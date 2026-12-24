from __future__ import annotations

from dataclasses import dataclass, field
import csv
import io
import uuid
import pandas as pd

from .schema import AlertItem, DataQualitySummary, SourceInfo, UniversalAnalyticsPayload


@dataclass
class IngestedData:
    df: pd.DataFrame
    payload: UniversalAnalyticsPayload
    fixes: list[str] = field(default_factory=list)


def _read_csv(data: bytes, fixes: list[str]) -> pd.DataFrame:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1254")
        fixes.append("Türkçe karakter kodlaması (Windows-1254) çevrildi.")
    try:
        sep = csv.Sniffer().sniff(text.split("\n", 1)[0], delimiters=",;\t|").delimiter
    except csv.Error:
        sep = ","
    if sep == ",":
        return pd.read_csv(io.StringIO(text))
    fixes.append(f"Ayraç '{'sekme' if sep == chr(9) else sep}' olarak algılandı.")
    df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str)
    # Türkçe sayı biçimi: 1.250 (binlik) ve 3,5 (ondalık)
    for col in df.columns:
        values = df[col].dropna().str.strip()
        if values.empty:
            continue
        if values.str.fullmatch(r"-?(\d+|\d{1,3}(\.\d{3})+)(,\d+)?").all():
            if values.str.contains(r"[.,]").any():
                fixes.append(f"{col}: Türkçe sayı biçimi sayıya çevrildi.")
            df[col] = pd.to_numeric(df[col].str.strip().str.replace(".", "", regex=False).str.replace(",", ".", regex=False))
        elif values.str.fullmatch(r"-?\d+(\.\d+)?").all():
            df[col] = pd.to_numeric(df[col].str.strip())
    return df


def _clean(df: pd.DataFrame, fixes: list[str]) -> pd.DataFrame:
    empty = int(df.isna().all(axis=1).sum())
    if empty:
        df = df.dropna(how="all")
        fixes.append(f"{empty} boş satır silindi.")
    trimmed = 0
    for col in df.columns:
        if not pd.api.types.is_string_dtype(df[col]):
            continue
        new = df[col].map(lambda v: v.strip() if isinstance(v, str) else v)
        trimmed += int(((new != df[col]) & df[col].notna()).sum())
        df[col] = new
        values = new.dropna().astype(str)
        if len(values) and values.str.fullmatch(r"\d{1,2}[./]\d{1,2}[./]\d{4}").all():
            df[col] = pd.to_datetime(new.str.replace("/", ".", regex=False), format="%d.%m.%Y", errors="coerce")
            fixes.append(f"{col}: gün.ay.yıl tarihleri çevrildi.")
    if trimmed:
        fixes.append(f"{trimmed} hücredeki fazla boşluk temizlendi.")
    dups = int(df.duplicated().sum())
    if dups:
        df = df.drop_duplicates()
        fixes.append(f"{dups} birebir tekrar eden satır silindi.")
    return df.reset_index(drop=True)


def ingest_bytes(data: bytes, file_name: str, sheet_name: str | None = None) -> IngestedData:
    lower = file_name.lower()
    fixes: list[str] = []
    if lower.endswith(".csv"):
        df = _read_csv(data, fixes)
    else:
        excel_file = pd.ExcelFile(io.BytesIO(data))
        target_sheet = sheet_name if (sheet_name in excel_file.sheet_names) else 0
        df = pd.read_excel(excel_file, sheet_name=target_sheet)

    df.columns = [str(c).strip() for c in df.columns]
    df = _clean(df, fixes)
    dup_count = int(df.duplicated().sum())
    missing_cells = int(df.isna().sum().sum())

    cols_text = " ".join(c.lower() for c in df.columns)
    if any(k in cols_text for k in ("hata", "defect", "uretilen", "üretilen", "spc")):
        domain = "manufacturing_quality"
    elif any(k in cols_text for k in ("sevkiyat", "lojistik", "rota", "truck")):
        domain = "logistics_supply_chain"
    else:
        domain = "process_analytics"

    alerts: list[AlertItem] = []
    if dup_count > 0:
        alerts.append(
            AlertItem(
                alert_id="dq_dup",
                severity="warning",
                category="data_quality",
                title=f"{dup_count} tekrarlı satır tespit edildi",
                recommended_action="Tekrarlı kayıtları doğrulayıp tekilleştirin.",
            )
        )
    if missing_cells > 0:
        alerts.append(
            AlertItem(
                alert_id="dq_missing",
                severity="info",
                category="data_quality",
                title=f"{missing_cells} boş hücre tespit edildi",
                recommended_action="Eksik değerlerin analiz kapsamına etkisini kontrol edin.",
            )
        )

    payload = UniversalAnalyticsPayload(
        run_id=uuid.uuid4().hex[:8],
        source=SourceInfo(
            file_name=file_name,
            row_count=int(len(df)),
            column_count=int(len(df.columns)),
            inferred_domain=domain,
        ),
        data_quality=DataQualitySummary(
            status="warning" if (dup_count > 0 or missing_cells > 0) else "ok",
            duplicate_rows=dup_count,
            missing_cells=missing_cells,
        ),
        alerts=alerts,
    )
    return IngestedData(df=df, payload=payload, fixes=fixes)
