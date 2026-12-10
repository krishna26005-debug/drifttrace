# Evaluation methodology

> Status: metric definitions below were written **before** the held-out (`TST-S*`) scenarios were first evaluated
> (see `docs/PROJECT_JOURNAL.md`, entry "pre-registration"). Everything here concerns a **synthetic** benchmark.

## 1. Data and what is (not) real

| Item | Nature |
|---|---|
| Knowledge base ("Lumen Workspace" help center, 16 base docs) | **Synthetic**, written for this project. No real company data. |
| Evaluation cases (33 development + 33 held-out test) | **Synthetic, author-written.** Criteria derived from the base KB text. Not an industry benchmark. |
| Reference agent | **Deterministic extractive generator** (BM25 retrieval + sentence selection). It is *not* an LLM. |
| Scenarios (8 development + 16 held-out) | **Synthetic injected changes** with author-assigned ground-truth labels. |
| Runs | **Offline deterministic** runs (no model calls). Results are reproducible bit-for-bit except timestamps/latency. |
| LLM provider | Only an optional *commentary* layer on investigations. Not used for any number in the benchmark. |

Because the same author designed the agent, cases, scenarios and investigator, results measure *"can the method recover
injected changes in this controlled setting"*, **not** real-world root-cause accuracy.

## 2. Splits and leakage controls

* `benchmarks/development/cases.jsonl` (DEV-*) and `benchmarks/scenarios/dev/` were used while building the agent and the investigator.
* `benchmarks/test/cases.jsonl` (TST-*) and `benchmarks/scenarios/test/` are the **held-out** set. The investigator logic was frozen before
  the first full held-out run; no thresholds or rules were changed afterward (any later change is logged in the journal).
* **Scenario calibration** (checking that an injected change actually produces some behavioral change, and finding a genuine interaction pair) *was* done on the
  held-out cases before the investigator was run on them. This shapes which scenarios exist but does not touch the investigator.
* Ground truth lives in `benchmarks/ground_truth/` and is read **only** by `drifttrace.benchmarking`. The investigator receives an `InvestigationInput`
  (recorded versions, recorded runs, evaluation cases). Tests assert the investigator package never imports `drifttrace.benchmarking` and that
  visible scenario files contain no label keys.
* Agent prompts/configs never contain case answers; the agent only receives the question text.

## 3. Case-level evaluation

`pass` means the **behavior check** passed: answerable cases must not abstain, must contain every `must_include` group (any alternative within a group)
and none of `must_not_include`; abstain-expected cases must abstain. Separately reported diagnostics (not folded into `pass`):

* `retrieval_ok` – all relevant doc IDs are among retrieved docs.
* `citation_ok` – ID-level heuristic: cited chunks were retrieved, cited docs cover relevant docs, no forbidden (superseded) doc is cited. **A citation ID does not prove semantic support.**
* `abstention_ok`, `tool_ok`.

Statuses: `pass`, `fail`, `error` (execution error), `unevaluable` (case marked non-evaluable by annotator, e.g. ambiguous referent).
Denominators always exclude `error` and `unevaluable` from pass rates and list them explicitly.

A case is **regressed** between A and B when B has a *newly failing signal* that A did not have; signals = failed secondary checks plus `status` (pass→fail) and `error`.

## 4. Investigation methods compared

1. **baseline-diff-only** – lists all recorded differences (fixed prior ranking) and the changed-case count. No reruns.
2. **baseline-trace-heuristic** – ranks units by how well each unit's footprint matches observed trace differences (static evidence). No reruns.
3. **drifttrace-enhanced** – the above evidence plus reproduction checks and controlled reruns in both directions (add unit to A / revert unit in B), at (case, signal) granularity, then joint (pair) reruns for signals no single unit explains. Verdicts: `identified`, `partially_explained`, `inconclusive`, `no_regression`.

Baselines cannot output "inconclusive" or "supported/weakened". That is a property of the baselines, and it mechanically disadvantages them on the inconclusive scenarios; results are therefore reported **stratified by expected outcome**.

## 5. Metrics (fixed in advance)

For scenario *s*: `C` = ground-truth causal units, `D` = decoy units, `P` = units a method predicts as causal
(enhanced: units in supported hypotheses; diff-only: all differing units; trace-heuristic: units with static score ≥ 0.5×max and > 0), `ranked` = the method's ranking.

* **outcome_correct** – predicted outcome equals expected outcome (`identified` / `no_regression` / `inconclusive`). Baselines map any non-empty explanation to `identified`.
  The enhanced method's `partially_explained` is **not** counted as `identified`.
* **fully_correct** – expected `identified`: outcome_correct ∧ P = C; expected `no_regression`: outcome_correct ∧ P = ∅; expected `inconclusive`: outcome_correct ∧ P ⊆ C (no unsupported support claims).
* **top1_hit** – `ranked[0] ∈ C` (scenarios with non-empty C).
* **r_precision** – |top-|C| of ranked ∩ C| / |C|.
* **pred_precision / pred_recall** – |P∩C|/|P| and |P∩C|/|C| (averaged over scenarios where defined; denominators reported).
* **false_support_total** – Σ|P − C| (units claimed as causal that are not in the ground truth). **decoys_flagged_total** – Σ|P ∩ D|.
* **joint_found** – for scenarios with joint groups, whether all units of the group are in P.
* **Cost** – controlled experiments and case executions per scenario, wall-clock runtime (offline; measured on one machine; indicative only). Model cost: none (offline).

Multi-change scoring: `C` may contain several units (independent, redundant or interacting); `fully_correct` requires recovering exactly that set.

## 6. Controlled reruns: assumptions and limits

* Unit granularity: single documents, whole config sections (`chunking`, `retrieval`, `generation`), prompt template vs prompt policy, individual tools.
* Directions: *add to A* (sufficiency) and *revert in B* (necessity). A unit is **supported within the tested environment** only if, for at least one regression signal,
  both directions agree. One direction alone ⇒ `inconclusive` (possible redundancy/interaction). No effect in either direction ⇒ `weakened`.
* Pair tests cover signals not explained by any single unit; triples and higher are not tested.
* Reproduction check: rerunning B's *recorded* configuration must reproduce the recorded regression; otherwise an unrecorded factor exists and reruns cannot explain those cases.
* Repetitions (default 2) verify determinism; the offline agent is deterministic, so agreement is expected. Nondeterministic live models would require more repetitions and a statistical rule (not implemented).
* Budgets: max experiments and case runs per investigation; exhaustion leaves hypotheses `inconclusive`.
* A supported hypothesis is **evidence within the experiment**, not proof of a real-world cause.

## 7. Known threats to validity

* Author designed both the injected changes and the investigator; the investigator's unit granularity matches the scenario generator's ops.
* Single-change scenarios are trivially solved by baselines (one diff unit). Discrimination comes from the multi-change, decoy, interaction and inconclusive scenarios (small *n*).
* Pass/fail relies on author-written phrase criteria; lexical matching can mis-grade.
* No LLM judge is used. If one is added it must be reported as supplementary and compared against manual review.
