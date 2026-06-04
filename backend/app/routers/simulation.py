from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.simulation import (
    FaultPropagationRequest,
    FaultPropagationResponse,
    MaintenanceWindowRequest,
    MaintenanceWindowResponse,
    SimulationRecordOut,
    WhatIfRequest,
    WhatIfResponse,
)
from backend.app.services.simulation_service import simulation_service

router = APIRouter(prefix="/api/simulation", tags=["仿真推演"])


@router.post("/what-if", response_model=WhatIfResponse)
def what_if(body: WhatIfRequest, user: dict = Depends(get_current_user)):
    return simulation_service.what_if(
        asset_id=body.asset_id,
        scenario=body.scenario,
        params=body.parameters,
        user_id=user.get("user_id"),
    )


@router.post("/fault-propagation", response_model=FaultPropagationResponse)
def fault_propagation(
    body: FaultPropagationRequest, user: dict = Depends(get_current_user)
):
    return simulation_service.fault_propagation(
        asset_id=body.asset_id,
        fault_type=body.fault_type,
    )


@router.post("/maintenance-window", response_model=MaintenanceWindowResponse)
def maintenance_window(
    body: MaintenanceWindowRequest, user: dict = Depends(get_current_user)
):
    return simulation_service.maintenance_window(
        asset_id=body.asset_id,
        urgency=body.urgency,
    )


@router.get("/history", response_model=list[SimulationRecordOut])
def simulation_history(user: dict = Depends(get_current_user)):
    return simulation_service.list_records()


@router.post("/compare")
def compare_scenarios(body: dict, user: dict = Depends(get_current_user)):
    """多场景仿真对比 — 同时推演多个 What-If 场景并排名"""
    return simulation_service.compare_scenarios(
        asset_id=body["asset_id"],
        scenarios=body["scenarios"],
        user_id=user.get("user_id"),
    )
