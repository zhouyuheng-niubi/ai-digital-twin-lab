"""Energy & Carbon Management Service."""
from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta

from backend.app.database import get_db

# Typical power consumption factors (kW) and carbon emission factors (kg CO2e / kWh)
EQUIPMENT_ENERGY_FACTORS = {
    "centrifugal_pump": 45.0,
    "motor": 30.0,
    "compressor": 110.0,
    "valve": 1.5,
    "default": 20.0,
}

CARBON_FACTOR_GRID = 0.5810  # kg CO2 / kWh (National Grid Average)


class EnergyService:
    def get_factory_energy_flow(self, org_id: str) -> dict:
        """Simulate Sankey diagram data for energy flow (Source -> Area -> Equipment)."""
        random.seed(datetime.now(UTC).day + hash(org_id))
        total_grid = round(random.uniform(40000, 60000), 1)
        total_solar = round(random.uniform(5000, 15000), 1)
        total_energy = total_grid + total_solar

        # Areas
        area_machining = round(total_energy * 0.45, 1)
        area_assembly = round(total_energy * 0.30, 1)
        area_facility = total_energy - area_machining - area_assembly

        nodes = [
            {"id": "Grid", "name": "市电网 (Grid)", "category": "Source"},
            {"id": "Solar", "name": "光伏微网 (Solar)", "category": "Source"},
            {"id": "Machining", "name": "机加工车间", "category": "Area"},
            {"id": "Assembly", "name": "装配车间", "category": "Area"},
            {"id": "Facility", "name": "厂务动力", "category": "Area"},
            {"id": "Motors", "name": "电机集群", "category": "Equipment"},
            {"id": "Compressors", "name": "空压机组", "category": "Equipment"},
            {"id": "HVAC", "name": "暖通空调", "category": "Equipment"},
            {"id": "Lighting", "name": "照明及其他", "category": "Equipment"},
        ]

        links = [
            {"source": "Grid", "target": "Machining", "value": round(total_grid * 0.5, 1)},
            {"source": "Grid", "target": "Assembly", "value": round(total_grid * 0.3, 1)},
            {"source": "Grid", "target": "Facility", "value": round(total_grid * 0.2, 1)},
            {"source": "Solar", "target": "Machining", "value": round(total_solar * 0.2, 1)},
            {"source": "Solar", "target": "Assembly", "value": round(total_solar * 0.3, 1)},
            {"source": "Solar", "target": "Facility", "value": round(total_solar * 0.5, 1)},
            
            {"source": "Machining", "target": "Motors", "value": round(area_machining * 0.7, 1)},
            {"source": "Machining", "target": "Lighting", "value": round(area_machining * 0.3, 1)},
            {"source": "Assembly", "target": "Motors", "value": round(area_assembly * 0.6, 1)},
            {"source": "Assembly", "target": "Lighting", "value": round(area_assembly * 0.4, 1)},
            {"source": "Facility", "target": "Compressors", "value": round(area_facility * 0.6, 1)},
            {"source": "Facility", "target": "HVAC", "value": round(area_facility * 0.4, 1)},
        ]

        return {
            "total_kwh": round(total_energy, 1),
            "carbon_emission_kg": round(total_grid * CARBON_FACTOR_GRID, 1), # Solar is zero carbon
            "nodes": nodes,
            "links": links
        }

    def get_carbon_footprint_trend(self, org_id: str, days: int = 30) -> list[dict]:
        """Generate historical carbon footprint and energy trend."""
        now = datetime.now(UTC)
        trend = []
        base_kwh = 45000
        
        for d in range(days, -1, -1):
            date = (now - timedelta(days=d)).strftime("%Y-%m-%d")
            random.seed(date)
            # Weekend effect
            dt = now - timedelta(days=d)
            multiplier = 0.6 if dt.weekday() >= 5 else 1.0 + random.uniform(-0.1, 0.15)
            
            kwh_grid = base_kwh * multiplier
            kwh_solar = 8000 * multiplier * random.uniform(0.5, 1.2) # Weather dependent
            
            trend.append({
                "date": date,
                "grid_kwh": round(kwh_grid, 1),
                "solar_kwh": round(kwh_solar, 1),
                "total_kwh": round(kwh_grid + kwh_solar, 1),
                "carbon_emission_kg": round(kwh_grid * CARBON_FACTOR_GRID, 1)
            })
        return trend

    def get_equipment_energy_ranking(self, org_id: str) -> dict:
        """Return Top 5 energy-consuming equipment (Red List) and Top 5 efficient (Green List)."""
        with get_db() as conn:
            assets = conn.execute(
                "SELECT asset_id, asset_name, equipment_type FROM assets WHERE org_id = ?",
                (org_id,)
            ).fetchall()
            
        data = []
        for a in assets:
            base_kw = EQUIPMENT_ENERGY_FACTORS.get(a["equipment_type"], 20.0)
            random.seed(a["asset_id"])
            # Simulating energy efficiency degradation
            degradation = random.uniform(1.0, 1.4) 
            daily_kwh = round(base_kw * 24 * 0.8 * degradation, 1) # 80% load factor
            carbon = round(daily_kwh * CARBON_FACTOR_GRID, 1)
            
            data.append({
                "asset_id": a["asset_id"],
                "asset_name": a["asset_name"],
                "equipment_type": a["equipment_type"],
                "daily_kwh": daily_kwh,
                "carbon_kg": carbon,
                "efficiency_degradation_pct": round((degradation - 1) * 100, 1)
            })
            
        data.sort(key=lambda x: x["daily_kwh"], reverse=True)
        return {
            "high_consumers": data[:5],
            "low_consumers": data[-5:][::-1] if len(data) > 5 else []
        }

energy_service = EnergyService()
