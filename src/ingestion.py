from __future__ import annotations

from dataclasses import dataclass
import io
import uuid
import pandas as pd

from .schema import AlertItem, DataQualitySummary, SourceInfo, UniversalAnalyticsPayload


@dataclass
class IngestedData:
    df: pd.DataFrame
    payload: UniversalAnalyticsPayload


def ingest_bytes(data: bytes, file_name: str, sheet_name: str | None = None) -> IngestedData:
    lower = file_name.lower()
    if lower.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(data))
    else:
        excel_file = pd.ExcelFile(io.BytesIO(data))
        target_sheet = sheet_name if (sheet_name in excel_file.sheet_names) else 0
        df = pd.read_excel(excel_file, sheet_name=target_sheet)

    df.columns = [str(c).strip() for c in df.columns]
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
    return IngestedData(df=df, payload=payload)
