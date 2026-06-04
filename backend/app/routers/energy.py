"""Energy and Carbon Footprint API endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.app.middleware.auth import get_current_user
from backend.app.services.energy_service import energy_service

router = APIRouter(prefix="/api/energy", tags=["能源与碳足迹"])


@router.get("/flow")
def get_energy_flow(user: dict = Depends(get_current_user)):
    """获取工厂能源流向 Sankey 图数据"""
    return energy_service.get_factory_energy_flow(user["org_id"])


@router.get("/carbon-trend")
def get_carbon_trend(
    days: int = Query(default=30, ge=1, le=365),
    user: dict = Depends(get_current_user)
):
    """获取碳足迹历史趋势"""
    return energy_service.get_carbon_footprint_trend(user["org_id"], days)


@router.get("/equipment-ranking")
def get_equipment_ranking(user: dict = Depends(get_current_user)):
    """获取高耗能/低耗能设备排行 (红黑榜)"""
    return energy_service.get_equipment_energy_ranking(user["org_id"])
