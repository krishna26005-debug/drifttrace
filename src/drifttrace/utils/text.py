"""Tokenisation helpers shared by retrieval, the reference agent and evaluation."""
from __future__ import annotations
import re

STOPWORDS = frozenset("""a an and are as at be but by can could do does did for from has have how i if in into is it its
me my no not of on or our so than that the their them then there these they this to up us was we what when where which who
whom will with would you your yours should may might must am been being were get got just also any all some more most other
such only own same too very s t cant dont wont isnt arent""".split())

_TOKEN = re.compile(r"[a-z0-9]+")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z$0-9\"'(])")


def _undouble(t: str) -> str:
    return t[:-1] if len(t) > 3 and t[-1] == t[-2] and t[-1].isalpha() else t


def stem(tok: str) -> str:
    """Very light suffix stripper (deterministic, dependency-free)."""
    if len(tok) <= 3 or tok.isdigit():
        return tok
    for suf in ("ations", "ation", "ings", "ing", "ies", "ed", "es", "s"):
        if tok.endswith(suf) and len(tok) - len(suf) >= 3:
            base = tok[: -len(suf)]
            return _undouble(base + "y" if suf == "ies" else base)
    return _undouble(tok)


def tokenize(text: str, drop_stop: bool = True) -> list[str]:
    toks = _TOKEN.findall(text.lower())
    if drop_stop:
        toks = [t for t in toks if t not in STOPWORDS]
    return [stem(t) for t in toks]


def split_sentences(text: str) -> list[str]:
    parts = _SENT_SPLIT.split(text.strip())
    return [p.strip() for p in parts if p.strip()]


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()
