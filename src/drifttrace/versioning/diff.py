"""Version comparison into atomic *change units*, plus transplanting a unit between versions.

Units are the granularity at which the investigator forms hypotheses and runs controlled reruns:
  doc:added:<id> | doc:removed:<id> | doc:modified:<id> | doc:unknown:<id>
  section:chunking | section:retrieval | section:generation
  prompt:template | prompt:policy | tool:<name>
  unknown:<section>   (metadata missing -> cannot be inferred or tested)
"""
from __future__ import annotations
from typing import Any, Optional
from pydantic import BaseModel
from drifttrace.versioning.models import VersionRecord, SECTIONS


class LeafChange(BaseModel):
    path: str
    before: Any = None
    after: Any = None


class ChangeUnit(BaseModel):
    unit_id: str
    kind: str  # doc_added|doc_removed|doc_modified|doc_unknown|config|prompt|tool|unknown
    label: str
    leaf_changes: list[LeafChange] = []
    testable: bool = True
    untestable_reason: Optional[str] = None


class VersionDiff(BaseModel):
    version_a: str
    version_b: str
    units: list[ChangeUnit]
    unchanged_known_sections: list[str] = []
    missing_in_a: list[str] = []
    missing_in_b: list[str] = []

    def unit(self, unit_id: str) -> ChangeUnit:
        for u in self.units:
            if u.unit_id == unit_id:
                return u
        raise KeyError(unit_id)

    @property
    def n_changes(self) -> int:
        return len([u for u in self.units if u.kind != "unknown"])


def _leaves(d: dict, prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        p = f"{prefix}{k}"
        if isinstance(v, dict):
            out.update(_leaves(v, p + "."))
        else:
            out[p] = v
    return out


def _leaf_diff(a: dict, b: dict, prefix: str) -> list[LeafChange]:
    la, lb = _leaves(a, prefix), _leaves(b, prefix)
    return [LeafChange(path=p, before=la.get(p), after=lb.get(p)) for p in sorted(set(la) | set(lb)) if la.get(p) != lb.get(p)]


def diff_versions(a: VersionRecord, b: VersionRecord) -> VersionDiff:
    units: list[ChangeUnit] = []
    # ---- documents
    for did in sorted(set(a.documents) | set(b.documents)):
        da, db = a.documents.get(did), b.documents.get(did)
        if da is None:
            units.append(ChangeUnit(unit_id=f"doc:added:{did}", kind="doc_added", label=f"Document added: {did}",
                                    leaf_changes=[LeafChange(path=f"documents.{did}.checksum", after=db.checksum)],
                                    testable=db.text is not None, untestable_reason=None if db.text is not None else "document text not recorded"))
        elif db is None:
            units.append(ChangeUnit(unit_id=f"doc:removed:{did}", kind="doc_removed", label=f"Document removed: {did}",
                                    leaf_changes=[LeafChange(path=f"documents.{did}.checksum", before=da.checksum)]))
        elif da.checksum is None or db.checksum is None:
            units.append(ChangeUnit(unit_id=f"doc:unknown:{did}", kind="doc_unknown", label=f"Document {did}: checksum missing, change unknown",
                                    testable=False, untestable_reason="checksum missing on at least one side; no change is inferred"))
        elif da.checksum != db.checksum:
            lc = [LeafChange(path=f"documents.{did}.checksum", before=da.checksum, after=db.checksum)]
            for f in ("title", "effective_date", "status", "topic"):
                if getattr(da, f) != getattr(db, f):
                    lc.append(LeafChange(path=f"documents.{did}.{f}", before=getattr(da, f), after=getattr(db, f)))
            ok = db.text is not None and da.text is not None
            units.append(ChangeUnit(unit_id=f"doc:modified:{did}", kind="doc_modified", label=f"Document modified: {did}",
                                    leaf_changes=lc, testable=ok, untestable_reason=None if ok else "document text not recorded"))
    # ---- config sections
    missing_a, missing_b, unchanged = [], [], []
    for sec in ("chunking", "retrieval", "generation"):
        sa, sb = getattr(a, sec), getattr(b, sec)
        if sa is None or sb is None:
            (missing_a if sa is None else missing_b).append(sec)
            who = "A" if sa is None else "B"
            units.append(ChangeUnit(unit_id=f"unknown:{sec}", kind="unknown", label=f"{sec}: not recorded in version {who} (unknown, not assumed unchanged)",
                                    testable=False, untestable_reason=f"{sec} metadata missing in {who}"))
            continue
        lc = _leaf_diff(sa.model_dump(), sb.model_dump(), f"{sec}.")
        if lc:
            units.append(ChangeUnit(unit_id=f"section:{sec}", kind="config", label=f"{sec.capitalize()} configuration changed", leaf_changes=lc))
        else:
            unchanged.append(sec)
    # ---- prompt
    if a.prompt is None or b.prompt is None:
        who = "A" if a.prompt is None else "B"
        (missing_a if a.prompt is None else missing_b).append("prompt")
        units.append(ChangeUnit(unit_id="unknown:prompt", kind="unknown", label=f"prompt: not recorded in version {who}",
                                testable=False, untestable_reason=f"prompt metadata missing in {who}"))
    else:
        tl = []
        if a.prompt.prompt_version != b.prompt.prompt_version:
            tl.append(LeafChange(path="prompt.prompt_version", before=a.prompt.prompt_version, after=b.prompt.prompt_version))
        if a.prompt.template != b.prompt.template:
            tl.append(LeafChange(path="prompt.template", before=a.prompt.template, after=b.prompt.template))
        if tl:
            units.append(ChangeUnit(unit_id="prompt:template", kind="prompt", label="Prompt text/version changed", leaf_changes=tl))
        pl = _leaf_diff(a.prompt.policy.model_dump(), b.prompt.policy.model_dump(), "prompt.policy.")
        if pl:
            units.append(ChangeUnit(unit_id="prompt:policy", kind="prompt", label="Prompt policy settings changed", leaf_changes=pl))
        if not tl and not pl:
            unchanged.append("prompt")
    # ---- tools
    if a.tools is None or b.tools is None:
        who = "A" if a.tools is None else "B"
        (missing_a if a.tools is None else missing_b).append("tools")
        units.append(ChangeUnit(unit_id="unknown:tools", kind="unknown", label=f"tools: not recorded in version {who}",
                                testable=False, untestable_reason=f"tool metadata missing in {who}"))
    else:
        for t in sorted(set(a.tools) | set(b.tools)):
            ta = a.tools[t].model_dump() if t in a.tools else None
            tb = b.tools[t].model_dump() if t in b.tools else None
            if ta != tb:
                lc = _leaf_diff(ta or {}, tb or {}, f"tools.{t}.")
                if ta is None or tb is None:
                    lc = [LeafChange(path=f"tools.{t}", before=ta, after=tb)]
                units.append(ChangeUnit(unit_id=f"tool:{t}", kind="tool", label=f"Tool configuration changed: {t}", leaf_changes=lc))
    return VersionDiff(version_a=a.version_id, version_b=b.version_id, units=units,
                       unchanged_known_sections=unchanged, missing_in_a=missing_a, missing_in_b=missing_b)


def transplant(target: VersionRecord, source: VersionRecord, unit: ChangeUnit, new_id: str) -> VersionRecord:
    """Return a copy of ``target`` whose state for ``unit`` equals ``source``'s state."""
    if not unit.testable:
        raise ValueError(f"unit {unit.unit_id} is not testable: {unit.untestable_reason}")
    out = target.model_copy(deep=True)
    out.version_id = new_id
    uid = unit.unit_id
    if uid.startswith("doc:"):
        did = uid.split(":", 2)[2]
        if did in source.documents:
            out.documents[did] = source.documents[did].model_copy(deep=True)
        else:
            out.documents.pop(did, None)
    elif uid.startswith("section:"):
        sec = uid.split(":", 1)[1]
        setattr(out, sec, getattr(source, sec).model_copy(deep=True))
    elif uid == "prompt:template":
        if out.prompt is None or source.prompt is None:
            raise ValueError("prompt metadata missing")
        out.prompt.prompt_version = source.prompt.prompt_version
        out.prompt.template = source.prompt.template
    elif uid == "prompt:policy":
        if out.prompt is None or source.prompt is None:
            raise ValueError("prompt metadata missing")
        out.prompt.policy = source.prompt.policy.model_copy(deep=True)
    elif uid.startswith("tool:"):
        t = uid.split(":", 1)[1]
        if out.tools is None or source.tools is None:
            raise ValueError("tool metadata missing")
        if t in source.tools:
            out.tools[t] = source.tools[t].model_copy(deep=True)
        else:
            out.tools.pop(t, None)
    else:
        raise ValueError(f"cannot transplant {uid}")
    return out
