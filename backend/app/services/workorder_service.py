from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException

from backend.app.database import get_db
from backend.app.schemas.workorder import (
    WorkOrderCreate,
    WorkOrderLogOut,
    WorkOrderOut,
    WorkOrderStats,
    WorkOrderTransition,
)


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


TRANSITIONS: dict[str, dict[str, str]] = {
    "submit":   {"from": "created",            "to": "pending_approval"},
    "approve":  {"from": "pending_approval",    "to": "assigned"},
    "assign":   {"from": "assigned",            "to": "assigned"},
    "start":    {"from": "assigned",            "to": "in_progress"},
    "pause":    {"from": "in_progress",         "to": "paused"},
    "resume":   {"from": "paused",              "to": "in_progress"},
    "complete": {"from": "in_progress",         "to": "pending_acceptance"},
    "accept":   {"from": "pending_acceptance",  "to": "completed"},
    "reject":   {"from": "pending_acceptance",  "to": "assigned"},
    "cancel":   {"from": "*",                   "to": "cancelled"},
}


def _row_to_workorder(row) -> WorkOrderOut:
    return WorkOrderOut(
        workorder_id=row["workorder_id"],
        org_id=row["org_id"],
        asset_id=row["asset_id"],
        alert_id=row["alert_id"],
        workorder_code=row["workorder_code"],
        title=row["title"],
        description=row["description"],
        severity=row["severity"],
        status=row["status"],
        assigned_to=row["assigned_to"],
        approved_by=row["approved_by"],
        started_at=row["started_at"],
        completed_at=row["completed_at"],
        feedback=row["feedback"],
        effectiveness=row["effectiveness"],
        created_by=row["created_by"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class WorkOrderService:

    def _gen_code(self) -> str:
        date_part = datetime.now(UTC).strftime("%Y%m%d")
        short = uuid.uuid4().hex[:4]
        return f"WO-{date_part}-{short}"

    def create(
        self,
        org_id: str,
        user_id: str,
        payload: WorkOrderCreate,
    ) -> WorkOrderOut:
        now = _now()
        wid = _new_id()
        code = self._gen_code()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO workorders (workorder_id, org_id, asset_id, alert_id, "
                "workorder_code, title, description, severity, status, spare_parts, "
                "created_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,'created',?,?,?,?)",
                (
                    wid, org_id, payload.asset_id, payload.alert_id,
                    code, payload.title, payload.description,
                    payload.severity, json.dumps(payload.spare_parts),
                    user_id, now, now,
                ),
            )
            self._log_action(conn, wid, "create", None, "created", user_id, "工单创建", now)
            row = conn.execute(
                "SELECT * FROM workorders WHERE workorder_id = ?", (wid,)
            ).fetchone()
            return _row_to_workorder(row)

    def list_workorders(
        self,
        org_id: str,
        asset_id: str | None = None,
        status: str | None = None,
        assigned_to: str | None = None,
    ) -> list[WorkOrderOut]:
        clauses = ["org_id = ?"]
        params: list = [org_id]
        if asset_id:
            clauses.append("asset_id = ?")
            params.append(asset_id)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if assigned_to:
            clauses.append("assigned_to = ?")
            params.append(assigned_to)
        where = " AND ".join(clauses)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM workorders WHERE {where} ORDER BY created_at DESC",
                params,
            ).fetchall()
            return [_row_to_workorder(r) for r in rows]

    def get(self, workorder_id: str) -> WorkOrderOut:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM workorders WHERE workorder_id = ?", (workorder_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Work order not found")
            return _row_to_workorder(row)

    def transition(
        self,
        workorder_id: str,
        user_id: str,
        payload: WorkOrderTransition,
    ) -> WorkOrderOut:
        action = payload.action
        if action not in TRANSITIONS:
            raise HTTPException(status_code=400, detail=f"Unknown action: {action}")
        rule = TRANSITIONS[action]
        now = _now()
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM workorders WHERE workorder_id = ?", (workorder_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Work order not found")

            current_status = row["status"]
            if rule["from"] != "*" and current_status != rule["from"]:
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot '{action}' from status '{current_status}' (expected '{rule['from']}')",
                )

            new_status = rule["to"]
            extra_sets = ["status = ?", "updated_at = ?"]
            extra_vals: list = [new_status, now]

            if action == "assign" and payload.assigned_to:
                extra_sets.append("assigned_to = ?")
                extra_vals.append(payload.assigned_to)
            if action == "approve":
                extra_sets.append("approved_by = ?")
                extra_vals.append(user_id)
                extra_sets.append("approved_at = ?")
                extra_vals.append(now)
            if action == "start":
                extra_sets.append("started_at = ?")
                extra_vals.append(now)
            if action in ("complete", "accept"):
                extra_sets.append("completed_at = ?")
                extra_vals.append(now)
            if payload.effectiveness:
                extra_sets.append("effectiveness = ?")
                extra_vals.append(payload.effectiveness)

            set_clause = ", ".join(extra_sets)
            extra_vals.append(workorder_id)
            conn.execute(
                f"UPDATE workorders SET {set_clause} WHERE workorder_id = ?",
                extra_vals,
            )
            self._log_action(
                conn, workorder_id, action, current_status, new_status,
                user_id, payload.remark, now,
            )
            updated = conn.execute(
                "SELECT * FROM workorders WHERE workorder_id = ?", (workorder_id,)
            ).fetchone()
            wo = _row_to_workorder(updated)

            if new_status == "completed" and updated["feedback"]:
                self._auto_learn(conn, updated)

            return wo

    def _log_action(
        self, conn, workorder_id: str, action: str,
        from_status: str | None, to_status: str,
        operator_id: str, remark: str | None, ts: str,
    ) -> None:
        conn.execute(
            "INSERT INTO workorder_logs (log_id, workorder_id, action, from_status, "
            "to_status, operator_id, remark, created_at) VALUES (?,?,?,?,?,?,?,?)",
            (_new_id(), workorder_id, action, from_status, to_status,
             operator_id, remark, ts),
        )

    def _auto_learn(self, conn, wo_row) -> None:
        """Knowledge flywheel: auto-distill completed workorder into knowledge."""
        try:
            from backend.app.ai import llm_service
            context = (
                f"设备: {wo_row['asset_id']}\n"
                f"工单标题: {wo_row['title']}\n"
                f"问题描述: {wo_row['description']}\n"
                f"处置反馈: {wo_row['feedback']}\n"
                f"效果评价: {wo_row['effectiveness']}"
            )
            knowledge_text = llm_service.chat(
                "你是工业知识管理专家。将以下工单信息提炼为一条结构化的故障经验条目，包含：故障现象、原因分析、解决方案、预防措施。简洁专业，150字以内。",
                context,
                temperature=0.3,
            )
            if knowledge_text.startswith("[AI服务暂时不可用"):
                knowledge_text = f"故障经验: {wo_row['title']}。{wo_row['feedback']}"

            doc_id = _new_id()
            now = _now()
            conn.execute(
                "INSERT INTO knowledge_documents (doc_id,org_id,doc_type,title,content,tags,source,status,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (doc_id, wo_row["org_id"], "auto_case", f"经验沉淀-{wo_row['title']}",
                 knowledge_text, '["auto","flywheel"]', "workorder_flywheel", "active", "system", now, now),
            )
            from backend.app.services.rag_service import rag_service
            rag_service.index_document(doc_id, knowledge_text, f"经验沉淀-{wo_row['title']}", "auto_case")
        except Exception:
            pass

    def get_logs(self, workorder_id: str) -> list[WorkOrderLogOut]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM workorder_logs WHERE workorder_id = ? ORDER BY created_at",
                (workorder_id,),
            ).fetchall()
            return [
                WorkOrderLogOut(
                    log_id=r["log_id"], workorder_id=r["workorder_id"],
                    action=r["action"], from_status=r["from_status"],
                    to_status=r["to_status"], operator_id=r["operator_id"],
                    remark=r["remark"], created_at=r["created_at"],
                )
                for r in rows
            ]

    def get_stats(self, org_id: str) -> WorkOrderStats:
        with get_db() as conn:
            total = conn.execute(
                "SELECT COUNT(*) as cnt FROM workorders WHERE org_id = ?", (org_id,)
            ).fetchone()["cnt"]

            st_rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM workorders WHERE org_id = ? GROUP BY status",
                (org_id,),
            ).fetchall()
            by_status = {r["status"]: r["cnt"] for r in st_rows}

            sev_rows = conn.execute(
                "SELECT severity, COUNT(*) as cnt FROM workorders WHERE org_id = ? GROUP BY severity",
                (org_id,),
            ).fetchall()
            by_severity = {r["severity"]: r["cnt"] for r in sev_rows}

            overdue = conn.execute(
                "SELECT COUNT(*) as cnt FROM workorders WHERE org_id = ? "
                "AND status NOT IN ('completed', 'cancelled') "
                "AND created_at < ?",
                (org_id, (datetime.now(UTC) - timedelta(days=7)).isoformat()),
            ).fetchone()["cnt"]

            comp = conn.execute(
                "SELECT started_at, completed_at FROM workorders "
                "WHERE org_id = ? AND status = 'completed' AND started_at IS NOT NULL AND completed_at IS NOT NULL",
                (org_id,),
            ).fetchall()
            if comp:
                total_hours = 0.0
                for c in comp:
                    start = datetime.fromisoformat(c["started_at"])
                    end = datetime.fromisoformat(c["completed_at"])
                    total_hours += (end - start).total_seconds() / 3600
                avg_hours = round(total_hours / len(comp), 1)
            else:
                avg_hours = None

            return WorkOrderStats(
                total=total,
                by_status=by_status,
                by_severity=by_severity,
                overdue=overdue,
                avg_completion_hours=avg_hours,
            )

    def evaluate_repair_effect(self, workorder_id: str) -> dict:
        """Evaluate repair effectiveness by comparing pre/post health scores — PDCA closure."""
        with get_db() as conn:
            wo = conn.execute(
                "SELECT * FROM workorders WHERE workorder_id = ?", (workorder_id,)
            ).fetchone()
            if not wo:
                raise HTTPException(status_code=404, detail="Work order not found")
            if wo["status"] not in ("completed", "pending_acceptance"):
                raise HTTPException(status_code=400, detail="工单尚未完成，无法评估维修效果")

            asset_id = wo["asset_id"]
            if not asset_id:
                return {"workorder_id": workorder_id, "evaluation": "无关联设备，跳过评估"}

            # Pre-repair: health score at workorder creation time
            created_at = wo["created_at"]
            pre_metrics = {}
            pre_rows = conn.execute(
                "SELECT metric, value FROM telemetry WHERE asset_id = ? AND ts <= ? "
                "ORDER BY ts DESC LIMIT 20",
                (asset_id, created_at),
            ).fetchall()
            for r in pre_rows:
                if r["metric"] not in pre_metrics:
                    pre_metrics[r["metric"]] = r["value"]

            # Post-repair: current health score
            post_rows = conn.execute(
                "SELECT t1.metric, t1.value FROM telemetry t1 "
                "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
                "WHERE asset_id = ? GROUP BY metric) t2 "
                "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
                "WHERE t1.asset_id = ?",
                (asset_id, asset_id),
            ).fetchall()
            post_metrics = {r["metric"]: r["value"] for r in post_rows}

            from backend.app.services.twin_service import twin_service
            pre_score, pre_grade, _ = twin_service.compute_health(pre_metrics, None)
            post_score, post_grade, _ = twin_service.compute_health(post_metrics, None)

            delta = post_score - pre_score
            if delta >= 15:
                verdict = "excellent"
                verdict_label = "维修效果优秀"
                summary = f"健康评分提升 {delta} 分，设备已恢复至良好状态。"
            elif delta >= 5:
                verdict = "good"
                verdict_label = "维修效果良好"
                summary = f"健康评分提升 {delta} 分，设备状态有所改善。"
            elif delta >= 0:
                verdict = "marginal"
                verdict_label = "维修效果一般"
                summary = f"健康评分变化 {delta} 分，维修可能未完全解决根因。"
            else:
                verdict = "ineffective"
                verdict_label = "维修无效或恶化"
                summary = f"健康评分下降 {abs(delta)} 分，需要重新诊断。"

            metric_comparison = []
            all_metrics = set(list(pre_metrics.keys()) + list(post_metrics.keys()))
            for m in sorted(all_metrics):
                pre_v = pre_metrics.get(m)
                post_v = post_metrics.get(m)
                metric_comparison.append({
                    "metric": m,
                    "pre_repair": round(pre_v, 2) if pre_v is not None else None,
                    "post_repair": round(post_v, 2) if post_v is not None else None,
                    "change": round(post_v - pre_v, 2) if pre_v is not None and post_v is not None else None,
                })

            report = {
                "workorder_id": workorder_id,
                "asset_id": asset_id,
                "workorder_title": wo["title"],
                "pre_repair": {"health_score": pre_score, "health_grade": pre_grade},
                "post_repair": {"health_score": post_score, "health_grade": post_grade},
                "delta_score": delta,
                "verdict": verdict,
                "verdict_label": verdict_label,
                "summary": summary,
                "metric_comparison": metric_comparison,
                "evaluated_at": _now(),
            }

            # Persist the evaluation result into the workorder
            conn.execute(
                "UPDATE workorders SET effectiveness = ?, updated_at = ? WHERE workorder_id = ?",
                (json.dumps(report, ensure_ascii=False), _now(), workorder_id),
            )

            return report

    def auto_create_from_alert(self, alert_id: str, org_id: str) -> WorkOrderOut:
        with get_db() as conn:
            alert = conn.execute(
                "SELECT * FROM alerts WHERE alert_id = ?", (alert_id,)
            ).fetchone()
            if not alert:
                raise HTTPException(status_code=404, detail="Alert not found")
            payload = WorkOrderCreate(
                asset_id=alert["asset_id"],
                title=f"告警工单: {alert['message'] or alert['metric']}",
                description=f"由告警 {alert_id} 自动生成: {alert['message']}",
                severity=alert["severity"],
                alert_id=alert_id,
            )
            wo = self.create(org_id, "system", payload)
            conn.execute(
                "UPDATE alerts SET workorder_id = ?, updated_at = ? WHERE alert_id = ?",
                (wo.workorder_id, _now(), alert_id),
            )
            return wo


workorder_service = WorkOrderService()
