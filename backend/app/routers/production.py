"""Production scheduling & federation API endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.app.middleware.auth import get_current_user
from backend.app.services.production_service import production_service
from backend.app.services.federation_service import federation_service

router = APIRouter(prefix="/api", tags=["排产&联邦"])


@router.post("/production/schedule")
def create_schedule(body: dict = None, user: dict = Depends(get_current_user)):
    """智能排产 — 生成优化生产计划 + 甘特图"""
    orders = (body or {}).get("orders")
    return production_service.schedule(user["org_id"], orders)


@router.get("/production/capacity")
def capacity_forecast(
    days: int = Query(default=7, ge=1, le=30),
    user: dict = Depends(get_current_user),
):
    """产能预测"""
    return production_service.capacity_forecast(user["org_id"], days)


@router.get("/federation/overview")
def federation_overview(user: dict = Depends(get_current_user)):
    """多工厂联邦管理 — 跨厂健康排名 + KPI 对比"""
    return federation_service.get_federation_overview()


@router.get("/spc/control-chart")
def spc_control_chart(
    metric: str = Query(default="temperature"),
    samples: int = Query(default=30, ge=10, le=100),
    user: dict = Depends(get_current_user),
):
    """SPC 统计过程控制 — 管控图 + 西部电子规则 + Cpk"""
    return federation_service.get_spc_control_chart(metric, samples)
