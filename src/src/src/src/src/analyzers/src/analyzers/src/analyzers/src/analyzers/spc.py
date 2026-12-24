from __future__ import annotations

from math import sqrt
from typing import Any
import numpy as np
import pandas as pd


def run_spc_analysis(
    df: pd.DataFrame,
    produced_col: str | None = None,
    defective_col: str | None = None,
    metric_col: str | None = None,
) -> dict[str, Any]:
    if produced_col and defective_col and produced_col in df.columns and defective_col in df.columns:
        prod = pd.to_numeric(df[produced_col], errors="coerce")
        defs = pd.to_numeric(df[defective_col], errors="coerce")
        valid = (prod > 0) & defs.notna()
        prod = prod[valid]
        defs = defs[valid]

        if len(prod) == 0:
            return {"method": "spc_control", "chart_type": "p_chart", "violations": [], "points": []}

        p_bar = float(defs.sum() / prod.sum())
        points: list[dict[str, Any]] = []
        violations: list[dict[str, Any]] = []

        for idx, (n_i, d_i) in enumerate(zip(prod.tolist(), defs.tolist())):
            p_i = float(d_i / n_i)
            sigma = sqrt(max(p_bar * (1.0 - p_bar) / n_i, 0.0))
            ucl = min(1.0, p_bar + 3.0 * sigma)
            lcl = max(0.0, p_bar - 3.0 * sigma)
            out_of_control = p_i > ucl or p_i < lcl
            point = {
                "index": idx,
                "value_pct": round(p_i * 100.0, 2),
                "ucl_pct": round(ucl * 100.0, 2),
                "lcl_pct": round(lcl * 100.0, 2),
                "ooc": out_of_control,
            }
            points.append(point)
            if out_of_control:
                violations.append(point)

        return {
            "method": "spc_control",
            "chart_type": "p_chart",
            "center_line_pct": round(p_bar * 100.0, 2),
            "violation_count": len(violations),
            "points": points[:200],
            "violations": violations[:50],
        }

    if not metric_col or metric_col not in df.columns:
        return {"method": "spc_control", "chart_type": "none", "violations": [], "points": []}

    series = pd.to_numeric(df[metric_col], errors="coerce").dropna()
    if len(series) < 3:
        return {"method": "spc_control", "chart_type": "xmr", "violations": [], "points": []}

    mean_val = float(series.mean())
    std_val = float(series.std(ddof=1))
    ucl = mean_val + 3.0 * std_val
    lcl = mean_val - 3.0 * std_val

    points = []
    violations = []
    for idx, val in enumerate(series.tolist()):
        ooc = bool(std_val > 0 and (val > ucl or val < lcl))
        item = {
            "index": idx,
            "value": round(float(val), 4),
            "ucl": round(ucl, 4),
            "lcl": round(lcl, 4),
            "ooc": ooc,
        }
        points.append(item)
        if ooc:
            violations.append(item)

    return {
        "method": "spc_control",
        "chart_type": "xmr",
        "metric": metric_col,
        "center_line": round(mean_val, 4),
        "violation_count": len(violations),
        "points": points[:200],
        "violations": violations[:50],
    }
