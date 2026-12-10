"""Build versions: the base reference version and variants produced by declarative change ops.

Ops (used by scenario files and by tests):
  add_doc{file} | replace_doc{file} | remove_doc{doc_id} | set{path,value}
  env{key,value}   -> unrecorded environment change (affects runs, NOT the version record)
  unrecord{section}-> section is dropped from the recorded metadata (unknown), runs still use the true config
"""
from __future__ import annotations
import subprocess
from pathlib import Path
from typing import Any, Optional
from drifttrace.utils.paths import BASE_KB_DIR, VARIANT_DIR, CONFIG_DIR, ROOT
from drifttrace.versioning.models import (DocumentRecord, VersionRecord, ChunkingConfig, RetrievalConfig,
                                          GenerationConfig, PromptConfig, PolicyConfig, ToolConfig)

DATASET_VERSION = "drifttrace-cases-v1"


def git_commit() -> Optional[str]:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None if out.returncode == 0 else None
    except Exception:
        return None


def parse_doc_file(path: Path) -> DocumentRecord:
    raw = path.read_text(encoding="utf-8")
    if not raw.startswith("---"):
        raise ValueError(f"{path}: missing front matter")
    _, fm, body = raw.split("---", 2)
    meta = {}
    for line in fm.strip().splitlines():
        k, _, v = line.partition(":")
        meta[k.strip()] = v.strip()
    return DocumentRecord.from_text(meta["id"], meta["title"], body.strip(), topic=meta.get("topic"),
                                    effective_date=meta.get("effective_date"), status=meta.get("status"))


def load_kb(directory: Path = BASE_KB_DIR) -> dict[str, DocumentRecord]:
    docs = {}
    for p in sorted(directory.glob("*.md")):
        d = parse_doc_file(p)
        docs[d.doc_id] = d
    return docs


def build_base_version(version_id: str = "V-BASE") -> VersionRecord:
    template = (CONFIG_DIR / "prompts" / "support-prompt-v1.txt").read_text(encoding="utf-8").strip()
    return VersionRecord(
        version_id=version_id, description="Reference support agent, base knowledge base (synthetic 'Lumen Workspace' docs)",
        code_version=git_commit(), seed=0, eval_dataset_version=DATASET_VERSION,
        documents=load_kb(),
        chunking=ChunkingConfig(size_words=100, overlap_words=20),
        retrieval=RetrievalConfig(),
        generation=GenerationConfig(),
        prompt=PromptConfig(prompt_version="support-prompt-v1", template=template, policy=PolicyConfig()),
        tools={"service_status": ToolConfig(enabled=True)},
    )


def _set_path(rec: VersionRecord, path: str, value: Any) -> None:
    parts = path.split(".")
    if parts[0] == "tools":
        if rec.tools is None:
            raise ValueError("tools section missing")
        if parts[1] not in rec.tools:
            from drifttrace.versioning.models import ToolConfig as TC
            rec.tools[parts[1]] = TC()
        setattr(rec.tools[parts[1]], parts[2], value)
        return
    obj: Any = getattr(rec, parts[0])
    if obj is None:
        raise ValueError(f"section {parts[0]} missing")
    for p in parts[1:-1]:
        obj = getattr(obj, p)
    if not hasattr(obj, parts[-1]):
        raise ValueError(f"unknown config path {path}")
    setattr(obj, parts[-1], value)


def apply_ops(base: VersionRecord, ops: list[dict], new_id: str, description: str = "") -> tuple[VersionRecord, dict, VersionRecord]:
    """Returns (recorded_version, env, true_version). ``recorded`` may have sections stripped by 'unrecord'."""
    true = base.model_copy(deep=True)
    true.version_id, true.description = new_id, description
    env: dict[str, Any] = {}
    unrecord: list[str] = []
    for op in ops:
        kind = op["op"]
        if kind in ("add_doc", "replace_doc"):
            d = parse_doc_file(VARIANT_DIR / op["file"])
            if kind == "add_doc" and d.doc_id in true.documents:
                raise ValueError(f"add_doc: {d.doc_id} already exists")
            if kind == "replace_doc" and d.doc_id not in true.documents:
                raise ValueError(f"replace_doc: {d.doc_id} not present")
            true.documents[d.doc_id] = d
        elif kind == "remove_doc":
            if op["doc_id"] not in true.documents:
                raise ValueError(f"remove_doc: {op['doc_id']} not present")
            del true.documents[op["doc_id"]]
        elif kind == "set":
            _set_path(true, op["path"], op["value"])
        elif kind == "env":
            env[op["key"]] = op["value"]
        elif kind == "unrecord":
            unrecord.append(op["section"])
        else:
            raise ValueError(f"unknown op {kind}")
    recorded = true.model_copy(deep=True)
    for sec in unrecord:
        setattr(recorded, sec, None)
    return recorded, env, true
