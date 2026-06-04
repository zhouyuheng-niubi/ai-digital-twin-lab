from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class KnowledgeDocCreate(BaseModel):
    doc_type: str = "manual"
    title: str
    content: str
    equipment_type: Optional[str] = None
    asset_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    source: Optional[str] = None


class KnowledgeDocUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    tags: Optional[List[str]] = None
    status: Optional[str] = None


class KnowledgeDocOut(BaseModel):
    doc_id: str
    org_id: str
    doc_type: str
    title: str
    content: str
    equipment_type: Optional[str]
    tags: List[str]
    version: int
    status: str
    created_at: datetime
    updated_at: datetime


class KnowledgeSearchRequest(BaseModel):
    query: str
    equipment_type: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)


class KnowledgeSearchResult(BaseModel):
    chunk_id: str
    doc_id: str
    title: str
    content: str
    score: float
