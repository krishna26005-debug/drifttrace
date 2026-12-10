"""Budget-conscious live LLM smoke test (2 model calls max). Requires LLM_* settings in the environment or .env.

  python scripts/live_smoke_test.py            # runs TST-S10 with the configured provider
Prints provider/model/success/validation/usage. The API key is never printed.
"""
import _bootstrap  # noqa: F401
import json, sys
from drifttrace.benchmarking.scenarios import list_scenarios, materialize
from drifttrace.investigation.engine import investigate
from drifttrace.llm import build_assistant
from drifttrace.llm.config import LLMConfig

cfg = LLMConfig.from_env()
print("config:", json.dumps(cfg.public()))
asst = build_assistant(cfg)
if asst is None:
    print("No live provider configured (LLM_PROVIDER=none or missing key/base URL). Nothing was sent anywhere.")
    print("Set LLM_PROVIDER, LLM_MODEL, LLM_API_KEY in .env (see .env.example) and rerun.")
    sys.exit(2)
asst.cfg  # budget is enforced by the assistant
sc = [s for s in list_scenarios("test") if s["scenario_id"] == "TST-S10"][0]
print("NOTE: sending version-diff metadata, case IDs and evidence summaries (not KB documents or questions) to", cfg.provider)
rep = investigate(materialize(sc), llm=asst)
l = rep.llm
print(json.dumps({"verdict": rep.verdict, "llm_status": l.status, "provider": l.provider, "model": l.model, "calls": l.calls, "usage": l.usage,
                  "validation_issues": l.validation_issues, "n_proposals": len(l.proposals), "summary": l.summary}, indent=1))
sys.exit(0 if l.status == "ok" else 1)
