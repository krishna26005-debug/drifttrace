"""Controlled reruns: build version variants by transplanting change units and run them on selected cases.

Assumptions (recorded on every experiment): the recorded version metadata is complete for the units under
test, the agent is deterministic given its configuration, and the runtime environment equals the default
environment (unrecorded environment drift is NOT modelled -- the B-reproduction check exists to detect it).
"""
from __future__ import annotations
from collections import Counter
from typing import Optional
from drifttrace.datasets.cases import EvalCase
from drifttrace.evaluation.checks import CaseEvaluation
from drifttrace.experiments.runner import run_version
from drifttrace.investigation.models import CaseOutcome, ControlledExperiment
from drifttrace.versioning.diff import ChangeUnit, transplant
from drifttrace.versioning.models import VersionRecord

ASSUMPTIONS = [
    "Recorded version metadata for the tested units is complete and accurate.",
    "Default runtime environment (unrecorded environment drift is not modelled).",
    "Agent is deterministic for a fixed configuration; repetitions check this.",
    "Only the listed units differ from the base version; all other factors are held constant.",
]


class BudgetExceeded(Exception):
    pass


class Budget:
    def __init__(self, max_experiments: int = 40, max_case_runs: int = 3000):
        self.max_experiments, self.max_case_runs = max_experiments, max_case_runs
        self.experiments = 0
        self.case_runs = 0

    def can_afford(self, n_cases: int, reps: int) -> bool:
        return self.experiments + 1 <= self.max_experiments and self.case_runs + n_cases * reps <= self.max_case_runs

    def charge(self, n_cases: int, reps: int) -> None:
        if not self.can_afford(n_cases, reps):
            raise BudgetExceeded(f"budget exhausted (experiments {self.experiments}/{self.max_experiments}, case runs {self.case_runs}/{self.max_case_runs})")
        self.experiments += 1
        self.case_runs += n_cases * reps

    def as_dict(self) -> dict:
        return {"experiments_used": self.experiments, "max_experiments": self.max_experiments,
                "case_runs_used": self.case_runs, "max_case_runs": self.max_case_runs}


def failure_set(ev: CaseEvaluation) -> set[str]:
    s = {k for k, v in ev.checks.items() if v is False}
    if ev.status == "fail":
        s.add("status")
    if ev.status == "error":
        s.add("error")
    return s


class ControlledRunner:
    def __init__(self, cases: list[EvalCase], budget: Budget, repetitions: int = 2):
        self.cases = {c.case_id: c for c in cases}
        self.budget = budget
        self.repetitions = repetitions
        self._n = 0

    def _variant(self, target: VersionRecord, source: VersionRecord, units: list[ChangeUnit], label: str) -> VersionRecord:
        rec = target
        for u in units:
            rec = transplant(rec, source, u, new_id=f"{label}")
        rec = rec.model_copy(deep=True)
        rec.version_id = label
        return rec

    def run(self, name: str, direction: str, target: VersionRecord, source: Optional[VersionRecord], units: list[ChangeUnit],
            case_ids: list[str], signatures: dict[str, set[str]]) -> ControlledExperiment:
        """signatures[case] = failure signals that newly appeared in B (the regression signature)."""
        self._n += 1
        eid = f"EXP-{self._n:03d}"
        label = target.version_id if source is None else f"{target.version_id}{'+' if direction == 'add_to_A' else '-'}" + "+".join(u.unit_id for u in units)
        rec = target if source is None else self._variant(target, source, units, label)
        cases = [self.cases[c] for c in case_ids]
        self.budget.charge(len(cases), self.repetitions)
        reps = [run_version(rec, cases, repetition=r, kind="controlled_rerun") for r in range(self.repetitions)]
        outcomes: dict[str, CaseOutcome] = {}
        agree_all = True
        errors: list[str] = []
        for cid in case_ids:
            fsets = [failure_set(rs.eval_by_case()[cid]) for rs in reps]
            traces = [rs.trace_by_case()[cid] for rs in reps]
            for t in traces:
                if t.error:
                    errors.append(f"{cid}: {t.error}")
            agree = all(f == fsets[0] for f in fsets) and all(t.answer == traces[0].answer for t in traces)
            agree_all &= agree
            f = Counter(frozenset(x) for x in fsets).most_common(1)[0][0]
            sig = signatures.get(cid, set())
            if direction in ("add_to_A", "repro_B"):
                lab = "reproduced" if sig and sig <= f else ("partial" if sig & f else "not_reproduced")
            else:  # revert_in_B / repro_A
                lab = "restored" if not (sig & f) else ("partial" if not sig <= f else "still_failing")
            if "error" in f and lab == "restored":
                lab = "error"
            outcomes[cid] = CaseOutcome(label=lab, failed_signals=sorted(f), agreement=agree)
        return ControlledExperiment(experiment_id=eid, name=name, direction=direction, units=[u.unit_id for u in units],
                                    base_version_id=target.version_id, variant_version_id=rec.version_id, variant_fingerprint=rec.fingerprint(),
                                    case_ids=case_ids, repetitions=self.repetitions, case_runs=len(cases) * self.repetitions,
                                    outcomes=outcomes, errors=sorted(set(errors)), deterministic_agreement=agree_all, assumptions=ASSUMPTIONS)
