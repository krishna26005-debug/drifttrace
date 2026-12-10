"""Fetch real public docs (MkDocs, BSD-2-Clause) at 7 release tags; snapshot ALL user/dev-guide docs and their sections.
   python scripts/real_data_prepare_multi.py   (needs git + network; writes data/real/mkdocs_multi/<tag>/)
Per tag: <docid>.md (cleaned text) and sections.json (heading + cleaned body per H2/H3 section).
"""
import json, re, subprocess, tempfile
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from real_data_prepare import clean
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "real" / "mkdocs_multi"
REPO = "https://github.com/mkdocs/mkdocs.git"
TAGS = ["1.0.4", "1.1.2", "1.2.4", "1.3.1", "1.4.3", "1.5.3", "1.6.1"]
SKIP = ("release-notes", "about/", "img/", "CNAME")

def doc_id(rel: str) -> str:
    return "MK-" + rel[:-3].replace("/", "-").replace("user-guide-", "ug-").replace("dev-guide-", "dg-")

def clean_heading(h: str) -> str:
    h = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", h)
    return re.sub(r"[`*#]|\{#.*?\}|<[^>]+>", "", h).strip()

def sections(raw: str):
    raw = re.sub(r"```.*?```", " ", raw, flags=re.S)
    parts = re.split(r"^(#{2,3})[ \t]+(.+?)[ \t]*$", raw, flags=re.M)
    out = []
    for i in range(1, len(parts) - 2, 3):
        body = clean(parts[i + 2])
        out.append({"heading": clean_heading(parts[i + 1]), "body": body})
    return out

if __name__ == "__main__":
    meta = {"project": "MkDocs", "repo": REPO, "license": "BSD-2-Clause (see repo LICENSE)", "tags": {}, "excluded": list(SKIP),
            "note": "docs/**/*.md except release notes/about; code blocks removed; sections = H2/H3"}
    for tag in TAGS:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, REPO, d], check=True)
            meta["tags"][tag] = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            dest = OUT / tag; dest.mkdir(parents=True, exist_ok=True)
            for old in dest.glob("*"): old.unlink()
            secs = {}
            for p in sorted((Path(d) / "docs").rglob("*.md")):
                rel = p.relative_to(Path(d) / "docs").as_posix()
                if any(s in rel for s in SKIP): continue
                raw = p.read_text(encoding="utf-8", errors="replace")
                did = doc_id(rel)
                (dest / f"{did}.md").write_text(clean(raw), encoding="utf-8")
                secs[did] = sections(raw)
            (dest / "sections.json").write_text(json.dumps(secs, indent=0), encoding="utf-8")
            print(tag, len(secs), "docs", sum(len(v) for v in secs.values()), "sections")
    (OUT / "SOURCE.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
