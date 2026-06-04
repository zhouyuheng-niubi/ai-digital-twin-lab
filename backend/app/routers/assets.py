from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.asset import (
    AssetCreate,
    AssetOut,
    AssetRelationCreate,
    AssetRelationOut,
    AssetUpdate,
    SensorPointCreate,
    SensorPointOut,
)
from backend.app.services.asset_service import asset_service

router = APIRouter(prefix="/api/assets", tags=["资产管理"])


@router.post("/", response_model=AssetOut)
def create_asset(body: AssetCreate, user: dict = Depends(get_current_user)):
    return asset_service.create(user["org_id"], body)


@router.get("/", response_model=list[AssetOut])
def list_assets(
    asset_type: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    parent_id: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
):
    return asset_service.list_assets(
        org_id=user["org_id"],
        asset_type=asset_type,
        status=status,
        parent_id=parent_id,
        search=search,
    )


@router.get("/{asset_id}", response_model=AssetOut)
def get_asset(asset_id: str, user: dict = Depends(get_current_user)):
    return asset_service.get(asset_id)


@router.put("/{asset_id}", response_model=AssetOut)
def update_asset(
    asset_id: str, body: AssetUpdate, user: dict = Depends(get_current_user)
):
    return asset_service.update(asset_id, body)


@router.delete("/{asset_id}", status_code=204)
def delete_asset(asset_id: str, user: dict = Depends(get_current_user)):
    asset_service.delete(asset_id)


@router.post("/{asset_id}/relations", response_model=AssetRelationOut)
def create_relation(
    asset_id: str,
    body: AssetRelationCreate,
    user: dict = Depends(get_current_user),
):
    return asset_service.create_relation(asset_id, body)


@router.get("/{asset_id}/relations", response_model=list[AssetRelationOut])
def list_relations(asset_id: str, user: dict = Depends(get_current_user)):
    return asset_service.get_relations(asset_id)


@router.post("/{asset_id}/sensors", response_model=SensorPointOut)
def create_sensor(
    asset_id: str,
    body: SensorPointCreate,
    user: dict = Depends(get_current_user),
):
    return asset_service.create_sensor(asset_id, body)


@router.get("/{asset_id}/sensors", response_model=list[SensorPointOut])
def list_sensors(asset_id: str, user: dict = Depends(get_current_user)):
    return asset_service.get_sensors(asset_id)


@router.get("/{asset_id}/lcc-analysis")
def get_lcc_analysis(asset_id: str, user: dict = Depends(get_current_user)):
    """获取设备全生命Maintainer期经济模型 (LCC) 及 ROI 建议"""
    return asset_service.get_lcc_analysis(asset_id)
