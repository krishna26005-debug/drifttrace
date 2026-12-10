"""Larger real-data experiment: MkDocs docs, 6 consecutive real release pairs, questions generated MECHANICALLY from headings.
Pre-registered scoring (written BEFORE the first run; investigator code is not modified for this experiment):
  * Cases per pair are generated from version A's H2/H3 sections (>=30 words) by a fixed rule: question = "In the <doc title> documentation, what does it say about <heading>?";
    must_include = OR-group of the (up to 3) rarest tokens (by A-corpus section frequency, len>=5, not in the question) in the section's first two sentences.
    Labels are structural (heading -> owning doc), NOT human judgement about the diff.
  * A case is "regressed" if it passes in A and fails in B. Its owning doc is its relevant_doc_id.
  * Structural gold set per pair = {doc:modified:D, doc:removed:D | D owns >=1 regressed case}.
  * For each method (enhanced investigator, diff-only, trace-heuristic) report precision/recall of predicted causal units vs the gold set, plus for the
    enhanced investigator: verdict, share of regressed cases explained by supported hypotheses, and cases left residual.
  * Regressions whose owning doc is unchanged ("non-local", e.g. retrieval displaced by another doc) are reported separately; they have no structural gold.
  * Limits: one project; cases are template questions; gold is structural; no human labels; the agent is the deterministic extractive one.
   python scripts/run_real_data_multi.py   (offline from data/real/mkdocs_multi/)
"""
import _bootstrap  # noqa: F401
import json, re
from collections import Counter
from drifttrace.benchmarking.artifacts import write_json
from drifttrace.comparison.regression import compare_runs
from drifttrace.datasets.cases import EvalCase, validate_cases
from drifttrace.experiments.controlled import Budget
from drifttrace.experiments.runner import run_version
from drifttrace.investigation.baselines import baseline_diff_only, baseline_trace_heuristic
from drifttrace.investigation.engine import investigate
from drifttrace.investigation.inputs import InvestigationInput
from drifttrace.utils.paths import ROOT
from drifttrace.versioning.builder import build_base_version
from drifttrace.versioning.diff import diff_versions
from drifttrace.versioning.models import DocumentRecord

RDIR = ROOT / "data" / "real" / "mkdocs_multi"
SRC = json.loads((RDIR / "SOURCE.json").read_text(encoding="utf-8"))
TAGS = list(SRC["tags"])
TOK = re.compile(r"[A-Za-z_][A-Za-z0-9_.\-]{4,}")


def version_from_snapshot(tag, base):
    v = base.model_copy(deep=True)
    v.version_id, v.description, v.eval_dataset_version = f"MKDOCS-{tag}", f"MkDocs {tag} docs (real, BSD-2-Clause)", "mkdocs-real-gen-v1"
    v.documents = {p.stem: DocumentRecord.from_text(p.stem, p.stem, p.read_text(encoding="utf-8")) for p in sorted((RDIR / tag).glob("*.md"))}
    v.tools = {}
    return v


def gen_cases(tag, pair_id):
    secs = json.loads((RDIR / tag / "sections.json").read_text(encoding="utf-8"))
    rows = [(d, s) for d, ss in secs.items() for s in ss if len(s["body"].split()) >= 30 and s["heading"]]
    df = Counter()
    for _, s in rows:
        df.update(set(t.lower() for t in TOK.findall(s["body"])))
    cases, seen = [], set()
    for d, s in rows:
        key = (d, s["heading"].lower())
        if key in seen:
            continue
        seen.add(key)
        title = d.replace("MK-", "").replace("ug-", "").replace("dg-", "").replace("-", " ")
        q = f"In the {title} documentation, what does it say about {s['heading']}?"
        first = " ".join(re.split(r"(?<=[.!?])\s+", s["body"].strip())[:2])
        toks = sorted({t.lower() for t in TOK.findall(first)} - set(w.lower() for w in TOK.findall(q)), key=lambda t: (df[t], -len(t), t))[:3]
        if not toks:
            continue
        cases.append(EvalCase(case_id=f"{pair_id}-{len(cases)+1:03d}", dataset_version="mkdocs-real-gen-v1", split="real", question=q,
                              category="single_passage", expected_behavior="answer", relevant_doc_ids=[d], must_include=[toks],
                              annotation_method="auto-generated from version-A headings (structural label)", reviewer_notes=f"section: {s['heading']}"))
    return cases


def prf(pred, gold):
    pred, gold = set(pred), set(gold)
    tp = len(pred & gold)
    return {"precision": (tp / len(pred)) if pred else None, "recall": (tp / len(gold)) if gold else None, "predicted": sorted(pred), "gold": sorted(gold)}


if __name__ == "__main__":
    base = build_base_version()
    out = {"source": SRC, "mode": "offline-deterministic; real docs; mechanically generated cases; structural gold; no human labels", "pairs": []}
    for ta, tb in zip(TAGS, TAGS[1:]):
        pid = f"MKG-{ta}-{tb}"
        A, B = version_from_snapshot(ta, base), version_from_snapshot(tb, base)
        cases = gen_cases(ta, pid.replace("MKG-", "").replace(".", "").replace("-", "_"))
        ra, rb = run_version(A, cases, split="real"), run_version(B, cases, split="real")
        reg = compare_runs(cases, ra, rb)
        d = diff_versions(A, B)
        inp = InvestigationInput(scenario_id=pid, version_a=A, version_b=B, cases=cases, run_a=ra, run_b=rb)
        owner = {c.case_id: c.relevant_doc_ids[0] for c in cases}
        regressed = [x.case_id for x in reg.deltas if x.transition == "pass_to_fail"]
        changed = {u.unit_id for u in d.units}
        local = [c for c in regressed if any(u in changed for u in (f"doc:modified:{owner[c]}", f"doc:removed:{owner[c]}"))]
        gold = {u for c in local for u in (f"doc:modified:{owner[c]}", f"doc:removed:{owner[c]}") if u in changed}
        rep = {"drifttrace-enhanced": investigate(inp, budget=Budget(max_experiments=60, max_case_runs=60000)),
               "baseline-diff-only": baseline_diff_only(inp), "baseline-trace-heuristic": baseline_trace_heuristic(inp)}
        e = rep["drifttrace-enhanced"]
        explained = {c for h in e.hypotheses if h.result == "supported_within_tested_environment" for c in h.explained_cases}
        row = {"pair": pid, "A": ta, "B": tb, "n_cases": len(cases), "pass_A": reg.summary_a.passed, "pass_B": reg.summary_b.passed,
               "n_units": len(d.units), "n_changed_docs": len([u for u in d.units if u.unit_id.startswith("doc:")]),
               "n_regressed": len(regressed), "n_local": len(local), "n_nonlocal": len(regressed) - len(local),
               "verdict": e.verdict, "explained_cases": len(explained & set(regressed)), "residual_cases": len(e.residual_cases),
               "budget": e.budget, "methods": {m: prf(r.predicted_causal_units, gold) for m, r in rep.items()},
               "hypotheses": [{"units": h.change_units, "result": h.result, "explained": h.explained_cases} for h in e.hypotheses],
               "validation": validate_cases(cases)}
        out["pairs"].append(row)
        print(pid, {k: row[k] for k in ("n_cases", "pass_A", "pass_B", "n_changed_docs", "n_regressed", "n_local", "n_nonlocal", "verdict", "explained_cases", "residual_cases")})
        for m, v in row["methods"].items():
            print("   ", m, "P", v["precision"], "R", v["recall"], "pred", len(v["predicted"]), "gold", len(v["gold"]))
    write_json(RDIR / "results.json", out)
