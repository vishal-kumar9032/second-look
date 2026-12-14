"""Rebuild data/demo/baseline from the week-1 pages (run from the repo root)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from secondlook.demo import DEMO, demo_agent, demo_brief  # noqa: E402

out = DEMO / "baseline"
agent = demo_agent(out, week="week1", with_baseline=False)
brief = demo_brief()
plan = agent.propose_plan(brief)
research = agent.research(brief, plan)
path = agent.store.save_snapshot(brief.company, research.claims, {p.url: p.content_hash for p in research.pages if p.content_hash})
for c in research.claims:
    print(c.id, c.verified, c.change, c.statement)
print("saved", path)
