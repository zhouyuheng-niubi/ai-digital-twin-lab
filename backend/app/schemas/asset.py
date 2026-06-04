from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AssetCreate(BaseModel):
    asset_code: str
    asset_name: str
    asset_type: str = "equipment"
    equipment_type: Optional[str] = None
    parent_asset_id: Optional[str] = None
    manufacturer: Optional[str] = None
    model_number: Optional[str] = None
    serial_number: Optional[str] = None
    install_date: Optional[str] = None
    location: Optional[str] = None
    geo_lat: Optional[float] = None
    geo_lng: Optional[float] = None
    rated_power_kw: Optional[float] = None
    rated_speed_rpm: Optional[float] = None
    design_pressure: Optional[float] = None
    design_temp: Optional[float] = None
    maintenance_cycle_days: Optional[int] = None
    tags: List[str] = Field(default_factory=list)
    extra: Dict[str, Any] = Field(default_factory=dict)


class AssetUpdate(BaseModel):
    asset_name: Optional[str] = None
    equipment_type: Optional[str] = None
    location: Optional[str] = None
    manufacturer: Optional[str] = None
    model_number: Optional[str] = None
    maintenance_cycle_days: Optional[int] = None
    tags: Optional[List[str]] = None
    extra: Optional[Dict[str, Any]] = None
    status: Optional[str] = None


class AssetOut(BaseModel):
    asset_id: str
    org_id: str
    parent_asset_id: Optional[str]
    asset_code: str
    asset_name: str
    asset_type: str
    equipment_type: Optional[str]
    manufacturer: Optional[str]
    model_number: Optional[str]
    location: Optional[str]
    geo_lat: Optional[float]
    geo_lng: Optional[float]
    rated_power_kw: Optional[float]
    design_pressure: Optional[float]
    design_temp: Optional[float]
    maintenance_cycle_days: Optional[int]
    tags: List[str]
    status: str
    created_at: datetime
    updated_at: datetime


class AssetRelationCreate(BaseModel):
    target_asset_id: str
    relation_type: str
    description: Optional[str] = None


class AssetRelationOut(BaseModel):
    relation_id: str
    source_asset_id: str
    target_asset_id: str
    relation_type: str
    description: Optional[str]


class SensorPointCreate(BaseModel):
    point_code: str
    metric_name: str
    unit: str
    source_protocol: Optional[str] = None
    source_address: Optional[str] = None
    sampling_interval_ms: int = 1000
    normal_min: Optional[float] = None
    normal_max: Optional[float] = None
    critical_min: Optional[float] = None
    critical_max: Optional[float] = None


class SensorPointOut(BaseModel):
    point_id: str
    asset_id: str
    point_code: str
    metric_name: str
    unit: str
    source_protocol: Optional[str]
    normal_min: Optional[float]
    normal_max: Optional[float]
    status: str
