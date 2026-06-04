"""Production Scheduling & Digital Rehearsal Engine."""
from __future__ import annotations

import random
import uuid
from datetime import UTC, datetime, timedelta

from backend.app.database import get_db


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


# Production line definitions
PRODUCTION_LINES = {
    "L1": {"name": "自动化流水线 1-1", "capacity_per_hour": 120, "efficiency": 0.92},
    "L2": {"name": "自动化流水线 1-2", "capacity_per_hour": 100, "efficiency": 0.88},
    "L3": {"name": "自动化流水线 1-3", "capacity_per_hour": 150, "efficiency": 0.95},
    "L4": {"name": "自动化流水线 1-4", "capacity_per_hour": 80, "efficiency": 0.85},
    "L5": {"name": "自动化流水线 2-1", "capacity_per_hour": 110, "efficiency": 0.90},
    "L6": {"name": "自动化流水线 2-2", "capacity_per_hour": 90, "efficiency": 0.87},
}

# Product catalog
PRODUCTS = {
    "A-100": {"name": "精密轴承组件 A-100", "process_time_min": 4.5, "changeover_min": 30},
    "B-200": {"name": "高强度齿轮 B-200", "process_time_min": 6.0, "changeover_min": 45},
    "C-300": {"name": "液压阀体 C-300", "process_time_min": 8.0, "changeover_min": 60},
    "D-400": {"name": "电机转子 D-400", "process_time_min": 5.5, "changeover_min": 20},
}


class ProductionService:

    def schedule(self, org_id: str, orders: list[dict] | None = None) -> dict:
        """Generate an optimized production schedule using priority-based greedy algorithm."""
        if not orders:
            orders = self._generate_demo_orders()

        # Sort by priority (higher first) then by due date
        sorted_orders = sorted(orders, key=lambda o: (-o.get("priority", 5), o.get("due_date", "")))

        now = datetime.now(UTC)
        line_availability = {lid: now for lid in PRODUCTION_LINES}
        schedule = []
        bottleneck_lines = {}

        for order in sorted_orders:
            product = PRODUCTS.get(order.get("product_id", "A-100"), PRODUCTS["A-100"])
            qty = order.get("quantity", 100)

            # Find the best available line (earliest free time)
            best_line = min(line_availability, key=lambda l: line_availability[l])
            line_info = PRODUCTION_LINES[best_line]

            # Calculate production time
            changeover = timedelta(minutes=product["changeover_min"])
            production_hours = qty * product["process_time_min"] / 60 / line_info["efficiency"]
            production_time = timedelta(hours=production_hours)

            start = line_availability[best_line] + changeover
            end = start + production_time
            line_availability[best_line] = end

            # Track line utilization
            bottleneck_lines[best_line] = bottleneck_lines.get(best_line, 0) + production_hours

            schedule.append({
                "order_id": order.get("order_id", _id()),
                "product_name": product["name"],
                "product_id": order.get("product_id", "A-100"),
                "quantity": qty,
                "priority": order.get("priority", 5),
                "line_id": best_line,
                "line_name": line_info["name"],
                "scheduled_start": start.isoformat(),
                "scheduled_end": end.isoformat(),
                "duration_hours": round(production_hours, 1),
                "changeover_min": product["changeover_min"],
                "on_time": end.isoformat() <= order.get("due_date", "2099-12-31T23:59:59"),
            })

        # Generate Gantt chart data
        gantt = []
        for line_id in PRODUCTION_LINES:
            line_tasks = [s for s in schedule if s["line_id"] == line_id]
            gantt.append({
                "line_id": line_id,
                "line_name": PRODUCTION_LINES[line_id]["name"],
                "tasks": [{
                    "order_id": t["order_id"],
                    "product_name": t["product_name"],
                    "start": t["scheduled_start"],
                    "end": t["scheduled_end"],
                    "duration_hours": t["duration_hours"],
                } for t in line_tasks],
                "total_hours": round(sum(t["duration_hours"] for t in line_tasks), 1),
                "utilization_pct": round(
                    sum(t["duration_hours"] for t in line_tasks) / 24 * 100, 1
                ),
            })

        # Bottleneck analysis
        bottleneck = max(bottleneck_lines, key=bottleneck_lines.get) if bottleneck_lines else None
        on_time_count = sum(1 for s in schedule if s.get("on_time"))

        return {
            "schedule": schedule,
            "gantt": gantt,
            "summary": {
                "total_orders": len(schedule),
                "on_time_rate": round(on_time_count / max(len(schedule), 1) * 100, 1),
                "total_production_hours": round(sum(s["duration_hours"] for s in schedule), 1),
                "bottleneck_line": {
                    "line_id": bottleneck,
                    "line_name": PRODUCTION_LINES.get(bottleneck, {}).get("name", ""),
                    "hours": round(bottleneck_lines.get(bottleneck, 0), 1),
                } if bottleneck else None,
                "lines_used": len(set(s["line_id"] for s in schedule)),
            },
        }

    def capacity_forecast(self, org_id: str, days: int = 7) -> dict:
        """Forecast production capacity for the next N days."""
        now = datetime.now(UTC)
        daily = []
        for d in range(days):
            date = (now + timedelta(days=d)).strftime("%Y-%m-%d")
            random.seed(hash(org_id + date))
            daily.append({
                "date": date,
                "max_capacity": sum(l["capacity_per_hour"] * 24 for l in PRODUCTION_LINES.values()),
                "planned_output": round(sum(
                    l["capacity_per_hour"] * 24 * l["efficiency"] * random.uniform(0.6, 1.0)
                    for l in PRODUCTION_LINES.values()
                )),
                "maintenance_slots": random.randint(0, 2),
            })

        return {
            "forecast": daily,
            "lines": [{"id": lid, **info} for lid, info in PRODUCTION_LINES.items()],
        }

    def _generate_demo_orders(self) -> list[dict]:
        """Generate demo production orders."""
        now = datetime.now(UTC)
        orders = []
        products = list(PRODUCTS.keys())
        for i in range(8):
            pid = products[i % len(products)]
            orders.append({
                "order_id": f"PO-{2026}-{1001 + i}",
                "product_id": pid,
                "quantity": random.randint(50, 500),
                "priority": random.choice([3, 5, 7, 9]),
                "due_date": (now + timedelta(hours=random.randint(12, 72))).isoformat(),
            })
        return orders


production_service = ProductionService()
