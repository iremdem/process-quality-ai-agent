from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class DateRange(BaseModel):
    start: str | None = None
    end: str | None = None
    timezone: str = "UTC"


class SourceInfo(BaseModel):
    file_name: str
    sheets: list[str] = Field(default_factory=list)
    inferred_domain: str = "generic_tabular"
    row_count: int = Field(ge=0)
    column_count: int = Field(ge=0)
    checksum_sha256: str


class ColumnProfile(BaseModel):
    name: str
    role: Literal["time", "metric", "dimension", "id", "flag", "text"]
    dtype: str
    null_pct: float = Field(ge=0.0, le=100.0)
    unique_count: int = Field(ge=0)


class SchemaProfile(BaseModel):
    primary_time_column: str | None = None
    columns: list[ColumnProfile]


class QualityCheck(BaseModel):
    code: str
    severity: Literal["info", "low", "medium", "high", "critical"]
    affected_rows: int = Field(ge=0)
    affected_pct: float = 0.0
    passed: bool
    columns_involved: list[str] = Field(default_factory=list)
    description: str


class DataQualityReport(BaseModel):
    status: Literal["ok", "warning", "critical"]
    duplicate_rows: int = Field(ge=0)
    missing_cells: int = Field(ge=0)
    parsing_fixes: list[str] = Field(default_factory=list)
    checks: list[QualityCheck] = Field(default_factory=list)


class ThresholdSpec(BaseModel):
    warning: float | None = None
    critical: float | None = None
    direction: Literal["higher_is_worse", "lower_is_worse", "band"] = "higher_is_worse"
    is_default: bool = True


class KPIItem(BaseModel):
    id: str
    label: str
    source_columns: list[str] = Field(default_factory=list)
    aggregation: Literal["sum", "mean", "median", "count", "distinct_count", "ratio", "custom"]
    value: float | None = None
    unit: str = ""
    threshold: ThresholdSpec | None = None
    status: Literal["ok", "warning", "critical", "unrated"] = "unrated"


class AlertItem(BaseModel):
    alert_id: str
    severity: Literal["info", "warning", "critical"]
    category: Literal["threshold", "anomaly", "data_quality", "trend"]
    title: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    recommended_action: str = ""


class UniversalAnalyticsPayload(BaseModel):
    schema_version: str = "1.0.0"
    run_id: str
    generated_at: str
    source: SourceInfo
    schema_profile: SchemaProfile
    data_quality: DataQualityReport
    kpis: list[KPIItem] = Field(default_factory=list)
    breakdowns: list[dict[str, Any]] = Field(default_factory=list)
    matrices: list[dict[str, Any]] = Field(default_factory=list)
    time_series: list[dict[str, Any]] = Field(default_factory=list)
    alerts: list[AlertItem] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)
