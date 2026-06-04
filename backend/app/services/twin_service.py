from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException

from backend.app.database import get_db
from backend.app.schemas.common import TelemetryPoint
from backend.app.schemas.twin import MetricStatus, TwinOverview, TwinSnapshot


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


METRIC_WEIGHTS = {
    "temperature": 0.30,
    "vibration": 0.25,
    "pressure": 0.15,
    "power": 0.15,
    "efficiency": 0.10,
}
DEFAULT_WEIGHT = 0.05

METRIC_DEFAULTS = {
    "temperature": {"unit": "°C", "normal_min": 20.0, "normal_max": 75.0, "sim_center": 55.0, "sim_spread": 20.0},
    "vibration":   {"unit": "mm/s", "normal_min": 0.0, "normal_max": 10.0, "sim_center": 5.0, "sim_spread": 4.0},
    "pressure":    {"unit": "bar", "normal_min": 35.0, "normal_max": 80.0, "sim_center": 55.0, "sim_spread": 15.0},
    "power":       {"unit": "kW", "normal_min": 10.0, "normal_max": 100.0, "sim_center": 50.0, "sim_spread": 20.0},
    "efficiency":  {"unit": "%", "normal_min": 70.0, "normal_max": 100.0, "sim_center": 88.0, "sim_spread": 8.0},
}


class TwinService:

    def compute_health(
        self,
        telemetry_dict: dict[str, float],
        asset_config: dict | None = None,
    ) -> tuple[int, str, str]:
        if not telemetry_dict:
            return 75, "B", "healthy"

        total_weight = 0.0
        weighted_score = 0.0
        for metric, value in telemetry_dict.items():
            weight = METRIC_WEIGHTS.get(metric, DEFAULT_WEIGHT)
            total_weight += weight
            defaults = METRIC_DEFAULTS.get(metric)
            if defaults:
                nmin, nmax = defaults["normal_min"], defaults["normal_max"]
            else:
                nmin, nmax = 0.0, 100.0
            if nmin <= value <= nmax:
                ratio = 1.0 - abs(value - (nmin + nmax) / 2) / ((nmax - nmin) / 2)
                score = 70 + 30 * ratio
            elif value < nmin:
                score = max(0, 70 - (nmin - value) / max(nmin, 1) * 100)
            else:
                score = max(0, 70 - (value - nmax) / max(nmax, 1) * 100)
            weighted_score += score * weight

        health = int(weighted_score / total_weight) if total_weight else 75
        health = max(0, min(100, health))

        if health >= 85:
            grade = "A"
        elif health >= 70:
            grade = "B"
        elif health >= 60:
            grade = "C"
        elif health >= 40:
            grade = "D"
        else:
            grade = "E"

        if health >= 70:
            status = "healthy"
        elif health >= 40:
            status = "warning"
        else:
            status = "critical"

        return health, grade, status

    def get_snapshot(self, asset_id: str) -> TwinSnapshot:
        with get_db() as conn:
            asset = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not asset:
                raise HTTPException(status_code=404, detail="Asset not found")

            rows = conn.execute(
                "SELECT t1.* FROM telemetry t1 "
                "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
                "WHERE asset_id = ? GROUP BY metric) t2 "
                "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
                "WHERE t1.asset_id = ?",
                (asset_id, asset_id),
            ).fetchall()

            telemetry_dict: dict[str, float] = {}
            metric_statuses: list[MetricStatus] = []
            for r in rows:
                telemetry_dict[r["metric"]] = r["value"]
                defaults = METRIC_DEFAULTS.get(r["metric"], {})
                nmin = defaults.get("normal_min", 0.0)
                nmax = defaults.get("normal_max", 100.0)
                if nmin <= r["value"] <= nmax:
                    m_status = "normal"
                else:
                    m_status = "abnormal"
                metric_statuses.append(MetricStatus(
                    metric=r["metric"], value=r["value"],
                    unit=r["unit"], normal_range=[nmin, nmax],
                    status=m_status, ts=r["ts"],
                ))

            health, grade, twin_status = self.compute_health(telemetry_dict, None)

            alert_count = conn.execute(
                "SELECT COUNT(*) as cnt FROM alerts WHERE asset_id = ? AND status = 'open'",
                (asset_id,),
            ).fetchone()["cnt"]

            risk = "low" if health >= 70 else ("medium" if health >= 40 else "high")

            maint_days = None
            if asset["maintenance_cycle_days"]:
                maint_days = asset["maintenance_cycle_days"]

            return TwinSnapshot(
                asset_id=asset_id,
                asset_name=asset["asset_name"],
                health_score=health,
                health_grade=grade,
                status=twin_status,
                risk_level=risk,
                telemetry=metric_statuses,
                running_hours=None,
                next_maintenance_in_days=maint_days,
                active_alerts_count=alert_count,
                last_sync_at=datetime.now(UTC),
            )

    def get_overview(self, org_id: str) -> TwinOverview:
        with get_db() as conn:
            total = conn.execute(
                "SELECT COUNT(*) as cnt FROM assets WHERE org_id = ? AND status != 'decommissioned'",
                (org_id,),
            ).fetchone()["cnt"]
            online = conn.execute(
                "SELECT COUNT(*) as cnt FROM assets WHERE org_id = ? AND status = 'active'",
                (org_id,),
            ).fetchone()["cnt"]

            assets = conn.execute(
                "SELECT asset_id FROM assets WHERE org_id = ? AND status = 'active'",
                (org_id,),
            ).fetchall()

            health_dist = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0}
            status_dist = {"healthy": 0, "warning": 0, "critical": 0}
            for a in assets:
                latest = conn.execute(
                    "SELECT t1.* FROM telemetry t1 "
                    "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
                    "WHERE asset_id = ? GROUP BY metric) t2 "
                    "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
                    "WHERE t1.asset_id = ?",
                    (a["asset_id"], a["asset_id"]),
                ).fetchall()
                td = {r["metric"]: r["value"] for r in latest}
                _, grade, st = self.compute_health(td, None)
                health_dist[grade] = health_dist.get(grade, 0) + 1
                status_dist[st] = status_dist.get(st, 0) + 1

            return TwinOverview(
                total_assets=total,
                online_assets=online,
                health_distribution=health_dist,
                status_distribution=status_dist,
            )

    def sync_simulated(self, asset_id: str) -> None:
        now = _now()
        with get_db() as conn:
            asset = conn.execute(
                "SELECT asset_id FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not asset:
                raise HTTPException(status_code=404, detail="Asset not found")
            for metric, info in METRIC_DEFAULTS.items():
                value = round(info["sim_center"] + random.uniform(
                    -info["sim_spread"], info["sim_spread"]
                ), 2)
                conn.execute(
                    "INSERT INTO telemetry (asset_id, metric, value, unit, ts, source) "
                    "VALUES (?, ?, ?, ?, ?, 'simulated')",
                    (asset_id, metric, value, info["unit"], now),
                )

    def get_topology(self, org_id: str) -> dict:
        # 模拟庞大的资产拓扑结构
        topology = {
            "id": "root",
            "name": "总部工业园区",
            "type": "campus",
            "children": []
        }
        
        # 构建两座厂房
        for b_idx in range(1, 3):
            building = {
                "id": f"b{b_idx}",
                "name": f"智能制造厂房 {b_idx}#",
                "type": "building",
                "children": []
            }
            # 每个厂房 4 条产线
            for l_idx in range(1, 5):
                line = {
                    "id": f"b{b_idx}-l{l_idx}",
                    "name": f"自动化流水线 {b_idx}-{l_idx}",
                    "type": "line",
                    "children": []
                }
                # 每条产线生成 50 个微缩设备节点以模拟海量数据
                for d_idx in range(1, 51):
                    x = (l_idx - 2.5) * 40 + random.uniform(-5, 5)
                    y = random.uniform(0, 5)
                    z = (d_idx - 25) * 5 + random.uniform(-2, 2)
                    
                    # 随机分配状态，模拟真实情况（90%正常，5%告警，5%离线）
                    status_rand = random.random()
                    if status_rand > 0.95:
                        status = "critical"
                    elif status_rand > 0.90:
                        status = "warning"
                    elif status_rand > 0.85:
                        status = "offline"
                    else:
                        status = "healthy"
                        
                    line["children"].append({
                        "id": f"b{b_idx}-l{l_idx}-d{d_idx}",
                        "name": f"数控加工单元 {d_idx}#",
                        "type": "device",
                        "status": status,
                        "position": [round(x, 2), round(y, 2), round(z, 2)],
                        "health_score": round(random.uniform(40, 100) if status != 'offline' else 0, 1),
                        "metrics": {
                            "temp": round(random.uniform(20, 80), 1),
                            "vib": round(random.uniform(0, 10), 2)
                        }
                    })
                building["children"].append(line)
            topology["children"].append(building)
            
        return topology

    def get_historical_snapshot(self, asset_id: str, timestamp: str) -> dict:
        """Get asset state at a specific historical timestamp — time travel."""
        with get_db() as conn:
            asset = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not asset:
                raise HTTPException(status_code=404, detail="Asset not found")

            rows = conn.execute(
                "SELECT metric, value, unit, ts FROM telemetry "
                "WHERE asset_id = ? AND ts <= ? ORDER BY ts DESC LIMIT 20",
                (asset_id, timestamp),
            ).fetchall()

            metrics = {}
            telemetry = []
            for r in rows:
                if r["metric"] not in metrics:
                    metrics[r["metric"]] = r["value"]
                    telemetry.append({
                        "metric": r["metric"],
                        "value": r["value"],
                        "unit": r["unit"],
                        "ts": r["ts"],
                    })

            score, grade, status = self.compute_health(metrics, None)

            return {
                "asset_id": asset_id,
                "asset_name": asset["asset_name"],
                "timestamp": timestamp,
                "health_score": score,
                "health_grade": grade,
                "status": status,
                "telemetry": telemetry,
            }

    def get_time_travel(self, org_id: str, timestamp: str) -> dict:
        """Return full plant state at a historical timestamp — for 3D scene replay."""
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name, equipment_type, location FROM assets "
                "WHERE org_id = ? AND asset_type = 'equipment'",
                (org_id,),
            ).fetchall()

        snapshots = []
        summary = {"total": 0, "healthy": 0, "warning": 0, "critical": 0}
        for asset in assets:
            try:
                snap = self.get_historical_snapshot(asset["asset_id"], timestamp)
                snapshots.append(snap)
                summary["total"] += 1
                if snap["status"] == "healthy":
                    summary["healthy"] += 1
                elif snap["status"] == "warning":
                    summary["warning"] += 1
                else:
                    summary["critical"] += 1
            except Exception:
                pass

        return {
            "timestamp": timestamp,
            "summary": summary,
            "snapshots": snapshots,
        }


twin_service = TwinService()
