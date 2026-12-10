"""Fetch real public docs (MkDocs, BSD-2-Clause) at two real release tags and snapshot the plain-text docs.
   python scripts/real_data_prepare.py        (needs git + network; writes data/real/mkdocs/{1.5.0,1.6.0}/*.md and SOURCE.json)
"""
import json, re, shutil, subprocess, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "real" / "mkdocs"
REPO = "https://github.com/mkdocs/mkdocs.git"
TAGS = ["1.5.0", "1.6.0"]
FILES = ["getting-started.md"] + [f"user-guide/{n}" for n in ("README.md", "choosing-your-theme.md", "cli.md", "configuration.md", "customizing-your-theme.md",
                                                                "deploying-your-docs.md", "installation.md", "localizing-your-theme.md", "writing-your-docs.md")]

def clean(t: str) -> str:
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"```.*?```", " ", t, flags=re.S)                 # drop fenced code blocks
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)                    # images
    t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)                # links -> text
    t = re.sub(r"^[>\s]*[#]+\s*", "", t, flags=re.M)               # headings / admonition markers
    t = re.sub(r"^[>\s]*(NOTE|DANGER|NEW|EXAMPLE|WARNING|TIP|BUG):\s*", "", t, flags=re.M)
    t = re.sub(r"\[([^\]]+)\]\[[^\]]*\]", r"\1", t)               # reference links [text][ref] -> text
    t = re.sub(r"\[([A-Za-z0-9 _.-]+)\]", r"\1", t)                # bare [Ref] -> Ref
    t = re.sub(r"__(\w+?)__", r"\1", t)
    t = re.sub(r"[`*]{1,3}", "", t)
    t = re.sub(r"^\s*[>?]+\s*", "", t, flags=re.M)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{2,}", "\n\n", t)).strip()

if __name__ == "__main__":
    meta = {"project": "MkDocs", "repo": REPO, "license": "BSD-2-Clause (see repo LICENSE)", "tags": {}, "note": "text extracted from docs/*.md; code blocks removed"}
    for tag in TAGS:
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "clone", "-q", "--depth", "1", "--branch", tag, REPO, d], check=True)
            sha = subprocess.run(["git", "-C", d, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            meta["tags"][tag] = sha
            dest = OUT / tag
            shutil.rmtree(dest, ignore_errors=True); dest.mkdir(parents=True, exist_ok=True)
            for f in FILES:
                (dest / f.replace("/", "__")).write_text(clean((Path(d) / "docs" / f).read_text(encoding="utf-8")), encoding="utf-8")
    (OUT / "SOURCE.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(meta)
