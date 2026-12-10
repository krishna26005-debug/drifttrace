# DriftTrace — AI Regression Investigation & Reliability Platform

DriftTrace answers: **"Why did my AI application's behavior change between version A and version B — and how sure are we?"**
It runs the same evaluation cases against both versions, finds the cases that changed, proposes candidate explanations from the version diff and traces, then runs **controlled reruns** (add one change to A / revert one change in B) to decide which explanations the evidence **supports, weakens, or cannot decide**. It can answer *"Inconclusive — more evidence is required."*

> **Honesty box.** Everything here runs on a **synthetic** knowledge base ("Lumen Workspace" help center), **author-written** evaluation cases and **injected** regressions, using a **deterministic extractive reference agent (not an LLM)**. Reported results are **offline deterministic / recorded**; no live-model numbers exist (no provider credentials were available). The investigator measures recovery of *injected* changes — **not** real-world root-cause accuracy.
> **OrbitDesk was not available; it was not integrated.** **Deployed on Streamlit Community Cloud:** https://drifttrace-26005.streamlit.app/ (checked reachable from a fresh browser session on 2026-12-10; it serves recorded offline results, no live model). Read-only mode was **not** enabled at that check, so the review form was visible; see `reports/VERIFICATION_REPORT.md`. GitHub Actions: one run on the pushed commit passed (test job + Docker build): https://github.com/krishna26005-debug/drifttrace/actions/runs/48536910846

| Screenshot (real, captured from the running app) | |
|---|---|
| ![overview](docs/screenshots/01_overview.png) | ![investigation](docs/screenshots/04_investigation.png) |
| ![regression cases](docs/screenshots/03_regression_cases.png) | ![trace explorer](docs/screenshots/05_trace_explorer.png) |

More: `docs/screenshots/` (all 7 pages). Public demo link: **none (not deployed)**. GitHub link: **none (no remote configured)**.

## Main features
* Versioned reference support agent (documents+checksums, chunking, BM25 retrieval, prompt policy, generation, tools) with structured traces.
* Version diff into *change units*; missing metadata reported as **unknown**, never inferred.
* Same-case regression detection with separate answer / retrieval / citation / abstention / tool / latency measures and explicit denominators.
* Investigation workflow: static trace evidence → reproduction checks → single-unit reruns in both directions → pair reruns → hypotheses with evidence ids → verdict → human review.
* Two baselines (diff-only, trace-heuristic) and a held-out scenario benchmark with hidden ground truth kept out of the investigator.
* FastAPI service, 7-page Streamlit UI, SQLite for reviews, Docker, GitHub Actions workflow.
* Live LLM provider layer (Anthropic, OpenAI-compatible incl. local Ollama) for *commentary only*: validated, budgeted, with deterministic fallback. **Mock-tested, plus one live smoke run each against local Ollama (llama3.2:3b) and a hosted API, Google Gemini via its OpenAI-compatible endpoint (gemini-2.5-flash; 2 calls, status ok); see `reports/VERIFICATION_REPORT.md`. Anthropic and OpenAI endpoints were not tested.**

## How it works (flow)
`Version A, Version B → same cases → run+trace → changed-case detection → candidate hypotheses → controlled reruns → evidence assessment → human-reviewable report` (details: `docs/ARCHITECTURE.md`).

* **Reference agent** — extractive generator over BM25; abstains on weak evidence; can call a status tool; every run traced.
* **Version tracking** — `VersionRecord` + `diff_versions` + `transplant` (`src/drifttrace/versioning`).
* **Regression detection** — `compare_runs`: pass→fail, fail→pass, both, errors, unevaluable; per-category counts.
* **Controlled-rerun methodology** — a unit is *supported within the tested environment* only if adding it to A reproduces **and** reverting it in B removes the regression signal; one direction ⇒ inconclusive; no effect ⇒ weakened; unreproducible from recorded config ⇒ unrecorded factor flagged. Assumptions are stored on each experiment.
* **Benchmark design** — dev (33 cases, 8 scenarios) vs held-out (33 cases, 16 scenarios); metrics fixed in `docs/EVALUATION_METHODOLOGY.md` before the held-out run.

## Actual results (offline deterministic, synthetic) — from `reports/INVESTIGATION_RESULTS.md`
Held-out: 16 scenarios (13 expect *identified*, 2 *inconclusive*, 1 *no regression*).

| Method | Fully correct | Identified-type (n=13) | Inconclusive (n=2) | Unsupported causal claims |
|---|---|---|---|---|
| Baseline: diff only | 13/16 | 12/13 | 0/2 | 5 |
| Baseline: trace heuristic | 13/16 | 12/13 | 0/2 | 0 |
| DriftTrace (controlled reruns) | **16/16** | 13/13 | 2/2 | 0 |

Read this carefully: 10 of 16 held-out scenarios are single-change (any method gets them right); the enhanced method's edge on identified scenarios is **one scenario**; its real differentiator is *being able to say inconclusive* — which the baselines structurally cannot. 16/16 is a ceiling effect on author-designed scenarios, not evidence of real-world accuracy. Base-version case pass rate: dev 29/31 evaluable, test 27/31 (2 ambiguous cases per split excluded as unevaluable). Failures and limits: `reports/FAILURE_ANALYSIS.md`.

## Real-data run (MkDocs docs, offline)
Besides the synthetic benchmark, the pipeline was run on real MkDocs documentation (1.5.0 vs 1.6.0, BSD-2-Clause):
5 observed regressions on 24 author-written questions were attributed to 3 changed docs. The agent is still the
deterministic extractive one, there is no ground-truth label, and the questions are selection-biased toward changed docs.
Details and caveats: `reports/REAL_DATA_RESULTS.md`.
A larger follow-up (6 consecutive MkDocs release pairs, 523 template-generated questions, structural labels, no human labels) is in `reports/REAL_DATA_LARGE_RESULTS.md`: 36 regressions, 35 explained by supported hypotheses; precision numbers there are lower bounds, not accuracy claims.

## Offline vs live modes
| Mode | Status |
|---|---|
| Offline deterministic (all reported numbers) | ✅ works |
| Recorded artifacts (what UI/API show) | ✅ works |
| Local live model (Ollama via `openai_compat`, llama3.2:3b) | mock-tested + one live smoke run (2 calls, ok) |
| Hosted live model: Gemini 2.5 Flash via OpenAI-compatible endpoint | mock-tested + one live smoke run (2 calls, ok); Anthropic/OpenAI endpoints **not run** |
A Claude Code subscription is **not** an API credential; you need a provider API key (or a local model).

## Setup (Windows, from the repo root)
```powershell
python -m venv .venv ; .\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m pytest                                   # 94 tests, no network/API key needed
python scripts/run_benchmark.py --split all        # regenerates data/sample_runs (offline)
python scripts/make_reports.py                     # regenerates reports/INVESTIGATION_RESULTS.md
streamlit run app/app.py                           # UI  -> http://localhost:8501
python -m uvicorn drifttrace.api.app:get_app --factory --app-dir src --port 8000   # API -> /docs
```
Read-only demo mode: `$env:DRIFTTRACE_READ_ONLY="1"`.

### Optional: live LLM commentary (local only)
```powershell
copy .env.example .env          # then edit .env locally; never commit it; never paste keys into chat
# anthropic:      LLM_PROVIDER=anthropic     LLM_MODEL=<model id>  LLM_API_KEY=<your key>
# local Ollama:   LLM_PROVIDER=openai_compat LLM_MODEL=<ollama model> LLM_BASE_URL=http://localhost:11434/v1
python scripts/live_smoke_test.py   # ≤ 2 model calls; prints provider/model/validation/usage (never the key)
```
Data sent to a provider: version-diff metadata, case ids, evidence summaries — not KB documents or questions (`docs/SECURITY_AND_PRIVACY.md`).

## API (`docs/API_GUIDE.md`)
`GET /health /versions /scenarios /runs/{id} /comparisons/{id} /investigations/{id} /investigations/{id}/trace`; write-gated `POST /runs /comparisons /investigations /investigations/{id}/review`. Public mode is read-only.

## Docker
```
docker build -t drifttrace . && docker run -p 8501:8501 drifttrace      # read-only recorded demo UI
```
Built and run locally (UI health OK, API returns 403 on POST in read-only mode).

## Testing, deployment, security
`docs/TESTING.md` · `docs/DEPLOYMENT.md` · `docs/SECURITY_AND_PRIVACY.md` · `reports/VERIFICATION_REPORT.md` (actual commands and outcomes).

## Limitations
Synthetic data; same author for agent/cases/scenarios/investigator; small n; lexical pass/fail criteria; deterministic agent (no nondeterminism statistics); singles and pairs only; section-level granularity (can't exonerate individual leaves of a section — probe P1); baselines can't abstain; reference agent has no live-LLM generation; only single-scenario smoke runs (local Ollama and Gemini), LLM commentary quality not evaluated; not deployed.

## Future improvements
Leaf-level units; triple combinations; statistical decision rule for nondeterministic live agents; live-LLM reference agent; a larger real-data study with independent labels; OTel traces; hosted demo.

## Attribution
Knowledge base, cases and scenarios: written for this project (synthetic, fictional company). No third-party datasets or model outputs are included. Libraries: FastAPI, Pydantic, Streamlit, Plotly, httpx, pandas, pytest, python-dotenv.
