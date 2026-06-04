from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta

from backend.app.database import get_db
from backend.app.services.twin_service import twin_service


class DashboardService:

    def get_overview(self, org_id: str) -> dict:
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
            for a in assets:
                latest = conn.execute(
                    "SELECT t1.metric, t1.value FROM telemetry t1 "
                    "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
                    "WHERE asset_id = ? GROUP BY metric) t2 "
                    "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
                    "WHERE t1.asset_id = ?",
                    (a["asset_id"], a["asset_id"]),
                ).fetchall()
                td = {r["metric"]: r["value"] for r in latest}
                _, grade, _ = twin_service.compute_health(td, None)
                health_dist[grade] = health_dist.get(grade, 0) + 1

            sev_rows = conn.execute(
                "SELECT severity, COUNT(*) as cnt FROM alerts "
                "WHERE org_id = ? AND status = 'open' GROUP BY severity",
                (org_id,),
            ).fetchall()
            active_alerts = {r["severity"]: r["cnt"] for r in sev_rows}

            open_wo = conn.execute(
                "SELECT COUNT(*) as cnt FROM workorders WHERE org_id = ? "
                "AND status NOT IN ('completed', 'cancelled')",
                (org_id,),
            ).fetchone()["cnt"]

            cutoff = (datetime.now(UTC) - timedelta(days=7)).isoformat()
            overdue_wo = conn.execute(
                "SELECT COUNT(*) as cnt FROM workorders WHERE org_id = ? "
                "AND status NOT IN ('completed', 'cancelled') AND created_at < ?",
                (org_id, cutoff),
            ).fetchone()["cnt"]

            avg_oee = round(random.uniform(82, 95), 1)
            energy_today = round(random.uniform(800, 1500), 1)
            mtbf = round(random.uniform(500, 2000), 1)
            mttr = round(random.uniform(2, 12), 1)

            return {
                "total_assets": total,
                "online_assets": online,
                "health_distribution": health_dist,
                "active_alerts": active_alerts,
                "open_workorders": open_wo,
                "overdue_workorders": overdue_wo,
                "avg_oee_percent": avg_oee,
                "energy_today_kwh": energy_today,
                "mtbf_hours": mtbf,
                "mttr_hours": mttr,
            }

    def get_health_distribution(self, org_id: str) -> dict:
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name FROM assets WHERE org_id = ? AND status = 'active'",
                (org_id,),
            ).fetchall()
            dist = {"A": 0, "B": 0, "C": 0, "D": 0, "E": 0}
            details: list[dict] = []
            for a in assets:
                latest = conn.execute(
                    "SELECT t1.metric, t1.value FROM telemetry t1 "
                    "INNER JOIN (SELECT metric, MAX(ts) as max_ts FROM telemetry "
                    "WHERE asset_id = ? GROUP BY metric) t2 "
                    "ON t1.metric = t2.metric AND t1.ts = t2.max_ts "
                    "WHERE t1.asset_id = ?",
                    (a["asset_id"], a["asset_id"]),
                ).fetchall()
                td = {r["metric"]: r["value"] for r in latest}
                score, grade, st = twin_service.compute_health(td, None)
                dist[grade] = dist.get(grade, 0) + 1
                details.append({
                    "asset_id": a["asset_id"],
                    "asset_name": a["asset_name"],
                    "health_score": score,
                    "health_grade": grade,
                    "status": st,
                })
            return {"distribution": dist, "details": details}

    def get_alert_trend(self, org_id: str, days: int = 7) -> list[dict]:
        trend: list[dict] = []
        with get_db() as conn:
            for i in range(days - 1, -1, -1):
                day = (datetime.now(UTC) - timedelta(days=i)).strftime("%Y-%m-%d")
                cnt = conn.execute(
                    "SELECT COUNT(*) as cnt FROM alerts WHERE org_id = ? AND created_at LIKE ?",
                    (org_id, f"{day}%"),
                ).fetchone()["cnt"]
                trend.append({"date": day, "count": cnt})
        return trend

    def get_workorder_stats(self, org_id: str) -> dict:
        with get_db() as conn:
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

            total = conn.execute(
                "SELECT COUNT(*) as cnt FROM workorders WHERE org_id = ?", (org_id,)
            ).fetchone()["cnt"]

            return {
                "total": total,
                "by_status": by_status,
                "by_severity": by_severity,
            }

    def get_energy_stats(self, org_id: str) -> dict:
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name, rated_power_kw FROM assets "
                "WHERE org_id = ? AND status = 'active'",
                (org_id,),
            ).fetchall()

            total_power = 0.0
            asset_energy: list[dict] = []
            for a in assets:
                latest = conn.execute(
                    "SELECT value FROM telemetry WHERE asset_id = ? AND metric = 'power' "
                    "ORDER BY ts DESC LIMIT 1",
                    (a["asset_id"],),
                ).fetchone()
                power = latest["value"] if latest else (a["rated_power_kw"] or 0)
                total_power += power
                asset_energy.append({
                    "asset_id": a["asset_id"],
                    "asset_name": a["asset_name"],
                    "current_power_kw": round(power, 2),
                    "rated_power_kw": a["rated_power_kw"],
                })

            return {
                "total_current_power_kw": round(total_power, 2),
                "estimated_daily_kwh": round(total_power * 24, 1),
                "assets": asset_energy,
            }
    def get_realtime_metrics(self, org_id: str) -> dict:
        # 生成高频雷达图、折线图等所需的大体量 Mock 数据
        now_ts = datetime.now(UTC)
        
        # 1. 综合能力雷达图数据 (OEE, 质量, 性能, 可靠性, 能耗比)
        radar_data = {
            "categories": ["OEE", "质量", "性能", "可靠性", "能耗比"],
            "series": [
                {"name": "当前值", "data": [round(random.uniform(80, 95), 1) for _ in range(5)]},
                {"name": "基准值", "data": [85.0, 90.0, 88.0, 92.0, 85.0]}
            ]
        }
        
        # 2. 高频秒级吞吐量折线图 (过去 60 秒)
        throughput_series = []
        for i in range(60, 0, -1):
            ts = (now_ts - timedelta(seconds=i)).strftime("%H:%M:%S")
            throughput_series.append({
                "time": ts,
                "value": round(random.uniform(100, 500) + math.sin(i / 10) * 50)
            })
            
        # 3. 故障概率热力图矩阵 (100 台设备 x 5 种故障)
        fault_types = ["过热", "振动异常", "压力异常", "电气故障", "磨损退化"]
        devices = []
        for d in range(1, 101):
            probabilities = []
            for _ in range(5):
                # 随机生成概率，大部分低概率，极少部分高概率
                if random.random() > 0.95:
                    p = round(random.uniform(60, 95))
                else:
                    p = round(random.uniform(0, 30))
                probabilities.append(p)
            devices.append({
                "device_name": f"产线设备-{d}#",
                "probabilities": probabilities
            })
            
        return {
            "radar": radar_data,
            "throughput_history": throughput_series,
            "fault_matrix": {
                "fault_types": fault_types,
                "devices": devices
            }
        }

    def get_oee_breakdown(self, org_id: str) -> dict:
        """OEE 三因子分解: 可用率 × 性能率 × 良品率"""
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name FROM assets WHERE org_id = ? AND status = 'active' AND asset_type = 'equipment'",
                (org_id,),
            ).fetchall()

        now = datetime.now(UTC)
        per_asset = []
        for asset in assets:
            # Simulate realistic but varied OEE factors
            random.seed(hash(asset["asset_id"]) + now.day)
            availability = round(random.uniform(85, 99), 1)
            performance = round(random.uniform(80, 98), 1)
            quality = round(random.uniform(90, 99.5), 1)
            oee = round(availability * performance * quality / 10000, 1)

            per_asset.append({
                "asset_id": asset["asset_id"],
                "asset_name": asset["asset_name"],
                "availability": availability,
                "performance": performance,
                "quality": quality,
                "oee": oee,
            })

        # Aggregate plant-level OEE
        if per_asset:
            avg_a = round(sum(a["availability"] for a in per_asset) / len(per_asset), 1)
            avg_p = round(sum(a["performance"] for a in per_asset) / len(per_asset), 1)
            avg_q = round(sum(a["quality"] for a in per_asset) / len(per_asset), 1)
        else:
            avg_a, avg_p, avg_q = 92.0, 88.0, 96.0
        avg_oee = round(avg_a * avg_p * avg_q / 10000, 1)

        # 7-day OEE trend
        trend = []
        for d in range(6, -1, -1):
            date = (now - timedelta(days=d)).strftime("%Y-%m-%d")
            random.seed(hash(org_id) + d + now.isocalendar()[1])
            da = round(random.uniform(85, 98), 1)
            dp = round(random.uniform(82, 96), 1)
            dq = round(random.uniform(91, 99), 1)
            trend.append({
                "date": date,
                "availability": da,
                "performance": dp,
                "quality": dq,
                "oee": round(da * dp * dq / 10000, 1),
            })

        # Loss analysis waterfall
        planned_time = 24.0  # hours
        downtime_loss = round(planned_time * (1 - avg_a / 100), 2)
        speed_loss = round((planned_time - downtime_loss) * (1 - avg_p / 100), 2)
        defect_loss = round((planned_time - downtime_loss - speed_loss) * (1 - avg_q / 100), 2)
        effective = round(planned_time - downtime_loss - speed_loss - defect_loss, 2)

        return {
            "plant_level": {
                "availability": avg_a,
                "performance": avg_p,
                "quality": avg_q,
                "oee": avg_oee,
            },
            "loss_waterfall": {
                "planned_time_hours": planned_time,
                "downtime_loss_hours": downtime_loss,
                "speed_loss_hours": speed_loss,
                "defect_loss_hours": defect_loss,
                "effective_production_hours": effective,
            },
            "trend_7d": trend,
            "per_asset": per_asset[:20],  # Top 20 for UI
        }


dashboard_service = DashboardService()
