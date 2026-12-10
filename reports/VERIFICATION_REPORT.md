# Verification report

Environment: Windows 11, Python 3.11.9, Git 2.54, Docker 29.9.3 (daemon running), Chrome via Playwright. Date: 2026-12-10. Commands are run from the repo root. "Verified" below means the command was actually executed in this session with the stated outcome.

## Verified
| # | Check | Command | Actual outcome |
|---|---|---|---|
| 1 | Reference KB prep, version creation | `build_base_version()` (via tests/benchmark) | 16 docs with sha256 checksums; fingerprint stable across rebuilds (`test_reproducible_fingerprint`) |
| 2 | Dev scenarios + held-out loading | `python scripts/run_benchmark.py --split all` | 8 dev + 16 held-out scenarios materialised and run; artifacts written to `data/sample_runs/` |
| 3 | Version A/B evaluation + regression detection | same | per-scenario regression reports (e.g. TST-S05: 8 regressed cases); denominators in `reports/INVESTIGATION_RESULTS.md` |
| 4 | Baseline + enhanced investigations, controlled reruns | same | held-out: enhanced 16/16 fully correct, both baselines 13/16 (71 controlled experiments in total) |
| 5 | Report generation | `python scripts/make_reports.py` | wrote `reports/INVESTIGATION_RESULTS.md` |
| 6 | Automated tests | `python -m pytest -o addopts="" -v` | **94 passed** in ~36 s (9 files; breakdown in `docs/TESTING.md`) |
| 7 | Hidden-label isolation | `tests/test_datasets_scenarios.py`, `tests/test_investigation.py::test_hidden_labels_not_needed` | pass: no `benchmarking` import / `ground_truth` string in investigator packages; investigation runs with ground-truth reads forbidden; visible scenario JSON has no label keys |
| 8 | API startup | `uvicorn drifttrace.api.app:get_app --factory --app-dir src --port 8077` (read-only) | `/health` → ok, 24 scenarios; `/docs` 200; `POST /comparisons` → 403; `INV-TST-S15-enhanced` → `inconclusive` |
| 9 | UI startup | `streamlit run app/app.py --server.port 8578` | HTTP 200, `/_stcore/health` → ok |
| 10 | UI rendering | Playwright (Chrome) `scripts/capture_screenshots.py` | all 7 pages loaded, 0 Streamlit exceptions; screenshots in `docs/screenshots/`; pages Overview, Investigation, Regression Cases, Trace Explorer, Benchmark Results were opened and inspected visually |
| 11 | Docker | `docker build -t drifttrace:local .` → `docker run -p 8601:8501` | build exit 0; UI HTTP 200 and `/_stcore/health` ok; container sees 24 scenarios; API variant in container: `/health` ok, `POST /comparisons` → 403 (read-only default) |
| 12 | LLM layer without credentials | `python scripts/live_smoke_test.py` | exit 2: "No live provider configured … Nothing was sent anywhere." (expected) |
| 13 | Secrets | regex scan for key-like strings; `git check-ignore` | none found outside test fixtures (`tests/test_llm.py` uses a fake key); `.env` absent and ignored; `data/runtime/` ignored |
| 14 | Exploratory probes | `python scripts/stress_probes.py` | 5 probes; results in `reports/stress_probes.json`, discussed in `reports/FAILURE_ANALYSIS.md` |

## NOT verified (and why)
* **Live LLM integration** (SUPERSEDED, see "Live LLM smoke test" at the end): originally no provider request had been made. Provider code is tested only against `httpx.MockTransport` / scripted mocks. No token usage or cost was measured. To run it: set `LLM_*` in a local `.env` (see README) then `python scripts/live_smoke_test.py`.
* **GitHub Actions**: `.github/workflows/ci.yml` exists; superseded: after pushing to GitHub the workflow ran once and both jobs (pytest, Docker build) succeeded: https://github.com/krishna26005-debug/drifttrace/actions/runs/48536910846. One run on one commit, Linux runner, Python 3.11.
* **Public deployment**: not performed (no account/authorization). No public URL exists or was opened.
* **OrbitDesk**: source not found; not integrated.
* `pip install -r requirements-dev.txt` on a clean venv and `pip install -e .` were not executed (dependencies were already installed). `requirements.txt` was exercised by the Docker build.
* Streamlit UI interactions beyond page load/scenario switch (e.g. submitting a review in a browser) were covered by `AppTest`/API tests, not by Playwright clicks.
* No load/performance or security penetration testing.

## Mode statement
All numbers are **offline deterministic** runs on **synthetic** data; the UI/API show **recorded** artifacts. No hosted or local live model was used.

## Live LLM smoke test (added later)
* Date: 2026-12-10. Command: `python scripts/live_smoke_test.py` with `LLM_PROVIDER=openai_compat`, `LLM_BASE_URL=http://localhost:11434/v1`, model `llama3.2:3b` (local Ollama, no API key, no cost).
* Result: verdict `identified` (deterministic, TST-S10); llm_status `ok`; 2 calls; 2287 input / 208 output tokens; validation_issues `[]`; 1 pair-test proposal; cost not computed (local, no pricing).
* This supersedes the earlier line "no real provider request was ever made" for the local provider only. **No hosted/paid API (Anthropic/OpenAI/Groq) was ever called.** One run, one scenario: it shows the provider path works end to end, not that the commentary is good. The generated summary was fluent but hedged ("relationship ... remains uncertain"); a 3B model's commentary quality was not evaluated.

## Live smoke test: hosted Gemini API (added later)
* Date: 2026-12-10. `python scripts/live_smoke_test.py` with `LLM_PROVIDER=openai_compat`, `LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/`, model `gemini-2.5-flash`; key supplied by the user in a local `.env` (never printed or committed).
* Result: verdict `identified` (deterministic, TST-S10); llm_status `ok`; 2 calls; 2675 input / 381 output tokens; validation_issues `[]`; 2 pair-test proposals; cost not computed (no pricing configured; free-tier status not verified).
* This is the first call to a hosted provider. The Anthropic-native and OpenAI endpoints were not tested; Gemini was reached only through the OpenAI-compatible path. One run, one scenario: it shows the path works, not that commentary is accurate. The summary stayed within recorded ids/numbers and added a hedge ("unverified pending broader cross-environment validation").

## Public deployment check (Streamlit Community Cloud)
* URL: https://drifttrace-26005.streamlit.app/. Checked 2026-12-10 with a fresh Chrome context (no cookies/sign-in) via Playwright. `curl` sees a 303 to a Streamlit auth handshake; a real browser ends on the app itself.
* Observed: Overview and Investigation render with the redesigned theme; the 3D evidence graph and Rotate/Pause buttons render; sidebar navigation to Investigation, Version Comparison, Benchmark Results, Trace Explorer and Methodology produced 0 Streamlit exceptions. Regression Cases was not re-checked on the live site. The animated rotation was not verified.
* **Gap found:** `DRIFTTRACE_READ_ONLY` was not set on the deployment: the sidebar lacked the "Read-only demo" caption and the Investigation page showed the review form (Reviewer field). No provider key is configured there (not checked by me; the app only reads one from the environment), so no paid calls are possible from the UI, but visitors could write review rows to the instance's ephemeral SQLite. Fix: add `DRIFTTRACE_READ_ONLY = "1"` under the app's Secrets, then re-verify.
* Hosting itself is the user's account; no uptime or load claims are made.

### Re-check after enabling read-only (2026-12-10)
* User added `DRIFTTRACE_READ_ONLY = "1"` to the app's Secrets. Fresh Chrome context via Playwright: sidebar shows "Read-only demo: writes disabled"; Investigation page shows the "disabled in the read-only" note and no Reviewer field; 0 Streamlit exceptions. The gap above is closed. Only the Overview/Investigation pages were re-checked.
