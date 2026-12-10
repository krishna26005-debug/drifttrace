# Larger real-data experiment: MkDocs, 6 consecutive real release pairs

Written for: anyone judging how far the DriftTrace results go on real text.

**Real:** MkDocs documentation (BSD-2-Clause, github.com/mkdocs/mkdocs) at 7 real tags: 1.0.4, 1.1.2, 1.2.4, 1.3.1, 1.4.3, 1.5.3, 1.6.1
(SHAs in `data/real/mkdocs_multi/SOURCE.json`), all user-guide/dev-guide docs (7–16 per tag, release notes and "about" excluded).
**Not real:** the agent is the deterministic extractive one (no LLM, no live calls). Questions are **template-generated** from section headings,
not written by me after seeing the diffs (this removes the selection bias of the earlier 24-case run). Labels are **structural**
(heading → owning doc), not human judgement. Mode: offline-deterministic.

Scoring rules were fixed in the docstring of `scripts/run_real_data_multi.py` before the first run; the investigator code was not changed.
Reproduce: `python scripts/real_data_prepare_multi.py` (network), then `python scripts/run_real_data_multi.py` (offline, ~30 s). Raw: `data/real/mkdocs_multi/results.json`.

## Per-pair results (copied from the run)
| A → B | cases | pass A | pass B | changed docs/units | pass→fail (owner doc changed) | verdict | regressed cases explained |
|---|---|---|---|---|---|---|---|
| 1.0.4 → 1.1.2 | 67 | 31 | 29 | 7 | 7 (7) | identified | 7 |
| 1.1.2 → 1.2.4 | 70 | 30 | 21 | 17 | 12 (12) | partially_explained | 11 |
| 1.2.4 → 1.3.1 | 92 | 40 | 40 | 4 | 2 (1) | identified | 2 |
| 1.3.1 → 1.4.3 | 93 | 40 | 42 | 18 | 7 (7) | identified | 7 |
| 1.4.3 → 1.5.3 | 97 | 46 | 46 | 11 | 4 (4) | identified | 4 |
| 1.5.3 → 1.6.1 | 104 | 49 | 49 | 8 | 4 (4) | identified | 4 |
| **total** | **523** | 236 | 227 | | **36 (35)** | | **35 of 36** |

Pass rate in A is only 45% (236/523): template questions are hard for a lexical extractive agent, so only about 45% of cases can regress at all.

## Method comparison against the structural gold set
Gold = changed-doc units whose doc owns ≥1 regressed case (18 units over 6 pairs). Micro-averaged:

| Method | predicted units | true positives | precision | recall |
|---|---|---|---|---|
| drifttrace-enhanced | 33 | 18 | 0.55 | 1.00 |
| baseline-diff-only | 65 | 18 | 0.28 | 1.00 |
| baseline-trace-heuristic | 22 | 12 | 0.55 | 0.67 |

**How to read it.** The gold set only includes a case's *own* doc, so precision here is a **lower bound**: the extra units the
investigator predicted are often real cross-document effects it confirmed by rerun (e.g. an added dev-guide doc outranking the owner in retrieval, or
`ug-configuration` explaining a case owned by a different doc in 1.2.4→1.3.1, the one non-local regression). I did not hand-verify each extra unit,
so I do not claim they are all correct. Some hypotheses were `inconclusive` and the investigator reported them as such.
Defensible claims: it keeps recall at 1.0 where the trace heuristic loses a third of the gold units, and it names fewer units than diff-only.
Not defensible: "55% precision" as an accuracy figure, or any generalisation beyond this one project.

## Other observations
- 1.1.2→1.2.4 (17 changed units, many added docs) is the only `partially_explained` verdict: 11 of 12 regressed cases explained; the reported
  residual includes signals on cases that did not change pass/fail (retrieval/citation checks), so `residual_cases` there (20) is larger than the 12 regressed cases.
- Budget: 60000 case-runs allowed for this run (default 3000 is too small for ~100 cases); recorded per pair in results.json.
- Fail→pass transitions exist (e.g. pass B > pass A in 1.3.1→1.4.3) and are not counted as regressions.

## Limits
One project; one agent; template questions; structural labels; no human or LLM judge; no ground truth about what *should* have changed; same author for tool and scoring rules.
