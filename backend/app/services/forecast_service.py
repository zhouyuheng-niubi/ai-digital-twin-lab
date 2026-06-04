"""Health trend forecasting and fault probability analysis."""
from __future__ import annotations

import math
import random
from datetime import UTC, datetime, timedelta

from backend.app.database import get_db
from backend.app.services.twin_service import twin_service


class ForecastService:

    def health_forecast(self, asset_id: str, days: int = 30) -> dict:
        with get_db() as conn:
            asset = conn.execute(
                "SELECT asset_name, equipment_type, maintenance_cycle_days FROM assets WHERE asset_id = ?",
                (asset_id,),
            ).fetchone()
            if not asset:
                raise KeyError("asset not found")

            rows = conn.execute(
                "SELECT ts, metric, value FROM telemetry WHERE asset_id = ? ORDER BY ts DESC LIMIT 500",
                (asset_id,),
            ).fetchall()

        daily_scores: list[dict] = []
        by_day: dict[str, list] = {}
        for r in rows:
            day = r["ts"][:10]
            by_day.setdefault(day, []).append(r)

        for day in sorted(by_day.keys()):
            metrics = {}
            for r in by_day[day]:
                metrics[r["metric"]] = r["value"]
            score, grade, status = twin_service.compute_health(metrics, None)
            daily_scores.append({"date": day, "score": score, "grade": grade})

        if len(daily_scores) < 2:
            snap = twin_service.get_snapshot(asset_id)
            today = datetime.now(UTC).strftime("%Y-%m-%d")
            daily_scores = [{"date": today, "score": snap.health_score, "grade": snap.health_grade}]

        scores = [d["score"] for d in daily_scores]
        n = len(scores)

        # ── Double Exponential Smoothing (Holt's Method) ──
        alpha = 0.6  # level smoothing
        beta = 0.3   # trend smoothing

        if n >= 3:
            level = scores[0]
            trend = (scores[min(2, n - 1)] - scores[0]) / min(2, n - 1)
            for s in scores[1:]:
                new_level = alpha * s + (1 - alpha) * (level + trend)
                new_trend = beta * (new_level - level) + (1 - beta) * trend
                level = new_level
                trend = new_trend
        else:
            level = scores[-1]
            trend = -0.3 if scores[-1] < 70 else -0.1

        # Multi-metric anomaly contribution
        metric_contributions = {}
        if by_day:
            last_day = sorted(by_day.keys())[-1]
            last_metrics = {}
            for r in by_day[last_day]:
                last_metrics[r["metric"]] = r["value"]
            for metric, value in last_metrics.items():
                from backend.app.services.twin_service import METRIC_DEFAULTS, METRIC_WEIGHTS
                defaults = METRIC_DEFAULTS.get(metric, {})
                weight = METRIC_WEIGHTS.get(metric, 0.05)
                nmin = defaults.get("normal_min", 0)
                nmax = defaults.get("normal_max", 100)
                deviation = 0
                if value > nmax:
                    deviation = (value - nmax) / max(nmax - nmin, 1) * 100
                elif value < nmin:
                    deviation = (nmin - value) / max(nmax - nmin, 1) * 100
                metric_contributions[metric] = {
                    "value": round(value, 2),
                    "weight": weight,
                    "deviation_pct": round(deviation, 1),
                    "risk": "high" if deviation > 20 else "medium" if deviation > 5 else "low",
                }

        # Generate forecast with confidence intervals
        forecast: list[dict] = []
        for d in range(1, days + 1):
            predicted_raw = level + trend * d
            noise = random.gauss(0, 1.2)
            predicted = max(0, min(100, predicted_raw + noise))
            date = (datetime.now(UTC) + timedelta(days=d)).strftime("%Y-%m-%d")
            grade = "A" if predicted >= 85 else "B" if predicted >= 70 else "C" if predicted >= 60 else "D" if predicted >= 40 else "E"
            # Confidence interval widens with forecast horizon
            ci_width = 5 + d * 0.5 + abs(trend) * d * 0.3
            upper = min(100, predicted + ci_width)
            lower = max(0, predicted - ci_width)
            forecast.append({
                "date": date,
                "predicted_score": round(predicted, 1),
                "grade": grade,
                "upper_bound": round(upper, 1),
                "lower_bound": round(lower, 1),
                "confidence": round(max(0.5, 1 - d * 0.015), 2),
            })

        maintenance_day = None
        for f in forecast:
            if f["predicted_score"] < 60:
                maintenance_day = f["date"]
                break

        return {
            "asset_id": asset_id,
            "asset_name": asset["asset_name"],
            "history": daily_scores,
            "forecast": forecast,
            "trend": "declining" if trend < -0.2 else "stable" if abs(trend) < 0.2 else "improving",
            "slope_per_day": round(trend, 3),
            "recommended_maintenance_date": maintenance_day,
            "maintenance_urgency": "urgent" if maintenance_day and forecast[0]["predicted_score"] < 60 else "planned" if maintenance_day else "none",
            "model": {
                "algorithm": "Holt-DES (Double Exponential Smoothing)",
                "alpha": alpha,
                "beta": beta,
                "final_level": round(level, 2),
                "final_trend": round(trend, 3),
                "data_points_used": n,
            },
            "metric_contributions": metric_contributions,
        }

    def fault_probability_matrix(self, org_id: str) -> dict:
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name, equipment_type FROM assets "
                "WHERE org_id = ? AND status = 'active' AND asset_type = 'equipment'",
                (org_id,),
            ).fetchall()

            fault_types = ["overheat", "vibration", "pressure", "electrical", "wear"]
            matrix: list[dict] = []

            for asset in assets:
                alert_counts = conn.execute(
                    "SELECT metric, COUNT(*) as cnt FROM alerts WHERE asset_id = ? GROUP BY metric",
                    (asset["asset_id"],),
                ).fetchall()
                alert_map = {r["metric"]: r["cnt"] for r in alert_counts}

                latest = conn.execute(
                    "SELECT metric, value FROM telemetry WHERE asset_id = ? ORDER BY ts DESC LIMIT 20",
                    (asset["asset_id"],),
                ).fetchall()
                metric_vals = {}
                for r in latest:
                    if r["metric"] not in metric_vals:
                        metric_vals[r["metric"]] = r["value"]

                probabilities = {}
                for ft in fault_types:
                    base = 0.05
                    if ft == "overheat":
                        temp = metric_vals.get("temperature", 50)
                        base = min(0.95, max(0.02, (temp - 60) / 40))
                        base += alert_map.get("temperature", 0) * 0.05
                    elif ft == "vibration":
                        vib = metric_vals.get("vibration", 3)
                        base = min(0.95, max(0.02, (vib - 5) / 10))
                        base += alert_map.get("vibration", 0) * 0.05
                    elif ft == "pressure":
                        prs = metric_vals.get("pressure", 50)
                        base = min(0.95, max(0.02, abs(prs - 65) / 50))
                        base += alert_map.get("pressure", 0) * 0.05
                    elif ft == "electrical":
                        cur = metric_vals.get("current", 30)
                        base = min(0.95, max(0.02, (cur - 40) / 30)) if cur else 0.05
                    elif ft == "wear":
                        base = 0.1 + random.uniform(0, 0.2)
                    probabilities[ft] = round(min(0.95, max(0.02, base)), 3)

                matrix.append({
                    "asset_id": asset["asset_id"],
                    "asset_name": asset["asset_name"],
                    "equipment_type": asset["equipment_type"],
                    "probabilities": probabilities,
                })

        return {
            "fault_types": fault_types,
            "fault_type_labels": {
                "overheat": "过热", "vibration": "振动异常",
                "pressure": "压力异常", "electrical": "电气故障", "wear": "磨损退化",
            },
            "matrix": matrix,
        }


forecast_service = ForecastService()
