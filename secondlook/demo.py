"""Helpers to run the bundled offline demo (fictional companies, recorded answers)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from .agent import Agent
from .fetch import Fetcher
from .llm import BaseLLM, ReplayLLM
from .models import FounderBrief
from .store import Store

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "data" / "demo"


def demo_brief() -> FounderBrief:
    return FounderBrief.model_validate(json.loads((DEMO / "brief.json").read_text()))


def demo_store(workdir: Path, with_baseline: bool = True) -> Store:
    """A fresh store, seeded with last week's scan so the demo shows changes."""
    workdir = Path(workdir)
    if workdir.exists():
        shutil.rmtree(workdir)
    store = Store(workdir)
    baseline = DEMO / "baseline" / "snapshots"
    if with_baseline and baseline.exists():
        for f in baseline.glob("*.json"):
            shutil.copy(f, workdir / "snapshots" / f.name)
    return store


def demo_agent(workdir: Path, week: str = "week2", llm: BaseLLM | None = None, with_baseline: bool = True) -> Agent:
    return Agent(
        llm=llm or ReplayLLM(DEMO / "llm" / week),
        fetcher=Fetcher(demo_sites=DEMO / "sites" / week),
        store=demo_store(workdir, with_baseline=with_baseline),
    )
