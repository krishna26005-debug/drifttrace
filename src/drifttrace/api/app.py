"""DriftTrace FastAPI service.

Security posture: read endpoints are open; write endpoints are disabled when DRIFTTRACE_READ_ONLY=1 (public demo),
otherwise require loopback origin or a matching X-Admin-Token. Live-LLM investigations additionally require the admin
token, a configured provider, and are rate limited. No stack traces are returned. Request bodies are size-limited.
"""
from __future__ import annotations
import hmac, os, time, uuid
from collections import defaultdict, deque
from typing import Literal, Optional
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from drifttrace import __version__
from drifttrace.llm.config import LLMConfig
from drifttrace.storage.repository import REVIEW_STATUSES, Repository

MAX_BODY_BYTES = 16 * 1024
LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}
ScenarioId = Field(pattern=r"^(DEV|TST)-S\d{2}$")


class ReviewIn(BaseModel):
    status: Literal["approved", "rejected", "needs_more_evidence"]
    reviewer: str = Field(min_length=1, max_length=80)
    note: Optional[str] = Field(default=None, max_length=1000)


class ScenarioIn(BaseModel):
    scenario_id: str = ScenarioId


class InvestigationIn(ScenarioIn):
    use_llm: bool = False


class RunIn(ScenarioIn):
    side: Literal["A", "B"]


class Settings:
    def __init__(self):
        self.read_only = os.environ.get("DRIFTTRACE_READ_ONLY", "0") == "1"
        self.admin_token = os.environ.get("DRIFTTRACE_ADMIN_TOKEN", "")
        self.llm_cfg = LLMConfig.from_env()


def create_app(repo: Optional[Repository] = None, settings: Optional[Settings] = None) -> FastAPI:
    repo = repo or Repository()
    st = settings or Settings()
    app = FastAPI(title="DriftTrace API", version=__version__,
                  description="AI regression investigation platform. Synthetic scenarios; offline deterministic runs unless stated.")
    hits: dict[str, deque] = defaultdict(deque)
    llm_hits: deque = deque()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        rid = uuid.uuid4().hex[:12]
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
            return JSONResponse({"error": "payload_too_large", "request_id": rid}, status_code=413)
        if request.method == "POST":
            ip = request.client.host if request.client else "?"
            now = time.time()
            q = hits[ip]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= 30:
                return JSONResponse({"error": "rate_limited", "request_id": rid}, status_code=429, headers={"Retry-After": "60"})
            q.append(now)
        t0 = time.perf_counter()
        try:
            resp = await call_next(request)
        except Exception:  # never leak stack traces
            return JSONResponse({"error": "internal_error", "request_id": rid}, status_code=500)
        resp.headers["X-Request-ID"] = rid
        resp.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - t0) * 1000:.1f}"
        return resp

    def require_write(request: Request) -> None:
        if st.read_only:
            raise HTTPException(403, "write endpoints are disabled (read-only demo)")
        tok = request.headers.get("x-admin-token", "")
        if st.admin_token:
            if not hmac.compare_digest(tok, st.admin_token):
                raise HTTPException(401, "missing or invalid X-Admin-Token")
        elif (request.client.host if request.client else "") not in LOCAL_HOSTS:
            raise HTTPException(403, "writes are only accepted from localhost unless DRIFTTRACE_ADMIN_TOKEN is configured")

    def need(x, what: str):
        if x is None:
            raise HTTPException(404, f"{what} not found")
        return x

    @app.get("/health")
    def health():
        return {"status": "ok", "version": __version__, "read_only": st.read_only, "mode": "offline-deterministic (recorded artifacts)",
                "n_scenarios": len(repo.scenario_ids()), "llm": st.llm_cfg.public() | {"live": st.llm_cfg.is_live()}}

    @app.get("/versions")
    def versions():
        return {"versions": repo.versions()}

    @app.get("/versions/{version_id}")
    def version(version_id: str):
        return need(repo.version(version_id), "version")

    @app.get("/scenarios")
    def scenarios():
        return {"scenarios": repo.scenarios(), "note": "Visible scenario metadata only; ground-truth labels are not exposed."}

    @app.get("/scenarios/{scenario_id}")
    def scenario(scenario_id: str):
        b = need(repo.bundle(scenario_id), "scenario")
        return b["scenario"]

    @app.get("/runs/{run_id:path}")
    def run(run_id: str):
        return need(repo.run_set(run_id), "run")

    @app.get("/comparisons/{comparison_id}")
    def comparison(comparison_id: str):
        return need(repo.comparison(comparison_id), "comparison")

    @app.get("/investigations/{investigation_id}")
    def investigation(investigation_id: str):
        return need(repo.investigation(investigation_id), "investigation")

    @app.get("/investigations/{investigation_id}/trace")
    def inv_trace(investigation_id: str):
        inv = need(repo.investigation(investigation_id), "investigation")
        b = repo.bundle(inv["scenario_id"])
        cases = inv["regressed_cases"][:10]
        ta = {t["case_id"]: t for t in b["base"]["run_a"]["traces"]} if b else {}
        tb = {t["case_id"]: t for t in b["run_b"]["traces"]} if b else {}
        return {"investigation_id": investigation_id, "workflow": inv["workflow"], "evidence": inv["evidence"], "experiments": inv["experiments"],
                "case_traces": {c: {"A": ta.get(c), "B": tb.get(c)} for c in cases}}

    @app.post("/investigations/{investigation_id}/review")
    def review(investigation_id: str, body: ReviewIn, request: Request, _=Depends(require_write)):
        need(repo.investigation(investigation_id), "investigation")
        return repo.set_review(investigation_id, body.status, body.reviewer, body.note)

    @app.post("/comparisons", status_code=201)
    def create_comparison(body: ScenarioIn, _=Depends(require_write)):
        from drifttrace.benchmarking.scenarios import list_scenarios, materialize
        from drifttrace.comparison.regression import compare_runs
        sc = need(next((s for s in list_scenarios("dev") + list_scenarios("test") if s["scenario_id"] == body.scenario_id), None), "scenario")
        inp = materialize(sc)
        cid = f"CMP-LOCAL-{body.scenario_id}-{repo.count_items('comparison') + 1}"
        out = {"comparison_id": cid, "scenario_id": body.scenario_id, "regression": compare_runs(inp.cases, inp.run_a, inp.run_b).model_dump(),
               "provenance": "computed on request: offline-deterministic"}
        repo.put_item("comparison", cid, out)
        return out

    @app.post("/runs", status_code=201)
    def create_run(body: RunIn, _=Depends(require_write)):
        from drifttrace.benchmarking.scenarios import list_scenarios, materialize
        sc = need(next((s for s in list_scenarios("dev") + list_scenarios("test") if s["scenario_id"] == body.scenario_id), None), "scenario")
        inp = materialize(sc)
        rs = inp.run_a if body.side == "A" else inp.run_b
        out = rs.model_dump()
        out["run_set_id"] += f"|local-{repo.count_items('run') + 1}"
        repo.put_item("run", out["run_set_id"], out)
        return {"run_id": out["run_set_id"], "n_cases": len(rs.evaluations), "mode": rs.mode}

    @app.post("/investigations", status_code=201)
    def create_investigation(body: InvestigationIn, request: Request, _=Depends(require_write)):
        from drifttrace.benchmarking.scenarios import list_scenarios, materialize
        from drifttrace.investigation.engine import investigate
        sc = need(next((s for s in list_scenarios("dev") + list_scenarios("test") if s["scenario_id"] == body.scenario_id), None), "scenario")
        asst = None
        if body.use_llm:
            if not st.admin_token or not hmac.compare_digest(request.headers.get("x-admin-token", ""), st.admin_token):
                raise HTTPException(401, "live-LLM investigations require a configured DRIFTTRACE_ADMIN_TOKEN and matching X-Admin-Token")
            if not st.llm_cfg.is_live():
                raise HTTPException(409, "no live LLM provider configured on the server")
            now = time.time()
            while llm_hits and now - llm_hits[0] > 3600:
                llm_hits.popleft()
            if len(llm_hits) >= 5:
                raise HTTPException(429, "live-LLM investigation limit reached (5 per hour)")
            llm_hits.append(now)
            from drifttrace.llm import build_assistant
            asst = build_assistant(st.llm_cfg)
        inv = investigate(materialize(sc), llm=asst, investigation_id=f"INV-{body.scenario_id}-local-{repo.count_items('investigation') + 1}")
        out = inv.model_dump()
        repo.put_item("investigation", inv.investigation_id, out)
        return out

    return app


def get_app() -> FastAPI:  # uvicorn drifttrace.api.app:get_app --factory
    return create_app()
