# Project journal

(Never contains secrets. Times are local.)

## Environment (2026-12-10)
* Windows 11, Python 3.11.9, Git 2.54, Docker 29.9.3 (daemon reachable). Node not installed.
* No LLM credentials in environment (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GOOGLE_API_KEY`, `GEMINI_API_KEY`, `GROQ_API_KEY`, `LLM_API_KEY` all unset). Ollama not installed.
* OrbitDesk source: **not found** on the machine. Reference agent was built inside this project; **no OrbitDesk integration is claimed.**
* Workspace was empty; not a git repo before this work (`git init` run; nothing committed by the assistant).
* Installed already: fastapi, uvicorn, pydantic 2, httpx, pandas, plotly, streamlit, pytest, python-dotenv.

## Phase log

### Phase 1-8 (build core) 
* Built: synthetic KB (16 base docs + 14 variant docs), versioning/diff/transplant, BM25 retrieval, deterministic extractive reference agent, trace schema, evaluation checks, regression comparison, controlled-rerun runner, investigation engine, two baselines, scoring.
* Dataset: `drifttrace-cases-v1`: 33 dev + 33 held-out cases; 8 dev + 16 held-out scenarios.
* Base-version calibration on dev cases: 29/31 evaluable pass (DEV-007, DEV-012 fail in base). Test cases: 27/31 evaluable pass (TST-004, TST-007, TST-012, TST-032 fail in base). Failing base cases were kept (not tuned away) except two wording fixes (DEV-006, DEV-018) and a real stemmer fix (`cancellation`->`cancel`).
* Problems found & fixed during dev: (1) DEV-S02 targeted a doc no dev case covered -> retargeted to KB-BIL-003; (2) TST-S13 first design was not a real interaction (stale doc alone broke the case) -> replaced after a pair search (max_sentences=2 + stale API doc; TST-005 fails only jointly); (3) investigator attributed whole cases, so two causes hitting the same case were both "partial" (DEV-S08) -> switched to (case, signal) attribution.

### Pre-registration (held-out freeze)
* Metric definitions: docs/EVALUATION_METHODOLOGY.md section 5, written before the first held-out run.
* Investigator code hash at freeze (engine+static_evidence+baselines+controlled+scoring+diff, sha256 prefix): `e0f24c76767e3351`.
* Any change to investigator logic after the first held-out run will be logged below with the reason.

### Held-out run #1 and post-freeze changes
* First full held-out run executed after the freeze: enhanced 16/16 fully correct, trace-heuristic baseline 13/16, diff-only 13/16 (see reports/INVESTIGATION_RESULTS.md for definitions/denominators).
* Post-freeze change (text only): verdict sentence formatting (`['H-001']` -> `H-001`) in `investigation/engine.py`. Logic unchanged; benchmark regenerated; held-out (test) split: every metric except runtime verified identical to the pre-change summary (the pre-change summary file contained only the test split, so the dev split was not diffed; dev verdicts were re-printed and unchanged).
* Post-freeze refactor: `InvestigationInput` moved to `investigation/inputs.py` so the investigator package imports nothing from `benchmarking` (isolation test tightened). Done before the first held-out run? **No — it was done after**; behavior unchanged (tests + identical outputs).
* Post-freeze change #2 (text only): verdict reason now states when the rerun budget was exhausted (found via stress probe P4). Logic unchanged; benchmark regenerated.

### Phase log (summary)
| Phase | Status | Notes |
|---|---|---|
| 1 Architecture/acceptance | done | docs/ARCHITECTURE.md, docs/EVALUATION_METHODOLOGY.md |
| 2 Reference agent | done | BM25 + extractive generator + tool; synthetic KB; no live generation |
| 3 Version tracking | done | `VersionRecord`, diff, transplant, unknown-metadata handling |
| 4 Dataset | done | 33 dev + 33 held-out cases; 2 unevaluable per split; manual inspection of base failures (see FAILURE_ANALYSIS) |
| 5 Scenarios | done | 8 dev + 16 held-out; ground truth separated; inconclusive + decoy + interaction + redundancy |
| 6 Traces | done | `RunTrace` with events, retrieval, tools, citations, timing; token/cost null offline |
| 7 Regression detection | done | transitions, flipped checks, denominators, categories |
| 8-9 Investigation + controlled reruns | done | single workflow, (case,signal) attribution, pairs, budgets |
| 10 Baseline/evaluation | done | 3 methods; reports generated from artifacts |
| 11 API | done | 13 routes; read-only mode |
| 12 UI | done | 7 pages; screenshots captured and inspected |
| 13 Security/privacy | done | docs + code controls; no assessment claimed |
| 14 Testing | done | 94 tests passing locally; Docker built/run; CI: 1 run passed on GitHub (https://github.com/krishna26005-debug/drifttrace/actions/runs/48536910846) |
| 15 Deployment | deployed on Streamlit Community Cloud (user-created); reachable 2026-12-10; read-only enabled and re-verified | see VERIFICATION_REPORT |
| LLM addendum | implemented, mock-tested, mock-tested + live smoke runs on local Ollama llama3.2:3b and hosted Gemini 2.5 Flash (OpenAI-compat endpoint) | no API credentials |

Commands of note: `python scripts/run_benchmark.py --split all`, `python scripts/make_reports.py`, `python -m pytest`, `docker build -t drifttrace:local .`.
Bugs found by tests/probes and fixed: stemmer double-letter (`cancellation`), investigator-import isolation, over-claim regex (literal backspace chars from a bad patch), per-case vs per-signal attribution, missing budget wording, base KB doc-count typo in docs (16, not 18).
Remaining blockers: no LLM credentials; no hosting/GitHub authorization; OrbitDesk source absent.

### Real-data run (MkDocs 1.5.0 -> 1.6.0)
* Added `scripts/real_data_prepare.py`, `scripts/run_real_data.py`, `benchmarks/real/mkdocs_cases.jsonl` (24 cases, author-written, no ground truth), `tests/test_real_data.py` (4 tests; suite now 98 passing).
* Result: A 20/24, B 15/24; 5 pass->fail attributed to the 3 changed docs; verdict identified. See `reports/REAL_DATA_RESULTS.md`.
* Cleaner bugs found and fixed along the way (underscore stripping; lost `` in replacements). Cases not edited to fit results. Investigator code unchanged.
* Still no LLM used, no live calls.

### Larger real-data run (MkDocs, 6 release pairs, 523 template-generated cases)
* Scoring rules pre-registered in `scripts/run_real_data_multi.py` before the first run; investigator unchanged. Result: 36 pass->fail, 35 explained; micro P/R vs structural gold: enhanced 0.55/1.00, diff-only 0.28/1.00, trace-heuristic 0.55/0.67 (precision is a lower bound; gold is incomplete). See `reports/REAL_DATA_LARGE_RESULTS.md`.
* Caveats: one project, structural labels, no human labels, extra predicted units not hand-verified.
