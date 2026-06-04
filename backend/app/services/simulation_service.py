from __future__ import annotations

import json
import uuid
from collections import deque
from datetime import UTC, datetime

from fastapi import HTTPException

from backend.app.database import get_db
from backend.app.schemas.simulation import (
    FaultImpact,
    FaultPropagationResponse,
    MaintenanceWindowResponse,
    PredictedOutcome,
    SimulationRecordOut,
    WhatIfResponse,
)


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


SCENARIO_MULTIPLIERS = {
    "high_load": {
        "temperature": {"op": "mul", "factor": 1.2},
        "vibration": {"op": "mul", "factor": 1.3},
        "power": {"op": "mul", "factor": 1.15},
        "pressure": {"op": "mul", "factor": 0.95},
        "efficiency": {"op": "mul", "factor": 0.9},
    },
    "ambient_change": {
        "temperature": {"op": "add", "factor": 0},  # delta from params
    },
    "degradation": {
        "temperature": {"op": "mul", "factor": 1.1},
        "vibration": {"op": "mul", "factor": 1.2},
        "efficiency": {"op": "mul", "factor": 0.85},
    },
}


class SimulationService:

    def _get_current_telemetry(self, conn, asset_id: str) -> dict[str, float]:
        rows = conn.execute(
            "SELECT t1.metric, t1.value FROM telemetry t1 "
            "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
            "WHERE asset_id = ? GROUP BY metric) t2 "
            "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
            "WHERE t1.asset_id = ?",
            (asset_id, asset_id),
        ).fetchall()
        return {r["metric"]: r["value"] for r in rows}

    def what_if(
        self,
        asset_id: str,
        scenario: str,
        params: dict,
        user_id: str | None = None,
    ) -> WhatIfResponse:
        with get_db() as conn:
            asset = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not asset:
                raise HTTPException(status_code=404, detail="Asset not found")

            current = self._get_current_telemetry(conn, asset_id)
            if not current:
                current = {"temperature": 55.0, "vibration": 5.0, "pressure": 55.0,
                           "power": 50.0, "efficiency": 88.0}

            multipliers = SCENARIO_MULTIPLIERS.get(scenario, {})
            outcomes: list[PredictedOutcome] = []
            risk_count = 0

            for metric, value in current.items():
                m = multipliers.get(metric)
                if m:
                    if m["op"] == "mul":
                        predicted = round(value * m["factor"], 2)
                    elif m["op"] == "add":
                        delta = params.get("ambient_delta", params.get("delta", 5))
                        predicted = round(value + delta, 2)
                    else:
                        predicted = value
                else:
                    predicted = value

                from backend.app.services.twin_service import METRIC_DEFAULTS
                defaults = METRIC_DEFAULTS.get(metric, {})
                nmax = defaults.get("normal_max", 100)
                nmin = defaults.get("normal_min", 0)
                if predicted > nmax or predicted < nmin:
                    risk = "high"
                    risk_count += 1
                elif predicted > nmax * 0.85 or predicted < nmin * 1.15:
                    risk = "medium"
                else:
                    risk = "low"

                outcomes.append(PredictedOutcome(
                    metric=metric, current=value, predicted=predicted, risk=risk,
                ))

            if risk_count >= 3:
                risk_summary = "high"
            elif risk_count >= 1:
                risk_summary = "medium"
            else:
                risk_summary = "low"

            scenario_data = (
                f"场景: {scenario}, 参数: {params}\n"
                f"预测结果:\n"
                + "\n".join(f"  {o.metric}: {o.current} → {o.predicted} (风险: {o.risk})" for o in outcomes)
                + f"\n高风险指标数: {risk_count}"
            )
            try:
                from backend.app.ai import llm_service
                llm_text = llm_service.simulation_analysis(scenario_data)
                if not llm_text.startswith("[AI服务暂时不可用"):
                    risk_summary = llm_text
                    actions = []
                    for line in llm_text.split("\n"):
                        s = line.strip().lstrip("0123456789.-）)、 ")
                        if s and any(kw in s for kw in ["建议", "检查", "安排", "执行", "降载", "监控", "准备"]):
                            if len(s) < 80:
                                actions.append(s)
                    if not actions:
                        actions = ["请参考上述 AI 分析采取措施"]
                else:
                    raise ValueError("fallback")
            except Exception:
                actions = []
                if risk_count >= 3:
                    risk_summary = "高风险：多项指标超过安全阈值，建议立即降载或停机检修"
                    actions = ["建议立即降载或停机检修", "通知维护团队准备应急预案"]
                elif risk_count >= 1:
                    risk_summary = "中等风险：部分指标偏高，需密切监控"
                    actions = ["建议密切监控相关指标", "准备维护计划"]
                else:
                    risk_summary = "低风险：当前场景风险可控"
                    actions = ["当前场景风险可控"]

            sim_id = _new_id()
            now = _now()
            results = {
                "outcomes": [o.model_dump() for o in outcomes],
                "risk_summary": risk_summary,
            }
            conn.execute(
                "INSERT INTO simulation_records (sim_id, asset_id, scenario, parameters, "
                "results, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
                (sim_id, asset_id, scenario, json.dumps(params),
                 json.dumps(results), user_id, now),
            )

            return WhatIfResponse(
                scenario=scenario,
                predicted_outcomes=outcomes,
                risk_summary=risk_summary,
                recommended_actions=actions,
            )

    def fault_propagation(
        self,
        asset_id: str,
        fault_type: str,
    ) -> FaultPropagationResponse:
        with get_db() as conn:
            asset = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not asset:
                raise HTTPException(status_code=404, detail="Asset not found")

            visited: set[str] = set()
            impacts: list[FaultImpact] = []
            queue: deque[tuple[str, int]] = deque()
            queue.append((asset_id, 0))

            while queue:
                current_id, depth = queue.popleft()
                if current_id in visited:
                    continue
                visited.add(current_id)

                if depth > 0:
                    a = conn.execute(
                        "SELECT * FROM assets WHERE asset_id = ?", (current_id,)
                    ).fetchone()
                    name = a["asset_name"] if a else current_id
                    if depth == 1:
                        impact_level = "high"
                        delay = 4.0
                    elif depth == 2:
                        impact_level = "medium"
                        delay = 2.0
                    else:
                        impact_level = "low"
                        delay = 1.0
                    impacts.append(FaultImpact(
                        asset_id=current_id, asset_name=name,
                        impact_level=impact_level,
                        estimated_delay_hours=delay,
                    ))

                if depth < 5:
                    rels = conn.execute(
                        "SELECT * FROM asset_relations WHERE source_asset_id = ? OR target_asset_id = ?",
                        (current_id, current_id),
                    ).fetchall()
                    for rel in rels:
                        neighbor = (
                            rel["target_asset_id"]
                            if rel["source_asset_id"] == current_id
                            else rel["source_asset_id"]
                        )
                        if neighbor not in visited:
                            queue.append((neighbor, depth + 1))

            return FaultPropagationResponse(
                source_asset_id=asset_id,
                fault_type=fault_type,
                impacts=impacts,
                total_affected=len(impacts),
            )

    def maintenance_window(
        self,
        asset_id: str,
        urgency: str,
    ) -> MaintenanceWindowResponse:
        with get_db() as conn:
            asset = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not asset:
                raise HTTPException(status_code=404, detail="Asset not found")

            current = self._get_current_telemetry(conn, asset_id)
            from backend.app.services.twin_service import twin_service
            health, grade, _ = twin_service.compute_health(current, None)

            if urgency == "critical" or health < 40:
                window = "立即停机 (0-2小时内)"
                risk = "极高风险，延迟可能导致设备损坏"
                downtime = 8.0
            elif urgency == "high" or health < 60:
                window = "24小时内安排维护窗口"
                risk = "高风险，延迟超过24小时可能引发次生故障"
                downtime = 4.0
            elif urgency == "normal" or health < 80:
                window = "本Maintainer内安排维护 (3-5个工作日)"
                risk = "中等风险，建议按计划执行"
                downtime = 2.0
            else:
                window = "下次计划性维护时一并处理"
                risk = "低风险，可纳入常规维护计划"
                downtime = 1.0

            return MaintenanceWindowResponse(
                asset_id=asset_id,
                recommended_window=window,
                risk_if_delayed=risk,
                estimated_downtime_hours=downtime,
            )

    def list_records(self, asset_id: str | None = None) -> list[SimulationRecordOut]:
        with get_db() as conn:
            if asset_id:
                rows = conn.execute(
                    "SELECT * FROM simulation_records WHERE asset_id = ? ORDER BY created_at DESC",
                    (asset_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM simulation_records ORDER BY created_at DESC LIMIT 100"
                ).fetchall()
            return [
                SimulationRecordOut(
                    sim_id=r["sim_id"], asset_id=r["asset_id"],
                    scenario=r["scenario"],
                    parameters=json.loads(r["parameters"]) if r["parameters"] else {},
                    results=json.loads(r["results"]) if r["results"] else {},
                    created_at=r["created_at"],
                )
                for r in rows
            ]

    def compare_scenarios(
        self,
        asset_id: str,
        scenarios: list[dict],
        user_id: str | None = None,
    ) -> dict:
        """Run multiple What-If scenarios and generate comparative analysis."""
        results = []
        for sc in scenarios:
            scenario_name = sc.get("scenario", "high_load")
            params = sc.get("parameters", {})
            label = sc.get("label", scenario_name)
            try:
                result = self.what_if(asset_id, scenario_name, params, user_id)
                high_risk_count = sum(1 for o in result.predicted_outcomes if o.risk == "high")
                medium_risk_count = sum(1 for o in result.predicted_outcomes if o.risk == "medium")

                # Compute composite risk score (0-100)
                risk_score = min(100, high_risk_count * 30 + medium_risk_count * 10)

                results.append({
                    "label": label,
                    "scenario": scenario_name,
                    "parameters": params,
                    "risk_score": risk_score,
                    "risk_summary": result.risk_summary,
                    "recommended_actions": result.recommended_actions,
                    "high_risk_metrics": high_risk_count,
                    "medium_risk_metrics": medium_risk_count,
                    "outcomes": [o.model_dump() for o in result.predicted_outcomes],
                })
            except Exception as e:
                results.append({
                    "label": label,
                    "scenario": scenario_name,
                    "error": str(e),
                    "risk_score": -1,
                })

        # Rank by risk
        valid = [r for r in results if r.get("risk_score", -1) >= 0]
        valid.sort(key=lambda r: r["risk_score"])

        # Best vs worst
        best = valid[0] if valid else None
        worst = valid[-1] if valid else None

        # Cross-scenario metric comparison
        metric_comparison = {}
        for r in valid:
            for o in r.get("outcomes", []):
                m = o["metric"]
                if m not in metric_comparison:
                    metric_comparison[m] = {"current": o["current"], "scenarios": {}}
                metric_comparison[m]["scenarios"][r["label"]] = {
                    "predicted": o["predicted"],
                    "risk": o["risk"],
                }

        return {
            "asset_id": asset_id,
            "scenarios_count": len(results),
            "ranking": [{"rank": i + 1, "label": r["label"], "risk_score": r["risk_score"]} for i, r in enumerate(valid)],
            "best_scenario": {"label": best["label"], "risk_score": best["risk_score"]} if best else None,
            "worst_scenario": {"label": worst["label"], "risk_score": worst["risk_score"]} if worst else None,
            "metric_comparison": metric_comparison,
            "details": results,
        }


simulation_service = SimulationService()
