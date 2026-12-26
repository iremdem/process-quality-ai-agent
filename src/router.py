from __future__ import annotations

from dataclasses import dataclass
import pandas as pd


@dataclass
class AnalysisPlan:
    time_columns: list[str]
    metric_columns: list[str]
    dimension_columns: list[str]
    flag_columns: list[str]
    methods: list[str]


def build_analysis_plan(df: pd.DataFrame) -> AnalysisPlan:
    time_columns = [
        col
        for col in df.columns
        if pd.api.types.is_datetime64_any_dtype(df[col])
        or any(k in col.lower() for k in ("tarih", "date", "timestamp"))
    ]
    metric_columns = [
        col
        for col in df.select_dtypes(include="number").columns
        if col not in time_columns
    ]
    flag_columns = [
        col
        for col in df.columns
        if col not in time_columns
        and col not in metric_columns
        and df[col].dropna().isin([0, 1, True, False]).all()
        and df[col].nunique(dropna=True) <= 2
    ]
    dimension_columns = [
        col
        for col in df.columns
        if col not in time_columns
        and col not in metric_columns
        and col not in flag_columns
        and df[col].nunique(dropna=True) <= 50
    ]

    methods = ["descriptive_kpi", "data_quality"]
    cols_lower = {c.lower() for c in df.columns}

    if {"uretilen_adet", "hatali_adet"}.issubset(cols_lower) or any(
        "hata" in c or "defect" in c for c in cols_lower
    ):
        methods.extend(["pareto", "spc_control"])

    if dimension_columns and metric_columns:
        methods.append("abc_concentration")

    if len(dimension_columns) >= 2 and metric_columns:
        methods.append("cross_tab_root_cause")

    if time_columns and metric_columns:
        methods.append("time_series_trend")

    return AnalysisPlan(
        time_columns=time_columns,
        metric_columns=metric_columns,
        dimension_columns=dimension_columns,
        flag_columns=flag_columns,
        methods=methods,
    )
