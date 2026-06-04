from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class MetricStatus(BaseModel):
    metric: str
    value: float
    unit: str
    normal_range: List[float]
    status: str
    ts: datetime


class TwinSnapshot(BaseModel):
    asset_id: str
    asset_name: str
    health_score: int = Field(ge=0, le=100)
    health_grade: str
    status: str
    risk_level: str
    telemetry: List[MetricStatus]
    running_hours: Optional[float] = None
    next_maintenance_in_days: Optional[int] = None
    active_alerts_count: int = 0
    last_sync_at: datetime


class TwinOverview(BaseModel):
    total_assets: int
    online_assets: int
    health_distribution: dict
    status_distribution: dict


class HealthHistoryPoint(BaseModel):
    ts: datetime
    health_score: int
    health_grade: str
