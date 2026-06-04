from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class TokenPayload(BaseModel):
    user_id: str
    org_id: str
    username: str
    roles: List[str]
    permissions: List[str]


class UserCreate(BaseModel):
    username: str
    password: str
    display_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    org_id: str
    role_codes: List[str] = Field(default_factory=list)


class UserUpdate(BaseModel):
    display_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    status: Optional[str] = None


class UserOut(BaseModel):
    user_id: str
    org_id: str
    username: str
    display_name: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    status: str
    roles: List[str] = Field(default_factory=list)
    last_login_at: Optional[datetime] = None
    created_at: datetime


class PasswordChange(BaseModel):
    old_password: str
    new_password: str


class OrgCreate(BaseModel):
    org_name: str
    org_type: str = "factory"
    parent_org_id: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    address: Optional[str] = None


class OrgOut(BaseModel):
    org_id: str
    org_name: str
    org_type: str
    parent_org_id: Optional[str]
    status: str
    created_at: datetime


class RoleOut(BaseModel):
    role_id: str
    role_name: str
    role_code: str
    description: Optional[str]
    permissions: List[str]
