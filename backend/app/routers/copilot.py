from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.copilot import (
    CopilotChatRequest,
    CopilotDiagnoseRequest,
    CopilotInsight,
    CopilotReportRequest,
)
from backend.app.services.rag_service import rag_service

router = APIRouter(prefix="/api/copilot", tags=["AI助手"])


@router.post("/chat", response_model=CopilotInsight)
def chat(body: CopilotChatRequest, user: dict = Depends(get_current_user)):
    return rag_service.ask(
        question=body.question,
        asset_id=body.asset_id,
        top_k=body.context_window,
    )


@router.post("/diagnose", response_model=CopilotInsight)
def diagnose(body: CopilotDiagnoseRequest, user: dict = Depends(get_current_user)):
    return rag_service.diagnose_asset(asset_id=body.asset_id)


@router.post("/recommend-sop", response_model=CopilotInsight)
def recommend_sop(body: dict, user: dict = Depends(get_current_user)):
    return rag_service.ask(
        question=f"推荐SOP: {body.get('fault_type', '')}",
        asset_id=body.get("asset_id"),
    )


@router.post("/generate-report", response_model=CopilotInsight)
def generate_report(body: CopilotReportRequest, user: dict = Depends(get_current_user)):
    return rag_service.generate_report(
        asset_id=body.asset_id,
        report_type=body.report_type,
        period_days=body.period_days,
    )


@router.get("/history", response_model=list)
def list_sessions(user: dict = Depends(get_current_user)):
    return []


@router.get("/history/{session_id}", response_model=list)
def get_session(session_id: str, user: dict = Depends(get_current_user)):
    return []
