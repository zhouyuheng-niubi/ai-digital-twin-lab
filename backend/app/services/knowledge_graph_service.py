"""Knowledge Graph Engine — Device-Fault-Solution triples with causal chain traversal."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from backend.app.database import get_db


def _id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


# Predefined industrial knowledge triples
_BUILTIN_TRIPLES: list[dict] = [
    # ── 过热故障链 ──
    {"entity": "温度过高", "type": "symptom", "relations": [
        {"target": "冷却系统故障", "relation": "caused_by"},
        {"target": "润滑不足", "relation": "caused_by"},
        {"target": "环境温度过高", "relation": "caused_by"},
        {"target": "过载运行", "relation": "caused_by"},
    ]},
    {"entity": "冷却系统故障", "type": "root_cause", "relations": [
        {"target": "清洗冷却器翅片", "relation": "solved_by"},
        {"target": "更换冷却液", "relation": "solved_by"},
        {"target": "检查冷却风扇电机", "relation": "solved_by"},
    ]},
    {"entity": "润滑不足", "type": "root_cause", "relations": [
        {"target": "补充润滑脂", "relation": "solved_by"},
        {"target": "检查油路密封", "relation": "solved_by"},
        {"target": "更换润滑泵", "relation": "solved_by"},
    ]},
    # ── 振动故障链 ──
    {"entity": "振动异常", "type": "symptom", "relations": [
        {"target": "轴承磨损", "relation": "caused_by"},
        {"target": "转子不平衡", "relation": "caused_by"},
        {"target": "联轴器松动", "relation": "caused_by"},
        {"target": "基础松动", "relation": "caused_by"},
    ]},
    {"entity": "轴承磨损", "type": "root_cause", "relations": [
        {"target": "更换轴承", "relation": "solved_by"},
        {"target": "激光对中检查", "relation": "solved_by"},
        {"target": "振动频谱分析确认", "relation": "solved_by"},
    ]},
    {"entity": "转子不平衡", "type": "root_cause", "relations": [
        {"target": "动平衡校正", "relation": "solved_by"},
        {"target": "清除转子积垢", "relation": "solved_by"},
    ]},
    {"entity": "联轴器松动", "type": "root_cause", "relations": [
        {"target": "重新紧固联轴器螺栓", "relation": "solved_by"},
        {"target": "更换弹性垫", "relation": "solved_by"},
    ]},
    # ── 压力故障链 ──
    {"entity": "压力异常", "type": "symptom", "relations": [
        {"target": "阀门泄漏", "relation": "caused_by"},
        {"target": "管路堵塞", "relation": "caused_by"},
        {"target": "泵效率下降", "relation": "caused_by"},
    ]},
    {"entity": "阀门泄漏", "type": "root_cause", "relations": [
        {"target": "更换阀门密封件", "relation": "solved_by"},
        {"target": "研磨阀座", "relation": "solved_by"},
    ]},
    {"entity": "管路堵塞", "type": "root_cause", "relations": [
        {"target": "管路吹扫清洗", "relation": "solved_by"},
        {"target": "更换过滤器滤芯", "relation": "solved_by"},
    ]},
    # ── 电气故障链 ──
    {"entity": "电气故障", "type": "symptom", "relations": [
        {"target": "绝缘老化", "relation": "caused_by"},
        {"target": "接线端子松动", "relation": "caused_by"},
        {"target": "变频器参数漂移", "relation": "caused_by"},
    ]},
    {"entity": "绝缘老化", "type": "root_cause", "relations": [
        {"target": "绝缘电阻测试", "relation": "solved_by"},
        {"target": "重新绕组或更换电机", "relation": "solved_by"},
    ]},
    # ── 磨损退化链 ──
    {"entity": "磨损退化", "type": "symptom", "relations": [
        {"target": "运行时间超标", "relation": "caused_by"},
        {"target": "材料疲劳", "relation": "caused_by"},
        {"target": "工况恶劣", "relation": "caused_by"},
    ]},
    {"entity": "运行时间超标", "type": "root_cause", "relations": [
        {"target": "按Maintainer期执行预防性维护", "relation": "solved_by"},
        {"target": "更换易损件", "relation": "solved_by"},
    ]},
]

# Relation label mapping
_RELATION_LABELS = {
    "caused_by": "原因",
    "solved_by": "解决方案",
    "related_to": "关联",
    "leads_to": "导致",
    "prevents": "预防",
}


class KnowledgeGraphService:

    def __init__(self) -> None:
        self._nodes: dict[str, dict] = {}
        self._edges: list[dict] = []
        self._load_builtins()

    def _load_builtins(self) -> None:
        for triple in _BUILTIN_TRIPLES:
            entity = triple["entity"]
            etype = triple["type"]
            if entity not in self._nodes:
                self._nodes[entity] = {
                    "id": entity,
                    "type": etype,
                    "properties": {},
                }
            for rel in triple.get("relations", []):
                target = rel["target"]
                relation = rel["relation"]
                if target not in self._nodes:
                    # Infer target type
                    if relation == "caused_by":
                        ttype = "root_cause"
                    elif relation == "solved_by":
                        ttype = "solution"
                    else:
                        ttype = "entity"
                    self._nodes[target] = {
                        "id": target,
                        "type": ttype,
                        "properties": {},
                    }
                self._edges.append({
                    "source": entity,
                    "target": target,
                    "relation": relation,
                    "label": _RELATION_LABELS.get(relation, relation),
                })

    def get_graph(self) -> dict:
        """Return full knowledge graph for visualization."""
        nodes = list(self._nodes.values())
        return {
            "nodes": nodes,
            "edges": self._edges,
            "stats": {
                "total_nodes": len(nodes),
                "symptoms": sum(1 for n in nodes if n["type"] == "symptom"),
                "root_causes": sum(1 for n in nodes if n["type"] == "root_cause"),
                "solutions": sum(1 for n in nodes if n["type"] == "solution"),
                "total_edges": len(self._edges),
            },
        }

    def trace_causal_chain(self, symptom: str) -> dict:
        """Traverse: symptom → root_causes → solutions (2-hop causal chain)."""
        symptom_key = None
        for key in self._nodes:
            if symptom in key or key in symptom:
                symptom_key = key
                break
        if not symptom_key:
            return {"symptom": symptom, "chains": [], "message": "未找到匹配的故障症状"}

        chains = []
        # Hop 1: symptom → root_causes
        for edge in self._edges:
            if edge["source"] == symptom_key and edge["relation"] == "caused_by":
                root_cause = edge["target"]
                solutions = []
                # Hop 2: root_cause → solutions
                for e2 in self._edges:
                    if e2["source"] == root_cause and e2["relation"] == "solved_by":
                        solutions.append(e2["target"])
                chains.append({
                    "root_cause": root_cause,
                    "solutions": solutions,
                    "confidence": round(0.7 + len(solutions) * 0.05, 2),
                })

        chains.sort(key=lambda c: c["confidence"], reverse=True)
        return {
            "symptom": symptom_key,
            "chains": chains,
            "total_root_causes": len(chains),
            "total_solutions": sum(len(c["solutions"]) for c in chains),
        }

    def add_triple(self, source: str, relation: str, target: str,
                   source_type: str = "entity", target_type: str = "entity") -> dict:
        """Dynamically add a new triple to the knowledge graph."""
        if source not in self._nodes:
            self._nodes[source] = {"id": source, "type": source_type, "properties": {}}
        if target not in self._nodes:
            self._nodes[target] = {"id": target, "type": target_type, "properties": {}}

        edge = {
            "source": source,
            "target": target,
            "relation": relation,
            "label": _RELATION_LABELS.get(relation, relation),
        }
        self._edges.append(edge)
        return edge


knowledge_graph_service = KnowledgeGraphService()
