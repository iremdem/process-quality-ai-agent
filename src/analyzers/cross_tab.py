from __future__ import annotations

from typing import Any
import pandas as pd


def run_cross_tab_matrix(
    df: pd.DataFrame,
    row_dim: str,
    col_dim: str,
    value_col: str,
    agg: str = "sum",
    top_n_cells: int = 10,
) -> dict[str, Any]:
    pivot = df.pivot_table(
        index=row_dim,
        columns=col_dim,
        values=value_col,
        aggfunc=agg,
        fill_value=0.0,
    )

    cells: list[dict[str, Any]] = []
    for r_key in pivot.index:
        for c_key in pivot.columns:
            val = float(pivot.loc[r_key, c_key])
            cells.append(
                {
                    "row_key": str(r_key),
                    "col_key": str(c_key),
                    "value": round(val, 4),
                }
            )

    top_cells = sorted(cells, key=lambda x: x["value"], reverse=True)[:top_n_cells]
    return {
        "method": "cross_tab_root_cause",
        "row_dimension": row_dim,
        "col_dimension": col_dim,
        "metric_id": value_col,
        "agg": agg,
        "row_keys": [str(k) for k in pivot.index],
        "col_keys": [str(k) for k in pivot.columns],
        "cells": cells,
        "top_cells": top_cells,
    }
