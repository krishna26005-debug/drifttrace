"""Project paths. Everything is resolved relative to the repository root (no absolute paths)."""
from __future__ import annotations
import os
from pathlib import Path


def project_root() -> Path:
    env = os.environ.get("DRIFTTRACE_ROOT")
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[3]


ROOT = project_root()
KB_DIR = ROOT / "data" / "knowledge_base"
BASE_KB_DIR = KB_DIR / "base"
VARIANT_DIR = KB_DIR / "variants"
FIXTURE_DIR = ROOT / "data" / "fixtures"
SAMPLE_RUNS_DIR = ROOT / "data" / "sample_runs"
RUNTIME_DIR = ROOT / "data" / "runtime"
BENCH_DIR = ROOT / "benchmarks"
CONFIG_DIR = ROOT / "configs"
REPORTS_DIR = ROOT / "reports"
