"""Control Command Service — Safe downlink command framework with approval workflow."""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException

from backend.app.database import get_db


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


# Supported control command types
COMMAND_TYPES = {
    "set_speed": {"label": "调速指令", "unit": "RPM", "risk_level": "medium", "requires_approval": True},
    "set_temp": {"label": "设定温度", "unit": "°C", "risk_level": "medium", "requires_approval": True},
    "set_pressure": {"label": "设定压力", "unit": "MPa", "risk_level": "high", "requires_approval": True},
    "start": {"label": "启动设备", "unit": None, "risk_level": "high", "requires_approval": True},
    "stop": {"label": "停机指令", "unit": None, "risk_level": "critical", "requires_approval": True},
    "emergency_stop": {"label": "紧急停机", "unit": None, "risk_level": "critical", "requires_approval": False},
    "reset_alarm": {"label": "报警复位", "unit": None, "risk_level": "low", "requires_approval": False},
    "set_mode": {"label": "切换模式", "unit": None, "risk_level": "medium", "requires_approval": True},
}

# Status machine: draft → pending_review → approved → executing → executed / rejected / failed
VALID_TRANSITIONS = {
    "draft": ["pending_review", "cancelled"],
    "pending_review": ["approved", "rejected"],
    "approved": ["executing"],
    "executing": ["executed", "failed"],
    "rejected": [],
    "executed": [],
    "failed": ["draft"],
    "cancelled": [],
}


class ControlService:

    def create_command(
        self,
        org_id: str,
        asset_id: str,
        command_type: str,
        target_value: float | None,
        created_by: str,
        reason: str = "",
    ) -> dict:
        """Create a new control command (draft or auto-submit)."""
        cmd_info = COMMAND_TYPES.get(command_type)
        if not cmd_info:
            raise HTTPException(status_code=400, detail=f"不支持的指令类型: {command_type}")

        cmd_id = _id()
        now = _now()

        # Auto-submit low-risk commands, draft high-risk ones
        initial_status = "pending_review" if cmd_info["requires_approval"] else "approved"

        with get_db() as conn:
            asset = conn.execute(
                "SELECT asset_name FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            asset_name = asset["asset_name"] if asset else asset_id

            conn.execute(
                """INSERT INTO control_commands 
                (cmd_id, org_id, asset_id, asset_name, command_type, command_label, 
                 target_value, unit, risk_level, status, reason, 
                 created_by, created_at, updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    cmd_id, org_id, asset_id, asset_name,
                    command_type, cmd_info["label"],
                    target_value, cmd_info.get("unit"),
                    cmd_info["risk_level"], initial_status,
                    reason, created_by, now, now,
                ),
            )

        return self.get_command(cmd_id)

    def get_command(self, cmd_id: str) -> dict:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM control_commands WHERE cmd_id = ?", (cmd_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="指令不存在")
            return dict(row)

    def list_commands(self, org_id: str, status: str | None = None, limit: int = 50) -> list[dict]:
        with get_db() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM control_commands WHERE org_id = ? AND status = ? ORDER BY created_at DESC LIMIT ?",
                    (org_id, status, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM control_commands WHERE org_id = ? ORDER BY created_at DESC LIMIT ?",
                    (org_id, limit),
                ).fetchall()
            return [dict(r) for r in rows]

    def transition(self, cmd_id: str, action: str, operator_id: str, remark: str = "") -> dict:
        """Transition command through the approval workflow."""
        with get_db() as conn:
            cmd = conn.execute(
                "SELECT * FROM control_commands WHERE cmd_id = ?", (cmd_id,)
            ).fetchone()
            if not cmd:
                raise HTTPException(status_code=404, detail="指令不存在")

            current = cmd["status"]
            if action not in VALID_TRANSITIONS.get(current, []):
                raise HTTPException(
                    status_code=400,
                    detail=f"无法从 [{current}] 转到 [{action}]，允许: {VALID_TRANSITIONS.get(current, [])}",
                )

            now = _now()
            updates = {"status": action, "updated_at": now}

            if action == "approved":
                updates["approved_by"] = operator_id
                updates["approved_at"] = now
            elif action == "executing":
                updates["executed_at"] = now
            elif action == "executed":
                updates["executed_at"] = now
            elif action == "rejected":
                updates["approved_by"] = operator_id
                updates["approved_at"] = now

            set_clause = ", ".join(f"{k} = ?" for k in updates)
            vals = list(updates.values()) + [cmd_id]
            conn.execute(f"UPDATE control_commands SET {set_clause} WHERE cmd_id = ?", vals)

            # Log the transition
            conn.execute(
                "INSERT INTO control_command_logs (log_id, cmd_id, action, from_status, to_status, operator_id, remark, created_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (_id(), cmd_id, action, current, action, operator_id, remark, now),
            )

        return self.get_command(cmd_id)

    def execute_command(self, cmd_id: str, operator_id: str) -> dict:
        """Simulate command execution (in real system, this would send to OPC-UA/MQTT)."""
        cmd = self.transition(cmd_id, "executing", operator_id, "开始执行指令")

        # Simulate execution result (in production, this would be async callback)
        import random
        success = random.random() > 0.1  # 90% success rate

        if success:
            result = self.transition(cmd_id, "executed", operator_id, "指令执行成功")
            result["execution_result"] = {
                "success": True,
                "message": f"指令已下发至 {cmd['asset_name']}",
                "protocol": "OPC-UA (simulated)",
                "response_time_ms": random.randint(50, 300),
            }
        else:
            result = self.transition(cmd_id, "failed", operator_id, "设备响应超时")
            result["execution_result"] = {
                "success": False,
                "message": "设备通信超时，请检查网络连接",
                "protocol": "OPC-UA (simulated)",
                "error_code": "TIMEOUT_001",
            }

        return result

    def get_command_stats(self, org_id: str) -> dict:
        with get_db() as conn:
            total = conn.execute(
                "SELECT COUNT(*) as cnt FROM control_commands WHERE org_id = ?", (org_id,)
            ).fetchone()["cnt"]
            pending = conn.execute(
                "SELECT COUNT(*) as cnt FROM control_commands WHERE org_id = ? AND status = 'pending_review'", (org_id,)
            ).fetchone()["cnt"]
            executed = conn.execute(
                "SELECT COUNT(*) as cnt FROM control_commands WHERE org_id = ? AND status = 'executed'", (org_id,)
            ).fetchone()["cnt"]
            failed = conn.execute(
                "SELECT COUNT(*) as cnt FROM control_commands WHERE org_id = ? AND status = 'failed'", (org_id,)
            ).fetchone()["cnt"]

        return {
            "total": total,
            "pending_review": pending,
            "executed": executed,
            "failed": failed,
            "success_rate": round(executed / max(executed + failed, 1) * 100, 1),
        }


control_service = ControlService()
