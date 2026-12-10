# Deployment

**Status: deployment-ready, NOT publicly deployed.** No hosting account/authorization was available in this session and no public URL was opened or verified.

## Recommended: Streamlit Community Cloud (free) — read-only recorded demo
1. Create a GitHub repo and push (the working tree is initialised with `git init` but nothing is committed):
   ```
   git add -A && git commit -m "DriftTrace initial import"
   git branch -M main
   git remote add origin https://github.com/<you>/drifttrace.git
   git push -u origin main
   ```
2. share.streamlit.io → *New app* → repo `<you>/drifttrace`, branch `main`, **main file `app/app.py`**, Python 3.11/3.12.
3. *Advanced settings → Secrets*: `DRIFTTRACE_READ_ONLY = "1"` (top-level secrets become environment variables). No API key is needed or should be added.
4. Open the URL; verify: Overview shows "Recorded results / Offline deterministic / No live LLM" badges; Investigation (`TST-S11`) shows supported + weakened hypotheses; `TST-S15` and `TST-S16` show *Inconclusive*; review controls say disabled.
5. Only then put the URL in the README.

## Alternative: Docker (Hugging Face Spaces "Docker" SDK, Render, Fly.io)
`docker build -t drifttrace . && docker run -p 8501:8501 drifttrace` (defaults to read-only). Spaces expects port 7860: `-e PORT=7860`. API variant: `docker run -p 8000:8000 drifttrace sh -c "uvicorn drifttrace.api.app:get_app --factory --app-dir src --host 0.0.0.0 --port 8000"`.

## Storage behavior
* The demo reads committed JSON in `data/sample_runs` (≈ read-only, immutable per deploy).
* SQLite (`data/runtime/drifttrace.sqlite`) is created on demand for reviews/local items. Hosting filesystems are typically **ephemeral**: contents are lost on restart/redeploy. Persistence across restarts was **not** verified and must not be assumed.

## Enabling live LLM commentary (local or private deployment only)
1. `copy .env.example .env`, edit locally: `LLM_PROVIDER=anthropic`, `LLM_MODEL=…`, `LLM_API_KEY=…` (or `openai_compat` + `LLM_BASE_URL`). On a host, use its secret manager.
2. `python scripts/live_smoke_test.py` (≤2 model calls). 3. For the API: set `DRIFTTRACE_ADMIN_TOKEN` and call `POST /investigations` with `use_llm=true` and `X-Admin-Token`.
Do **not** enable this on the public read-only demo.

## Troubleshooting
| Symptom | Fix |
|---|---|
| "No benchmark artifacts found" | `python scripts/run_benchmark.py` (regenerates `data/sample_runs`) |
| `ModuleNotFoundError: drifttrace` | run from repo root; scripts/app add `src` to `sys.path`; or `pip install -e .` |
| Streamlit `width="stretch"` error | upgrade: `pip install -U "streamlit>=1.50"` |
| Port in use | `--server.port 8600` / `--port 8100` |
| 403 on POST | read-only mode or missing `X-Admin-Token` |
| LLM `fallback` status | read `validation_issues` in the investigation's `llm` section; check key/model/timeouts |
