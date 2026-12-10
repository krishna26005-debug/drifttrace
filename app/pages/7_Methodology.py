import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit as st
from components import ui

ui.setup("Methodology & Limitations")
st.markdown("""
### What is real and what is synthetic
| Item | Nature |
|---|---|
| Knowledge base (fictional "Lumen Workspace" help center, 16 docs + 14 variant docs) | **Synthetic** |
| Evaluation cases (33 development + 33 held-out) | **Synthetic, author-written**; not an industry benchmark |
| Reference agent | **Deterministic extractive** generator over BM25 retrieval — *not* an LLM |
| Scenarios (8 development + 16 held-out) | **Synthetic injected changes** with author-assigned ground truth |
| Results shown | **Recorded offline-deterministic runs** (no model calls) |

### Pipeline
Version A + Version B → same cases → traces → changed-case detection → candidate hypotheses → controlled reruns
(add unit to A / revert unit in B, then pairs) → evidence assessment → human-reviewable report.

### Evaluation rules
* *Pass* = behavior check only. Retrieval, citation, abstention and tool checks are reported **separately**.
* A citation ID is not evidence that the passage supports the claim; valid structure is not correctness.
* Cases the annotator marked ambiguous are **unevaluable** and excluded from pass rates (counted explicitly).

### Causal interpretation
* A hypothesis is *supported within the tested environment* only when both directions of a controlled rerun agree. That is evidence, **not proof** of a real-world root cause.
* *Weakened* = no effect in either direction. *Inconclusive* = untestable (missing metadata), one-directional, unreproducible (unrecorded factor), or out of budget.
* Units are tested at document / config-section granularity; pairs are the largest combination tested.

### Benchmark splits and hidden labels
Development cases/scenarios were used while building. Held-out ones were evaluated after the investigator logic was frozen (metric definitions pre-written). Ground truth is stored apart and never read by the investigator (enforced by tests).

### Models, providers, privacy
""")
cfg = ui.llm_status()
st.markdown(f"* Live LLM provider in this process: **{'configured' if cfg['live'] else 'not configured (offline mode)'}** — provider `{cfg['provider']}`; API key configured: `{cfg['api_key_configured']}` (the key itself is never displayed).")
st.markdown("""
* The LLM layer (when enabled locally) only writes *commentary* and proposes joint tests; IDs/numbers are validated and it can never change a verdict. If validation fails the system falls back to a deterministic summary.
* When enabled, **version-diff metadata, case IDs and evidence summaries** are sent to the configured third-party provider — not knowledge-base documents, user questions or secrets. Local models (Ollama) keep data on the machine.
* The public demo has no write path to paid models and requires no visitor key.

### Known limitations
Synthetic data; same author for agent, cases, scenarios and investigator; small *n*; lexical pass/fail criteria; offline determinism (no nondeterministic live-model statistics); pair-level combinations only; baselines cannot abstain, which disadvantages them on inconclusive scenarios by design.
""")
