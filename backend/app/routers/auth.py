from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.auth import (
    LoginRequest,
    PasswordChange,
    TokenResponse,
    UserOut,
)
from backend.app.services.auth_service import auth_service

router = APIRouter(prefix="/api/auth", tags=["认证"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest):
    try:
        return auth_service.login(body.username, body.password)
    except KeyError as exc:
        raise HTTPException(status_code=401, detail="invalid credentials") from exc


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: dict):
    try:
        return auth_service.refresh_token(body["refresh_token"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="invalid refresh token") from exc


@router.post("/logout")
def logout(user: dict = Depends(get_current_user)):
    auth_service.logout(user["user_id"])
    return {"message": "logged out"}


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(get_current_user)):
    try:
        return auth_service.get_user(user["user_id"])
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="user not found") from exc


@router.put("/password")
def change_password(body: PasswordChange, user: dict = Depends(get_current_user)):
    try:
        auth_service.change_password(
            user["user_id"], body.old_password, body.new_password
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"message": "password changed"}
