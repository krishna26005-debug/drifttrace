"""Deterministic investigation workflow (a plain-Python state machine -- single workflow, NOT multiple agents).

Steps: detect regressions -> diff versions -> collect trace evidence -> reproduction checks ->
single-unit controlled reruns (both directions) -> joint (pair) reruns for unexplained cases ->
assess evidence -> verdict/report. An optional LLM assistant may add *commentary* and propose joint tests;
it never sets a verdict.
"""
from __future__ import annotations
import itertools, time
from typing import Optional
from drifttrace.investigation.inputs import InvestigationInput
from drifttrace.comparison.regression import compare_runs
from drifttrace.datasets.cases import EvalCase
from drifttrace.evaluation.checks import CaseEvaluation
from drifttrace.experiments.controlled import Budget, BudgetExceeded, ControlledRunner, failure_set
from drifttrace.investigation.models import *
from drifttrace.investigation.static_evidence import static_link_scores, unit_prior_rank
from drifttrace.versioning.diff import ChangeUnit, VersionDiff, diff_versions

SUPPORTED, WEAKENED, INCONCL = RESULTS


class _Ev:
    def __init__(self):
        self.items: list[Evidence] = []

    def add(self, kind: str, summary: str, **kw) -> str:
        eid = f"EV-{len(self.items) + 1:03d}"
        self.items.append(Evidence(evidence_id=eid, kind=kind, summary=summary, **kw))
        return eid


def regression_signatures(inp: InvestigationInput) -> dict[str, set[str]]:
    ea, eb = inp.run_a.eval_by_case(), inp.run_b.eval_by_case()
    sigs = {}
    for c in inp.cases:
        a, b = ea.get(c.case_id), eb.get(c.case_id)
        if a is None or b is None or "unevaluable" in (a.status, b.status):
            continue
        s = failure_set(b) - failure_set(a)
        if s:
            sigs[c.case_id] = s
    return sigs


def investigate(inp: InvestigationInput, budget: Optional[Budget] = None, repetitions: int = 2, llm=None,
                allow_reruns: bool = True, investigation_id: Optional[str] = None) -> InvestigationReport:
    t_start = time.perf_counter()
    budget = budget or Budget()
    ev = _Ev()
    wf: list[WorkflowStep] = []

    def step(name: str, fn):
        t0 = time.perf_counter()
        try:
            out = fn()
            wf.append(WorkflowStep(step=name, status="done", duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
            return out
        except BudgetExceeded as e:
            wf.append(WorkflowStep(step=name, status="failed", detail=str(e), duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
            return None

    A, B = inp.version_a, inp.version_b
    iid = investigation_id or f"INV-{inp.scenario_id}-enhanced"
    # ---- 1 detect regressions
    t0 = time.perf_counter()
    rr = compare_runs(inp.cases, inp.run_a, inp.run_b)
    sigs = regression_signatures(inp)
    regressed = sorted(sigs)
    e_run = ev.add("run_diff", f"{len(regressed)} of {rr.n_cases} cases regressed (new failing signals). Transitions: {rr.counts}.",
                   case_ids=regressed, run_ids=[inp.run_a.run_set_id, inp.run_b.run_set_id], data={"counts": rr.counts, "regression_types": rr.regression_type_counts})
    wf.append(WorkflowStep(step="detect_regressions", status="done", detail=f"{len(regressed)} regressed", duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
    # ---- 2 diff versions
    t0 = time.perf_counter()
    diff: VersionDiff = diff_versions(A, B)
    units = diff.units
    e_diff = ev.add("version_diff", f"{len(units)} change unit(s) between {A.version_id} and {B.version_id}: " + ", ".join(u.unit_id for u in units) if units else "No recorded differences.",
                    unit_ids=[u.unit_id for u in units], data={"unchanged_known_sections": diff.unchanged_known_sections})
    gap_ev: dict[str, str] = {}
    for u in units:
        if not u.testable:
            gap_ev[u.unit_id] = ev.add("metadata_gap", f"{u.unit_id} cannot be tested: {u.untestable_reason}.", unit_ids=[u.unit_id])
    wf.append(WorkflowStep(step="diff_versions", status="done", detail=f"{len(units)} units", duration_ms=round((time.perf_counter() - t0) * 1000, 2)))

    base_kwargs = dict(investigation_id=iid, scenario_id=inp.scenario_id, method="drifttrace-enhanced", version_a=A.version_id,
                       version_b=B.version_id, n_cases=rr.n_cases, regressed_cases=regressed)
    if not regressed:
        wf.append(WorkflowStep(step="controlled_reruns", status="skipped", detail="no regressed cases"))
        rep = InvestigationReport(**base_kwargs, verdict="no_regression", ranked_units=[u.unit_id for u in unit_prior_rank(units)],
                                  verdict_reason="No case shows a newly failing signal between the versions on this case set; recorded changes are not implicated by any observed behavioral difference. This does not prove the changes are harmless on other inputs.",
                                  evidence=ev.items, workflow=wf, budget=budget.as_dict(), limitations=_limitations(), next_steps_for_human=["Review whether the case set covers the changed documents/settings."],
                                  runtime_ms=round((time.perf_counter() - t_start) * 1000, 2))
        return rep

    # ---- 3 static trace evidence + ranking
    t0 = time.perf_counter()
    static = static_link_scores(units, inp, sigs)
    for cid in regressed[:12]:
        ta, tb = inp.run_a.trace_by_case()[cid], inp.run_b.trace_by_case()[cid]
        ev.add("trace_diff", f"{cid}: A retrieved {[r.chunk_id for r in ta.retrieved][:4]}, B retrieved {[r.chunk_id for r in tb.retrieved][:4]}; abstained A={ta.abstained} B={tb.abstained}; tools A={[t.status for t in ta.tool_calls]} B={[t.status for t in tb.tool_calls]}; newly failing: {sorted(sigs[cid])}.",
               case_ids=[cid], run_ids=[ta.run_id, tb.run_id])
    wf.append(WorkflowStep(step="collect_trace_evidence", status="done", duration_ms=round((time.perf_counter() - t0) * 1000, 2)))

    # ---- optional LLM hypothesis proposals (validated, advisory only)
    llm_section = LLMSection()
    llm_pairs: list[tuple[str, str]] = []
    if llm is not None:
        t0 = time.perf_counter()
        digest = _digest(rr, units, static, ev.items, sigs)
        llm_section, llm_pairs = llm.propose(digest, valid_units={u.unit_id for u in units}, valid_evidence={e.evidence_id for e in ev.items})
        wf.append(WorkflowStep(step="llm_hypothesis_proposals", status="done" if llm_section.status == "ok" else "failed",
                               detail=f"llm status={llm_section.status}", duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
    else:
        wf.append(WorkflowStep(step="llm_hypothesis_proposals", status="skipped", detail="no LLM provider configured (offline deterministic mode)"))

    # ---- 4 reproduction checks
    experiments: list[ControlledExperiment] = []
    runner = ControlledRunner(inp.cases, budget, repetitions)
    a_ok, b_ok = A.is_complete(), B.is_complete()
    reproducible = list(regressed)
    repro_note = ""
    if allow_reruns and b_ok and a_ok:
        def _repro():
            xa = runner.run("Rerun recorded A config on regressed cases", "repro_A", A, None, [], regressed, sigs)
            xb = runner.run("Rerun recorded B config on regressed cases", "repro_B", B, None, [], regressed, sigs)
            return xa, xb
        res = step("reproduction_checks", _repro)
        if res:
            xa, xb = res
            experiments += [xa, xb]
            bad = [c for c, o in xb.outcomes.items() if o.label != "reproduced"]
            reproducible = [c for c in regressed if c not in bad]
            e_rep = ev.add("repro_check", f"Re-running B's recorded configuration reproduces the recorded regression signature in {len(reproducible)} of {len(regressed)} regressed cases; A's recorded outcomes are matched in {sum(1 for o in xa.outcomes.values() if o.label == 'restored')} of {len(regressed)}.",
                           case_ids=regressed, experiment_id=xb.experiment_id, data={"unreproducible": bad})
            repro_note = e_rep
    else:
        ev.add("repro_check", "Reproduction check not possible: " + ("reruns disabled" if not allow_reruns else f"version(s) lack complete metadata (A missing {A.missing_sections()}, B missing {B.missing_sections()})."))
        wf.append(WorkflowStep(step="reproduction_checks", status="skipped", detail="incomplete metadata or reruns disabled"))
        if not b_ok:
            reproducible = list(regressed)  # cannot filter; reruns that need B are unavailable anyway
    unreproducible = [c for c in regressed if c not in reproducible]

    # ---- 5 single-unit controlled reruns (attribution at (case, signal) granularity)
    sig_all = {(c, x) for c in regressed for x in sigs[c]}
    sig_testable = {(c, x) for c in reproducible for x in sigs[c]}
    suff_sig: dict[str, set] = {}
    nec_sig: dict[str, set] = {}
    exp_ids: dict[str, list[str]] = {u.unit_id: [] for u in units}
    test_cases = reproducible

    def _suff(x):   # signals that appear when the unit is added to A
        return {(c, sg) for c, o in x.outcomes.items() for sg in sigs[c] if sg in o.failed_signals}

    def _nec(y):    # signals that disappear when the unit is reverted in B
        return {(c, sg) for c, o in y.outcomes.items() for sg in sigs[c] if sg not in o.failed_signals}

    if allow_reruns and a_ok and test_cases:
        def _singles():
            for u in sorted(units, key=lambda u: -static.get(u.unit_id, 0)):
                if not u.testable:
                    continue
                x = runner.run(f"Add {u.unit_id} to A", "add_to_A", A, B, [u], test_cases, sigs)
                experiments.append(x); exp_ids[u.unit_id].append(x.experiment_id)
                suff_sig[u.unit_id] = _suff(x)
                if b_ok:
                    y = runner.run(f"Revert {u.unit_id} in B", "revert_in_B", B, A, [u], test_cases, sigs)
                    experiments.append(y); exp_ids[u.unit_id].append(y.experiment_id)
                    nec_sig[u.unit_id] = _nec(y)
        step("single_unit_reruns", _singles)
    else:
        wf.append(WorkflowStep(step="single_unit_reruns", status="skipped", detail="no reproducible regressed cases, incomplete A, or reruns disabled"))

    expl_sig: dict[str, set] = {u.unit_id: (suff_sig.get(u.unit_id, set()) & nec_sig.get(u.unit_id, set())) for u in units if u.testable}
    covered: set = set().union(*expl_sig.values()) if expl_sig else set()

    # ---- 6 joint (pair) reruns for signals no single unit explains
    pair_sig: dict[tuple[str, str], set] = {}
    pair_exps: dict[tuple[str, str], list[str]] = {}
    unexplained = sorted({c for c, _ in (sig_testable - covered)})
    if allow_reruns and a_ok and b_ok and unexplained:
        def signal(u):
            return bool(suff_sig.get(u, set()) or nec_sig.get(u, set()))
        testable = [u for u in units if u.testable and u.unit_id in suff_sig]
        sig_units = [u for u in testable if signal(u.unit_id)]
        pool = sig_units if len(sig_units) >= 2 else testable
        cand = [tuple(sorted(p)) for p in itertools.combinations([u.unit_id for u in pool], 2)]
        for pr in llm_pairs:           # validated LLM-proposed pairs are tested first
            pr = tuple(sorted(pr))
            if pr in cand:
                cand.remove(pr); cand.insert(0, pr)
        def _pairs():
            nonlocal covered
            for pr in cand:
                us = [diff.unit(p) for p in pr]
                if not all(u.testable for u in us):
                    continue
                todo = sig_testable - covered
                cases_here = sorted({c for c, _ in todo})
                if not cases_here:
                    break
                x = runner.run(f"Add {pr[0]} + {pr[1]} to A", "add_to_A", A, B, us, cases_here, sigs)
                y = runner.run(f"Revert {pr[0]} + {pr[1]} in B", "revert_in_B", B, A, us, cases_here, sigs)
                experiments.extend([x, y]); pair_exps[pr] = [x.experiment_id, y.experiment_id]
                hit = _suff(x) & _nec(y) & todo
                if hit:
                    pair_sig[pr] = hit
                    covered = covered | hit
        step("joint_reruns", _pairs)
    else:
        wf.append(WorkflowStep(step="joint_reruns", status="skipped", detail="every testable regressed signal explained by a single unit, or prerequisites missing"))
    explained_sig = covered
    explained_cases_all = {c for c, _ in explained_sig}

    # ---- 7 assess evidence -> hypotheses
    t0 = time.perf_counter()
    hyps: list[Hypothesis] = []
    exp_by_id = {x.experiment_id: x for x in experiments}
    for u in sorted(units, key=lambda u: (-static.get(u.unit_id, 0), u.unit_id)):
        uid = u.unit_id
        h = Hypothesis(hypothesis_id=f"H-{len(hyps) + 1:03d}", description=f"{u.label} ({uid}) is responsible for some or all of the {len(regressed)} regressed cases.",
                       change_units=[uid], affected_cases=regressed, static_score=round(static.get(uid, 0), 3), controlled_tests=exp_ids.get(uid, []))
        if static.get(uid, 0) > 0:
            h.supporting_evidence.append(e_run)
        if not u.testable:
            h.result, h.result_reason = INCONCL, f"Cannot be tested: {u.untestable_reason}."
            h.contradicting_evidence.append(gap_ev[uid])
            h.limitations = ["No controlled test is possible; the change is neither confirmed nor excluded."]
            h.recommended_next_step = "Recover the missing version metadata (e.g. from deployment logs) and rerun the investigation."
        else:
            sf, nc = suff_sig.get(uid, set()), nec_sig.get(uid, set())
            es = expl_sig.get(uid, set())
            h.explained_cases = sorted({c for c, _ in es})
            ev_ids = [_exp_ev(ev, exp_by_id[i]) for i in exp_ids[uid]]
            joint = [pr for pr in pair_sig if uid in pr]
            if es:
                h.result = SUPPORTED
                h.result_reason = (f"Within the tested environment, adding this change to A reproduces, and reverting it in B removes, {len(es)} regression signal(s) across {len(h.explained_cases)} of {len(test_cases)} testable regressed cases.")
                h.supporting_evidence += [e_run] if e_run not in h.supporting_evidence else []
                h.supporting_evidence += ev_ids
                if (sf | nc) - es:
                    h.limitations.append("Some signals showed an effect in only one direction (possible overlap with other changes).")
                h.recommended_next_step = "Human review: confirm the change was unintended or update the evaluation expectations."
            else:
                if not test_cases:
                    h.result, h.result_reason = INCONCL, "No regressed case could be reproduced from recorded configurations, so no controlled test was valid."
                elif not b_ok and uid in suff_sig:
                    h.result, h.result_reason = INCONCL, ("Adding this change to A " + ("reproduced some signals" if sf else "did not reproduce the regression") + ", but reverting it in B could not be tested because B's metadata is incomplete; interaction or an unrecorded factor cannot be excluded.")
                elif joint:
                    h.result, h.result_reason = INCONCL, f"Not conclusive alone; a joint test with {[p for pr in joint for p in pr if p != uid]} explained signals (see joint hypothesis)."
                elif sf or nc:
                    h.result, h.result_reason = INCONCL, "Evidence holds in one direction only (sufficiency without necessity, or vice versa); possible redundancy, interaction or confounding."
                elif uid in suff_sig:
                    h.result = WEAKENED
                    h.result_reason = "Neither adding the change to A nor reverting it in B altered any regression signal; the controlled reruns do not support it as a cause of these regressions."
                else:
                    h.result, h.result_reason = INCONCL, "No controlled test was run for this unit (budget exhausted or prerequisites unavailable)."
                (h.contradicting_evidence if h.result == WEAKENED else h.supporting_evidence).extend(ev_ids)
                h.limitations += ["Findings hold only in the offline deterministic environment with the recorded configurations."]
                h.recommended_next_step = "Deprioritise; look at other units." if h.result == WEAKENED else "Inspect the listed units' traces manually."
        h.supporting_evidence = [x for x in dict.fromkeys(h.supporting_evidence) if x]
        hyps.append(h)
    for pr, hs in pair_sig.items():
        x_ids = pair_exps[pr]
        cs = sorted({c for c, _ in hs})
        hyps.append(Hypothesis(hypothesis_id=f"H-{len(hyps) + 1:03d}", kind="joint",
                               description=f"The combination of {pr[0]} and {pr[1]} is jointly responsible for signals that neither explains alone.",
                               change_units=list(pr), affected_cases=cs, explained_cases=cs, result=SUPPORTED,
                               result_reason=f"Adding both changes to A reproduces, and reverting both in B removes, {len(hs)} signal(s) in {len(cs)} case(s) that no single change explained.",
                               controlled_tests=x_ids, supporting_evidence=[_exp_ev(ev, exp_by_id[i]) for i in x_ids],
                               limitations=["Joint effect (interaction or redundancy) -- single-change tests alone could not separate the contributions.", "Pairs only; higher-order combinations were not tested."],
                               recommended_next_step="Human review of both changes together."))
    wf.append(WorkflowStep(step="assess_evidence", status="done", duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
    supported_units = {u.unit_id: sorted({c for c, _ in expl_sig.get(u.unit_id, set())}) for u in units if u.testable}
    explained = explained_cases_all

    # ---- 8 verdict
    residual = sorted({c for c, _ in (sig_all - explained_sig)})
    untestable = [u.unit_id for u in units if not u.testable]
    supported_all = [h for h in hyps if h.result == SUPPORTED]
    reasons = []
    if unreproducible:
        reasons.append(f"{len(unreproducible)} regressed case(s) are not reproduced when B's recorded configuration is rerun, which indicates an unrecorded factor (e.g. environment) -- controlled reruns cannot explain them")
    if untestable:
        reasons.append(f"untestable units due to missing metadata: {untestable}")
    if not b_ok:
        reasons.append("version B is incomplete so reversion tests are impossible")
    if any(w.status == "failed" and "budget" in w.detail for w in wf):
        reasons.append("the controlled-rerun budget was exhausted before all planned tests ran")
    if not residual:
        verdict = "identified"
        vreason = f"All {len(sig_all)} regression signals in {len(regressed)} regressed cases are explained by supported hypotheses within the tested environment (hypotheses {', '.join(h.hypothesis_id for h in supported_all)}). This supports, but does not prove, a causal role in this synthetic setting."
    elif explained:
        verdict = "partially_explained"
        vreason = f"{len(sig_all & explained_sig)} of {len(sig_all)} regression signals are explained by supported hypotheses; {len(residual)} case(s) retain unexplained signals" + (": " + "; ".join(reasons) if reasons else "") + "."
    else:
        verdict = "inconclusive"
        vreason = "Inconclusive — more evidence is required. No hypothesis is supported by controlled reruns" + (": " + "; ".join(reasons) if reasons else "") + "."
    if verdict == "identified" and not allow_reruns:
        verdict = "inconclusive"
    ranked = sorted(units, key=lambda u: (_result_rank(next(h for h in hyps if h.change_units == [u.unit_id] and h.kind == "single")),
                                          -len(supported_units.get(u.unit_id, [])), -static.get(u.unit_id, 0), u.unit_id))
    predicted = sorted({uu for h in supported_all for uu in h.change_units})
    limits = _limitations()
    if unreproducible:
        limits.append(f"Cases not reproducible from recorded config: {unreproducible}")
    nxt = []
    if residual:
        nxt.append(f"Inspect residual cases manually: {residual[:8]}")
    if untestable:
        nxt.append("Recover missing version metadata: " + ", ".join(untestable))
    if unreproducible:
        nxt.append("Check for unrecorded environment changes (tool backends, data sources) in B's runtime.")
    nxt.append("Human review of supported hypotheses before changing the AI application.")
    rep = InvestigationReport(**base_kwargs, verdict=verdict, verdict_reason=vreason, residual_cases=residual, ranked_units=[u.unit_id for u in ranked],
                              predicted_causal_units=predicted, hypotheses=hyps, experiments=experiments, evidence=ev.items, workflow=wf,
                              budget=budget.as_dict(), llm=llm_section, limitations=limits, next_steps_for_human=nxt,
                              runtime_ms=round((time.perf_counter() - t_start) * 1000, 2))
    # ---- optional LLM summary (commentary only)
    if llm is not None and llm_section.status in ("ok", "fallback", "disabled"):
        t0 = time.perf_counter()
        rep.llm = llm.summarize(rep, llm_section)
        rep.workflow.append(WorkflowStep(step="llm_summary", status="done" if rep.llm.status == "ok" else "failed", detail=f"llm status={rep.llm.status}",
                                         duration_ms=round((time.perf_counter() - t0) * 1000, 2)))
    return rep


def _exp_ev(ev: _Ev, x: ControlledExperiment) -> str:
    for e in ev.items:
        if e.experiment_id == x.experiment_id:
            return e.evidence_id
    counts = {}
    for o in x.outcomes.values():
        counts[o.label] = counts.get(o.label, 0) + 1
    return ev.add("rerun", f"{x.experiment_id} ({x.name}): outcomes {counts} over {len(x.case_ids)} case(s), {x.repetitions} repetition(s), repetitions agree={x.deterministic_agreement}.",
                  case_ids=x.case_ids, unit_ids=x.units, experiment_id=x.experiment_id, data={"outcome_counts": counts})


def _result_rank(h: Hypothesis) -> int:
    return {SUPPORTED: 0, INCONCL: 1, WEAKENED: 2}[h.result]


def _limitations() -> list[str]:
    return ["Synthetic knowledge base, synthetic cases and a deterministic extractive reference agent -- not a production system.",
            "A supported hypothesis means controlled reruns agree within this environment; it is not proof of real-world root cause.",
            "Units are tested at config-section / document granularity; combinations beyond pairs are not tested.",
            "Pass/fail depends on the author-written criteria in the evaluation cases."]


def _digest(rr, units, static, evidence, sigs) -> dict:
    return {"regression_counts": rr.counts, "regression_types": rr.regression_type_counts,
            "units": [{"unit_id": u.unit_id, "label": u.label, "testable": u.testable, "leaf_changes": [lc.model_dump() for lc in u.leaf_changes][:4],
                       "static_link_score": round(static.get(u.unit_id, 0), 3)} for u in units],
            "regressed_cases": {c: sorted(s) for c, s in list(sigs.items())[:15]},
            "evidence": [{"id": e.evidence_id, "kind": e.kind, "summary": e.summary[:300]} for e in evidence]}
