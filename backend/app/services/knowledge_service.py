from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException

from backend.app.database import get_db
from backend.app.schemas.knowledge import (
    KnowledgeDocCreate,
    KnowledgeDocOut,
    KnowledgeDocUpdate,
    KnowledgeSearchResult,
)


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def _now() -> str:
    return datetime.now(UTC).isoformat()


_STOP_WORDS = {
    "的", "是", "在", "了", "和", "有", "对", "与", "不", "为",
    "the", "is", "a", "an", "and", "or", "of", "to", "in", "for",
}


def _tokenize(text: str) -> set[str]:
    text = text.lower()
    alpha = set(re.findall(r"[a-z0-9_\-]+", text))
    chinese = set(re.findall(r"[\u4e00-\u9fff]", text))
    clist = re.findall(r"[\u4e00-\u9fff]", text)
    bigrams = {clist[i] + clist[i + 1] for i in range(len(clist) - 1)}
    return (alpha | chinese | bigrams) - _STOP_WORDS


def _row_to_doc(row) -> KnowledgeDocOut:
    tags = json.loads(row["tags"]) if row["tags"] else []
    return KnowledgeDocOut(
        doc_id=row["doc_id"],
        org_id=row["org_id"],
        doc_type=row["doc_type"],
        title=row["title"],
        content=row["content"],
        equipment_type=row["equipment_type"],
        tags=tags,
        version=row["version"],
        status=row["status"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class KnowledgeService:

    def create_doc(
        self,
        org_id: str,
        user_id: str,
        payload: KnowledgeDocCreate,
    ) -> KnowledgeDocOut:
        now = _now()
        doc_id = _new_id()
        with get_db() as conn:
            conn.execute(
                "INSERT INTO knowledge_documents (doc_id, org_id, doc_type, title, "
                "content, equipment_type, asset_id, tags, source, version, status, "
                "created_by, created_at, updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,1,'active',?,?,?)",
                (
                    doc_id, org_id, payload.doc_type, payload.title,
                    payload.content, payload.equipment_type, payload.asset_id,
                    json.dumps(payload.tags), payload.source,
                    user_id, now, now,
                ),
            )
            self._create_chunks(conn, doc_id, payload.content, now)
            row = conn.execute(
                "SELECT * FROM knowledge_documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
            return _row_to_doc(row)

    def _create_chunks(self, conn, doc_id: str, content: str, ts: str) -> None:
        conn.execute("DELETE FROM knowledge_chunks WHERE doc_id = ?", (doc_id,))
        paragraphs = [p.strip() for p in content.split("\n\n") if p.strip()]
        if not paragraphs:
            paragraphs = [content]
        for i, para in enumerate(paragraphs):
            conn.execute(
                "INSERT INTO knowledge_chunks (chunk_id, doc_id, chunk_index, "
                "content, token_count, created_at) VALUES (?,?,?,?,?,?)",
                (_new_id(), doc_id, i, para, len(para), ts),
            )

    def list_docs(
        self,
        org_id: str,
        doc_type: str | None = None,
    ) -> list[KnowledgeDocOut]:
        clauses = ["org_id = ?", "status = 'active'"]
        params: list = [org_id]
        if doc_type:
            clauses.append("doc_type = ?")
            params.append(doc_type)
        where = " AND ".join(clauses)
        with get_db() as conn:
            rows = conn.execute(
                f"SELECT * FROM knowledge_documents WHERE {where} ORDER BY created_at DESC",
                params,
            ).fetchall()
            return [_row_to_doc(r) for r in rows]

    def get_doc(self, doc_id: str) -> KnowledgeDocOut:
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM knowledge_documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Document not found")
            return _row_to_doc(row)

    def update_doc(
        self,
        doc_id: str,
        payload: KnowledgeDocUpdate,
    ) -> KnowledgeDocOut:
        now = _now()
        updates = payload.model_dump(exclude_unset=True)
        if not updates:
            return self.get_doc(doc_id)
        if "tags" in updates and updates["tags"] is not None:
            updates["tags"] = json.dumps(updates["tags"])
        with get_db() as conn:
            row = conn.execute(
                "SELECT * FROM knowledge_documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
            if not row:
                raise HTTPException(status_code=404, detail="Document not found")
            new_version = row["version"] + 1
            sets = ", ".join(f"{k} = ?" for k in updates)
            vals = list(updates.values())
            vals.extend([new_version, now, doc_id])
            conn.execute(
                f"UPDATE knowledge_documents SET {sets}, version = ?, updated_at = ? "
                f"WHERE doc_id = ?",
                vals,
            )
            if "content" in updates:
                self._create_chunks(conn, doc_id, updates["content"], now)
            updated = conn.execute(
                "SELECT * FROM knowledge_documents WHERE doc_id = ?", (doc_id,)
            ).fetchone()
            return _row_to_doc(updated)

    def delete_doc(self, doc_id: str) -> None:
        now = _now()
        with get_db() as conn:
            cur = conn.execute(
                "UPDATE knowledge_documents SET status = 'deleted', updated_at = ? WHERE doc_id = ?",
                (now, doc_id),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=404, detail="Document not found")

    def search(
        self,
        org_id: str,
        query: str,
        top_k: int = 5,
    ) -> list[KnowledgeSearchResult]:
        query_tokens = _tokenize(query)
        if not query_tokens:
            return []
        with get_db() as conn:
            chunks = conn.execute(
                "SELECT kc.chunk_id, kc.doc_id, kc.content, kd.title "
                "FROM knowledge_chunks kc "
                "JOIN knowledge_documents kd ON kd.doc_id = kc.doc_id "
                "WHERE kd.org_id = ? AND kd.status = 'active'",
                (org_id,),
            ).fetchall()
            scored: list[tuple[float, dict]] = []
            for c in chunks:
                chunk_tokens = _tokenize(c["content"])
                overlap = query_tokens & chunk_tokens
                if not overlap:
                    continue
                score = len(overlap) / max(len(query_tokens), 1)
                scored.append((score, dict(c)))
            scored.sort(key=lambda x: x[0], reverse=True)
            return [
                KnowledgeSearchResult(
                    chunk_id=item["chunk_id"],
                    doc_id=item["doc_id"],
                    title=item["title"],
                    content=item["content"],
                    score=round(score, 3),
                )
                for score, item in scored[:top_k]
            ]


knowledge_service = KnowledgeService()
