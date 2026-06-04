from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from pathlib import Path

from backend.app.database import get_db
from backend.app.schemas.copilot import CopilotInsight


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


_KB_PATH = Path(__file__).parent / "knowledge_base" / "maintenance_kb.txt"

_STOP_WORDS = {
    "的", "是", "在", "了", "和", "有", "对", "与", "不", "为",
    "这", "那", "就", "也", "都", "而", "及", "着", "或", "一个",
    "the", "is", "a", "an", "and", "or", "of", "to", "in", "for",
    "it", "on", "at", "by", "with", "from", "as", "be", "was", "are",
    "what", "how", "why", "when", "where", "which", "who",
}


def _tokenize(text: str) -> set[str]:
    text = text.lower()
    alpha_tokens = set(re.findall(r"[a-z0-9_\-]+", text))
    chinese_chars = set(re.findall(r"[\u4e00-\u9fff]", text))
    bigrams: set[str] = set()
    clist = re.findall(r"[\u4e00-\u9fff]", text)
    for i in range(len(clist) - 1):
        bigrams.add(clist[i] + clist[i + 1])
    tokens = alpha_tokens | chinese_chars | bigrams
    return tokens - _STOP_WORDS


def _tokenize_list(text: str) -> list[str]:
    """Return tokens as list (with duplicates for TF counting)."""
    text = text.lower()
    alpha_tokens = re.findall(r"[a-z0-9_\-]+", text)
    clist = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = [clist[i] + clist[i + 1] for i in range(len(clist) - 1)]
    all_tokens = alpha_tokens + list(clist) + bigrams
    return [t for t in all_tokens if t not in _STOP_WORDS]


class RagService:

    def __init__(self) -> None:
        self._chunks: list[dict] = []
        self._df: dict[str, int] = {}  # document frequency
        self._avg_dl: float = 0.0      # average document length for BM25
        self._load_knowledge_base()

    def _rebuild_index(self) -> None:
        """Rebuild TF-IDF index statistics."""
        self._df = {}
        total_len = 0
        for chunk in self._chunks:
            total_len += len(chunk.get("token_list", []))
            for t in chunk.get("tokens", set()):
                self._df[t] = self._df.get(t, 0) + 1
        self._avg_dl = total_len / max(len(self._chunks), 1)

    def _load_knowledge_base(self) -> None:
        if not _KB_PATH.exists():
            return
        content = _KB_PATH.read_text(encoding="utf-8")
        for block in content.strip().split("\n\n"):
            block = block.strip()
            if not block:
                continue
            parts = block.split(":", 1)
            if len(parts) == 2:
                tag, body = parts[0].strip(), parts[1].strip()
            else:
                tag, body = "general", block
            tokens = _tokenize(body)
            token_list = _tokenize_list(body)
            self._chunks.append({
                "chunk_id": _new_id(),
                "tag": tag,
                "content": body,
                "tokens": tokens,
                "token_list": token_list,
            })
        self._rebuild_index()

    def index_document(self, doc_id: str, content: str, title: str, doc_type: str) -> None:
        paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
        if not paragraphs:
            paragraphs = [content]
        for i, para in enumerate(paragraphs):
            tokens = _tokenize(para)
            token_list = _tokenize_list(para)
            self._chunks.append({
                "chunk_id": f"{doc_id}_{i}",
                "tag": doc_type,
                "content": para,
                "tokens": tokens,
                "token_list": token_list,
                "title": title,
                "doc_id": doc_id,
            })
        self._rebuild_index()

    def search_knowledge(self, query: str, top_k: int = 5) -> list[dict]:
        """BM25 ranking with TF-IDF weighting — production-grade retrieval."""
        query_tokens = _tokenize_list(query)
        query_set = set(query_tokens)
        if not query_set:
            return []

        import math as _math
        N = len(self._chunks)
        k1, b = 1.5, 0.75  # BM25 hyperparameters

        scored = []
        for chunk in self._chunks:
            doc_tokens = chunk.get("token_list", [])
            doc_set = chunk.get("tokens", set())
            dl = len(doc_tokens)
            overlap = query_set & doc_set
            if not overlap:
                continue

            # Count term frequency in this document
            tf_map: dict[str, int] = {}
            for t in doc_tokens:
                if t in overlap:
                    tf_map[t] = tf_map.get(t, 0) + 1

            # BM25 score
            score = 0.0
            matched_terms = []
            for term in overlap:
                tf = tf_map.get(term, 0)
                df = self._df.get(term, 1)
                idf = _math.log((N - df + 0.5) / (df + 0.5) + 1)
                tf_norm = (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * dl / max(self._avg_dl, 1)))
                term_score = idf * tf_norm
                score += term_score
                matched_terms.append({"term": term, "tf": tf, "idf": round(idf, 3), "contribution": round(term_score, 3)})

            scored.append((score, chunk, matched_terms))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {"chunk_id": c["chunk_id"], "content": c["content"],
             "tag": c["tag"], "score": round(s, 3),
             "matched_terms": mt[:5],
             "algorithm": "BM25+TF-IDF"}
            for s, c, mt in scored[:top_k]
        ]


    def _build_device_context(self, asset_id: str | None) -> tuple[str, str]:
        """Return (device_summary, telemetry_detail) for the given asset."""
        if not asset_id:
            return "", ""
        try:
            from backend.app.services.twin_service import twin_service
            snap = twin_service.get_snapshot(asset_id)
            summary = (
                f"设备 {snap.asset_name} 当前健康评分 {snap.health_score} ({snap.health_grade}), "
                f"状态: {snap.status}, 风险: {snap.risk_level}"
            )
            detail = ""
            for m in snap.telemetry:
                detail += f"  {m.metric}: {m.value}{m.unit} [{m.status}]\n"
            return summary, detail
        except Exception:
            return "", ""

    def ask(
        self,
        question: str,
        asset_id: str | None = None,
        top_k: int = 3,
    ) -> CopilotInsight:
        matches = self.search_knowledge(question, top_k=top_k)
        device_summary, device_detail = self._build_device_context(asset_id)

        kb_text = "\n".join(m["content"] for m in matches) if matches else ""
        device_ctx = ""
        if device_summary:
            device_ctx = device_summary + "\n" + device_detail

        from backend.app.ai import llm_service
        llm_answer = llm_service.copilot_chat(
            question=question,
            knowledge_context=kb_text,
            device_context=device_ctx,
        )

        is_llm_ok = not llm_answer.startswith("[AI服务暂时不可用")
        confidence = 0.88 if is_llm_ok else (min(0.7, matches[0]["score"] + 0.3) if matches else 0.3)

        actions: list[str] = []
        if is_llm_ok:
            for line in llm_answer.split("\n"):
                stripped = line.strip().lstrip("0123456789.-）)、 ")
                if stripped and any(kw in stripped for kw in ["建议", "检查", "安排", "执行", "立即", "降载", "更换", "清洗", "核查"]):
                    if len(stripped) < 80:
                        actions.append(stripped)
            if not actions:
                actions = ["请根据上述分析结果采取相应措施", "安排现场巡检确认"]
        else:
            q_lower = question.lower()
            if any(kw in q_lower for kw in ["温度", "过热", "temperature"]):
                actions = ["检查冷却系统和润滑状态", "考虑降载运行"]
            elif any(kw in q_lower for kw in ["振动", "vibration"]):
                actions = ["执行激光对中检查", "检查联轴器和轴承"]
            elif any(kw in q_lower for kw in ["压力", "pressure"]):
                actions = ["检查阀门和管路", "核查泵入口液位"]
            else:
                actions = ["建议安排现场巡检", "查阅设备维护手册"]

        references: dict = {"ai_model": "deepseek-chat" if is_llm_ok else "local-rules"}
        if matches:
            references["knowledge_chunks"] = [
                {"chunk_id": m["chunk_id"], "score": m["score"]}
                for m in matches
            ]
        if asset_id:
            references["asset_id"] = asset_id

        return CopilotInsight(
            answer=llm_answer,
            confidence=round(confidence, 2),
            recommended_actions=actions[:5],
            references=references,
        )

    def diagnose_asset(self, asset_id: str) -> CopilotInsight:
        """Use DeepSeek to generate a structured diagnosis report for a device."""
        device_summary, device_detail = self._build_device_context(asset_id)
        if not device_summary:
            return CopilotInsight(
                answer="未找到设备数据，请先同步孪生快照。",
                confidence=0.0,
                recommended_actions=["先执行孪生同步操作"],
                references={},
            )

        kb_matches = self.search_knowledge(device_summary, top_k=3)
        kb_text = "\n".join(m["content"] for m in kb_matches) if kb_matches else ""

        context = f"## 设备状态\n{device_summary}\n{device_detail}"
        if kb_text:
            context += f"\n## 相关知识\n{kb_text}"

        from backend.app.ai import llm_service
        report = llm_service.diagnose(context)

        return CopilotInsight(
            answer=report,
            confidence=0.85,
            recommended_actions=["按诊断报告建议执行处置", "记录处置结果到工单系统"],
            references={"ai_model": "deepseek-chat", "type": "diagnosis", "asset_id": asset_id},
        )

    def generate_report(self, asset_id: str, report_type: str = "inspection", period_days: int = 7) -> CopilotInsight:
        """Use DeepSeek to auto-generate an inspection or fault report."""
        device_summary, device_detail = self._build_device_context(asset_id)
        context = f"报告Maintainer期: 最近{period_days}天\n"
        if device_summary:
            context += f"设备信息: {device_summary}\n当前指标:\n{device_detail}"
        else:
            context += "设备数据暂未同步。"

        with get_db() as conn:
            alerts = conn.execute(
                "SELECT metric, current_value, severity, message, created_at FROM alerts "
                "WHERE asset_id = ? ORDER BY created_at DESC LIMIT 10",
                (asset_id,),
            ).fetchall()
            if alerts:
                context += "\n## 近期告警记录\n"
                for a in alerts:
                    context += f"- [{a['severity']}] {a['metric']}: {a['message']} ({a['created_at']})\n"

            wos = conn.execute(
                "SELECT title, status, severity, created_at FROM workorders "
                "WHERE asset_id = ? ORDER BY created_at DESC LIMIT 5",
                (asset_id,),
            ).fetchall()
            if wos:
                context += "\n## 近期工单\n"
                for w in wos:
                    context += f"- [{w['severity']}] {w['title']} — {w['status']} ({w['created_at']})\n"

        from backend.app.ai import llm_service
        report = llm_service.generate_report(context, report_type)

        return CopilotInsight(
            answer=report,
            confidence=0.82,
            recommended_actions=["审阅报告并确认", "归档到知识库"],
            references={"ai_model": "deepseek-chat", "type": report_type, "asset_id": asset_id},
        )


rag_service = RagService()
