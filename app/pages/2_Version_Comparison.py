import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import difflib
import streamlit as st
from components import ui

sid = ui.setup("Version Comparison", "What changed between version A and version B (from recorded version metadata only)?")
b = ui.bundle(sid)
d = b["version_diff"]
va, vb = b["base"]["version_a"], b["version_b"]

st.markdown(f"**A:** `{d['version_a']}` &nbsp;→&nbsp; **B:** `{d['version_b']}`")
if d["missing_in_a"] or d["missing_in_b"]:
    st.warning(f"**Missing metadata.** Not recorded in A: {d['missing_in_a'] or 'none'}; not recorded in B: {d['missing_in_b'] or 'none'}. "
               "DriftTrace reports these as *unknown*; it does not assume they are unchanged and cannot test them.")
if not d["units"]:
    st.success("No recorded differences between the versions.")
rows = []
for u in d["units"]:
    rows.append({"unit": u["unit_id"], "kind": u["kind"], "what changed": u["label"], "testable": "yes" if u["testable"] else f"no – {u['untestable_reason']}",
                 "details": "; ".join(f"{l['path']}: {l['before']!r} → {l['after']!r}" if not str(l['path']).endswith('template') else f"{l['path']} changed" for l in u["leaf_changes"])[:300]})
st.subheader(f"Change units ({len(rows)})")
st.dataframe(rows, hide_index=True, width="stretch")
st.caption("Units are the granularity of hypotheses and controlled reruns: one per document, config section, prompt template/policy, or tool. "
           "Known unchanged sections: " + (", ".join(d["unchanged_known_sections"]) or "none"))

docs = [u for u in d["units"] if u["unit_id"].startswith("doc:")]
if docs:
    st.subheader("Document changes")
    for u in docs:
        did = u["unit_id"].split(":", 2)[2]
        with st.expander(u["label"], expanded=len(docs) <= 2):
            ta = (va["documents"].get(did) or {}).get("text") or ""
            tb = (vb["documents"].get(did) or {}).get("text") or ""
            ca = (va["documents"].get(did) or {}).get("checksum")
            cb = (vb["documents"].get(did) or {}).get("checksum")
            st.caption(f"checksum A: `{(ca or 'n/a')[:12]}` · checksum B: `{(cb or 'n/a')[:12]}`")
            if ta and tb:
                wa, wb = ta.split(), tb.split()
                out = []
                for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, wa, wb).get_opcodes():
                    if op == "equal":
                        out.append(" ".join(wb[j1:j2]))
                    else:
                        if i2 > i1: out.append("~~" + " ".join(wa[i1:i2]) + "~~")
                        if j2 > j1: out.append("**" + " ".join(wb[j1:j2]) + "**")
                st.markdown(" ".join(out))
            else:
                st.code(tb or ta or "(document text not recorded)")
pu = [u for u in d["units"] if u["unit_id"].startswith("prompt:")]
if pu:
    st.subheader("Prompt changes")
    for u in pu:
        for l in u["leaf_changes"]:
            st.markdown(f"`{l['path']}`")
            if l["path"].endswith("template"):
                st.code("--- A\n" + str(l["before"]) + "\n--- B\n" + str(l["after"]))
            else:
                st.write(f"{l['before']!r} → {l['after']!r}")
    st.caption("Offline note: only prompt *policy* settings change the deterministic agent's behavior; template text is recorded and diffed but has no behavioral effect offline.")
