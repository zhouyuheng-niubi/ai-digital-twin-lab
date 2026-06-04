from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.middleware.auth import get_current_user, require_permission
from backend.app.schemas.auth import OrgCreate, OrgOut
from backend.app.services.auth_service import auth_service

router = APIRouter(prefix="/api/orgs", tags=["组织管理"])


@router.post("/", response_model=OrgOut)
def create_org(
    body: OrgCreate,
    _: dict = Depends(require_permission("org:write")),
):
    return auth_service.create_org(body)


@router.get("/", response_model=list[OrgOut])
def list_orgs(user: dict = Depends(get_current_user)):
    return auth_service.list_orgs(user["org_id"])


@router.get("/{org_id}", response_model=OrgOut)
def get_org(org_id: str, user: dict = Depends(get_current_user)):
    try:
        return auth_service.get_org(org_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="org not found") from exc


@router.put("/{org_id}", response_model=OrgOut)
def update_org(
    org_id: str,
    body: OrgCreate,
    _: dict = Depends(require_permission("org:write")),
):
    try:
        return auth_service.update_org(org_id, body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="org not found") from exc
