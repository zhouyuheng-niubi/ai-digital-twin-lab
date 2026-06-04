"""Control command API endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.app.middleware.auth import get_current_user
from backend.app.services.control_service import control_service, COMMAND_TYPES

router = APIRouter(prefix="/api/control", tags=["反向控制"])


@router.get("/command-types")
def list_command_types(user: dict = Depends(get_current_user)):
    """获取支持的指令类型"""
    return [{"type": k, **v} for k, v in COMMAND_TYPES.items()]


@router.post("/commands")
def create_command(body: dict, user: dict = Depends(get_current_user)):
    """创建控制指令"""
    return control_service.create_command(
        org_id=user["org_id"],
        asset_id=body["asset_id"],
        command_type=body["command_type"],
        target_value=body.get("target_value"),
        created_by=user["user_id"],
        reason=body.get("reason", ""),
    )


@router.get("/commands")
def list_commands(
    status: str = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    user: dict = Depends(get_current_user),
):
    """列出控制指令"""
    return control_service.list_commands(user["org_id"], status=status, limit=limit)


@router.get("/commands/{cmd_id}")
def get_command(cmd_id: str, user: dict = Depends(get_current_user)):
    return control_service.get_command(cmd_id)


@router.post("/commands/{cmd_id}/approve")
def approve_command(cmd_id: str, user: dict = Depends(get_current_user)):
    """审批通过指令"""
    return control_service.transition(cmd_id, "approved", user["user_id"], "审批通过")


@router.post("/commands/{cmd_id}/reject")
def reject_command(cmd_id: str, body: dict = None, user: dict = Depends(get_current_user)):
    """驳回指令"""
    remark = (body or {}).get("remark", "审批驳回")
    return control_service.transition(cmd_id, "rejected", user["user_id"], remark)


@router.post("/commands/{cmd_id}/execute")
def execute_command(cmd_id: str, user: dict = Depends(get_current_user)):
    """执行指令 (模拟 OPC-UA 下发)"""
    return control_service.execute_command(cmd_id, user["user_id"])


@router.get("/stats")
def command_stats(user: dict = Depends(get_current_user)):
    """指令统计"""
    return control_service.get_command_stats(user["org_id"])
