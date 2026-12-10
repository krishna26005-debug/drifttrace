"""Structured run trace schema."""
from __future__ import annotations
from typing import Any, Optional
from pydantic import BaseModel, Field


class TraceEvent(BaseModel):
    seq: int
    type: str           # question | tool_route | tool_call | retrieval | policy_check | generation | answer | error
    t_ms: float         # offset from run start
    data: dict[str, Any] = Field(default_factory=dict)


class RetrievedChunk(BaseModel):
    rank: int
    chunk_id: str
    doc_id: str
    score: float
    snippet: str


class ToolCall(BaseModel):
    tool: str
    status: str         # ok | unavailable | error
    detail: Optional[str] = None
    result: Optional[dict[str, Any]] = None


class RunTrace(BaseModel):
    run_id: str
    case_id: str
    version_id: str
    repetition: int = 0
    mode: str = "offline-deterministic"
    question: str
    events: list[TraceEvent] = []
    retrieved: list[RetrievedChunk] = []
    tool_calls: list[ToolCall] = []
    prompt_version: Optional[str] = None
    model_config_summary: dict[str, Any] = {}
    answer: str = ""
    citations: list[str] = []
    abstained: bool = False
    abstain_reason: Optional[str] = None
    error: Optional[str] = None
    started_at: str = ""
    duration_ms: float = 0.0
    token_usage: Optional[dict[str, int]] = None   # None: offline agent does not use tokens
    cost_usd: Optional[float] = None               # None: no cost measured

    def retrieved_doc_ids(self) -> list[str]:
        seen, out = set(), []
        for r in self.retrieved:
            if r.doc_id not in seen:
                seen.add(r.doc_id); out.append(r.doc_id)
        return out
