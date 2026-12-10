"""Tools for the reference agent. ``service_status`` reads a synthetic fixture."""
from __future__ import annotations
import json, re
from dataclasses import dataclass, field
from typing import Any, Optional
from drifttrace.utils.paths import FIXTURE_DIR

_STATUS_TRIGGER = re.compile(r"\b(currently|right now|at the moment|status|outage|down|working|operational|degraded)\b", re.I)
_COMPONENTS = {
    "web app": re.compile(r"\b(web app|dashboard|website|app)\b", re.I),
    "api": re.compile(r"\bapi\b", re.I),
    "email notifications": re.compile(r"\b(email notifications?|notification emails?|notifications?)\b", re.I),
    "exports": re.compile(r"\bexports?\b", re.I),
}


@dataclass
class ToolEnv:
    """Runtime environment of tools. NOT part of the recorded version (can drift unrecorded)."""
    service_status_fixture: Optional[str] = None
    service_status_fail: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "ToolEnv":
        d = d or {}
        return cls(service_status_fixture=d.get("service_status_fixture"), service_status_fail=bool(d.get("service_status_fail", False)))


def route_tool(question: str) -> Optional[str]:
    if _STATUS_TRIGGER.search(question) and any(p.search(question) for p in _COMPONENTS.values()):
        return "service_status"
    return None


def run_service_status(question: str, env: ToolEnv) -> dict[str, Any]:
    if env.service_status_fail:
        return {"status": "error", "detail": "status backend timeout (simulated environment fault)"}
    path = FIXTURE_DIR / (env.service_status_fixture or "service_status.json")
    data = json.loads(path.read_text(encoding="utf-8"))
    for name, pat in _COMPONENTS.items():
        if pat.search(question):
            st = data["components"][name]
            return {"status": "ok", "result": {"component": name, "state": st, "as_of": data["as_of"]},
                    "answer": f"As of the latest status check ({data['as_of']}), {name} is {st}."}
    return {"status": "error", "detail": "no known component in question"}
