from __future__ import annotations

from typing import Any
import pandas as pd


def run_pareto_analysis(
    df: pd.DataFrame,
    dimension_col: str,
    value_col: str,
    exclude_values: set[str] | None = None,
) -> dict[str, Any]:
    work = df.copy()
    if exclude_values:
        mask = ~work[dimension_col].astype(str).str.strip().isin(exclude_values)
        work = work[mask]

    grouped = (
        work.groupby(dimension_col, dropna=False)
        .agg(
            record_count=(value_col, "count"),
            total_value=(value_col, "sum"),
        )
        .sort_values("total_value", ascending=False)
    )

    grand_total = float(grouped["total_value"].sum())
    rows: list[dict[str, Any]] = []
    cumulative = 0.0

    for key, row in grouped.iterrows():
        val = float(row["total_value"])
        share = (val / grand_total * 100.0) if grand_total > 0 else 0.0
        cumulative += share
        rows.append(
            {
                "key": str(key),
                "record_count": int(row["record_count"]),
                "value": round(val, 4),
                "share_pct": round(share, 2),
                "cumulative_pct": round(cumulative, 2),
            }
        )

    return {
        "method": "pareto",
        "dimension": dimension_col,
        "metric_id": value_col,
        "chart_hint": "pareto",
        "total": round(grand_total, 4),
        "rows": rows,
    }
