from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.middleware.auth import get_current_user
from backend.app.services.agent_service import agent_service
from backend.app.services.scheduler_service import scheduler_service

router = APIRouter(prefix="/api/agent", tags=["AI Agent"])


@router.post("/patrol")
def run_patrol(user: dict = Depends(get_current_user)):
    return agent_service.run_patrol(user["org_id"])


@router.get("/patrols")
def list_patrols(limit: int = 20, user: dict = Depends(get_current_user)):
    return agent_service.list_patrols(user["org_id"], limit=limit)


@router.get("/scheduler/status")
def scheduler_status(user: dict = Depends(get_current_user)):
    """获取定时巡检调度状态（日巡/Maintainer巡/月巡）"""
    return scheduler_service.get_status()


@router.post("/scheduler/trigger")
def scheduler_trigger(body: dict = None, user: dict = Depends(get_current_user)):
    """手动触发指定级别的巡检"""
    level = (body or {}).get("level", "daily")
    return scheduler_service.trigger_now(user["org_id"], level)
