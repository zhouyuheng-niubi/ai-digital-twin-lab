from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AlertRuleCreate(BaseModel):
    rule_name: str
    rule_type: str = "threshold"
    target_asset_id: Optional[str] = None
    target_metric: Optional[str] = None
    condition: Dict[str, Any] = Field(default_factory=dict)
    severity: str = "medium"
    cooldown_sec: int = 300


class AlertRuleUpdate(BaseModel):
    rule_name: Optional[str] = None
    condition: Optional[Dict[str, Any]] = None
    severity: Optional[str] = None
    enabled: Optional[bool] = None


class AlertRuleOut(BaseModel):
    rule_id: str
    org_id: str
    rule_name: str
    rule_type: str
    target_asset_id: Optional[str]
    target_metric: Optional[str]
    condition: Dict[str, Any]
    severity: str
    cooldown_sec: int
    enabled: bool
    created_at: datetime


class AlertOut(BaseModel):
    alert_id: str
    org_id: str
    rule_id: Optional[str]
    asset_id: str
    metric: str
    current_value: Optional[float]
    threshold_value: Optional[float]
    severity: str
    status: str
    message: Optional[str]
    ack_by: Optional[str]
    ack_at: Optional[datetime]
    resolved_at: Optional[datetime]
    workorder_id: Optional[str]
    created_at: datetime


class AlertAck(BaseModel):
    remark: Optional[str] = None


class AlertStats(BaseModel):
    total: int
    by_severity: Dict[str, int]
    by_status: Dict[str, int]
    trend_7d: List[Dict[str, Any]]
