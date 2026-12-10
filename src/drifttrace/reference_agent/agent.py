"""Reference support agent: retrieval + *deterministic extractive* answer generation.

This is NOT an LLM. It is a transparent, reproducible stand-in whose behaviour is controlled by
versioned configuration (documents, chunking, retrieval, prompt policy, generation, tools). That
makes regressions injectable and controlled reruns exactly repeatable. The optional live LLM
provider (drifttrace.llm) is used only by the investigator, not by this agent.
"""
from __future__ import annotations
import json, re, time
from datetime import datetime, timezone
from typing import Any, Optional
from drifttrace.reference_agent.tools import ToolEnv, route_tool, run_service_status
from drifttrace.retrieval.bm25 import BM25Index, build_index
from drifttrace.tracing.schema import RetrievedChunk, RunTrace, ToolCall, TraceEvent
from drifttrace.utils.text import split_sentences, tokenize, norm
from drifttrace.versioning.models import VersionRecord

ABSTAIN_TEXT = "I don't have enough information in the help center to answer that. Please contact support at support@lumen.example."


class IncompleteVersionError(ValueError):
    pass


class SupportAgent:
    def __init__(self, rec: VersionRecord, env: Optional[ToolEnv] = None):
        missing = rec.missing_sections()
        if missing:
            raise IncompleteVersionError(f"version {rec.version_id} has unrecorded sections {missing}; it cannot be instantiated")
        self.rec = rec
        self.env = env or ToolEnv()
        self.index: BM25Index = build_index(rec)

    # ------------------------------------------------------------------
    def answer(self, question: str, case_id: str = "adhoc", repetition: int = 0) -> RunTrace:
        rec = self.rec
        t0 = time.perf_counter()
        tr = RunTrace(run_id=f"{rec.version_id}|{case_id}|r{repetition}", case_id=case_id, version_id=rec.version_id,
                      repetition=repetition, mode=rec.run_mode, question=question, prompt_version=rec.prompt.prompt_version,
                      model_config_summary={"generator": rec.generation.name, "max_sentences": rec.generation.max_sentences, "llm": None},
                      started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
        seq = [0]

        def ev(t: str, **data: Any) -> None:
            tr.events.append(TraceEvent(seq=seq[0], type=t, t_ms=round((time.perf_counter() - t0) * 1000, 3), data=data))
            seq[0] += 1

        try:
            ev("question", text=question)
            self._run(tr, ev, question)
        except Exception as e:  # execution error is recorded, never crashes the harness
            tr.error = f"{type(e).__name__}: {e}"
            ev("error", message=tr.error)
        tr.duration_ms = round((time.perf_counter() - t0) * 1000, 3)
        return tr

    # ------------------------------------------------------------------
    def _run(self, tr: RunTrace, ev, question: str) -> None:
        rec, pol, gen = self.rec, self.rec.prompt.policy, self.rec.generation
        tool = route_tool(question)
        ev("tool_route", routed_tool=tool)
        if tool:
            cfg = rec.tools.get(tool)
            if cfg is None or not cfg.enabled:
                tr.tool_calls.append(ToolCall(tool=tool, status="unavailable", detail="tool not enabled in this version"))
                ev("tool_call", tool=tool, status="unavailable")
                self._abstain(tr, ev, "tool_unavailable")
                return
            res = run_service_status(question, self.env)
            tr.tool_calls.append(ToolCall(tool=tool, status=res["status"], detail=res.get("detail"), result=res.get("result")))
            ev("tool_call", tool=tool, status=res["status"], detail=res.get("detail"))
            if res["status"] == "ok":
                tr.answer = res["answer"] + (f" [tool:{tool}]" if pol.cite_sources else "")
                tr.citations = [f"tool:{tool}"] if pol.cite_sources else []
                ev("answer", abstained=False, source="tool")
                return
            self._abstain(tr, ev, "tool_error")
            return
        # ---- retrieval
        hits = self.index.search(question, rec.retrieval.top_k, rec.retrieval.min_score)
        tr.retrieved = [RetrievedChunk(rank=i + 1, chunk_id=c.chunk_id, doc_id=c.doc_id, score=round(s, 4), snippet=c.text[:240])
                        for i, (c, s) in enumerate(hits)]
        ev("retrieval", method=rec.retrieval.method, top_k=rec.retrieval.top_k, chunk_ids=[c.chunk_id for c, _ in hits],
           scores=[round(s, 4) for _, s in hits])
        # ---- policy: prefer most recent doc per topic
        if pol.prefer_recent_docs and hits:
            hits = self._prefer_recent(hits, ev)
        # ---- policy: weak evidence -> abstain
        q_terms = sorted(set(tokenize(question)))
        covered, total = 0.0, 0.0
        found = set()
        for c, _ in hits:
            found |= set(tokenize(c.text))
        for t in q_terms:
            w = self.index.idf_of(t)
            total += w
            if t in found:
                covered += w
        coverage = covered / total if total else 0.0
        ev("policy_check", coverage=round(coverage, 3), threshold=pol.min_query_coverage, abstain_on_weak_evidence=pol.abstain_on_weak_evidence, n_hits=len(hits))
        if not hits or (pol.abstain_on_weak_evidence and coverage < pol.min_query_coverage):
            self._abstain(tr, ev, "weak_evidence" if hits else "no_retrieval_hits")
            return
        # ---- extractive generation
        picked = self._select_sentences(q_terms, hits, gen)
        if not picked:
            self._abstain(tr, ev, "no_supporting_sentence")
            return
        parts, cites = [], []
        for text, cid in picked:
            parts.append(f"{text} [{cid}]" if pol.cite_sources else text)
            if pol.cite_sources and cid not in cites:
                cites.append(cid)
        tr.answer = " ".join(parts)
        tr.citations = cites
        ev("generation", generator=gen.name, n_sentences=len(picked), sources=[cid for _, cid in picked])
        ev("answer", abstained=False, source="retrieval")

    def _abstain(self, tr: RunTrace, ev, reason: str) -> None:
        tr.abstained, tr.abstain_reason, tr.answer = True, reason, ABSTAIN_TEXT
        ev("answer", abstained=True, reason=reason)

    def _prefer_recent(self, hits, ev):
        best: dict[str, tuple[str, str]] = {}
        for c, _ in hits:
            d = self.rec.documents[c.doc_id]
            key = d.topic or c.doc_id
            cand = (d.effective_date or "", c.doc_id)
            if key not in best or cand > best[key]:
                best[key] = cand
        kept = [(c, s) for c, s in hits if best[self.rec.documents[c.doc_id].topic or c.doc_id][1] == c.doc_id]
        dropped = sorted({c.doc_id for c, _ in hits} - {c.doc_id for c, _ in kept})
        ev("policy_check", rule="prefer_recent_docs", dropped_docs=dropped)
        return kept

    def _select_sentences(self, q_terms, hits, gen):
        cands = []  # (score, chunk_rank, pos, text, chunk_id, doc_id)
        seen = set()
        for rank, (c, _) in enumerate(hits):
            for pos, sent in enumerate(split_sentences(c.text)):
                key = norm(sent)
                if key in seen:
                    continue
                st = set(tokenize(sent))
                matched = [t for t in q_terms if t in st]
                if len(matched) < gen.min_sentence_overlap:
                    continue
                seen.add(key)
                cands.append((sum(self.index.idf_of(t) for t in matched), rank, pos, sent, c.chunk_id, c.doc_id))
        if not cands:
            return []
        top = max(x[0] for x in cands)
        cands = [x for x in cands if x[0] >= gen.relative_score_floor * top]
        # round-robin by document (docs ordered by best chunk rank) so multi-document questions get cross-document evidence
        by_doc: dict[str, list] = {}
        for x in sorted(cands, key=lambda x: (-x[0], x[1], x[2])):
            by_doc.setdefault(x[5], []).append(x)
        doc_order = sorted(by_doc, key=lambda d: min(x[1] for x in by_doc[d]))
        chosen: list = []
        level = 0
        while len(chosen) < gen.max_sentences and any(len(by_doc[d]) > level for d in doc_order):
            for d in doc_order:
                if len(by_doc[d]) > level and len(chosen) < gen.max_sentences:
                    chosen.append(by_doc[d][level])
            level += 1
        chosen.sort(key=lambda x: (x[1], x[2]))
        return [(x[3], x[4]) for x in chosen]
