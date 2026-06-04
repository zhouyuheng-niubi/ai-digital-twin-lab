from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class WorkOrderCreate(BaseModel):
    asset_id: str
    title: str
    description: Optional[str] = None
    severity: str = "medium"
    alert_id: Optional[str] = None
    spare_parts: List[Dict[str, Any]] = Field(default_factory=list)


class WorkOrderTransition(BaseModel):
    action: str
    remark: Optional[str] = None
    assigned_to: Optional[str] = None
    effectiveness: Optional[str] = None


class WorkOrderOut(BaseModel):
    workorder_id: str
    org_id: str
    asset_id: str
    alert_id: Optional[str]
    workorder_code: str
    title: str
    description: Optional[str]
    severity: str
    status: str
    assigned_to: Optional[str]
    approved_by: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    feedback: Optional[str]
    effectiveness: Optional[str]
    created_by: Optional[str]
    created_at: datetime
    updated_at: datetime


class WorkOrderLogOut(BaseModel):
    log_id: str
    workorder_id: str
    action: str
    from_status: Optional[str]
    to_status: Optional[str]
    operator_id: Optional[str]
    remark: Optional[str]
    created_at: datetime


class WorkOrderStats(BaseModel):
    total: int
    by_status: Dict[str, int]
    by_severity: Dict[str, int]
    overdue: int
    avg_completion_hours: Optional[float]
