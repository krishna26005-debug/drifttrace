# Security and privacy

No compliance standard is claimed; no formal security assessment was performed.

## Data
* Public demo data is **fictional/synthetic**. No private documents are committed (`.gitignore`, `.dockerignore`).
* Traces keep 240-char passage snippets and answers; secrets are never written to traces or reports. Offline runs carry no prompts to external services.

## Secrets
* Provider key only via `LLM_API_KEY` env var or a git-ignored `.env`. `.env.example` has placeholders only. `LLMConfig.api_key` is `repr=False`; `public()` exposes only `api_key_configured`. Provider exceptions never echo the key (tested). Never paste keys into chat; never put them in the repo, journal or reports.
* Hosting: set secrets in the platform's secret manager (Streamlit Cloud *Secrets*, Render/Spaces *Environment variables*), not in files.

## What is sent to a third-party model provider (only if you enable one)
Version-diff metadata (change-unit ids and leaf values, truncated), case ids, evidence summaries (include chunk ids, check names, counts), hypothesis results. **Not sent:** knowledge-base document text, user questions, answers, API keys. Prompt-template diffs can contain template text (truncated). With a local model (Ollama, `LLM_BASE_URL=http://localhost:11434/v1`) nothing leaves the machine.

## Untrusted content
Retrieved passages and evidence strings are treated as data. The system prompt says so, and model output is constrained by validation: unknown unit/evidence ids are dropped, numbers not present in recorded facts and over-claims of causal certainty cause fallback. The model cannot change a verdict because verdicts are computed before the model is consulted.

## Service hardening
Read-only mode, admin token, loopback-only writes by default, rate limits, body-size cap, input validation, generic 500s, no arbitrary code execution (scenario ops are a closed vocabulary; scenario ids are regex-validated).

## Budgets
Controlled reruns: max experiments and case executions. LLM: max calls per investigation (default 3), output-token cap, timeout, bounded retries. No endpoint lets anonymous users trigger paid calls.

## Residual risks
In-memory rate limiting resets on restart and is per-process; the SQLite file is unencrypted; `X-Admin-Token` over plain HTTP is only safe on localhost or behind TLS; the Streamlit read-only flag is an environment convention — a host that forgets to set `DRIFTTRACE_READ_ONLY=1` would let visitors write reviews to its local SQLite (low impact, no paid calls).
