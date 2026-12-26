from __future__ import annotations

from typing import Any
import pandas as pd


def run_abc_analysis(
    df: pd.DataFrame,
    dimension_col: str,
    value_col: str,
    a_cutoff: float = 80.0,
    b_cutoff: float = 95.0,
) -> dict[str, Any]:
    grouped = (
        df.groupby(dimension_col, dropna=False)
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
        if cumulative <= a_cutoff:
            abc_class = "A"
        elif cumulative <= b_cutoff:
            abc_class = "B"
        else:
            abc_class = "C"

        rows.append(
            {
                "key": str(key),
                "record_count": int(row["record_count"]),
                "value": round(val, 4),
                "share_pct": round(share, 2),
                "cumulative_pct": round(cumulative, 2),
                "extras": {"abc_class": abc_class},
            }
        )

    return {
        "method": "abc_concentration",
        "dimension": dimension_col,
        "metric_id": value_col,
        "chart_hint": "bar",
        "cutoffs": {"A": a_cutoff, "B": b_cutoff},
        "rows": rows,
    }
