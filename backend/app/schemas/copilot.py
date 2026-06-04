from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class CopilotChatRequest(BaseModel):
    session_id: Optional[str] = None
    asset_id: Optional[str] = None
    question: str
    context_window: int = Field(default=5, ge=1, le=20)


class CopilotInsight(BaseModel):
    answer: str
    confidence: float = Field(ge=0.0, le=1.0)
    recommended_actions: List[str]
    references: Dict[str, Any] = Field(default_factory=dict)


class CopilotDiagnoseRequest(BaseModel):
    asset_id: str


class CopilotReportRequest(BaseModel):
    asset_id: str
    report_type: str = "inspection"
    period_days: int = 7


class CopilotSessionOut(BaseModel):
    session_id: str
    user_id: str
    asset_id: Optional[str]
    title: Optional[str]
    created_at: datetime


class CopilotMessageOut(BaseModel):
    message_id: str
    role: str
    content: str
    metadata: Dict[str, Any]
    created_at: datetime
