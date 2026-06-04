from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException

from backend.app.database import get_db
from backend.app.schemas.asset import (
    AssetCreate,
    AssetOut,
    AssetRelationCreate,
    AssetRelationOut,
    AssetUpdate,
    SensorPointCreate,
    SensorPointOut,
)


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _row_to_asset(row) -> AssetOut:
    tags = json.loads(row["tags"]) if row["tags"] else []
    return AssetOut(
        asset_id=row["asset_id"],
        org_id=row["org_id"],
        parent_asset_id=row["parent_asset_id"],
        asset_code=row["asset_code"],
        asset_name=row["asset_name"],
        asset_type=row["asset_type"],
        equipment_type=row["equipment_type"],
        manufacturer=row["manufacturer"],
        model_number=row["model_number"],
        location=row["location"],
        geo_lat=row["geo_lat"],
        geo_lng=row["geo_lng"],
        rated_power_kw=row["rated_power_kw"],
        design_pressure=row["design_pressure"],
        design_temp=row["design_temp"],
        maintenance_cycle_days=row["maintenance_cycle_days"],
        tags=tags,
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class AssetService:

    def create(self, org_id: str, payload: AssetCreate) -> AssetOut:
        now = _now()
        asset_id = _new_id()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO assets (asset_id, org_id, parent_asset_id, asset_code, "
                "asset_name, asset_type, equipment_type, manufacturer, model_number, "
                "serial_number, install_date, location, geo_lat, geo_lng, "
                "rated_power_kw, rated_speed_rpm, design_pressure, design_temp, "
                "maintenance_cycle_days, tags, extra, status, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'active',?,?)",
                (
                    asset_id, org_id, payload.parent_asset_id,
                    payload.asset_code, payload.asset_name, payload.asset_type,
                    payload.equipment_type, payload.manufacturer, payload.model_number,
                    payload.serial_number, payload.install_date, payload.location,
                    payload.geo_lat, payload.geo_lng,
                    payload.rated_power_kw, payload.rated_speed_rpm,
                    payload.design_pressure, payload.design_temp,
                    payload.maintenance_cycle_days,
                    json.dumps(payload.tags), json.dumps(payload.extra),
                    now, now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            return _row_to_asset(row)

    def list_assets(
        self,
        org_id: str,
        asset_type: str | None = None,
        status: str | None = None,
        parent_id: str | None = None,
        search: str | None = None,
    ) -> list[AssetOut]:
        clauses = ["org_id = ?"]
        params: list = [org_id]
        if asset_type:
            clauses.append("asset_type = ?")
            params.append(asset_type)
        if status:
            clauses.append("status = ?")
            params.append(status)
        if parent_id:
            clauses.append("parent_asset_id = ?")
            params.append(parent_id)
        if search:
            clauses.append("(asset_name LIKE ? OR asset_code LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])
        where = " AND ".join(clauses)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM assets WHERE {where} ORDER BY created_at DESC",
                params,
            ).fetchall()
            return [_row_to_asset(r) for r in rows]

    def get(self, asset_id: str) -> AssetOut:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM assets WHERE asset_id = ?", (asset_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Asset not found")
            return _row_to_asset(row)

    def update(self, asset_id: str, payload: AssetUpdate) -> AssetOut:
        now = _now()
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return self.get(asset_id)
        if "tags" in updates and updates["tags"] is not None:
            updates["tags"] = json.dumps(updates["tags"])
        if "extra" in updates and updates["extra"] is not None:
            updates["extra"] = json.dumps(updates["extra"])
        sets = ", ".join(f"{k} = ?" for k in updates)
        vals = list(updates.values())
        vals.extend([now, asset_id])
        with get_db() as conn:
            cur = conn.execute(
                f"UPDATE assets SET {sets}, updated_at = ? WHERE asset_id = ?",
                vals,
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Asset not found")
        return self.get(asset_id)

    def delete(self, asset_id: str) -> None:
        now = _now()
        with get_db() as conn:
            cur = conn.execute(
                "UPDATE assets SET status = 'decommissioned', updated_at = ? WHERE asset_id = ?",
                (now, asset_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Asset not found")

    def create_relation(self, source_id: str, payload: AssetRelationCreate) -> AssetRelationOut:
        rid = _new_id()
        now = _now()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO asset_relations (relation_id, source_asset_id, target_asset_id, "
                "relation_type, description, created_at) VALUES (?,?,?,?,?,?)",
                (rid, source_id, payload.target_asset_id, payload.relation_type,
                 payload.description, now),
            )
            return AssetRelationOut(
                relation_id=rid,
                source_asset_id=source_id,
                target_asset_id=payload.target_asset_id,
                relation_type=payload.relation_type,
                description=payload.description,
            )

    def get_relations(self, asset_id: str) -> list[AssetRelationOut]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM asset_relations WHERE source_asset_id = ? OR target_asset_id = ?",
                (asset_id, asset_id),
            ).fetchall()
            return [
                AssetRelationOut(
                    relation_id=r["relation_id"],
                    source_asset_id=r["source_asset_id"],
                    target_asset_id=r["target_asset_id"],
                    relation_type=r["relation_type"],
                    description=r["description"],
                )
                for r in rows
            ]

    def create_sensor(self, asset_id: str, payload: SensorPointCreate) -> SensorPointOut:
        pid = _new_id()
        now = _now()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO sensor_points (point_id, asset_id, point_code, metric_name, "
                "unit, source_protocol, source_address, sampling_interval_ms, "
                "normal_min, normal_max, critical_min, critical_max, status, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'active',?)",
                (
                    pid, asset_id, payload.point_code, payload.metric_name,
                    payload.unit, payload.source_protocol, payload.source_address,
                    payload.sampling_interval_ms,
                    payload.normal_min, payload.normal_max,
                    payload.critical_min, payload.critical_max,
                    now,
                ),
            )
            return SensorPointOut(
                point_id=pid, asset_id=asset_id,
                point_code=payload.point_code, metric_name=payload.metric_name,
                unit=payload.unit, source_protocol=payload.source_protocol,
                normal_min=payload.normal_min, normal_max=payload.normal_max,
                status="active",
            )

    def get_sensors(self, asset_id: str) -> list[SensorPointOut]:
        with get_db() as conn:
            rows = conn.execute(
                "SELECT * FROM sensor_points WHERE asset_id = ? ORDER BY created_at",
                (asset_id,),
            ).fetchall()
            return [
                SensorPointOut(
                    point_id=r["point_id"], asset_id=r["asset_id"],
                    point_code=r["point_code"], metric_name=r["metric_name"],
                    unit=r["unit"], source_protocol=r["source_protocol"],
                    normal_min=r["normal_min"], normal_max=r["normal_max"],
                    status=r["status"],
                )
                for r in rows
            ]

    def get_count_by_org(self, org_id: str) -> int:
        with get_db() as conn:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM assets WHERE org_id = ? AND status != 'decommissioned'",
                (org_id,),
            ).fetchone()
            return row["cnt"] if row else 0

    def get_lcc_analysis(self, asset_id: str) -> dict:
        """Calculate Life Cycle Cost (LCC) comparing cumulative maintenance vs replacement."""
        import random
        random.seed(hash(asset_id))
        
        asset = self.get(asset_id)
        
        # Initial CAPEX (Replacement Cost)
        replacement_cost = round(random.uniform(50000, 200000), 0)
        
        # Current Age in Years (Simulated 1 to 10 years)
        current_age = round(random.uniform(2, 8), 1)
        
        # Yearly Maintenance Cost (Increases as it ages)
        base_maintenance = replacement_cost * 0.05
        
        years = list(range(1, 13))
        maintenance_costs = []
        cumulative_maintenance = 0
        cumulative_costs = []
        
        for y in years:
            # Non-linear degradation cost model (bathtub curve tail)
            yearly_cost = base_maintenance * (1 + 0.15 * (y ** 1.5))
            cumulative_maintenance += yearly_cost
            
            maintenance_costs.append(round(yearly_cost, 0))
            cumulative_costs.append(round(cumulative_maintenance, 0))
            
        # Find economic life (where yearly maintenance > annualized replacement cost)
        economic_life = 10
        for y in years:
            annualized_replacement = replacement_cost / y
            if maintenance_costs[y-1] > annualized_replacement:
                economic_life = y
                break
                
        # Calculate ROI of replacing now vs later
        replace_now_cost = replacement_cost + base_maintenance
        keep_cost = maintenance_costs[int(current_age)] if int(current_age) < len(maintenance_costs) else maintenance_costs[-1]
        
        recommendation = "建议重置 (Replace)" if current_age >= economic_life else "继续维保 (Maintain)"

        return {
            "asset_id": asset_id,
            "asset_name": asset.asset_name,
            "current_age_years": current_age,
            "economic_life_years": economic_life,
            "replacement_cost_cny": replacement_cost,
            "next_year_maintenance_est": round(keep_cost, 0),
            "recommendation": recommendation,
            "chart_data": {
                "years": years,
                "yearly_maintenance": maintenance_costs,
                "cumulative_maintenance": cumulative_costs,
                "annualized_replacement": [round(replacement_cost / y, 0) for y in years]
            }
        }


asset_service = AssetService()
