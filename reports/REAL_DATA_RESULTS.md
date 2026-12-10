# Real-data experiment: MkDocs 1.5.0 → 1.6.0 documentation

**What is real:** the documents (MkDocs `docs/*.md`, BSD-2-Clause, repo https://github.com/mkdocs/mkdocs, tags
`1.5.0` = `0d9e3414e128b1fb1397c22ef60846f762b45a01`, `1.6.0` = `0998fec7eb32d269f02c6d87071d6163c251db30`)
and the changes between them (10 docs in the snapshot, 3 of which differ).

**What is not real:** the agent is still the deterministic extractive reference agent (no LLM, no live calls);
the 24 questions (`benchmarks/real/mkdocs_cases.jsonl`) were written by me from the docs; there is **no
hidden ground-truth label** for this run. Mode: offline-deterministic.

Reproduce: `python scripts/real_data_prepare.py` (needs network + git) then `python scripts/run_real_data.py`
(offline from the snapshots in `data/real/mkdocs/`). Raw output: `data/real/mkdocs/results.json`.

## Numbers (copied from the run)
| | A (1.5.0 docs) | B (1.6.0 docs) |
|---|---|---|
| cases passing (behaviour check) | 20 / 24 | 15 / 24 |

Transitions: 5 pass→fail (MK-001..005), 4 fail→fail (MK-006, 007, 008, 024), 15 pass→pass.
Change units found by the diff: exactly the 3 modified docs (`getting-started`, `configuration`, `choosing-your-theme`).
Investigation: 8 experiments, 80 case-runs; verdict `identified`.

| Hypothesis (unit) | Cases explained |
|---|---|
| doc:modified:MK-configuration | MK-004, MK-005 |
| doc:modified:MK-getting-started | MK-001, MK-002 |
| doc:modified:MK-choosing-your-theme | MK-003 |

Both baselines (diff-only, trace-heuristic) rank the same three docs; the trace-heuristic baseline's
predicted set omits `choosing-your-theme`.

## Manual validation
I compared each attribution against the real diff between the tags: each of the 5 regressed questions asks about
text that the corresponding document changed between 1.5.0 and 1.6.0, so the attributions are consistent with the
diff. This is my own reading, not an independent label — and the questions were written *after* I had seen the diff,
so the regressions are selection-biased toward changed docs. This run shows the pipeline works on real text; it is
not an accuracy measurement.

## Findings worth being honest about
- **Expected-abstain cases fail in both versions (MK-006/007/008).** They ask about 1.6.0-only features
  (e.g. `draft_docs`). The lexical agent finds overlapping words and never abstains. Also, in B the gold
  becomes stale (the feature now exists in docs): "expected-behaviour drift" — a real evaluation hazard, not an agent fix.
- **MK-024** fails in both: extractive sentence selection picks the wrong sentence.
- **Cleaner bug found and fixed during this run.** My markdown cleaner first stripped underscores
  (`site_name` → `sitename`), then, in a patch, deleted bracketed/`__x__` text because a regex replacement lost its `\1`
  (A dropped 19→18 and MK-009/017 failed). Fixed; numbers above are from the fixed cleaner. Cases were not edited to fit.
- The verdict wording printed by the investigator says "in this synthetic setting"; for this run read it as
  "in the tested offline environment". I did not change investigator code for this.

## What to conclude
- Fine to say: the pipeline runs end to end on real, permissively licensed documentation changes and attributes
  5 observed regressions to the 3 changed documents via controlled reruns, offline.
- Not fine to say: that it was evaluated on real user traffic, that an LLM was involved, that attribution accuracy
  was measured on real data, or that results generalise beyond this one doc diff.
