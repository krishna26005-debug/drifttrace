"""Persist/load precomputed benchmark artifacts under data/sample_runs (read-only demo data)."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any, Optional
from drifttrace.utils.paths import SAMPLE_RUNS_DIR


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False, default=str), encoding="utf-8")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def base_path(split: str) -> Path:
    return SAMPLE_RUNS_DIR / split / "_base.json"


def scenario_path(split: str, sid: str) -> Path:
    return SAMPLE_RUNS_DIR / split / f"{sid}.json"


def list_bundles() -> list[dict]:
    out = []
    for split in ("dev", "test"):
        d = SAMPLE_RUNS_DIR / split
        if not d.exists():
            continue
        for p in sorted(d.glob("*-S*.json")):
            b = read_json(p)
            out.append({"scenario_id": b["scenario"]["scenario_id"], "split": split, "path": str(p.relative_to(SAMPLE_RUNS_DIR))})
    return out


def load_bundle(sid: str) -> Optional[dict]:
    split = "dev" if sid.startswith("DEV") else "test"
    p = scenario_path(split, sid)
    if not p.exists():
        return None
    b = read_json(p)
    b["base"] = read_json(base_path(split))
    return b
