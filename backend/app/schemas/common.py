from __future__ import annotations

from datetime import datetime
from typing import Any, Generic, List, Optional, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=200)


class PageResult(BaseModel, Generic[T]):
    total: int
    page: int
    page_size: int
    items: List[Any]


class HealthCheckResponse(BaseModel):
    status: str
    service: str
    version: str


class TelemetryPoint(BaseModel):
    metric: str
    value: float
    unit: str
    ts: datetime


class IoTIngest(BaseModel):
    asset_id: str
    source: str = Field(default="mqtt")
    telemetry: List[TelemetryPoint]


class TelemetryQuery(BaseModel):
    asset_id: str
    metric: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=500)
