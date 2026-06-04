from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.app.middleware.auth import get_current_user
from backend.app.schemas.knowledge import (
    KnowledgeDocCreate,
    KnowledgeDocOut,
    KnowledgeDocUpdate,
    KnowledgeSearchRequest,
    KnowledgeSearchResult,
)
from backend.app.services.knowledge_service import knowledge_service

router = APIRouter(prefix="/api/knowledge", tags=["知识库"])


@router.post("/documents", response_model=KnowledgeDocOut)
def create_doc(body: KnowledgeDocCreate, user: dict = Depends(get_current_user)):
    return knowledge_service.create_doc(user["org_id"], user["user_id"], body)


@router.get("/documents", response_model=list[KnowledgeDocOut])
def list_docs(
    doc_type: Optional[str] = Query(default=None),
    user: dict = Depends(get_current_user),
):
    return knowledge_service.list_docs(user["org_id"], doc_type=doc_type)


@router.get("/documents/{doc_id}", response_model=KnowledgeDocOut)
def get_doc(doc_id: str, user: dict = Depends(get_current_user)):
    try:
        return knowledge_service.get_doc(doc_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="document not found") from exc


@router.put("/documents/{doc_id}", response_model=KnowledgeDocOut)
def update_doc(
    doc_id: str,
    body: KnowledgeDocUpdate,
    user: dict = Depends(get_current_user),
):
    try:
        return knowledge_service.update_doc(doc_id, body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="document not found") from exc


@router.delete("/documents/{doc_id}", status_code=204)
def delete_doc(doc_id: str, user: dict = Depends(get_current_user)):
    try:
        knowledge_service.delete_doc(doc_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="document not found") from exc


@router.post("/search", response_model=list[KnowledgeSearchResult])
def search(body: KnowledgeSearchRequest, user: dict = Depends(get_current_user)):
    return knowledge_service.search(
        org_id=user["org_id"],
        query=body.query,
        top_k=body.top_k,
    )


@router.get("/graph")
def get_knowledge_graph(user: dict = Depends(get_current_user)):
    """获取完整的设备-故障-方案知识图谱"""
    from backend.app.services.knowledge_graph_service import knowledge_graph_service
    return knowledge_graph_service.get_graph()


@router.get("/graph/trace")
def trace_causal_chain(symptom: str, user: dict = Depends(get_current_user)):
    """故障因果链追溯：症状 → 根因 → 解决方案"""
    from backend.app.services.knowledge_graph_service import knowledge_graph_service
    return knowledge_graph_service.trace_causal_chain(symptom)


@router.post("/graph/triple")
def add_triple(body: dict, user: dict = Depends(get_current_user)):
    """动态添加知识三元组"""
    from backend.app.services.knowledge_graph_service import knowledge_graph_service
    return knowledge_graph_service.add_triple(
        source=body["source"],
        relation=body["relation"],
        target=body["target"],
        source_type=body.get("source_type", "entity"),
        target_type=body.get("target_type", "entity"),
    )
