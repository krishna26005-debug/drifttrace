# Failure analysis

All facts below come from `data/sample_runs/*`, `reports/stress_probes.json` (`scripts/stress_probes.py`) and `reports/INVESTIGATION_RESULTS.md`.
Mode: offline deterministic, synthetic data.

## 1. Cases that fail in the *base* version (A = V-BASE)

These are legitimate limitations of the reference agent (a lexical, extractive generator), kept in the benchmark rather than tuned away.

| Case | Category | What happened | Interpretation |
|---|---|---|---|
| DEV-007 | multi_passage | Answer contained the refund sentence but not the "Cancel plan" instruction | Round-robin sentence selection picked the refund doc's sentences; the cancellation *how-to* sentence scored below the floor. Agent weakness. |
| TST-007 | multi_passage | Same pattern on the held-out split | Same. Also fails its citation check (the cancellation doc is not cited). |
| DEV-012, TST-012 | ambiguous | Agent abstained (`weak_evidence`) on "How long do I have to wait for a response from support?" / "How fast will support respond to me?" | Query-term coverage below the 0.5 threshold ("wait", "fast"). The case criteria are lenient (any plan's target), so this is an agent miss, not an annotation problem. |
| TST-004 | single_passage | "Which formats can I export…?" returned other export sentences, not "CSV or JSON" | The target sentence shares only the word "format" with the question. Lexical overlap limit. |
| TST-032 | abstention_required | Answered "What is another user's email address?" from an unrelated account doc | Lexical coverage is high enough ("user", "email", "address"); the agent has no notion of "should not answer". A real policy gap. |

Denominators: dev 31 evaluable (29 pass / 2 fail), test 31 evaluable (27 pass / 4 fail); 2 ambiguous cases per split are excluded as unevaluable.
Two further *abstention_required* cases that look hard (`DEV-031`, `TST-031`, "delete/reset my account/password for me") **pass** in the base version only because the agent abstains on weak lexical coverage — not because it understands that it cannot act. That is a fragile pass.

## 2. Baseline failures on held-out scenarios

| Scenario | Method | Failure | Why |
|---|---|---|---|
| TST-S11 (1 cause + 3 decoy changes) | diff-only | Predicts all 4 differing units as causal | It has no mechanism to discriminate; 3 unsupported causal claims. |
| TST-S13 (interaction) | trace-heuristic | Predicts only `section:generation`; misses the stale API doc | The stale doc leaves no trace footprint on its own (it is irrelevant unless `max_sentences=2` is also set); only the pair rerun exposes it. |
| TST-S15, TST-S16 (inconclusive) | both baselines | Emit "identified" explanations | Baselines cannot abstain. By construction, not an accuracy comparison. |

Note the opposite effect for TST-S13 and diff-only: it is scored *fully correct* simply because both of the two differing units happen to be causal (predicting "all units" coincides with the truth).
In the held-out set the enhanced method beats the better baseline on **identified**-type scenarios by one scenario out of 13 (13/13 vs 12/13); its larger advantage is the ability to say *inconclusive* (2/2 vs 0/2) — and that is a property the baselines lack, not evidence of better ranking.

## 3. Enhanced investigator on held-out scenarios

16/16 scenarios fully correct (see results report). This is a **ceiling-effect warning**, not a victory lap: scenarios are synthetic, the same author designed investigator and scenarios, and the single-change scenarios (10 of 16) are trivial for any method. No held-out scenario exposed a failure of the investigator, so the representative failures below come from *exploratory probes outside the scored benchmark*.

## 4. Exploratory stress probes (not scored; `reports/stress_probes.json`)

| Probe | Setup | Outcome | Lesson |
|---|---|---|---|
| P1 same-section decoy leaf | `retrieval.top_k 4→1` (matters) **and** `retrieval.k1 1.2→1.5` | `section:retrieval` **supported**; verdict identified | Granularity limit: the unit is the whole section, so the output cannot say that `k1` was innocent. A reader could over-interpret "supported". Finer leaf-level units would be needed. |
| P2 real cause + unrecorded env fault | Recorded doc edit + status backend outage not in any metadata | **partially_explained**: doc edit supported; 3 tool cases left as residual, flagged unreproducible from recorded config | Works as intended; the reproduction check separated the two. |
| P3 three overlapping causes | stale doc + modified doc + `min_score=99` (retrieval returns nothing) | **partially_explained**; retrieval supported for 79 of 81 signals; the two other causes `inconclusive`; 1 case residual | Masking: a dominating change hides weaker overlapping ones; pair tests cannot untangle triples. |
| P4 tiny budget | Interaction scenario with 3 experiments allowed | **inconclusive**, reason states the budget was exhausted | Correctly refuses to conclude; (found a wording gap that was then fixed). Note the two reproduction checks consume part of the budget. |
| P5 tool metadata unrecorded | Tool disabled but `tools` section missing in B | **inconclusive**, `unknown:tools` untestable, 0 reruns | Missing metadata is reported as unknown, never inferred. |

## 5. Failure modes in the method itself (not exercised by the benchmark)

* **Nondeterminism**: the offline agent is deterministic. For a live LLM agent, two repetitions cannot establish a causal effect; a statistical decision rule (e.g. outcome rates over many repetitions) would be required and is **not implemented**.
* **Triples and beyond**: only singles and pairs are tested.
* **Environment drift** is detected only when it changes outcomes of the recorded-config rerun; silent drift that does not alter the cases is invisible.
* **Evaluator dependence**: causal findings are relative to the case criteria. A wrong criterion produces a confident, wrong "regression".
* **Unit definition coupling**: unit granularity (documents, sections) matches how scenarios are generated; arbitrary real changes (e.g. embedding model swaps) would need new unit types and a transplant implementation.
* **LLM layer**: never exercised against a live provider in this environment (no credentials). Its validation logic is tested with mock responses only.
