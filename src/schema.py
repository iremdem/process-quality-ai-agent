from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class SourceInfo(BaseModel):
    file_name: str
    row_count: int
    column_count: int
    inferred_domain: str = "general_operations"


class KPIItem(BaseModel):
    id: str
    label: str
    source_columns: list[str] = Field(default_factory=list)
    aggregation: str = "sum"
    value: float | int | None = None
    unit: str = ""
    status: str = "unrated"


class AlertItem(BaseModel):
    alert_id: str
    severity: str = "info"
    category: str = "quality"
    title: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    recommended_action: str = ""


class DataQualitySummary(BaseModel):
    status: str = "ok"
    duplicate_rows: int = 0
    missing_cells: int = 0


class UniversalAnalyticsPayload(BaseModel):
    run_id: str = "local_run"
    source: SourceInfo
    data_quality: DataQualitySummary = Field(default_factory=DataQualitySummary)
    kpis: list[KPIItem] = Field(default_factory=list)
    alerts: list[AlertItem] = Field(default_factory=list)
    breakdowns: list[dict[str, Any]] = Field(default_factory=list)
    matrices: list[dict[str, Any]] = Field(default_factory=list)
