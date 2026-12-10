"""Read access to precomputed benchmark artifacts + SQLite for locally created items and human reviews.

The SQLite file lives under data/runtime (git-ignored). On hosting platforms with ephemeral disks it is NOT
persistent across restarts -- the public demo is read-only and uses the committed artifacts.
"""
from __future__ import annotations
import json, os, sqlite3, threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from drifttrace.benchmarking import artifacts as art
from drifttrace.utils.paths import RUNTIME_DIR

REVIEW_STATUSES = ("pending_human_review", "approved", "rejected", "needs_more_evidence")


class Repository:
    def __init__(self, db_path: Optional[str] = None):
        path = db_path or os.environ.get("DRIFTTRACE_DB") or str(RUNTIME_DIR / "drifttrace.sqlite")
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._db.executescript("""
            CREATE TABLE IF NOT EXISTS items(kind TEXT, id TEXT, body TEXT, created_at TEXT, PRIMARY KEY(kind, id));
            CREATE TABLE IF NOT EXISTS reviews(investigation_id TEXT PRIMARY KEY, status TEXT, reviewer TEXT, note TEXT, updated_at TEXT);
            """)
        self._cache: dict[str, dict] = {}

    # ---- bundles (precomputed artifacts)
    def bundle(self, scenario_id: str) -> Optional[dict]:
        if scenario_id not in self._cache:
            b = art.load_bundle(scenario_id)
            if b is None:
                return None
            self._cache[scenario_id] = b
        return self._cache[scenario_id]

    def scenario_ids(self) -> list[str]:
        return [x["scenario_id"] for x in art.list_bundles()]

    def scenarios(self) -> list[dict]:
        out = []
        for sid in self.scenario_ids():
            b = self.bundle(sid)
            sc = b["scenario"]
            enh = b["investigations"]["drifttrace-enhanced"]
            out.append({"scenario_id": sid, "split": sc["split"], "title": sc["title"], "version_a": b["base"]["version_a"]["version_id"],
                        "version_b": b["version_b"]["version_id"], "n_regressed": len(enh["regressed_cases"]), "enhanced_verdict": enh["verdict"],
                        "mode": "recorded offline-deterministic run"})
        return out

    def versions(self) -> list[dict]:
        seen, out = set(), []
        for sid in self.scenario_ids():
            b = self.bundle(sid)
            for v in (b["base"]["version_a"], b["version_b"]):
                if v["version_id"] not in seen:
                    seen.add(v["version_id"])
                    miss = [s for s in ("chunking", "retrieval", "generation", "prompt", "tools") if v.get(s) is None]
                    out.append({"version_id": v["version_id"], "description": v.get("description", ""), "n_documents": len(v["documents"]),
                                "missing_sections": miss, "prompt_version": (v.get("prompt") or {}).get("prompt_version")})
        return out

    def version(self, version_id: str) -> Optional[dict]:
        for sid in self.scenario_ids():
            b = self.bundle(sid)
            for v in (b["base"]["version_a"], b["version_b"]):
                if v["version_id"] == version_id:
                    return v
        return None

    def run_set(self, run_id: str) -> Optional[dict]:
        for sid in self.scenario_ids():
            b = self.bundle(sid)
            for rs in (b["base"]["run_a"], b["run_b"]):
                if rs["run_set_id"] == run_id:
                    return rs
        return self.get_item("run", run_id)

    def comparison(self, comparison_id: str) -> Optional[dict]:
        if comparison_id.startswith("CMP-"):
            b = self.bundle(comparison_id[4:])
            if b:
                return {"comparison_id": comparison_id, "scenario_id": comparison_id[4:], "version_diff": b["version_diff"], "regression": b["regression"],
                        "provenance": "recorded offline-deterministic runs"}
        return self.get_item("comparison", comparison_id)

    def investigation(self, inv_id: str) -> Optional[dict]:
        # INV-<scenario>-<method>
        parts = inv_id.split("-", 3)
        if len(parts) == 4 and parts[0] == "INV":
            b = self.bundle(f"{parts[1]}-{parts[2]}")
            key = "drifttrace-enhanced" if parts[3] == "enhanced" else parts[3]
            if b and key in b["investigations"]:
                inv = dict(b["investigations"][key])
                inv["review"] = self.get_review(inv_id) or inv["review"]
                return inv
        it = self.get_item("investigation", inv_id)
        if it:
            it["review"] = self.get_review(inv_id) or it["review"]
        return it

    # ---- local items
    def put_item(self, kind: str, id_: str, body: dict) -> None:
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO items VALUES(?,?,?,?)", (kind, id_, json.dumps(body, default=str), datetime.now(timezone.utc).isoformat()))
            self._db.commit()

    def get_item(self, kind: str, id_: str) -> Optional[dict]:
        with self._lock:
            row = self._db.execute("SELECT body FROM items WHERE kind=? AND id=?", (kind, id_)).fetchone()
        return json.loads(row[0]) if row else None

    def count_items(self, kind: str) -> int:
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM items WHERE kind=?", (kind,)).fetchone()[0]

    # ---- reviews
    def set_review(self, inv_id: str, status: str, reviewer: str, note: Optional[str]) -> dict:
        if status not in REVIEW_STATUSES:
            raise ValueError("invalid review status")
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock:
            self._db.execute("INSERT OR REPLACE INTO reviews VALUES(?,?,?,?,?)", (inv_id, status, reviewer, note, now))
            self._db.commit()
        return {"status": status, "reviewer": reviewer, "note": note, "updated_at": now}

    def get_review(self, inv_id: str) -> Optional[dict]:
        with self._lock:
            r = self._db.execute("SELECT status, reviewer, note, updated_at FROM reviews WHERE investigation_id=?", (inv_id,)).fetchone()
        return {"status": r[0], "reviewer": r[1], "note": r[2], "updated_at": r[3]} if r else None
