# Testing

Run: `python -m pytest` (≈ 35 s; no network, no API key). **99 tests passed** in the latest local run (94 at the original freeze; 5 added for the real-data runs) (Windows, Python 3.11.9). GitHub Actions: workflow in `.github/workflows/ci.yml` ran once on GitHub (Linux, Python 3.11) and passed: https://github.com/krishna26005-debug/drifttrace/actions/runs/48536910846

| File | Tests | Covers |
|---|---|---|
| `test_versioning.py` | 10 | creation, checksums, add/remove/modify diff, config/prompt/tool diff, **missing metadata ⇒ unknown, not changed**, transplant isolation, op validation, fingerprint reproducibility |
| `test_reference_agent.py` | 12 | chunker, retrieval + source refs, abstention, versioned policy, tool ok/unavailable/error, version-specific top-k, stale doc effect, incomplete version, execution error captured, determinism |
| `test_datasets_scenarios.py` | 12 | unique ids, **split separation**, category coverage, **hidden-label isolation** (AST import scan, forbidden keys, visible-file leak check), scenario reproducibility, multi-change/inconclusive presence, ground-truth ids valid |
| `test_regression.py` | 7 | pass→fail, fail→pass, secondary-check regressions, error vs unevaluable, **denominators**, category breakdown, "valid structure ≠ correct", citation ≠ support |
| `test_investigation.py` | 13 | schema, **evidence-id resolution**, supported/weakened split, no-regression, inconclusive (metadata, environment), joint (interaction + redundancy), same-case multi-cause, experiment bookkeeping, **budget exhaustion ⇒ inconclusive**, runner isolation, baselines, runs with ground-truth reads forbidden |
| `test_llm.py` | 15 | request shape, usage, **invalid key (no retry, no key in error)**, 429 retry/backoff/`Retry-After`, outage, timeout, bad response, **key never exposed**, valid mock integration (verdict unchanged), cost only with pricing, invalid ids dropped, invented numbers/over-claim ⇒ fallback, provider failure ⇒ offline result, call budget |
| `test_api.py` | 11 | health, listing, no ground-truth leakage, comparison/investigation/trace retrieval, 404 without traces, validation (422), read-only 403, review round trip, admin token, LLM gating, payload limit/500 hiding, rate limit |
| `test_ui.py` | 12 | each page renders with **no visitor credentials**, entry point, scenario switch + inconclusive label, "Recorded results" label everywhere, missing-artifact message, read-only disables review |
| `test_reproducibility.py` | 2 | committed benchmark artifacts equal a fresh run (runtime fields ignored); investigations are repeat-identical |

## Not covered / not done
* No test against a live LLM provider (none available). The mock tests verify our handling of HTTP statuses and malformed output, not real provider behavior.
* UI tests use Streamlit `AppTest` (no JS); visual checks were manual via Playwright screenshots (`scripts/capture_screenshots.py`).
* `pip install -e .` packaging path not exercised.
* Load/performance testing not done.
