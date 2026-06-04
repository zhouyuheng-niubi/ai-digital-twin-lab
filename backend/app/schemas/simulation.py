from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class WhatIfRequest(BaseModel):
    asset_id: str
    scenario: str = "high_load"
    parameters: Dict[str, Any] = Field(default_factory=dict)


class PredictedOutcome(BaseModel):
    metric: str
    current: float
    predicted: float
    risk: str


class WhatIfResponse(BaseModel):
    scenario: str
    predicted_outcomes: List[PredictedOutcome]
    risk_summary: str
    recommended_actions: List[str]


class FaultPropagationRequest(BaseModel):
    asset_id: str
    fault_type: str


class FaultImpact(BaseModel):
    asset_id: str
    asset_name: str
    impact_level: str
    estimated_delay_hours: float


class FaultPropagationResponse(BaseModel):
    source_asset_id: str
    fault_type: str
    impacts: List[FaultImpact]
    total_affected: int


class MaintenanceWindowRequest(BaseModel):
    asset_id: str
    urgency: str = "normal"


class MaintenanceWindowResponse(BaseModel):
    asset_id: str
    recommended_window: str
    risk_if_delayed: str
    estimated_downtime_hours: float


class SimulationRecordOut(BaseModel):
    sim_id: str
    asset_id: str
    scenario: str
    parameters: Dict[str, Any]
    results: Dict[str, Any]
    created_at: datetime
