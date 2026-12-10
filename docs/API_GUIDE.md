# API guide

Run locally: `python -m uvicorn drifttrace.api.app:get_app --factory --app-dir src --port 8000` → interactive docs at `http://127.0.0.1:8000/docs`.

| Method & path | Purpose | Notes |
|---|---|---|
| `GET /health` | status, read-only flag, scenario count, LLM config (**no key**) | |
| `GET /versions`, `GET /versions/{id}` | versions with missing sections / full record | |
| `GET /scenarios`, `GET /scenarios/{id}` | visible scenario metadata | ground-truth labels are never exposed |
| `GET /runs/{run_id}` | a run set (traces + evaluations); id like `RS\|V-BASE\|test\|recorded\|r0` | |
| `GET /comparisons/{id}` | `CMP-<scenario>`: version diff + regression report | |
| `GET /investigations/{id}` | `INV-<scenario>-enhanced` / `-baseline-diff-only` / `-baseline-trace-heuristic` | hypotheses, evidence, experiments, review status, LLM section, timing |
| `GET /investigations/{id}/trace` | workflow, evidence, experiments, A/B traces of regressed cases | |
| `POST /comparisons` `{scenario_id}` | compute a comparison on request (offline) | write-gated |
| `POST /runs` `{scenario_id, side: A\|B}` | execute a recorded configuration (offline) | write-gated |
| `POST /investigations` `{scenario_id, use_llm}` | run an investigation; `use_llm` needs admin token + live provider | write-gated, ≤5 live-LLM runs/hour |
| `POST /investigations/{id}/review` `{status, reviewer, note}` | human review: `approved` \| `rejected` \| `needs_more_evidence` | write-gated |

## Access control
* `DRIFTTRACE_READ_ONLY=1` → every POST returns 403 (public demo).
* Otherwise POST requires loopback origin, or `X-Admin-Token` equal to `DRIFTTRACE_ADMIN_TOKEN` when that variable is set (constant-time compare).
* Live-LLM investigations always require the admin token and a configured provider.
* 30 POSTs/minute/IP, 16 KB body cap (413), no stack traces (`{"error":"internal_error","request_id":…}`), pydantic input validation (422).

## Example
```
curl http://127.0.0.1:8000/investigations/INV-TST-S11-enhanced
curl -X POST http://127.0.0.1:8000/investigations/INV-TST-S11-enhanced/review -H "content-type: application/json" -d '{"status":"approved","reviewer":"alice","note":"matches my reading of the diff"}'
```
Responses carry version ids, run ids, changed cases, configuration differences, hypotheses with evidence references, controlled-experiment results, review status, workflow timings, and LLM metadata (model, calls, usage) when applicable. `X-Response-Time-ms` and `X-Request-ID` headers are added.
