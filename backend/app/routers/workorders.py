from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.workorder import (
    WorkOrderCreate,
    WorkOrderLogOut,
    WorkOrderOut,
    WorkOrderStats,
    WorkOrderTransition,
)
from backend.app.services.workorder_service import workorder_service

router = APIRouter(prefix="/api/workorders", tags=["工单管理"])


@router.post("/", response_model=WorkOrderOut)
def create_workorder(body: WorkOrderCreate, user: dict = Depends(get_current_user)):
    return workorder_service.create(user["org_id"], user["user_id"], body)


@router.get("/", response_model=list[WorkOrderOut])
def list_workorders(
    asset_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    assigned_to: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
):
    return workorder_service.list_workorders(
        org_id=user["org_id"],
        asset_id=asset_id,
        status=status,
        assigned_to=assigned_to,
    )


@router.get("/stats", response_model=WorkOrderStats)
def workorder_stats(user: dict = Depends(get_current_user)):
    return workorder_service.get_stats(user["org_id"])


@router.get("/my", response_model=list[WorkOrderOut])
def my_workorders(user: dict = Depends(get_current_user)):
    return workorder_service.list_workorders(
        org_id=user["org_id"], assigned_to=user["user_id"]
    )


@router.get("/{wo_id}", response_model=dict)
def get_workorder(wo_id: str, user: dict = Depends(get_current_user)):
    try:
        order = workorder_service.get(wo_id)
        logs = workorder_service.get_logs(wo_id)
        return {"workorder": order, "logs": logs}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="workorder not found") from exc


@router.patch("/{wo_id}/status", response_model=WorkOrderOut)
def transition_status(
    wo_id: str,
    body: WorkOrderTransition,
    user: dict = Depends(get_current_user),
):
    try:
        return workorder_service.transition(wo_id, user["user_id"], body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="workorder not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/{wo_id}/assign", response_model=WorkOrderOut)
def assign_workorder(
    wo_id: str,
    body: dict,
    user: dict = Depends(get_current_user),
):
    payload = WorkOrderTransition(
        action="assign",
        assigned_to=body.get("assigned_to"),
    )
    return workorder_service.transition(wo_id, user["user_id"], payload)


@router.get("/{wo_id}/effect-report")
def get_effect_report(wo_id: str, user: dict = Depends(get_current_user)):
    """维修效果验证报告 — PDCA 闭环最后一环"""
    return workorder_service.evaluate_repair_effect(wo_id)
