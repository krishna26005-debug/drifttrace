# Architecture

DriftTrace investigates *why the behavior of an AI application changed between two versions*. Everything below describes what is actually implemented.

```
Version A, Version B  (versioned records: documents+checksums, chunking, retrieval, prompt, generation, tools)
        │ same evaluation cases
        ▼
 run + trace both versions ──► case evaluation (answer / retrieval / citation / abstention / tool, kept separate)
        ▼
 changed-case detection (regression signals per case)      version diff → change units (doc, section, prompt, tool, unknown)
        ▼                                                          │
 static trace evidence (which unit's footprint matches?) ◄────────┘
        ▼
 reproduction checks: rerun recorded A and B configs ──► unrecorded factor? flag unreproducible cases
        ▼
 controlled reruns, per unit:  A + unit   (sufficiency)   and   B − unit   (necessity)         [2 repetitions each]
        ▼  (signals still unexplained)
 joint reruns for unit pairs
        ▼
 evidence assessment → hypotheses {supported within tested environment | weakened | inconclusive}
        ▼
 verdict {identified | partially_explained | inconclusive | no_regression} → report → human review (approve/reject/needs more evidence)
        ┆
        └─ optional LLM commentary (validated; never sets results)
```

## Intended user
An engineer who ships a RAG/agent application and needs to explain a behavior change after a knowledge-base, retrieval, prompt or tool change — and who wants evidence, not a story.

## Reference AI application (`src/drifttrace/reference_agent`)
* Fictional "Lumen Workspace" help center (**synthetic**): 16 base docs in `data/knowledge_base/base`, 14 variant docs in `variants/` (stale, modified, cosmetic, irrelevant) used by scenarios.
* Retrieval: in-process **BM25** over word-window chunks (`retrieval/bm25.py`, ties broken by chunk id → deterministic). Chunk ids `DOC#cN`.
* Generation: **deterministic extractive generator** — selects the highest-scoring question-matching sentences, round-robin across documents, cites chunk ids. *It is not an LLM.* Behavior flags (the "prompt policy": `abstain_on_weak_evidence`, `min_query_coverage`, `cite_sources`, `prefer_recent_docs`) mirror prompt instructions. The prompt *template text* is versioned and diffed, but offline it has no behavioral effect (live-LLM generation in the reference agent is **not implemented**).
* Tool: `service_status` (reads a synthetic fixture; can be disabled per version; can fail via an *unrecorded* environment flag used by one scenario).
* Every run produces a structured `RunTrace` (events with offsets, retrieved chunks with scores, tool calls, answer, citations, abstention, error, timing; token/cost fields stay `null` offline).

## Version model (`versioning/`)
`VersionRecord`: document ids + sha256 checksums + text, chunking, retrieval, generation, prompt (version, template, policy), tools, eval dataset version, git commit (if repo has commits), seed, run mode, timestamp. A section that is `None` means **not recorded** — the diff emits an `unknown:<section>` unit (untestable) instead of inferring "unchanged". `fingerprint()` hashes content ignoring ids/timestamps (reproducibility tests). `transplant()` copies one unit's state from one version to another — the basis for controlled reruns.

## Evaluation (`datasets/`, `evaluation/`, `comparison/`)
Versioned JSONL cases (dev 33 / held-out test 33, 10 categories). `pass` = behavior check only; retrieval/citation/abstention/tool reported separately; `error` and `unevaluable` excluded from pass-rate denominators and listed explicitly. `compare_runs` yields transitions (pass→fail, fail→pass, both, errors, unevaluable), flipped checks, regression types, category breakdown, latency.

## Investigation (`investigation/`, `experiments/`)
A single deterministic workflow (a plain-Python state machine with recorded steps) — **not** multiple agents. Attribution is at *(case, signal)* granularity so two causes hitting the same case are separated. Hypotheses carry supporting/contradicting evidence ids, controlled tests, limitations, next step. Budgets cap experiments and case executions; exhaustion yields `inconclusive`, never a guess.
Baselines (`baselines.py`): *diff-only* and *trace-heuristic* (no reruns).

## Hidden-label isolation (`benchmarking/`)
Scenario files visible to humans/UI contain only recorded change ops. Ground truth (`benchmarks/ground_truth/`, including *hidden* ops like unrecorded environment faults or dropped metadata) is read only by `drifttrace.benchmarking`. The investigator receives `InvestigationInput` (`investigation/inputs.py`). Tests enforce: no import of `benchmarking` in the investigator packages, no `ground_truth` string in them, and the investigation runs with ground-truth reads forbidden.

## LLM layer (`llm/`)
Provider interface with Anthropic Messages API, OpenAI-compatible (OpenAI/Groq/**local Ollama**) and a scripted mock. Timeouts, bounded retries with exponential backoff / `Retry-After`, per-investigation call budget, token-usage capture; cost only when pricing is configured (labeled *estimate*). Output validation: pydantic schemas, unit/evidence id checks, number whitelist, over-claim regex; failure ⇒ deterministic fallback summary. Verdicts never depend on the model. See `docs/SECURITY_AND_PRIVACY.md` for what is sent to a provider.

## Storage / API / UI
* `storage/repository.py`: committed artifacts (`data/sample_runs`) for reads; SQLite (`data/runtime`, git-ignored) for locally created items and human reviews.
* `api/app.py`: FastAPI (see `API_GUIDE.md`). `app/`: Streamlit, 7 pages, reads the same repository.

## Operating modes
| Mode | What runs | Status here |
|---|---|---|
| Offline deterministic | agent, evaluation, reruns, investigator, baselines | **works; all reported numbers** |
| Recorded | precomputed artifacts shown by UI/API | **works; public demo design** |
| Local live model | LLM commentary via Ollama / OpenAI-compat | implemented, **mock-tested only** |
| Hosted live model | Anthropic / OpenAI-compat with key | implemented, **not tested live (no credentials)** |

## Deployment boundaries
Public demo = read-only recorded results, no visitor key, no write path to paid models. Live inference stays local/authenticated. See `DEPLOYMENT.md`.
