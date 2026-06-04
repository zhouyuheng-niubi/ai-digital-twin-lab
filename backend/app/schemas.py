from datetime import datetime
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class TwinAssetCreate(BaseModel):
    name: str = Field(..., description="Asset name")
    asset_type: str = Field(..., description="Asset type, e.g. motor/pump")
    location: str = Field(..., description="Physical location")
    tags: List[str] = Field(default_factory=list)


class TwinAsset(TwinAssetCreate):
    asset_id: str
    created_at: datetime


class TelemetryPoint(BaseModel):
    metric: str
    value: float
    unit: str
    ts: datetime


class TwinSnapshot(BaseModel):
    asset_id: str
    health_score: int = Field(..., ge=0, le=100)
    status: str
    telemetry: List[TelemetryPoint]
    last_sync_at: datetime


class AlertRule(BaseModel):
    metric: str
    op: str = Field(..., description=">, <, >=, <=")
    threshold: float
    severity: str = Field(default="medium")


class Alert(BaseModel):
    alert_id: str
    asset_id: str
    metric: str
    current_value: float
    threshold: float
    severity: str
    message: str
    created_at: datetime


class CopilotQuery(BaseModel):
    asset_id: Optional[str] = None
    question: str


class CopilotInsight(BaseModel):
    answer: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    recommended_actions: List[str]
    references: Dict[str, str] = Field(default_factory=dict)


class IoTTelemetryIngest(BaseModel):
    asset_id: str
    source: str = Field(default="mqtt")
    telemetry: List[TelemetryPoint]


class IoTTelemetryQuery(BaseModel):
    asset_id: str
    metric: Optional[str] = None
    limit: int = Field(default=50, ge=1, le=500)


class WorkOrderCreate(BaseModel):
    asset_id: str
    title: str
    description: str
    severity: str = Field(default="medium")
    source_alert_id: Optional[str] = None


class WorkOrder(BaseModel):
    workorder_id: str
    asset_id: str
    title: str
    description: str
    severity: str
    status: str
    source_alert_id: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class WorkOrderStatusUpdate(BaseModel):
    status: str = Field(..., description="open, in_progress, resolved, closed")


class KnowledgeChunk(BaseModel):
    chunk_id: str
    topic: str
    content: str


class RagQuery(BaseModel):
    question: str
    asset_id: Optional[str] = None
    top_k: int = Field(default=3, ge=1, le=10)
