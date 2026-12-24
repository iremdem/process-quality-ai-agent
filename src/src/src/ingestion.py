from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import io
from pathlib import Path
import re
import uuid
import pandas as pd

from .schema import (
    AlertItem,
    ColumnProfile,
    DataQualityReport,
    KPIItem,
    QualityCheck,
    SchemaProfile,
    SourceInfo,
    UniversalAnalyticsPayload,
)


@dataclass
class IngestionResult:
    df: pd.DataFrame
    payload: UniversalAnalyticsPayload


def _compute_sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _split_merged_single_column(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    fixes: list[str] = []
    if df.shape[1] == 1 and len(df) > 0:
        header = str(df.columns[0])
        for sep in (",", ";", "\t", "|"):
            if sep in header:
                cols = [c.strip() for c in header.split(sep)]
                expanded = df.iloc[:, 0].astype(str).str.split(sep, expand=True)
                if expanded.shape[1] == len(cols):
                    expanded.columns = cols
                    fixes.append(f"single_column_split_sep_{repr(sep)}_{len(cols)}_cols")
                    return expanded, fixes
    return df, fixes


def _infer_domain(columns: list[str]) -> str:
    low = {c.lower() for c in columns}
    if {"uretilen_adet", "hatali_adet"}.issubset(low) or any("hata" in c or "defect" in c for c in low):
        return "manufacturing_quality"
    if any("delay" in c or "shipment" in c or "traffic" in c or "inventory" in c for c in low):
        return "logistics_operations"
    return "generic_tabular"


def _classify_column_role(series: pd.Series, col_name: str) -> str:
    name_l = col_name.lower()
    if pd.types.is_datetime64_any_dtype(series) or any(k in name_l for k in ("tarih", "date", "timestamp", "time")):
        return "time"
    if series.dropna().isin([0, 1, True, False]).all() and series.nunique(dropna=True) <= 2:
        return "flag"
    if pd.api.types.is_numeric_dtype(series):
        if re.search(r"(id|code|no|kod)$", name_l) and series.nunique(dropna=True) > 20:
            return "id"
        return "metric"
    nunique = series.nunique(dropna=True)
    if nunique <= max(30, int(len(series) * 0.15)):
        return "dimension"
    if re.search(r"(id|code|lot|sku|order)$", name_l):
        return "id"
    return "text"


def _detect_cross_field_mismatches(df: pd.DataFrame) -> QualityCheck | None:
    cols_map = {c.lower(): c for c in df.columns}
    delay_col = cols_map.get("logistics_delay")
    reason_col = cols_map.get("logistics_delay_reason")
    if not (delay_col and reason_col):
        return None

    delay_num = pd.to_numeric(df[delay_col], errors="coerce")
    reason_str = df[reason_col].astype(str).str.strip().str.lower()
    none_tokens = {"", "none", "nan", "null", "na", "-"}

    mismatch = ((delay_num == 1) & (reason_str.isin(none_tokens))) | (
        (delay_num == 0) & (~reason_str.isin(none_tokens))
    )
    count = int(mismatch.sum())
    if count == 0:
        return None
    pct = round(count / max(len(df), 1) * 100, 2)
    return QualityCheck(
        code="DELAY_REASON_MISMATCH",
        severity="high",
        affected_rows=count,
        affected_pct=pct,
        passed=False,
        columns_involved=[delay_col, reason_col],
        description=f"{delay_col} ile {reason_col} alanlari {count} kayitta (%{pct}) birbiriyle celisiyor.",
    )


def ingest_bytes(data: bytes, file_name: str, sheet_name: str | None = None) -> IngestionResult:
    checksum = _compute_sha256(data)
    suffix = Path(file_name).suffix.lower()
    sheets: list[str] = []

    if suffix in (".xlsx", ".xls"):
        excel_file = pd.ExcelFile(io.BytesIO(data))
        sheets = list(excel_file.sheet_names)
        target_sheet = sheet_name or sheets[0]
        raw_df = pd.read_excel(excel_file, sheet_name=target_sheet)
    else:
        raw_df = pd.read_csv(io.BytesIO(data))
        target_sheet = None

    df, fixes = _split_merged_single_column(raw_df)
    df.columns = [str(c).strip() for c in df.columns]

    for col in df.columns:
        col_l = col.lower()
        if any(k in col_l for k in ("tarih", "date", "timestamp")):
            parsed_dt = pd.to_datetime(df[col], errors="coerce")
            if parsed_dt.notna().mean() >= 0.7:
                df[col] = parsed_dt
                fixes.append(f"parsed_datetime_{col}")
                continue
        if df[col].dtype == object or str(df[col].dtype).startswith("string"):
            cleaned = df[col].astype(str).str.replace(",", ".", regex=False).str.strip()
            numeric_try = pd.to_numeric(cleaned, errors="coerce")
            non_null_orig = df[col].notna().sum()
            if non_null_orig > 0 and (numeric_try.notna().sum() / non_null_orig) >= 0.85:
                df[col] = numeric_try
                fixes.append(f"cast_numeric_{col}")

    duplicate_rows = int(df.duplicated().sum())
    missing_cells = int(df.isna().sum().sum())

    checks: list[QualityCheck] = []
    if duplicate_rows > 0:
        checks.append(
            QualityCheck(
                code="DUPLICATE_ROWS",
                severity="medium",
                affected_rows=duplicate_rows,
                affected_pct=round(duplicate_rows / max(len(df), 1) * 100, 2),
                passed=False,
                description=f"{duplicate_rows} tekrarlanan satir bulundu.",
            )
        )
    if missing_cells > 0:
        checks.append(
            QualityCheck(
                code="MISSING_CELLS",
                severity="medium",
                affected_rows=int(df.isna().any(axis=1).sum()),
                affected_pct=round(df.isna().any(axis=1).mean() * 100, 2),
                passed=False,
                description=f"Toplam {missing_cells} bos hucre tespit edildi.",
            )
        )
    mismatch_check = _detect_cross_field_mismatches(df)
    if mismatch_check:
        checks.append(mismatch_check)

    dq_status = "ok"
    if any(c.severity == "critical" and not c.passed for c in checks):
        dq_status = "critical"
    elif any(not c.passed for c in checks):
        dq_status = "warning"

    col_profiles: list[ColumnProfile] = []
    primary_time: str | None = None
    for col in df.columns:
        role = _classify_column_role(df[col], col)
        if role == "time" and primary_time is None:
            primary_time = col
        col_profiles.append(
            ColumnProfile(
                name=col,
                role=role,  # type: ignore[arg-type]
                dtype=str(df[col].dtype),
                null_pct=round(float(df[col].isna().mean() * 100), 2),
                unique_count=int(df[col].nunique(dropna=True)),
            )
        )

    kpis: list[KPIItem] = [
        KPIItem(
            id="row_count",
            label="Toplam Kayit",
            source_columns=[],
            aggregation="count",
            value=float(len(df)),
            unit="kayit",
            status="ok",
        )
    ]

    alerts: list[AlertItem] = []
    for idx, chk in enumerate(checks, start=1):
        if not chk.passed:
            alerts.append(
                AlertItem(
                    alert_id=f"dq_{idx:02d}",
                    severity="critical" if chk.severity == "critical" else "warning",
                    category="data_quality",
                    title=chk.description,
                    evidence={"code": chk.code, "affected_rows": chk.affected_rows, "affected_pct": chk.affected_pct},
                    recommended_action="Kaynak log/ETL kuralini dogrulayin ve karantina satirlarini inceleyin.",
                )
            )

    run_id = f"run_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    payload = UniversalAnalyticsPayload(
        run_id=run_id,
        generated_at=datetime.now(timezone.utc).isoformat(),
        source=SourceInfo(
            file_name=file_name,
            sheets=sheets,
            inferred_domain=_infer_domain(list(df.columns)),
            row_count=int(len(df)),
            column_count=int(len(df.columns)),
            checksum_sha256=checksum,
        ),
        schema_profile=SchemaProfile(primary_time_column=primary_time, columns=col_profiles),
        data_quality=DataQualityReport(
            status=dq_status,  # type: ignore[arg-type]
            duplicate_rows=duplicate_rows,
            missing_cells=missing_cells,
            parsing_fixes=fixes,
            checks=checks,
        ),
        kpis=kpis,
        alerts=alerts,
    )
    return IngestionResult(df=df, payload=payload)
