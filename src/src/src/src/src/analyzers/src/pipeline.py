from __future__ import annotations

from typing import Any
import pandas as pd

from .analyzers import (
    run_abc_analysis,
    run_cross_tab_matrix,
    run_pareto_analysis,
    run_spc_analysis,
)
from .ingestion import ingest_bytes
from .router import build_analysis_plan
from .schema import AlertItem, KPIItem


def run_pipeline(
    data: bytes,
    file_name: str,
    sheet_name: str | None = None,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    ingested = ingest_bytes(data, file_name=file_name, sheet_name=sheet_name)
    df = ingested.df
    payload = ingested.payload

    plan = build_analysis_plan(df)
    cols_lower = {c.lower(): c for c in df.columns}

    # Temel sayısal KPI'lar
    for col in plan.metric_columns[:4]:
        s = pd.to_numeric(df[col], errors="coerce")
        payload.kpis.append(
            KPIItem(
                id=f"sum_{col.lower()}",
                label=f"Toplam {col}",
                source_columns=[col],
                aggregation="sum",
                value=round(float(s.sum()), 2),
                unit="adet",
                status="unrated",
            )
        )

    breakdowns: list[dict[str, Any]] = []
    matrices: list[dict[str, Any]] = []

    prod_col = cols_lower.get("uretilen_adet")
    def_col = cols_lower.get("hatali_adet")
    defect_type_col = cols_lower.get("hata_turu")

    if prod_col and def_col:
        total_prod = float(pd.to_numeric(df[prod_col], errors="coerce").sum())
        total_def = float(pd.to_numeric(df[def_col], errors="coerce").sum())
        rate = (total_def / total_prod * 100.0) if total_prod > 0 else 0.0
        payload.kpis.append(
            KPIItem(
                id="overall_defect_rate",
                label="Genel Hata Orani",
                source_columns=[prod_col, def_col],
                aggregation="ratio",
                value=round(rate, 2),
                unit="%",
                status="critical" if rate >= 5.0 else ("warning" if rate >= 3.0 else "ok"),
            )
        )
        if defect_type_col:
            breakdowns.append(
                run_pareto_analysis(df, dimension_col=defect_type_col, value_col=def_col, exclude_values={"Hata Yok"})
            )
        spc_res = run_spc_analysis(df, produced_col=prod_col, defective_col=def_col)
        if spc_res.get("violation_count", 0) > 0:
            payload.alerts.append(
                AlertItem(
                    alert_id="spc_01",
                    severity="warning",
                    category="anomaly",
                    title=f"SPC kontrol siniri asimi: {spc_res['violation_count']} kayit",
                    evidence={"center_line_pct": spc_res.get("center_line_pct")},
                    recommended_action="Kontrol disi noktalardaki makine, vardiya ve lot kayitlarini inceleyin.",
                )
            )
        breakdowns.append(spc_res)
    elif plan.metric_columns:
        spc_res = run_spc_analysis(df, metric_col=plan.metric_columns[0])
        if spc_res.get("violation_count", 0) > 0:
            payload.alerts.append(
                AlertItem(
                    alert_id="spc_01",
                    severity="warning",
                    category="anomaly",
                    title=f"SPC anomali tespit edildi: {spc_res['violation_count']} kayit",
                    evidence={"metric": plan.metric_columns[0]},
                    recommended_action="Ayrik degerlerin kaynak loglarini kontrol edin.",
                )
            )

    if plan.dimension_columns and plan.metric_columns:
        dim0 = plan.dimension_columns[0]
        met0 = def_col or plan.metric_columns[0]
        breakdowns.append(run_abc_analysis(df, dimension_col=dim0, value_col=met0))

    if len(plan.dimension_columns) >= 2 and plan.metric_columns:
        r_dim, c_dim = plan.dimension_columns[0], plan.dimension_columns[1]
        met0 = def_col or plan.metric_columns[0]
        matrices.append(run_cross_tab_matrix(df, row_dim=r_dim, col_dim=c_dim, value_col=met0))

    payload.breakdowns = breakdowns
    payload.matrices = matrices
    return df, payload.model_dump()
