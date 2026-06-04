"""AI Agent autonomous patrol engine — Perceive/Reason/Decide/Act/Learn closed loop."""
from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

from backend.app.database import get_db
from backend.app.services.twin_service import twin_service
from backend.app.services.rag_service import rag_service


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


class AgentPatrolStep:
    def __init__(self, name: str, status: str = "pending"):
        self.name = name
        self.status = status
        self.started_at: str | None = None
        self.completed_at: str | None = None
        self.duration_ms: int = 0
        self.result: Any = None

    def start(self):
        self.status = "running"
        self.started_at = _now()

    def complete(self, result: Any):
        self.status = "completed"
        self.completed_at = _now()
        self.result = result
        if self.started_at:
            from datetime import datetime as dt
            s = dt.fromisoformat(self.started_at)
            e = dt.fromisoformat(self.completed_at)
            self.duration_ms = int((e - s).total_seconds() * 1000)

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "status": self.status,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": self.duration_ms,
            "result": self.result,
        }


class AgentService:

    def run_patrol(self, org_id: str) -> dict:
        patrol_id = _id()
        steps: list[AgentPatrolStep] = []
        anomalies: list[dict] = []
        diagnoses: list[dict] = []
        actions_taken: list[dict] = []
        knowledge_added: list[dict] = []

        # ── Step 1: PERCEIVE ──
        step1 = AgentPatrolStep("perceive")
        step1.start()
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name, equipment_type FROM assets "
                "WHERE org_id = ? AND status = 'active' AND asset_type = 'equipment'",
                (org_id,),
            ).fetchall()

        scanned: list[dict] = []
        for asset in assets:
            try:
                snap = twin_service.get_snapshot(asset["asset_id"])
                entry = {
                    "asset_id": asset["asset_id"],
                    "asset_name": asset["asset_name"],
                    "health_score": snap.health_score,
                    "health_grade": snap.health_grade,
                    "status": snap.status,
                }
                scanned.append(entry)
                if snap.health_score < 70:
                    anomalies.append({
                        **entry,
                        "equipment_type": asset["equipment_type"],
                        "telemetry": [{"metric": m.metric, "value": m.value, "unit": m.unit, "status": m.status} for m in snap.telemetry],
                    })
            except Exception:
                pass

        step1.complete({
            "total_scanned": len(scanned),
            "anomalies_found": len(anomalies),
            "devices": scanned,
        })
        steps.append(step1)

        # ── Step 2: REASON ──
        step2 = AgentPatrolStep("reason")
        step2.start()
        for anomaly in anomalies:
            try:
                insight = rag_service.diagnose_asset(anomaly["asset_id"])
                diagnoses.append({
                    "asset_id": anomaly["asset_id"],
                    "asset_name": anomaly["asset_name"],
                    "health_score": anomaly["health_score"],
                    "diagnosis": insight.answer[:500],
                    "confidence": insight.confidence,
                    "actions": insight.recommended_actions,
                })
            except Exception as e:
                diagnoses.append({
                    "asset_id": anomaly["asset_id"],
                    "asset_name": anomaly["asset_name"],
                    "diagnosis": f"诊断失败: {e}",
                    "confidence": 0,
                    "actions": ["人工排查"],
                })
        step2.complete({"diagnoses": len(diagnoses), "details": diagnoses})
        steps.append(step2)

        # ── Step 3: DECIDE ──
        step3 = AgentPatrolStep("decide")
        step3.start()
        decisions: list[dict] = []
        for diag in diagnoses:
            severity = "high" if diag.get("health_score", 100) < 50 else "medium"
            decisions.append({
                "asset_id": diag["asset_id"],
                "asset_name": diag["asset_name"],
                "recommended_action": "create_workorder",
                "severity": severity,
                "title": f"[Agent巡检] {diag['asset_name']} 健康异常",
                "description": diag.get("diagnosis", "")[:300],
            })
        step3.complete({"decisions": len(decisions), "details": decisions})
        steps.append(step3)

        # ── Step 4: ACT ──
        step4 = AgentPatrolStep("act")
        step4.start()
        with get_db() as conn:
            for dec in decisions:
                existing = conn.execute(
                    "SELECT COUNT(*) as c FROM workorders WHERE asset_id = ? AND status NOT IN ('completed','cancelled','archived')",
                    (dec["asset_id"],),
                ).fetchone()["c"]
                if existing > 0:
                    actions_taken.append({
                        "asset_id": dec["asset_id"],
                        "action": "skipped",
                        "reason": "已有未关闭工单",
                    })
                    continue

                wo_id = _id()
                now = _now()
                code = f"WO-AGT-{datetime.now(UTC).strftime('%Y%m%d')}-{wo_id[:4]}"
                conn.execute(
                    "INSERT INTO workorders (workorder_id,org_id,asset_id,workorder_code,title,description,"
                    "severity,status,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (wo_id, org_id, dec["asset_id"], code, dec["title"],
                     dec["description"], dec["severity"], "created", "agent", now, now),
                )
                conn.execute(
                    "INSERT INTO workorder_logs (log_id,workorder_id,action,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?)",
                    (_id(), wo_id, "created", "created", "agent", "AI Agent自主巡检自动创建", now),
                )
                actions_taken.append({
                    "asset_id": dec["asset_id"],
                    "action": "workorder_created",
                    "workorder_id": wo_id,
                    "workorder_code": code,
                })
        step4.complete({"actions": len(actions_taken), "details": actions_taken})
        steps.append(step4)

        # ── Step 5: LEARN ──
        step5 = AgentPatrolStep("learn")
        step5.start()
        for diag in diagnoses:
            if diag.get("confidence", 0) > 0.5 and diag.get("diagnosis"):
                try:
                    doc_id = _id()
                    content = f"AI Agent巡检发现: {diag['asset_name']}健康评分{diag.get('health_score','N/A')}。{diag['diagnosis'][:300]}"
                    with get_db() as conn:
                        conn.execute(
                            "INSERT INTO knowledge_documents (doc_id,org_id,doc_type,title,content,tags,source,status,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (doc_id, org_id, "auto_case", f"Agent巡检-{diag['asset_name']}",
                             content, json.dumps(["agent", "auto"]), "agent_patrol", "active", "agent", _now(), _now()),
                        )
                    rag_service.index_document(doc_id, content, f"Agent巡检-{diag['asset_name']}", "auto_case")
                    knowledge_added.append({"doc_id": doc_id, "asset_name": diag["asset_name"]})
                except Exception:
                    pass
        step5.complete({"knowledge_added": len(knowledge_added), "details": knowledge_added})
        steps.append(step5)

        report = {
            "patrol_id": patrol_id,
            "org_id": org_id,
            "started_at": steps[0].started_at,
            "completed_at": steps[-1].completed_at,
            "total_duration_ms": sum(s.duration_ms for s in steps),
            "summary": {
                "devices_scanned": len(scanned),
                "anomalies_found": len(anomalies),
                "diagnoses_made": len(diagnoses),
                "workorders_created": sum(1 for a in actions_taken if a["action"] == "workorder_created"),
                "knowledge_added": len(knowledge_added),
            },
            "steps": [s.to_dict() for s in steps],
        }

        with get_db() as conn:
            conn.execute(
                "INSERT INTO simulation_records (sim_id,asset_id,scenario,parameters,results,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
                (patrol_id, "all", "agent_patrol", json.dumps({"org_id": org_id}), json.dumps(report), "agent", _now()),
            )

        return report

    def list_patrols(self, org_id: str, limit: int = 20) -> list[dict]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT sim_id, results, created_at FROM simulation_records "
                "WHERE scenario = 'agent_patrol' ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        patrols = []
        for r in rows:
            try:
                data = json.loads(r["results"])
                patrols.append({
                    "patrol_id": r["sim_id"],
                    "created_at": r["created_at"],
                    "summary": data.get("summary", {}),
                })
            except Exception:
                pass
        return patrols


agent_service = AgentService()
