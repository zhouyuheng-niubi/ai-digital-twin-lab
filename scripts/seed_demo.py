#!/usr/bin/env python3
"""Demo scenario seeder — populates the platform with realistic industrial data."""
from __future__ import annotations

import json
import math
import random
import uuid
from datetime import UTC, datetime, timedelta

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from backend.app.database import get_db, init_db

_NOW = datetime.now(UTC)


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _ts(dt: datetime) -> str:
    return dt.isoformat()


EQUIPMENT = [
    {"code": "EQ-PUMP-001", "name": "1号循环泵",   "type": "pump",       "loc": "A车间-北侧-B12", "power": 15,  "pressure": 80,  "temp": 100, "cycle": 180, "lat": 31.230, "lng": 121.470},
    {"code": "EQ-PUMP-002", "name": "2号循环泵",   "type": "pump",       "loc": "A车间-北侧-B14", "power": 15,  "pressure": 80,  "temp": 100, "cycle": 180, "lat": 31.230, "lng": 121.471},
    {"code": "EQ-MOTR-001", "name": "1号驱动电机", "type": "motor",      "loc": "A车间-东侧-C03", "power": 30,  "pressure": None,"temp": 120, "cycle": 365, "lat": 31.231, "lng": 121.470},
    {"code": "EQ-MOTR-002", "name": "2号驱动电机", "type": "motor",      "loc": "B车间-西侧-D05", "power": 22,  "pressure": None,"temp": 120, "cycle": 365, "lat": 31.231, "lng": 121.471},
    {"code": "EQ-HEXR-001", "name": "1号换热器",   "type": "exchanger",  "loc": "A车间-中部-E01", "power": 5,   "pressure": 60,  "temp": 150, "cycle": 270, "lat": 31.230, "lng": 121.472},
    {"code": "EQ-HEXR-002", "name": "2号换热器",   "type": "exchanger",  "loc": "B车间-中部-E03", "power": 5,   "pressure": 60,  "temp": 150, "cycle": 270, "lat": 31.231, "lng": 121.472},
    {"code": "EQ-VALV-001", "name": "主进料阀",    "type": "valve",      "loc": "A车间-入口-A01", "power": 0.5, "pressure": 100, "temp": 80,  "cycle": 730, "lat": 31.229, "lng": 121.470},
    {"code": "EQ-COMP-001", "name": "空压机",      "type": "compressor", "loc": "公用车间-F02",   "power": 55,  "pressure": 120, "temp": 110, "cycle": 180, "lat": 31.229, "lng": 121.471},
]

SENSORS_TEMPLATE = {
    "pump":       [("temperature","°C",40,80), ("vibration","mm/s",0,12), ("pressure","bar",35,90), ("power","kW",0,15), ("flow","m³/h",50,200)],
    "motor":      [("temperature","°C",40,80), ("vibration","mm/s",0,10), ("current","A",10,60), ("power","kW",0,30), ("speed","rpm",1400,3000)],
    "exchanger":  [("temperature","°C",30,120), ("pressure","bar",20,60), ("flow","m³/h",20,100), ("delta_t","°C",5,30)],
    "valve":      [("pressure","bar",30,100), ("position","%",0,100), ("temperature","°C",20,60)],
    "compressor": [("temperature","°C",40,90), ("vibration","mm/s",0,12), ("pressure","bar",60,120), ("power","kW",0,55), ("flow","m³/h",100,500)],
}

# Two devices will have degradation trends for demo
DEGRADING_INDICES = [0, 7]  # pump-001 and compressor

KNOWLEDGE_DOCS = [
    ("pump-overheat", "fault_case", "循环泵高温故障处理", "pump",
     "故障现象：循环泵运行温度持续高于80°C。原因分析：1)润滑油变质或不足；2)轴承磨损导致摩擦加剧；3)冷却回路堵塞或流量不足。处置方案：立即降载运行，检查润滑系统，必要时停机更换轴承。预防措施：每月检查润滑油位和品质，每季度清洗冷却回路。"),
    ("vibration-analysis", "manual", "设备振动分析指南", "pump",
     "振动值超过12mm/s通常与以下原因相关：1)轴系对中偏移；2)联轴器松动或磨损；3)轴承损坏（内圈/外圈/滚动体）；4)不平衡质量。诊断步骤：先做激光对中测量，再做结构紧固检查，最后做轴承振动频谱分析。"),
    ("pressure-drop", "sop", "压力异常处理SOP", "pump",
     "当压力低于35bar时执行以下步骤：1)检查进口阀门开度是否正常；2)检查管路是否有泄漏点；3)检查过滤器是否堵塞；4)核对泵入口液位是否满足NPSH要求；5)检查密封是否完好。"),
    ("motor-maintenance", "manual", "电机维护保养手册", "motor",
     "电机定期维护要点：1)每月检查绝缘电阻（应>5MΩ）；2)每季度检查轴承温度和振动；3)每半年检查接线端子紧固；4)每年进行一次综合检测。电机温度超过120°C时应立即报警并准备切换备用。"),
    ("exchanger-fouling", "fault_case", "换热器结垢故障案例", "exchanger",
     "故障现象：换热效率下降，出口温差缩小。原因：管束结垢导致传热系数降低。处置：安排化学清洗或机械清洗。判断标准：当ΔT低于设计值50%时需安排清洗。"),
    ("preventive-strategy", "expert_note", "预防性维护策略经验", None,
     "健康分低于60的设备应在24小时内生成检修工单。健康分在60-70之间的设备建议增加巡检频率至每日一次。关键设备（A类标签）的维护窗口应避开生产高峰期。备件库存应保持关键轴承和密封件至少2套安全库存。"),
    ("energy-optimization", "expert_note", "能耗优化经验总结", None,
     "通过变频调速可降低泵类设备30%能耗。避免设备在低效率区间运行（负载率低于40%或高于95%）。利用谷电时段安排高能耗作业。定期校准流量计和压力表确保控制精度。"),
    ("compressor-guide", "manual", "空压机运维指南", "compressor",
     "空压机关键监控指标：排气温度不超过90°C，振动值不超过12mm/s，排气压力维持在设定值±5%。常见故障：1)排气温度过高——检查冷却油路和油滤；2)压力不足——检查进气阀和密封；3)异常振动——检查联轴器对中和地脚螺栓。"),
]

ALERT_RULES_EXTRA = [
    ("功率过载报警",   "threshold", "power",       {"op": ">", "value": 50},  "high"),
    ("流量异常报警",   "threshold", "flow",        {"op": "<", "value": 30},  "medium"),
    ("电流过高报警",   "threshold", "current",     {"op": ">", "value": 55},  "high"),
    ("温差异常报警",   "threshold", "delta_t",     {"op": "<", "value": 8},   "medium"),
]


def seed():
    init_db()
    with get_db() as conn:
        admin = conn.execute("SELECT user_id, org_id FROM users WHERE username = 'admin'").fetchone()
        if not admin:
            print("ERROR: Run the server first to create default admin user")
            return
        admin_id = admin["user_id"]
        org_id = admin["org_id"]

        existing = conn.execute("SELECT COUNT(*) as c FROM assets WHERE org_id = ?", (org_id,)).fetchone()["c"]
        if existing > 0:
            print("Demo data already exists. Clearing and re-seeding...")
            for tbl in [
                "copilot_messages",
                "copilot_sessions",
                "workorder_logs",
                "workorders",
                "alerts",
                "telemetry",
                "sensor_points",
                "asset_relations",
                "knowledge_chunks",
                "knowledge_documents",
                "alert_rules",
                "simulation_records",
                "audit_logs",
            ]:
                conn.execute(f"DELETE FROM {tbl}")
            conn.execute("DELETE FROM assets WHERE org_id = ?", (org_id,))

        # ── Workshops ──
        workshops = []
        for wname in ["A车间", "B车间", "公用车间"]:
            wid = _id()
            conn.execute(
                "INSERT INTO assets (asset_id,org_id,asset_code,asset_name,asset_type,location,status,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                (wid, org_id, f"WS-{wname}", wname, "workshop", wname, "active", _ts(_NOW), _ts(_NOW)),
            )
            workshops.append(wid)

        # ── Equipment ──
        asset_ids = []
        for i, eq in enumerate(EQUIPMENT):
            aid = _id()
            asset_ids.append(aid)
            parent = workshops[0] if "A车间" in eq["loc"] else workshops[1] if "B车间" in eq["loc"] else workshops[2]
            conn.execute(
                "INSERT INTO assets (asset_id,org_id,parent_asset_id,asset_code,asset_name,asset_type,equipment_type,"
                "location,geo_lat,geo_lng,rated_power_kw,design_pressure,design_temp,maintenance_cycle_days,"
                "tags,status,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (aid, org_id, parent, eq["code"], eq["name"], "equipment", eq["type"],
                 eq["loc"], eq["lat"], eq["lng"], eq["power"], eq["pressure"], eq["temp"], eq["cycle"],
                 json.dumps(["关键设备"] if i in DEGRADING_INDICES else ["普通设备"]),
                 "active", _ts(_NOW - timedelta(days=365)), _ts(_NOW)),
            )

        # ── Relations (process topology) ──
        relations = [(0,4,"downstream"),(4,2,"downstream"),(1,5,"downstream"),(5,3,"downstream"),(6,0,"upstream"),(6,1,"upstream"),(7,0,"upstream"),(7,1,"upstream")]
        for src_i, tgt_i, rtype in relations:
            conn.execute(
                "INSERT INTO asset_relations (relation_id,source_asset_id,target_asset_id,relation_type,created_at) VALUES (?,?,?,?,?)",
                (_id(), asset_ids[src_i], asset_ids[tgt_i], rtype, _ts(_NOW)),
            )

        # ── Sensor Points ──
        for i, eq in enumerate(EQUIPMENT):
            sensors = SENSORS_TEMPLATE.get(eq["type"], [])
            for metric, unit, nmin, nmax in sensors:
                conn.execute(
                    "INSERT INTO sensor_points (point_id,asset_id,point_code,metric_name,unit,normal_min,normal_max,status,created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (_id(), asset_ids[i], f"{eq['code']}-{metric}", metric, unit, nmin, nmax, "active", _ts(_NOW)),
                )

        # ── 7 days of telemetry data ──
        print("Generating 7 days of telemetry data...")
        telemetry_rows = []
        for i, eq in enumerate(EQUIPMENT):
            sensors = SENSORS_TEMPLATE.get(eq["type"], [])
            is_degrading = i in DEGRADING_INDICES
            for day_offset in range(7, -1, -1):
                for hour in range(0, 24, 2):  # Every 2 hours
                    ts = _NOW - timedelta(days=day_offset, hours=hour)
                    degradation_factor = 1.0
                    if is_degrading:
                        degradation_factor = 1.0 + (7 - day_offset) * 0.04  # Gradual degradation

                    for metric, unit, nmin, nmax in sensors:
                        mid = (nmin + nmax) / 2
                        spread = (nmax - nmin) / 4
                        base = mid + random.gauss(0, spread * 0.3)
                        # Apply degradation: temperature/vibration go up
                        if is_degrading and metric in ("temperature", "vibration"):
                            base *= degradation_factor
                        # Add time-of-day pattern
                        base += math.sin(hour / 24 * 2 * math.pi) * spread * 0.15
                        value = round(max(nmin * 0.5, min(nmax * 1.5, base)), 2)
                        telemetry_rows.append((asset_ids[i], metric, value, unit, _ts(ts), "sim"))

        print("Generating recent high-resolution telemetry (last 60 min, 5-min step)...")
        for minutes_ago in range(0, 60, 5):
            ts = _NOW - timedelta(minutes=minutes_ago)
            for i, eq in enumerate(EQUIPMENT):
                sensors = SENSORS_TEMPLATE.get(eq["type"], [])
                is_degrading = i in DEGRADING_INDICES
                for metric, unit, nmin, nmax in sensors:
                    mid = (nmin + nmax) / 2
                    spread = (nmax - nmin) / 4
                    base = mid + random.gauss(0, spread * 0.25)
                    if is_degrading and metric in ("temperature", "vibration"):
                        base *= 1.12 + (60 - minutes_ago) / 500.0
                    base += math.sin(minutes_ago / 60 * math.pi) * spread * 0.08
                    value = round(max(nmin * 0.5, min(nmax * 1.55, base)), 2)
                    telemetry_rows.append((asset_ids[i], metric, value, unit, _ts(ts), "sim"))

        conn.executemany(
            "INSERT INTO telemetry (asset_id,metric,value,unit,ts,source) VALUES (?,?,?,?,?,?)",
            telemetry_rows,
        )
        telemetry_count = len(telemetry_rows)
        print(f"  Inserted {telemetry_count} telemetry points")

        # ── Alert Rules ──
        for name, rtype, metric, cond, sev in ALERT_RULES_EXTRA:
            conn.execute(
                "INSERT INTO alert_rules (rule_id,org_id,rule_name,rule_type,target_metric,condition,severity,enabled,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (_id(), org_id, name, rtype, metric, json.dumps(cond), sev, 1, _ts(_NOW), _ts(_NOW)),
            )

        # ── Historical Alerts (mix: resolved / open / acknowledged) ──
        alert_ids: list[str] = []
        alert_data = [
            (0, "temperature", 83.5, 80, "high", 5),
            (0, "vibration", 13.2, 12, "high", 4),
            (0, "temperature", 81.1, 80, "high", 3),
            (7, "temperature", 87.2, 80, "high", 2),
            (7, "vibration", 14.5, 12, "high", 2),
            (7, "pressure", 118.5, 120, "medium", 1),
            (1, "temperature", 82.0, 80, "high", 6),
            (2, "vibration", 11.5, 12, "medium", 5),
            (3, "temperature", 79.8, 80, "low", 4),
            (4, "pressure", 55.2, 60, "medium", 3),
            (5, "delta_t", 7.5, 8, "medium", 2),
            (0, "temperature", 85.1, 80, "high", 1),
            (7, "temperature", 89.3, 80, "high", 1),
            (7, "vibration", 15.1, 12, "high", 0),
            (0, "vibration", 12.8, 12, "high", 0),
        ]
        resolved_pairs: list[tuple[str, str, int]] = []  # (alert_id, message, days_ago)
        for eq_i, metric, val, thresh, sev, days_ago in alert_data:
            alid = _id()
            alert_ids.append(alid)
            status = "resolved" if days_ago > 1 else "open"
            msg = f"{metric} 当前值 {val}，阈值 {thresh}"
            t_create = _NOW - timedelta(days=days_ago)
            conn.execute(
                "INSERT INTO alerts (alert_id,org_id,asset_id,metric,current_value,threshold_value,severity,status,message,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (alid, org_id, asset_ids[eq_i], metric, val, thresh, sev, status, msg, _ts(t_create), _ts(t_create)),
            )
            if status == "resolved":
                resolved_pairs.append((alid, msg, days_ago))

        # One acknowledged alert (awaiting maintenance window)
        al_ack = _id()
        alert_ids.append(al_ack)
        t_ack = _NOW - timedelta(hours=18)
        conn.execute(
            "INSERT INTO alerts (alert_id,org_id,asset_id,metric,current_value,threshold_value,severity,status,message,ack_by,ack_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (al_ack, org_id, asset_ids[6], "pressure", 92.0, 100, "medium", "acknowledged",
             "主进料阀压力波动偏大，已确认待检修窗口处理", admin_id, _ts(_NOW - timedelta(hours=2)),
             _ts(t_ack), _ts(t_ack)),
        )

        # ── Work Orders: completed (with feedback) ──
        wo_data = [
            (0, "循环泵轴承更换", "温度持续偏高，振动增大，判断轴承磨损", "high", "completed",
             "更换了SKF6210轴承，清洗润滑系统，温度恢复正常60°C，振动降至5mm/s", "effective", 6),
            (7, "空压机冷却系统清洗", "排气温度逐步升高至87°C", "high", "completed",
             "清洗冷却油路和油滤，更换润滑油，温度降至72°C", "effective", 4),
            (4, "换热器化学清洗", "出口温差缩小至设计值60%", "medium", "completed",
             "执行酸洗+碱洗，传热系数恢复至设计值95%", "effective", 3),
            (1, "2号泵例行保养", "达到180天保养Maintainer期", "low", "completed",
             "更换润滑油，检查密封，紧固地脚螺栓，各项指标正常", "effective", 2),
            (2, "电机绝缘检测", "年度检测计划", "low", "completed",
             "绝缘电阻12MΩ，接线端子紧固良好，运行正常", "effective", 1),
        ]
        completed_woids: list[str] = []
        for eq_i, title, desc, sev, status, feedback, eff, days_ago in wo_data:
            woid = _id()
            completed_woids.append(woid)
            code = f"WO-{(_NOW - timedelta(days=days_ago)).strftime('%Y%m%d')}-{woid[:4]}"
            t0 = _NOW - timedelta(days=days_ago)
            t1 = _NOW - timedelta(days=days_ago - 0.5)
            conn.execute(
                "INSERT INTO workorders (workorder_id,org_id,asset_id,workorder_code,title,description,severity,status,"
                "feedback,effectiveness,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (woid, org_id, asset_ids[eq_i], code, title, desc, sev, status,
                 feedback, eff, admin_id, _ts(t0), _ts(t1)),
            )
            for action, d, to_st in [
                ("create", days_ago, "created"),
                ("complete", days_ago - 0.5, "completed"),
            ]:
                conn.execute(
                    "INSERT INTO workorder_logs (log_id,workorder_id,action,from_status,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (_id(), woid, action, "created" if action == "create" else "in_progress", to_st, admin_id,
                     "seed", _ts(_NOW - timedelta(days=d))),
                )

        # Link first 3 resolved alerts ↔ first 3 completed workorders (闭环：告警处置归档)
        for i in range(min(3, len(resolved_pairs), len(completed_woids))):
            alid, _, _ = resolved_pairs[i]
            wid = completed_woids[i]
            conn.execute("UPDATE alerts SET workorder_id = ? WHERE alert_id = ?", (wid, alid))
            conn.execute("UPDATE workorders SET alert_id = ? WHERE workorder_id = ?", (alid, wid))

        # ── Active pipeline workorders + open alerts (处置中闭环) ──
        al_live1 = _id()
        t_alert1 = _NOW - timedelta(hours=8)
        conn.execute(
            "INSERT INTO alerts (alert_id,org_id,asset_id,metric,current_value,threshold_value,severity,status,message,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (al_live1, org_id, asset_ids[0], "temperature", 84.2, 80, "high", "open",
             "1号循环泵温度持续超阈，已生成检修工单", _ts(t_alert1), _ts(t_alert1)),
        )
        w_live1 = _id()
        code_live1 = f"WO-{_NOW.strftime('%Y%m%d')}-{w_live1[:4]}"
        t_wo1 = _NOW - timedelta(hours=7)
        conn.execute(
            "INSERT INTO workorders (workorder_id,org_id,asset_id,alert_id,workorder_code,title,description,severity,status,"
            "assigned_to,approved_by,approved_at,started_at,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (w_live1, org_id, asset_ids[0], al_live1, code_live1, "1号泵温升处置", "现场已拆检联轴器与轴承端盖，等待备件到货后更换",
             "high", "in_progress", admin_id, admin_id, _ts(_NOW - timedelta(hours=6)), _ts(_NOW - timedelta(hours=5)),
             admin_id, _ts(t_wo1), _ts(_NOW - timedelta(minutes=30))),
        )
        conn.execute("UPDATE alerts SET workorder_id = ? WHERE alert_id = ?", (w_live1, al_live1))
        for action, from_st, to_st, hrs_ago, remark in [
            ("create", None, "created", 7, "工单创建"),
            ("submit", "created", "pending_approval", 7, "提交审批"),
            ("approve", "pending_approval", "assigned", 6, "审批通过"),
            ("start", "assigned", "in_progress", 5, "开始检修"),
        ]:
            conn.execute(
                "INSERT INTO workorder_logs (log_id,workorder_id,action,from_status,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (_id(), w_live1, action, from_st, to_st, admin_id, remark, _ts(_NOW - timedelta(hours=hrs_ago))),
            )

        al_live2 = _id()
        conn.execute(
            "INSERT INTO alerts (alert_id,org_id,asset_id,metric,current_value,threshold_value,severity,status,message,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (al_live2, org_id, asset_ids[7], "vibration", 13.8, 12, "high", "open",
             "空压机振动上升，工单待审批", _ts(_NOW - timedelta(hours=3)), _ts(_NOW - timedelta(hours=3))),
        )
        w_live2 = _id()
        code_live2 = f"WO-{_NOW.strftime('%Y%m%d')}-{w_live2[:4]}"
        conn.execute(
            "INSERT INTO workorders (workorder_id,org_id,asset_id,alert_id,workorder_code,title,description,severity,status,"
            "created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (w_live2, org_id, asset_ids[7], al_live2, code_live2, "空压机振动复核", "安排动平衡与地脚螺栓复紧", "high", "pending_approval",
             admin_id, _ts(_NOW - timedelta(hours=2, minutes=50)), _ts(_NOW - timedelta(hours=2))),
        )
        conn.execute("UPDATE alerts SET workorder_id = ? WHERE alert_id = ?", (w_live2, al_live2))
        for action, from_st, to_st, hrs_ago, remark in [
            ("create", None, "created", 2.8, "工单创建"),
            ("submit", "created", "pending_approval", 2.7, "提交车间主任审批"),
        ]:
            conn.execute(
                "INSERT INTO workorder_logs (log_id,workorder_id,action,from_status,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (_id(), w_live2, action, from_st, to_st, admin_id, remark, _ts(_NOW - timedelta(hours=hrs_ago))),
            )

        w_pipe3 = _id()
        code3 = f"WO-{_NOW.strftime('%Y%m%d')}-{w_pipe3[:4]}"
        conn.execute(
            "INSERT INTO workorders (workorder_id,org_id,asset_id,workorder_code,title,description,severity,status,"
            "assigned_to,approved_by,approved_at,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (w_pipe3, org_id, asset_ids[5], code3, "2号换热器流量标定", "仪表科下Maintainer标定电磁流量计，先记录基线数据",
             "medium", "assigned", admin_id, admin_id, _ts(_NOW - timedelta(hours=12)),
             admin_id, _ts(_NOW - timedelta(hours=14)), _ts(_NOW - timedelta(hours=13))),
        )
        for action, from_st, to_st, hrs_ago, remark in [
            ("create", None, "created", 14, "工单创建"),
            ("submit", "created", "pending_approval", 13.5, "提交"),
            ("approve", "pending_approval", "assigned", 12, "批准并指派"),
        ]:
            conn.execute(
                "INSERT INTO workorder_logs (log_id,workorder_id,action,from_status,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (_id(), w_pipe3, action, from_st, to_st, admin_id, remark, _ts(_NOW - timedelta(hours=hrs_ago))),
            )

        w_pipe4 = _id()
        code4 = f"WO-{_NOW.strftime('%Y%m%d')}-{w_pipe4[:4]}"
        conn.execute(
            "INSERT INTO workorders (workorder_id,org_id,asset_id,workorder_code,title,description,severity,status,"
            "created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (w_pipe4, org_id, asset_ids[3], code4, "2号驱动电机润滑", "按Maintainer期补充润滑脂，记录加注量", "low", "created",
             admin_id, _ts(_NOW - timedelta(hours=4)), _ts(_NOW - timedelta(hours=4))),
        )
        conn.execute(
            "INSERT INTO workorder_logs (log_id,workorder_id,action,from_status,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (_id(), w_pipe4, "create", None, "created", admin_id, "工单创建", _ts(_NOW - timedelta(hours=4))),
        )

        w_pipe5 = _id()
        code5 = f"WO-{_NOW.strftime('%Y%m%d')}-{w_pipe5[:4]}"
        conn.execute(
            "INSERT INTO workorders (workorder_id,org_id,asset_id,workorder_code,title,description,severity,status,"
            "created_by,created_at,updated_at,started_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (w_pipe5, org_id, asset_ids[2], code5, "1号电机绕组温升复测", "夜班完成复测，等待白班验收归档", "medium", "pending_acceptance",
             admin_id, _ts(_NOW - timedelta(hours=20)), _ts(_NOW - timedelta(hours=1)), _ts(_NOW - timedelta(hours=8))),
        )
        for action, from_st, to_st, hrs_ago, remark in [
            ("create", None, "created", 20, "创建"),
            ("submit", "created", "pending_approval", 19.5, "提交"),
            ("approve", "pending_approval", "assigned", 19, "批准"),
            ("start", "assigned", "in_progress", 8, "现场复测"),
            ("complete", "in_progress", "pending_acceptance", 1, "工作完成，待验收"),
        ]:
            conn.execute(
                "INSERT INTO workorder_logs (log_id,workorder_id,action,from_status,to_status,operator_id,remark,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (_id(), w_pipe5, action, from_st, to_st, admin_id, remark, _ts(_NOW - timedelta(hours=hrs_ago))),
            )

        # ── What-if simulation history (非巡检 Agent，供仿真/大屏链路展示) ──
        sim_high = {
            "outcomes": [
                {"metric": "temperature", "current": 72.0, "predicted": 86.4, "risk": "medium"},
                {"metric": "vibration", "current": 8.2, "predicted": 10.66, "risk": "low"},
                {"metric": "power", "current": 12.0, "predicted": 13.8, "risk": "low"},
            ],
            "risk_summary": "中等风险：高负荷场景下温升明显，建议缩短巡检间隔并准备备件",
        }
        conn.execute(
            "INSERT INTO simulation_records (sim_id,asset_id,scenario,parameters,results,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
            (_id(), asset_ids[0], "high_load", json.dumps({"duration_h": 4, "load_pct": 95}),
             json.dumps(sim_high), admin_id, _ts(_NOW - timedelta(hours=8))),
        )
        sim_deg = {
            "outcomes": [
                {"metric": "temperature", "current": 78.0, "predicted": 85.8, "risk": "medium"},
                {"metric": "efficiency", "current": 88.0, "predicted": 74.8, "risk": "high"},
            ],
            "risk_summary": "高风险：效率下滑与温升耦合，建议尽快安排停机检查轴承与密封",
        }
        conn.execute(
            "INSERT INTO simulation_records (sim_id,asset_id,scenario,parameters,results,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
            (_id(), asset_ids[7], "degradation", json.dumps({"months": 6}),
             json.dumps(sim_deg), admin_id, _ts(_NOW - timedelta(hours=30))),
        )

        # ── Copilot 示例会话 ──
        sess_id = _id()
        conn.execute(
            "INSERT INTO copilot_sessions (session_id,user_id,asset_id,title,created_at,updated_at) VALUES (?,?,?,?,?,?)",
            (sess_id, admin_id, asset_ids[0], "1号循环泵 · 工况解读", _ts(_NOW - timedelta(days=1)), _ts(_NOW - timedelta(hours=5))),
        )
        copilot_turns = [
            ("user", "最近这台泵振动和温度同时往上走，最可能哪几类原因？"),
            ("assistant",
             "结合孪生指标与知识库案例，优先排查：1）轴承润滑不足或变质；2）联轴器对中偏移；3）冷却回路流量偏低。"
             "建议对照《设备振动分析指南》先做频谱与对中复测。"),
            ("user", "如果今晚不能停机，可以先做哪些临时措施？"),
            ("assistant", "可临时降载至额定功率的约70%，加强冷却水流量监控，每小时记录振动与温度；若振动>14mm/s 或温度>88°C 应申请紧急停机。"),
        ]
        for i, (role, content) in enumerate(copilot_turns):
            conn.execute(
                "INSERT INTO copilot_messages (message_id,session_id,role,content,metadata,created_at) VALUES (?,?,?,?,?,?)",
                (_id(), sess_id, role, content, "{}", _ts(_NOW - timedelta(hours=6 - i))),
            )

        # ── 审计日志抽样 ──
        audit_rows = [
            ("login", None, "/api/auth/login", "POST", 200, 45),
            ("query", "asset", "/api/assets", "GET", 200, 28),
            ("query", "alert", "/api/alerts", "GET", 200, 33),
            ("query", "workorder", "/api/workorders", "GET", 200, 31),
            ("twin_sync", "asset", "/api/twins/", "POST", 200, 120),
        ]
        for i, (action, rtype, path, method, code, ms) in enumerate(audit_rows):
            conn.execute(
                "INSERT INTO audit_logs (log_id,org_id,user_id,username,action,resource_type,resource_id,request_method,request_path,response_code,ip_address,duration_ms,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (_id(), org_id, admin_id, "admin", action, rtype, None, method, path, code, "10.0.0.1", ms,
                 _ts(_NOW - timedelta(minutes=30 - i * 5))),
            )

        # ── Knowledge Documents ──
        for tag, dtype, title, etype, content in KNOWLEDGE_DOCS:
            docid = _id()
            conn.execute(
                "INSERT INTO knowledge_documents (doc_id,org_id,doc_type,title,content,equipment_type,tags,source,status,created_by,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (docid, org_id, dtype, title, content, etype, json.dumps([tag]), "seed", "active", admin_id, _ts(_NOW), _ts(_NOW)),
            )
            # Chunks
            for ci, para in enumerate(content.split("。")):
                para = para.strip()
                if len(para) < 10:
                    continue
                conn.execute(
                    "INSERT INTO knowledge_chunks (chunk_id,doc_id,chunk_index,content,token_count,created_at) VALUES (?,?,?,?,?,?)",
                    (_id(), docid, ci, para + "。", len(para), _ts(_NOW)),
                )

        # ── Closed-loop DB checks (告警↔工单、遥测、仿真、Copilot) ──
        bi = conn.execute(
            "SELECT COUNT(*) AS c FROM alerts a "
            "INNER JOIN workorders w ON a.workorder_id = w.workorder_id AND w.alert_id = a.alert_id"
        ).fetchone()["c"]
        if bi < 4:
            raise RuntimeError(f"闭环校验失败: 告警与工单双向关联不足 (count={bi}, expect>=4)")
        open_linked = conn.execute(
            "SELECT COUNT(*) AS c FROM alerts WHERE status = 'open' AND workorder_id IS NOT NULL"
        ).fetchone()["c"]
        if open_linked < 2:
            raise RuntimeError("闭环校验失败: 开放告警应至少 2 条绑定处置工单")
        if conn.execute("SELECT COUNT(*) AS c FROM telemetry").fetchone()["c"] < 500:
            raise RuntimeError("闭环校验失败: 遥测数据量异常")
        if conn.execute("SELECT COUNT(*) AS c FROM simulation_records").fetchone()["c"] < 2:
            raise RuntimeError("闭环校验失败: 缺少仿真记录")
        if conn.execute("SELECT COUNT(*) AS c FROM copilot_messages").fetchone()["c"] < 4:
            raise RuntimeError("闭环校验失败: Copilot 示例消息不足")

        n_alerts = len(alert_data) + 1 + 2  # 历史 + 已确认 + 两条处置中关联告警
        n_workorders = len(wo_data) + 5  # 已完成 + 流水线示例
        print("Demo data seeded successfully!")
        print(f"  Org: {org_id}")
        print(f"  Assets: {len(EQUIPMENT)} equipment + 3 workshops")
        print(f"  Telemetry: {telemetry_count} points (7d coarse + last 60min dense)")
        print(f"  Alerts: {n_alerts} (resolved/open/acknowledged; 含告警↔工单互链)")
        print(f"  Work orders: {n_workorders} (completed + pending_approval/assigned/in_progress/pending_acceptance/created)")
        print(f"  Simulation records: 2 (high_load / degradation)")
        print(f"  Copilot: 1 session, 4 messages")
        print(f"  Audit logs: {len(audit_rows)}")
        print(f"  Knowledge: {len(KNOWLEDGE_DOCS)} documents")
        print(f"  Degrading devices: {EQUIPMENT[0]['name']}, {EQUIPMENT[7]['name']}")
        print("  闭环校验: 告警 workorder_id ↔ 工单 alert_id；历史告警已关联已完成工单；开放告警绑定在办工单。")


if __name__ == "__main__":
    seed()
