from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, status

from backend.app.config import JWT_ACCESS_EXPIRE_MINUTES
from backend.app.database import get_db
from backend.app.middleware.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from backend.app.schemas.auth import OrgCreate, OrgOut, TokenResponse, UserCreate, UserOut, UserUpdate


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


_DEFAULT_ROLES: list[dict] = [
    {
        "role_code": "super_admin",
        "role_name": "超级管理员",
        "description": "Full platform access",
        "permissions": json.dumps([
            "user:read", "user:write", "user:delete",
            "asset:read", "asset:write", "asset:delete",
            "alert:read", "alert:write", "alert:ack", "alert:admin",
            "workorder:read", "workorder:write", "workorder:approve",
            "knowledge:read", "knowledge:write",
            "simulation:run", "copilot:use",
            "dashboard:read", "audit:read", "system:admin",
        ]),
    },
    {
        "role_code": "factory_admin",
        "role_name": "工厂管理员",
        "description": "Factory-level administration",
        "permissions": json.dumps([
            "user:read", "user:write",
            "asset:read", "asset:write",
            "alert:read", "alert:write", "alert:ack", "alert:admin",
            "workorder:read", "workorder:write", "workorder:approve",
            "knowledge:read", "knowledge:write",
            "simulation:run", "copilot:use",
            "dashboard:read", "audit:read",
        ]),
    },
    {
        "role_code": "engineer",
        "role_name": "工程师",
        "description": "Engineering operations",
        "permissions": json.dumps([
            "asset:read", "asset:write",
            "alert:read", "alert:ack",
            "workorder:read", "workorder:write",
            "knowledge:read",
            "simulation:run", "copilot:use",
            "dashboard:read",
        ]),
    },
    {
        "role_code": "inspector",
        "role_name": "巡检员",
        "description": "Inspection and monitoring",
        "permissions": json.dumps([
            "asset:read",
            "alert:read", "alert:ack",
            "workorder:read", "workorder:write",
            "knowledge:read",
            "copilot:use",
            "dashboard:read",
        ]),
    },
    {
        "role_code": "manager",
        "role_name": "管理者",
        "description": "Management overview",
        "permissions": json.dumps([
            "asset:read",
            "alert:read",
            "workorder:read", "workorder:approve",
            "knowledge:read",
            "simulation:run", "copilot:use",
            "dashboard:read", "audit:read",
        ]),
    },
]


class AuthService:

    def _get_user_roles(self, conn, user_id: str) -> tuple[list[str], list[str]]:
        rows = conn.execute(
            "SELECT r.role_code, r.permissions FROM roles r "
            "JOIN user_roles ur ON ur.role_id = r.role_id "
            "WHERE ur.user_id = ?",
            (user_id,),
        ).fetchall()
        role_codes: list[str] = []
        permissions: set[str] = set()
        for row in rows:
            role_codes.append(row["role_code"])
            for p in json.loads(row["permissions"]):
                permissions.add(p)
        return role_codes, sorted(permissions)

    def login(self, username: str, password: str) -> TokenResponse:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
            if not row or not verify_password(password, row["password_hash"]):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid username or password",
                )
            if row["status"] != "active":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User account is inactive",
                )
            role_codes, permissions = self._get_user_roles(conn, row["user_id"])
            token_data = {
                "user_id": row["user_id"],
                "org_id": row["org_id"],
                "username": row["username"],
                "roles": role_codes,
                "permissions": permissions,
            }
            conn.execute(
                "UPDATE users SET last_login_at = ? WHERE user_id = ?",
                (_now(), row["user_id"]),
            )
            return TokenResponse(
                access_token=create_access_token(token_data),
                refresh_token=create_refresh_token(token_data),
                expires_in=JWT_ACCESS_EXPIRE_MINUTES * 60,
            )

    def refresh_token(self, refresh_token: str) -> TokenResponse:
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (payload["user_id"],)
            ).fetchone()
            if not row or row["status"] != "active":
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User not found or inactive",
                )
            role_codes, permissions = self._get_user_roles(conn, row["user_id"])
            token_data = {
                "user_id": row["user_id"],
                "org_id": row["org_id"],
                "username": row["username"],
                "roles": role_codes,
                "permissions": permissions,
            }
            return TokenResponse(
                access_token=create_access_token(token_data),
                refresh_token=create_refresh_token(token_data),
                expires_in=JWT_ACCESS_EXPIRE_MINUTES * 60,
            )

    def create_user(self, payload: UserCreate, creator_org_id: str) -> UserOut:
        now = _now()
        user_id = _new_id()
        with get_db() as conn:
            existing = conn.execute(
                "SELECT user_id FROM users WHERE username = ?", (payload.username,)
            ).fetchone()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Username already exists",
                )
            org_id = payload.org_id or creator_org_id
            conn.execute(
                "INSERT INTO users (user_id, org_id, username, password_hash, "
                "display_name, email, phone, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)",
                (
                    user_id, org_id, payload.username,
                    hash_password(payload.password),
                    payload.display_name, payload.email, payload.phone,
                    now, now,
                ),
            )
            for rc in payload.role_codes:
                role_row = conn.execute(
                    "SELECT role_id FROM roles WHERE role_code = ?", (rc,)
                ).fetchone()
                if role_row:
                    conn.execute(
                        "INSERT OR IGNORE INTO user_roles (user_id, role_id, scope_org_id, granted_at) "
                        "VALUES (?, ?, ?, ?)",
                        (user_id, role_row["role_id"], org_id, now),
                    )
        return self.get_user(user_id)

    def list_users(self, org_id: str) -> list[UserOut]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM users WHERE org_id = ? ORDER BY created_at DESC",
                (org_id,),
            ).fetchall()
            result = []
            for r in rows:
                roles, _ = self._get_user_roles(conn, r["user_id"])
                result.append(UserOut(
                    user_id=r["user_id"], org_id=r["org_id"],
                    username=r["username"], display_name=r["display_name"],
                    email=r["email"], phone=r["phone"], status=r["status"],
                    roles=roles, last_login_at=r["last_login_at"],
                    created_at=r["created_at"],
                ))
            return result

    def get_user(self, user_id: str) -> UserOut:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="User not found")
            roles, _ = self._get_user_roles(conn, user_id)
            return UserOut(
                user_id=row["user_id"], org_id=row["org_id"],
                username=row["username"], display_name=row["display_name"],
                email=row["email"], phone=row["phone"], status=row["status"],
                roles=roles, last_login_at=row["last_login_at"],
                created_at=row["created_at"],
            )

    def update_user(self, user_id: str, payload: UserUpdate) -> UserOut:
        now = _now()
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="User not found")
            updates = payload.model_dump(exclude_unset=True)
            if not updates:
                return self.get_user(user_id)
            sets = ", ".join(f"{k} = ?" for k in updates)
            vals = list(updates.values())
            vals.extend([now, user_id])
            conn.execute(
                f"UPDATE users SET {sets}, updated_at = ? WHERE user_id = ?",
                vals,
            )
        return self.get_user(user_id)

    def change_password(self, user_id: str, old_pw: str, new_pw: str) -> None:
        with get_db() as conn:
            row = conn.execute(
                "SELECT password_hash FROM users WHERE user_id = ?", (user_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="User not found")
            if not verify_password(old_pw, row["password_hash"]):
                raise HTTPException(status_code=400, detail="Old password is incorrect")
            conn.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE user_id = ?",
                (hash_password(new_pw), _now(), user_id),
            )

    def create_org(self, payload: OrgCreate) -> OrgOut:
        now = _now()
        org_id = _new_id()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO organizations (org_id, org_name, org_type, parent_org_id, "
                "contact_name, contact_phone, address, status, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,'active',?,?)",
                (
                    org_id, payload.org_name, payload.org_type, payload.parent_org_id,
                    payload.contact_name, payload.contact_phone, payload.address,
                    now, now,
                ),
            )
            return self.get_org(org_id)

    def list_orgs(self, org_id: str) -> list[OrgOut]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM organizations ORDER BY created_at DESC"
            ).fetchall()
            return [
                OrgOut(
                    org_id=r["org_id"],
                    org_name=r["org_name"],
                    org_type=r["org_type"],
                    parent_org_id=r["parent_org_id"],
                    status=r["status"],
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def get_org(self, org_id: str) -> OrgOut:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM organizations WHERE org_id = ?", (org_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Organization not found")
            return OrgOut(
                org_id=row["org_id"],
                org_name=row["org_name"],
                org_type=row["org_type"],
                parent_org_id=row["parent_org_id"],
                status=row["status"],
                created_at=row["created_at"],
            )

    def update_org(self, org_id: str, payload: OrgCreate) -> OrgOut:
        now = _now()
        with get_db() as conn:
            cur = conn.execute(
                "UPDATE organizations SET org_name = ?, org_type = ?, parent_org_id = ?, "
                "contact_name = ?, contact_phone = ?, address = ?, updated_at = ? "
                "WHERE org_id = ?",
                (
                    payload.org_name, payload.org_type, payload.parent_org_id,
                    payload.contact_name, payload.contact_phone, payload.address,
                    now, org_id,
                ),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Organization not found")
            return self.get_org(org_id)

    def seed_defaults(self) -> None:
        now = _now()
        with get_db() as conn:
            org = conn.execute("SELECT org_id FROM organizations LIMIT 1").fetchone()
            if org:
                return
            org_id = _new_id()
            conn.execute(
                "INSERT INTO organizations (org_id, org_name, org_type, status, created_at, updated_at) "
                "VALUES (?, ?, ?, 'active', ?, ?)",
                (org_id, "默认工厂", "factory", now, now),
            )
            role_map: dict[str, str] = {}
            for rd in _DEFAULT_ROLES:
                rid = _new_id()
                role_map[rd["role_code"]] = rid
                conn.execute(
                    "INSERT OR IGNORE INTO roles (role_id, role_name, role_code, description, permissions, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (rid, rd["role_name"], rd["role_code"], rd["description"], rd["permissions"], now),
                )
            admin_id = _new_id()
            conn.execute(
                "INSERT INTO users (user_id, org_id, username, password_hash, "
                "display_name, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, 'active', ?, ?)",
                (admin_id, org_id, "admin", hash_password("admin123"), "系统管理员", now, now),
            )
            conn.execute(
                "INSERT INTO user_roles (user_id, role_id, scope_org_id, granted_at) "
                "VALUES (?, ?, ?, ?)",
                (admin_id, role_map["super_admin"], org_id, now),
            )


auth_service = AuthService()
auth_service.seed_defaults()
