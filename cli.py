"""Headless run of Second Look, useful for judges and tests.

    python cli.py --demo                 # offline demo, auto-accepts nothing
    python cli.py --provider groq --brief my_brief.json

The CLI stops at both human checkpoints and asks you in the terminal.
Use --yes to approve the plan as proposed (the insight decisions are still yours).
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from secondlook.agent import Agent, build_memo
from secondlook.demo import demo_agent, demo_brief
from secondlook.fetch import Fetcher
from secondlook.llm import make_llm
from secondlook.models import Decision, FounderBrief
from secondlook.store import Store


def ask(prompt: str, choices: str) -> str:
    while True:
        ans = input(f"{prompt} [{choices}] ").strip().lower()
        if ans and ans[0] in choices:
            return ans[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--demo", action="store_true", help="offline demo with recorded answers")
    ap.add_argument("--provider", default="groq", help="groq | openrouter | gemini | ollama")
    ap.add_argument("--brief", type=Path, help="JSON brief (see data/demo/brief.json)")
    ap.add_argument("--yes", action="store_true", help="approve the proposed plan without editing")
    ap.add_argument("--decide", default="", help="non-interactive decisions, e.g. 'a,e,a,r'")
    ap.add_argument("--out", type=Path, default=Path("memo.md"))
    args = ap.parse_args()

    if args.demo:
        brief = demo_brief()
        agent = demo_agent(Path(tempfile.gettempdir()) / "secondlook-cli-demo")
    else:
        if not args.brief:
            ap.error("--brief is required unless --demo")
        brief = FounderBrief.model_validate(json.loads(args.brief.read_text()))
        data = Path(os.environ.get("SECONDLOOK_DATA", ".secondlook_data"))
        agent = Agent(make_llm(args.provider, cache_dir=data / "llm_cache"), Fetcher(), Store(data))

    plan = agent.propose_plan(brief)
    print(f"\nPLAN: {plan.goal}")
    for t in plan.targets:
        for u in t.urls:
            print(f"  - {t.name}: {u}  (focus: {', '.join(t.focus)})")
    if not args.yes and ask("Checkpoint 1: approve this plan?", "yn") != "y":
        print("Stopped. Nothing was fetched.")
        return

    research = agent.research(brief, plan)
    for p in research.pages:
        for flag in p.injection_flags:
            print(f"  ! {p.url} has text aimed at AI assistants (ignored): {flag}")
    held = [c for c in research.claims if not c.verified]
    print(f"\n{len(research.verified)} facts verified, {len(held)} held back")
    for c in held:
        print(f"  held back: {c.statement} ({c.verify_note})")

    insights = agent.synthesize(brief, research)
    preset = [x.strip() for x in args.decide.split(",") if x.strip()]
    decisions = []
    for n, ins in enumerate(insights):
        print(f"\n{ins.id}. {ins.headline}\n   {ins.so_what}\n   confidence {ins.confidence}, "
              f"second look: {ins.critic_support}. {ins.critic_note}")
        v = preset[n][0] if n < len(preset) else ask("Checkpoint 2: accept, edit or reject?", "aer")
        verdict = {"a": "accept", "e": "edit", "r": "reject"}[v]
        headline = input("   New headline: ") if verdict == "edit" and not preset else ""
        decisions.append(Decision(insight_id=ins.id, verdict=verdict, edited_headline=headline))

    agent.store.save_snapshot(brief.company, research.claims,
                              {p.url: p.content_hash for p in research.pages if p.content_hash})
    memo = build_memo(brief, insights, decisions, research.claims, agent.log)
    args.out.write_text(memo)
    print(f"\nMemo written to {args.out}. {agent.log.calls} model calls, about {agent.log.tokens:,} tokens.")


if __name__ == "__main__":
    main()
