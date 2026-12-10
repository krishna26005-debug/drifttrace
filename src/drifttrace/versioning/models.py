"""Versioned artifact model for the reference support application.

A section that is ``None`` means *metadata was not recorded* (unknown) -- not "unchanged".
"""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Optional
from pydantic import BaseModel, Field
from drifttrace.utils.hashing import fingerprint, sha256_text

SCHEMA_VERSION = "1"
SECTIONS = ("chunking", "retrieval", "generation", "prompt", "tools")


class DocumentRecord(BaseModel):
    doc_id: str
    title: str
    topic: Optional[str] = None
    effective_date: Optional[str] = None
    status: Optional[str] = None
    checksum: Optional[str] = None
    text: Optional[str] = None

    @classmethod
    def from_text(cls, doc_id: str, title: str, text: str, **kw: Any) -> "DocumentRecord":
        return cls(doc_id=doc_id, title=title, text=text, checksum=sha256_text(text), **kw)


class ChunkingConfig(BaseModel):
    size_words: int = Field(100, ge=10, le=2000)
    overlap_words: int = Field(20, ge=0)


class RetrievalConfig(BaseModel):
    method: str = "bm25"
    top_k: int = Field(4, ge=1, le=20)
    k1: float = 1.2
    b: float = 0.75
    min_score: float = 0.0
    title_boost: int = Field(0, ge=0, le=5)


class PolicyConfig(BaseModel):
    """Behaviour switches of the *offline* generator that mirror prompt instructions."""
    abstain_on_weak_evidence: bool = True
    min_query_coverage: float = 0.5
    cite_sources: bool = True
    prefer_recent_docs: bool = False


class PromptConfig(BaseModel):
    prompt_version: str
    template: str
    policy: PolicyConfig = PolicyConfig()


class GenerationConfig(BaseModel):
    name: str = "extractive-v1"
    max_sentences: int = Field(3, ge=1, le=10)
    relative_score_floor: float = 0.6
    min_sentence_overlap: int = 1


class ToolConfig(BaseModel):
    enabled: bool = True


class VersionRecord(BaseModel):
    schema_version: str = SCHEMA_VERSION
    version_id: str
    description: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds"))
    code_version: Optional[str] = None
    seed: Optional[int] = 0
    run_mode: str = "offline-deterministic"
    eval_dataset_version: Optional[str] = None
    documents: dict[str, DocumentRecord] = Field(default_factory=dict)
    chunking: Optional[ChunkingConfig] = None
    retrieval: Optional[RetrievalConfig] = None
    generation: Optional[GenerationConfig] = None
    prompt: Optional[PromptConfig] = None
    tools: Optional[dict[str, ToolConfig]] = None

    def missing_sections(self) -> list[str]:
        return [s for s in SECTIONS if getattr(self, s) is None]

    def is_complete(self) -> bool:
        return not self.missing_sections()

    def fingerprint(self) -> str:
        """Content fingerprint: identical content => identical fingerprint (ignores ids/timestamps)."""
        body = self.model_dump(exclude={"version_id", "created_at", "code_version", "description"})
        for d in body["documents"].values():
            d.pop("text", None)  # checksum already covers text; keeps fingerprint small
        return fingerprint(body)

    def summary(self) -> dict[str, Any]:
        return {
            "version_id": self.version_id,
            "description": self.description,
            "created_at": self.created_at,
            "fingerprint": self.fingerprint(),
            "n_documents": len(self.documents),
            "missing_sections": self.missing_sections(),
            "prompt_version": self.prompt.prompt_version if self.prompt else None,
        }
