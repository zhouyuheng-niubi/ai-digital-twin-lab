"""Federation Service — Multi-factory aggregated view + SPC quality control."""
from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta

from backend.app.database import get_db


class FederationService:

    # Simulated multi-factory dataset
    FACTORIES = [
        {"factory_id": "f1", "name": "华东智造基地", "city": "示例地区", "lat": 30.27, "lng": 120.15},
        {"factory_id": "f2", "name": "华南精密工厂", "city": "示例地区", "lat": 22.54, "lng": 114.06},
        {"factory_id": "f3", "name": "华北重工中心", "city": "示例地区", "lat": 39.08, "lng": 117.20},
        {"factory_id": "f4", "name": "西南新能源基地", "city": "示例地区", "lat": 30.57, "lng": 104.07},
        {"factory_id": "f5", "name": "中部装配总厂", "city": "示例地区", "lat": 30.59, "lng": 114.31},
    ]

    def get_federation_overview(self) -> dict:
        """Get aggregated multi-factory overview with health ranking."""
        now = datetime.now(UTC)
        factories = []
        for f in self.FACTORIES:
            random.seed(hash(f["factory_id"]) + now.day)
            health = round(random.uniform(72, 98), 1)
            oee = round(random.uniform(75, 95), 1)
            devices = random.randint(200, 800)
            alerts = random.randint(0, 15)
            uptime = round(random.uniform(95, 99.9), 1)

            factories.append({
                **f,
                "health_score": health,
                "oee": oee,
                "total_devices": devices,
                "online_devices": devices - random.randint(0, int(devices * 0.05)),
                "active_alerts": alerts,
                "uptime_pct": uptime,
                "production_rate": round(random.uniform(80, 100), 1),
                "energy_kwh": round(random.uniform(5000, 20000), 0),
                "grade": "A" if health >= 90 else "B" if health >= 80 else "C" if health >= 70 else "D",
            })

        factories.sort(key=lambda f: f["health_score"], reverse=True)

        # Cross-factory KPI comparison
        kpi_comparison = {
            "health": {f["name"]: f["health_score"] for f in factories},
            "oee": {f["name"]: f["oee"] for f in factories},
            "uptime": {f["name"]: f["uptime_pct"] for f in factories},
            "alerts": {f["name"]: f["active_alerts"] for f in factories},
        }

        return {
            "factories": factories,
            "ranking": [{"rank": i + 1, "name": f["name"], "score": f["health_score"], "grade": f["grade"]}
                        for i, f in enumerate(factories)],
            "total_summary": {
                "total_factories": len(factories),
                "total_devices": sum(f["total_devices"] for f in factories),
                "total_alerts": sum(f["active_alerts"] for f in factories),
                "avg_health": round(sum(f["health_score"] for f in factories) / len(factories), 1),
                "avg_oee": round(sum(f["oee"] for f in factories) / len(factories), 1),
            },
            "kpi_comparison": kpi_comparison,
        }

    def get_spc_control_chart(self, metric: str = "temperature", samples: int = 30) -> dict:
        """Generate SPC (Statistical Process Control) chart with Western Electric Rules."""
        random.seed(hash(metric) + datetime.now(UTC).day)

        # Generate sample data (subgroup means)
        target = {"temperature": 65.0, "vibration": 4.5, "pressure": 2.8, "current": 15.0}.get(metric, 50.0)
        sigma = target * 0.03  # 3% natural variation

        data_points = []
        now = datetime.now(UTC)
        violations = []

        for i in range(samples):
            ts = (now - timedelta(hours=samples - i)).isoformat()

            # Introduce occasional special causes
            if random.random() > 0.92:
                value = target + random.gauss(0, sigma * 2.5)  # Out-of-control
            elif random.random() > 0.85:
                value = target + sigma * 1.5 + random.gauss(0, sigma * 0.3)  # Trend shift
            else:
                value = target + random.gauss(0, sigma)  # Normal variation

            value = round(value, 2)
            data_points.append({"index": i, "timestamp": ts, "value": value})

        # Calculate control limits
        values = [d["value"] for d in data_points]
        x_bar = sum(values) / len(values)
        s = math.sqrt(sum((v - x_bar) ** 2 for v in values) / (len(values) - 1))

        ucl = round(x_bar + 3 * s, 2)  # Upper Control Limit
        lcl = round(x_bar - 3 * s, 2)  # Lower Control Limit
        uwl = round(x_bar + 2 * s, 2)  # Upper Warning Limit
        lwl = round(x_bar - 2 * s, 2)  # Lower Warning Limit

        # Western Electric Rules check
        for i, dp in enumerate(data_points):
            v = dp["value"]
            # Rule 1: Single point beyond 3σ
            if v > ucl or v < lcl:
                violations.append({
                    "index": i, "rule": "WE-Rule1", "description": "单点超出3σ控制限",
                    "value": v, "severity": "critical",
                })
            # Rule 2: 2 out of 3 consecutive points beyond 2σ (same side)
            elif i >= 2:
                recent = values[i-2:i+1]
                above = sum(1 for v2 in recent if v2 > uwl)
                below = sum(1 for v2 in recent if v2 < lwl)
                if above >= 2 or below >= 2:
                    violations.append({
                        "index": i, "rule": "WE-Rule2", "description": "3点中有2点超出2σ",
                        "value": v, "severity": "warning",
                    })

        # Process Capability Index (Cpk)
        usl = target * 1.05  # Upper spec limit
        lsl = target * 0.95  # Lower spec limit
        cpu = (usl - x_bar) / (3 * s) if s > 0 else 999
        cpl = (x_bar - lsl) / (3 * s) if s > 0 else 999
        cpk = round(min(cpu, cpl), 2)

        return {
            "metric": metric,
            "control_limits": {
                "ucl": ucl, "uwl": uwl,
                "center": round(x_bar, 2),
                "lwl": lwl, "lcl": lcl,
            },
            "data_points": data_points,
            "violations": violations,
            "process_capability": {
                "cpk": cpk,
                "cp": round((usl - lsl) / (6 * s), 2) if s > 0 else 999,
                "usl": round(usl, 2),
                "lsl": round(lsl, 2),
                "mean": round(x_bar, 2),
                "sigma": round(s, 3),
                "verdict": "优秀" if cpk >= 1.67 else "合格" if cpk >= 1.33 else "临界" if cpk >= 1.0 else "不合格",
            },
            "total_violations": len(violations),
            "sample_count": samples,
        }


federation_service = FederationService()
