from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

from backend.app.database import get_db
from backend.app.schemas.alert import (
    AlertOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    AlertStats,
)
from backend.app.schemas.common import TelemetryPoint


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _row_to_rule(row) -> AlertRuleOut:
    return AlertRuleOut(
        rule_id=row["rule_id"],
        org_id=row["org_id"],
        rule_name=row["rule_name"],
        rule_type=row["rule_type"],
        target_asset_id=row["target_asset_id"],
        target_metric=row["target_metric"],
        condition=json.loads(row["condition"]) if row["condition"] else {},
        severity=row["severity"],
        cooldown_sec=row["cooldown_sec"],
        enabled=bool(row["enabled"]),
        created_at=row["created_at"],
    )


def _row_to_alert(row) -> AlertOut:
    return AlertOut(
        alert_id=row["alert_id"],
        org_id=row["org_id"],
        rule_id=row["rule_id"],
        asset_id=row["asset_id"],
        metric=row["metric"],
        current_value=row["current_value"],
        threshold_value=row["threshold_value"],
        severity=row["severity"],
        status=row["status"],
        message=row["message"],
        ack_by=row["ack_by"],
        ack_at=row["ack_at"],
        resolved_at=row["resolved_at"],
        workorder_id=row["workorder_id"],
        created_at=row["created_at"],
    )


_DEFAULT_RULES = [
    {
        "rule_name": "温度过高报警",
        "rule_type": "threshold",
        "target_metric": "temperature",
        "condition": json.dumps({"operator": ">", "value": 80}),
        "severity": "high",
    },
    {
        "rule_name": "振动异常报警",
        "rule_type": "threshold",
        "target_metric": "vibration",
        "condition": json.dumps({"operator": ">", "value": 12}),
        "severity": "high",
    },
    {
        "rule_name": "压力偏低报警",
        "rule_type": "threshold",
        "target_metric": "pressure",
        "condition": json.dumps({"operator": "<", "value": 35}),
        "severity": "medium",
    },
]


class AlertService:

    def __init__(self) -> None:
        self._seed_default_rules()

    def _seed_default_rules(self) -> None:
        now = _now()
        with get_db() as conn:
            existing = conn.execute("SELECT COUNT(*) as cnt FROM alert_rules").fetchone()
            if existing["cnt"] > 0:
                return
            org = conn.execute("SELECT org_id FROM organizations LIMIT 1").fetchone()
            org_id = org["org_id"] if org else "system"
            for rd in _DEFAULT_RULES:
                conn.execute(
                    "INSERT INTO alert_rules (rule_id, org_id, rule_name, rule_type, "
                    "target_metric, condition, severity, cooldown_sec, enabled, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,300,1,?,?)",
                    (_new_id(), org_id, rd["rule_name"], rd["rule_type"],
                     rd["target_metric"], rd["condition"], rd["severity"], now, now),
                )

    def create_rule(self, org_id: str, payload: AlertRuleCreate) -> AlertRuleOut:
        now = _now()
        rule_id = _new_id()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO alert_rules (rule_id, org_id, rule_name, rule_type, "
                "target_asset_id, target_metric, condition, severity, cooldown_sec, "
                "enabled, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,1,?,?)",
                (
                    rule_id, org_id, payload.rule_name, payload.rule_type,
                    payload.target_asset_id, payload.target_metric,
                    json.dumps(payload.condition), payload.severity,
                    payload.cooldown_sec, now, now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM alert_rules WHERE rule_id = ?", (rule_id,)
            ).fetchone()
            return _row_to_rule(row)

    def list_rules(self, org_id: str) -> list[AlertRuleOut]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM alert_rules WHERE org_id = ? ORDER BY created_at DESC",
                (org_id,),
            ).fetchall()
            return [_row_to_rule(r) for r in rows]

    def update_rule(self, rule_id: str, payload: AlertRuleUpdate) -> AlertRuleOut:
        now = _now()
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            with get_db() as conn:
                row = conn.execute("SELECT * FROM alert_rules WHERE rule_id = ?", (rule_id,)).fetchone()
                if not row:
                    raise HTTPException(status_code=404, detail="Rule not found")
                return _row_to_rule(row)
        if "condition" in updates and updates["condition"] is not None:
            updates["condition"] = json.dumps(updates["condition"])
        if "enabled" in updates:
            updates["enabled"] = 1 if updates["enabled"] else 0
        sets = ", ".join(f"{k} = ?" for k in updates)
        vals = list(updates.values())
        vals.extend([now, rule_id])
        with get_db() as conn:
            cur = conn.execute(
                f"UPDATE alert_rules SET {sets}, updated_at = ? WHERE rule_id = ?",
                vals,
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Rule not found")
            row = conn.execute("SELECT * FROM alert_rules WHERE rule_id = ?", (rule_id,)).fetchone()
            return _row_to_rule(row)

    def delete_rule(self, rule_id: str) -> None:
        with get_db() as conn:
            cur = conn.execute("DELETE FROM alert_rules WHERE rule_id = ?", (rule_id,))
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Rule not found")

    def evaluate_and_fire(
        self,
        asset_id: str,
        org_id: str,
        telemetry: list[TelemetryPoint],
    ) -> None:
        now = _now()
        with get_db() as conn:
            rules = conn.execute(
                "SELECT * FROM alert_rules WHERE org_id = ? AND enabled = 1 "
                "AND (target_asset_id IS NULL OR target_asset_id = ?)",
                (org_id, asset_id),
            ).fetchall()
            for rule in rules:
                cond = json.loads(rule["condition"]) if rule["condition"] else {}
                target_metric = rule["target_metric"]
                operator = cond.get("operator", ">")
                threshold = cond.get("value")
                if target_metric is None or threshold is None:
                    continue
                for point in telemetry:
                    if point.metric != target_metric:
                        continue
                    triggered = False
                    if operator == ">" and point.value > threshold:
                        triggered = True
                    elif operator == "<" and point.value < threshold:
                        triggered = True
                    elif operator == ">=" and point.value >= threshold:
                        triggered = True
                    elif operator == "<=" and point.value <= threshold:
                        triggered = True
                    elif operator == "==" and point.value == threshold:
                        triggered = True
                    if not triggered:
                        continue
                    cooldown = rule["cooldown_sec"] or 300
                    cooldown_cutoff = (
                        datetime.now(UTC) - timedelta(seconds=cooldown)
                    ).isoformat()
                    recent = conn.execute(
                        "SELECT alert_id FROM alerts WHERE rule_id = ? AND asset_id = ? "
                        "AND created_at > ?",
                        (rule["rule_id"], asset_id, cooldown_cutoff),
                    ).fetchone()
                    if recent:
                        continue
                    alert_id = _new_id()
                    message = f"{target_metric} = {point.value} {operator} {threshold}"
                    conn.execute(
                        "INSERT INTO alerts (alert_id, org_id, rule_id, asset_id, metric, "
                        "current_value, threshold_value, severity, status, message, "
                        "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,'open',?,?,?)",
                        (
                            alert_id, org_id, rule["rule_id"], asset_id,
                            target_metric, point.value, threshold,
                            rule["severity"], message, now, now,
                        ),
                    )

    def list_alerts(
        self,
        org_id: str,
        asset_id: str | None = None,
        status: str | None = None,
        severity: str | None = None,
        limit: int = 50,
    ) -> list[AlertOut]:
        clauses = ["org_id = ?"]
        params: list = [org_id]
        if asset_id:
            clauses.append("asset_id = ?")
            params.append(asset_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if severity:
            clauses.append("severity = ?")
            params.append(severity)
        where = " AND ".join(clauses)
        params.append(limit)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM alerts WHERE {where} ORDER BY created_at DESC LIMIT ?",
                params,
            ).fetchall()
            return [_row_to_alert(r) for r in rows]

    def get_alert(self, alert_id: str) -> AlertOut:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM alerts WHERE alert_id = ?", (alert_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Alert not found")
            return _row_to_alert(row)

    def acknowledge(self, alert_id: str, user_id: str) -> None:
        now = _now()
        with get_db() as conn:
            cur = conn.execute(
                "UPDATE alerts SET status = 'acknowledged', ack_by = ?, ack_at = ?, "
                "updated_at = ? WHERE alert_id = ? AND status = 'open'",
                (user_id, now, now, alert_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Alert not found or already acknowledged")

    def resolve(self, alert_id: str, user_id: str) -> None:
        now = _now()
        with get_db() as conn:
            cur = conn.execute(
                "UPDATE alerts SET status = 'resolved', resolved_at = ?, "
                "updated_at = ? WHERE alert_id = ? AND status IN ('open', 'acknowledged')",
                (now, now, alert_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Alert not found or already resolved")

    def get_stats(self, org_id: str) -> AlertStats:
        with get_db() as conn:
            total = conn.execute(
                "SELECT COUNT(*) as cnt FROM alerts WHERE org_id = ?", (org_id,)
            ).fetchone()["cnt"]

            sev_rows = conn.execute(
                "SELECT severity, COUNT(*) as cnt FROM alerts WHERE org_id = ? GROUP BY severity",
                (org_id,),
            ).fetchall()
            by_severity = {r["severity"]: r["cnt"] for r in sev_rows}

            st_rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM alerts WHERE org_id = ? GROUP BY status",
                (org_id,),
            ).fetchall()
            by_status = {r["status"]: r["cnt"] for r in st_rows}

            trend: list[dict] = []
            for i in range(6, -1, -1):
                day = (datetime.now(UTC) - timedelta(days=i)).strftime("%Y-%m-%d")
                cnt = conn.execute(
                    "SELECT COUNT(*) as cnt FROM alerts WHERE org_id = ? AND created_at LIKE ?",
                    (org_id, f"{day}%"),
                ).fetchone()["cnt"]
                trend.append({"date": day, "count": cnt})

            return AlertStats(
                total=total,
                by_severity=by_severity,
                by_status=by_status,
                trend_7d=trend,
            )


alert_service = AlertService()
