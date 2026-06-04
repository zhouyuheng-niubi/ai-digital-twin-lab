from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.middleware.auth import get_current_user, require_permission
from backend.app.schemas.alert import (
    AlertAck,
    AlertOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    AlertStats,
)
from backend.app.services.alert_service import alert_service

router = APIRouter(prefix="/api/alerts", tags=["告警中心"])


# ── Alert queries ──────────────────────────────────────────────


@router.get("/", response_model=list[AlertOut])
def list_alerts(
    asset_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    user: dict = Depends(get_current_user),
):
    return alert_service.list_alerts(
        org_id=user["org_id"],
        asset_id=asset_id,
        status=status,
        severity=severity,
        limit=limit,
    )


@router.get("/stats", response_model=AlertStats)
def alert_stats(user: dict = Depends(get_current_user)):
    return alert_service.get_stats(user["org_id"])


# ── Alert rules (MUST come before /{alert_id}) ────────────────


@router.post("/rules", response_model=AlertRuleOut)
def create_rule(
    body: AlertRuleCreate,
    user: dict = Depends(require_permission("alert:write")),
):
    return alert_service.create_rule(user["org_id"], body)


@router.get("/rules", response_model=list[AlertRuleOut])
def list_rules(user: dict = Depends(get_current_user)):
    return alert_service.list_rules(user["org_id"])


@router.put("/rules/{rule_id}", response_model=AlertRuleOut)
def update_rule(
    rule_id: str,
    body: AlertRuleUpdate,
    _: dict = Depends(require_permission("alert:write")),
):
    return alert_service.update_rule(rule_id, body)


@router.delete("/rules/{rule_id}", status_code=204)
def delete_rule(
    rule_id: str,
    _: dict = Depends(require_permission("alert:write")),
):
    alert_service.delete_rule(rule_id)


# ── Individual alert operations ───────────────────────────────


@router.get("/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: str, user: dict = Depends(get_current_user)):
    return alert_service.get_alert(alert_id)


@router.post("/{alert_id}/ack")
def ack_alert(
    alert_id: str,
    body: AlertAck,
    user: dict = Depends(get_current_user),
):
    alert_service.acknowledge(alert_id, user["user_id"])
    return {"message": "alert acknowledged"}


@router.post("/{alert_id}/resolve")
def resolve_alert(alert_id: str, user: dict = Depends(get_current_user)):
    alert_service.resolve(alert_id, user["user_id"])
    return {"message": "alert resolved"}
