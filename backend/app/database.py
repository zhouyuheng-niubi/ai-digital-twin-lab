from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from backend.app.config import DATA_DIR

DB_PATH = DATA_DIR / "platform.db"
_lock = Lock()

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS organizations (
    org_id TEXT PRIMARY KEY,
    org_name TEXT NOT NULL,
    org_type TEXT NOT NULL DEFAULT 'factory',
    parent_org_id TEXT,
    contact_name TEXT,
    contact_phone TEXT,
    address TEXT,
    status TEXT DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    display_name TEXT,
    email TEXT,
    phone TEXT,
    status TEXT DEFAULT 'active',
    last_login_at TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS roles (
    role_id TEXT PRIMARY KEY,
    role_name TEXT UNIQUE NOT NULL,
    role_code TEXT UNIQUE NOT NULL,
    description TEXT,
    permissions TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS user_roles (
    user_id TEXT NOT NULL,
    role_id TEXT NOT NULL,
    scope_org_id TEXT,
    granted_at TEXT NOT NULL,
    PRIMARY KEY (user_id, role_id)
);

CREATE TABLE IF NOT EXISTS assets (
    asset_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    parent_asset_id TEXT,
    asset_code TEXT NOT NULL,
    asset_name TEXT NOT NULL,
    asset_type TEXT NOT NULL DEFAULT 'equipment',
    equipment_type TEXT,
    manufacturer TEXT,
    model_number TEXT,
    serial_number TEXT,
    install_date TEXT,
    location TEXT,
    geo_lat REAL,
    geo_lng REAL,
    rated_power_kw REAL,
    rated_speed_rpm REAL,
    design_pressure REAL,
    design_temp REAL,
    maintenance_cycle_days INTEGER,
    tags TEXT DEFAULT '[]',
    extra TEXT DEFAULT '{}',
    status TEXT DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_assets_org_code ON assets(org_id, asset_code);

CREATE TABLE IF NOT EXISTS asset_relations (
    relation_id TEXT PRIMARY KEY,
    source_asset_id TEXT NOT NULL,
    target_asset_id TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    description TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sensor_points (
    point_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL,
    point_code TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    unit TEXT NOT NULL,
    source_protocol TEXT,
    source_address TEXT,
    sampling_interval_ms INTEGER DEFAULT 1000,
    normal_min REAL,
    normal_max REAL,
    critical_min REAL,
    critical_max REAL,
    status TEXT DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS telemetry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    value REAL NOT NULL,
    unit TEXT NOT NULL,
    ts TEXT NOT NULL,
    source TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_telemetry_asset_ts ON telemetry(asset_id, ts DESC);
CREATE INDEX IF NOT EXISTS idx_telemetry_metric ON telemetry(asset_id, metric, ts DESC);

CREATE TABLE IF NOT EXISTS alert_rules (
    rule_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    rule_name TEXT NOT NULL,
    rule_type TEXT NOT NULL DEFAULT 'threshold',
    target_asset_id TEXT,
    target_metric TEXT,
    condition TEXT NOT NULL DEFAULT '{}',
    severity TEXT NOT NULL DEFAULT 'medium',
    cooldown_sec INTEGER DEFAULT 300,
    enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    rule_id TEXT,
    asset_id TEXT NOT NULL,
    metric TEXT NOT NULL,
    current_value REAL,
    threshold_value REAL,
    severity TEXT NOT NULL,
    status TEXT DEFAULT 'open',
    message TEXT,
    ack_by TEXT,
    ack_at TEXT,
    resolved_at TEXT,
    workorder_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerts_asset ON alerts(asset_id, created_at DESC);

CREATE TABLE IF NOT EXISTS workorders (
    workorder_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    alert_id TEXT,
    workorder_code TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT,
    severity TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'created',
    assigned_to TEXT,
    approved_by TEXT,
    approved_at TEXT,
    started_at TEXT,
    completed_at TEXT,
    spare_parts TEXT DEFAULT '[]',
    attachments TEXT DEFAULT '[]',
    feedback TEXT,
    effectiveness TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workorder_logs (
    log_id TEXT PRIMARY KEY,
    workorder_id TEXT NOT NULL,
    action TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT,
    operator_id TEXT,
    remark TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_documents (
    doc_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    doc_type TEXT NOT NULL DEFAULT 'manual',
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    equipment_type TEXT,
    asset_id TEXT,
    tags TEXT DEFAULT '[]',
    source TEXT,
    version INTEGER DEFAULT 1,
    status TEXT DEFAULT 'active',
    created_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    log_id TEXT PRIMARY KEY,
    org_id TEXT,
    user_id TEXT,
    username TEXT,
    action TEXT NOT NULL,
    resource_type TEXT,
    resource_id TEXT,
    request_method TEXT,
    request_path TEXT,
    response_code INTEGER,
    ip_address TEXT,
    duration_ms INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit_logs(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS system_configs (
    config_key TEXT PRIMARY KEY,
    config_value TEXT NOT NULL DEFAULT '{}',
    description TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS simulation_records (
    sim_id TEXT PRIMARY KEY,
    asset_id TEXT NOT NULL,
    scenario TEXT NOT NULL,
    parameters TEXT NOT NULL DEFAULT '{}',
    results TEXT NOT NULL DEFAULT '{}',
    created_by TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_sessions (
    session_id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    asset_id TEXT,
    title TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copilot_messages (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    metadata TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS control_commands (
    cmd_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    asset_name TEXT,
    command_type TEXT NOT NULL,
    command_label TEXT,
    target_value REAL,
    unit TEXT,
    risk_level TEXT NOT NULL DEFAULT 'medium',
    status TEXT NOT NULL DEFAULT 'draft',
    reason TEXT,
    approved_by TEXT,
    approved_at TEXT,
    executed_at TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ctrl_cmd_org ON control_commands(org_id, created_at DESC);

CREATE TABLE IF NOT EXISTS control_command_logs (
    log_id TEXT PRIMARY KEY,
    cmd_id TEXT NOT NULL,
    action TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT,
    operator_id TEXT,
    remark TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS production_orders (
    order_id TEXT PRIMARY KEY,
    org_id TEXT NOT NULL,
    product_name TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    priority INTEGER NOT NULL DEFAULT 5,
    due_date TEXT,
    line_id TEXT,
    status TEXT NOT NULL DEFAULT 'pending',
    scheduled_start TEXT,
    scheduled_end TEXT,
    actual_start TEXT,
    actual_end TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""



def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db():
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with _lock, get_db() as conn:
        conn.executescript(SCHEMA_SQL)


init_db()
