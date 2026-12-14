"""The Second Look agent: plan -> [founder approves] -> research -> verify ->
compare -> synthesise -> self-critique -> [founder decides] -> memo.

The agent never acts outside the app. It reads public pages the founder
approved and writes a memo that only contains insights the founder accepted.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from . import prompts
from .fetch import Fetcher
from .llm import BaseLLM
from .models import (
    Claim,
    Decision,
    FounderBrief,
    Insight,
    Page,
    Plan,
    PlanTarget,
    RunLog,
    StepLog,
)
from .store import Store
from .verify import VERIFY_THRESHOLD, compare_with_previous, quote_score, verify_claims

CATEGORIES = {"pricing", "product", "hiring", "positioning", "partnership", "other"}
CONF_RANK = {"low": 0, "medium": 1, "high": 2}
SUPPORT_CAP = {"strong": "high", "partial": "medium", "weak": "low"}
DEFAULT_FOCUS = ["pricing", "product launches", "hiring", "positioning"]


# ---- Shapes the model must return (lenient where small models drift) ----


class _ClaimDraft(BaseModel):
    category: str = "other"
    statement: str
    quote: str

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str) -> str:
        v = (v or "other").strip().lower()
        return v if v in CATEGORIES else "other"


class _ExtractOut(BaseModel):
    claims: list[_ClaimDraft] = Field(default_factory=list)


class _InsightDraft(BaseModel):
    headline: str
    so_what: str
    evidence: list[str] = Field(default_factory=list)
    confidence: str = "medium"
    counterpoint: str = ""
    would_change_my_mind: str = ""
    suggested_next_step: str = ""

    @field_validator("confidence")
    @classmethod
    def _conf(cls, v: str) -> str:
        v = (v or "medium").strip().lower()
        return v if v in CONF_RANK else "medium"


class _SynthOut(BaseModel):
    insights: list[_InsightDraft] = Field(default_factory=list)


class _Review(BaseModel):
    insight_id: str
    support: str = "partial"
    note: str = ""

    @field_validator("support")
    @classmethod
    def _sup(cls, v: str) -> str:
        v = (v or "partial").strip().lower()
        return v if v in SUPPORT_CAP else "partial"


class _CritiqueOut(BaseModel):
    reviews: list[_Review] = Field(default_factory=list)


@dataclass
class ResearchResult:
    pages: list[Page] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    gone: list[Claim] = field(default_factory=list)
    skipped_urls: list[str] = field(default_factory=list)

    @property
    def verified(self) -> list[Claim]:
        return [c for c in self.claims if c.verified]

    @property
    def news(self) -> list[Claim]:
        return [c for c in self.verified if c.change in ("new", "changed", "unknown")]


def _msgs(user: str) -> list[dict]:
    return [{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": user}]


class Agent:
    def __init__(self, llm: BaseLLM, fetcher: Fetcher, store: Store, max_pages: int = 12):
        self.llm = llm
        self.fetcher = fetcher
        self.store = store
        self.max_pages = max_pages
        self.log = RunLog(provider=llm.name)

    def _record(self, step: str, tier: str, started: float, usage=None, calls: int = 0, detail: str = ""):
        self.log.steps.append(
            StepLog(
                step=step,
                model=self.llm.model_for(tier) if calls else "",
                calls=calls,
                prompt_tokens=usage.prompt_tokens if usage else 0,
                completion_tokens=usage.completion_tokens if usage else 0,
                seconds=round(time.perf_counter() - started, 2),
                estimated=bool(usage and usage.estimated),
                detail=detail,
            )
        )

    # ---------------- Step 1: plan (then the founder approves it) ----------------

    def propose_plan(self, brief: FounderBrief) -> Plan:
        started = time.perf_counter()
        listing = "\n".join(
            f"- {c.name}: " + ", ".join(c.urls) for c in brief.competitors
        )
        user = prompts.PLAN.format(
            company=brief.company,
            one_liner=brief.one_liner,
            customers=brief.customers or "not given",
            question=brief.question,
            competitors=listing,
        )
        plan, usage, calls = self.llm.chat_json(_msgs(user), Plan, tier="fast", task_key="plan")
        plan = self.sanitize_plan(plan, brief)
        self._record("Plan research", "fast", started, usage, calls, f"{plan.url_count()} pages proposed")
        return plan

    @staticmethod
    def sanitize_plan(plan: Plan, brief: FounderBrief) -> Plan:
        """Keep only URLs the founder listed; add back any competitor the model dropped."""
        allowed = {c.name: set(c.urls) for c in brief.competitors}
        targets: dict[str, PlanTarget] = {}
        for t in plan.targets:
            name = next((n for n in allowed if n.lower() == t.name.strip().lower()), None)
            if not name:
                continue
            urls = [u for u in t.urls if u in allowed[name]]
            focus = [f.strip() for f in t.focus if f.strip()][:4] or list(DEFAULT_FOCUS)
            if name in targets:
                targets[name].urls += [u for u in urls if u not in targets[name].urls]
            else:
                targets[name] = PlanTarget(name=name, urls=urls, focus=focus)
        for c in brief.competitors:
            if c.name not in targets:
                targets[c.name] = PlanTarget(name=c.name, urls=list(c.urls), focus=list(DEFAULT_FOCUS))
            elif not targets[c.name].urls:
                targets[c.name].urls = list(c.urls)
        return Plan(
            goal=plan.goal or brief.question,
            targets=list(targets.values()),
            rationale=plan.rationale,
            suggested_extra_pages=plan.suggested_extra_pages[:5],
        )

    # ---------------- Step 2: research the approved plan ----------------

    def research(self, brief: FounderBrief, approved: Plan) -> ResearchResult:
        result = ResearchResult()
        prev_hashes = self.store.previous_hashes(brief.company)
        prev_claims = self.store.previous_claims(brief.company)

        # Fetch: only URLs in the approved plan, up to the page budget.
        started = time.perf_counter()
        jobs = [(t, u) for t in approved.targets for u in t.urls]
        if len(jobs) > self.max_pages:
            result.skipped_urls = [u for _, u in jobs[self.max_pages :]]
            jobs = jobs[: self.max_pages]
        focus_by_url = {}
        for target, url in jobs:
            page = self.fetcher.fetch(url, target.name)
            if page.status == "ok" and prev_hashes.get(url) == page.content_hash:
                page.status = "unchanged"
            result.pages.append(page)
            focus_by_url[url] = target.focus
        unchanged = sum(p.status == "unchanged" for p in result.pages)
        failed = sum(p.status in ("error", "blocked") for p in result.pages)
        self._record(
            "Fetch approved pages", "fast", started,
            detail=f"{len(result.pages)} pages, {unchanged} unchanged (skipped), {failed} failed",
        )

        # Extract facts only from pages that changed since the last scan.
        started = time.perf_counter()
        fresh: list[Claim] = []
        total_calls, total_usage = 0, None
        for page in result.pages:
            if page.status != "ok":
                continue
            user = prompts.EXTRACT.format(
                competitor=page.competitor,
                focus=", ".join(focus_by_url.get(page.url) or DEFAULT_FOCUS),
                url=page.url,
                text=page.text,
            )
            out, usage, calls = self.llm.chat_json(
                _msgs(user), _ExtractOut, tier="fast", task_key=f"extract:{page.url}"
            )
            total_calls += calls
            if total_usage is None:
                total_usage = usage
            else:
                total_usage.prompt_tokens += usage.prompt_tokens
                total_usage.completion_tokens += usage.completion_tokens
                total_usage.estimated = total_usage.estimated or usage.estimated
            for d in out.claims[:6]:
                fresh.append(
                    Claim(
                        id="tmp",
                        competitor=page.competitor,
                        category=d.category,
                        statement=d.statement.strip(),
                        quote=d.quote.strip(),
                        source_url=page.url,  # set by code, never by the model
                    )
                )
        self._record("Extract facts with quotes", "fast", started, total_usage, total_calls,
                     f"{len(fresh)} facts from {sum(p.status == 'ok' for p in result.pages)} changed pages")

        # Verify quotes and numbers against the pages (no model involved).
        started = time.perf_counter()
        fresh = verify_claims(fresh, result.pages)
        bad = sum(not c.verified for c in fresh)
        self._record("Verify quotes and numbers", "fast", started,
                     detail=f"{len(fresh) - bad} verified, {bad} held back")

        # Compare with the last scan.
        started = time.perf_counter()
        unchanged_urls = {p.url for p in result.pages if p.status == "unchanged"}
        carried = []
        for old in prev_claims:
            if old.source_url in unchanged_urls:
                c = old.model_copy()
                c.change, c.verified = "unchanged", True
                c.verify_note = "Page unchanged since last scan."
                carried.append(c)
        comparable = [c for c in prev_claims if c.source_url not in unchanged_urls]
        verified_fresh = [c for c in fresh if c.verified]
        _, gone = compare_with_previous(verified_fresh, comparable)
        # A fact only counts as gone if its quote has really left the page. This stops a
        # sloppy extraction this week from looking like a competitor change.
        page_by_url = {p.url: p for p in result.pages if p.status == "ok"}
        for g in gone:
            page = page_by_url.get(g.source_url)
            if page is None:
                continue  # page failed to load: say nothing rather than guess
            if quote_score(g.quote, page.text)[0] >= VERIFY_THRESHOLD:
                c = g.model_copy()
                c.change, c.verified = "unchanged", True
                c.verify_note = "Still on the page (carried from last scan)."
                carried.append(c)
            else:
                result.gone.append(g)
        result.claims = carried + fresh
        for i, c in enumerate(result.claims, start=1):
            c.id = f"F{i}"
        counts = {k: sum(c.change == k for c in result.verified) for k in ("new", "changed", "unchanged")}
        self._record("Compare with last scan", "fast", started,
                     detail=f"{counts['new']} new, {counts['changed']} changed, "
                            f"{counts['unchanged']} unchanged, {len(result.gone)} gone")
        return result

    # ---------------- Step 3: synthesise and self-critique ----------------

    def synthesize(self, brief: FounderBrief, research: ResearchResult) -> list[Insight]:
        started = time.perf_counter()
        if not research.news and not research.gone:
            self._record("Write insights", "smart", started,
                         detail="Nothing new or changed, so no model call was needed")
            return []
        lines = "\n".join(
            f"{c.id} | {c.competitor} | {c.category} | {c.change}"
            + (f" (was: {c.previous_statement})" if c.previous_statement else "")
            + f" | {c.statement}"
            for c in research.verified
        )
        gone = "\n".join(f"- {g.competitor}: {g.statement}" for g in research.gone) or "none"
        user = prompts.SYNTHESIZE.format(
            company=brief.company,
            one_liner=brief.one_liner,
            customers=brief.customers or "not given",
            question=brief.question,
            claims=lines,
            gone=gone,
        )
        out, usage, calls = self.llm.chat_json(_msgs(user), _SynthOut, tier="smart", task_key="synthesize")
        valid_ids = {c.id for c in research.verified}
        insights: list[Insight] = []
        dropped = 0
        for draft in out.insights[:4]:
            ev = [e.strip() for e in draft.evidence]
            good = [e for e in ev if e in valid_ids]
            if not good:
                dropped += 1  # no verified evidence, no insight
                continue
            insights.append(
                Insight(
                    id=f"I{len(insights) + 1}",
                    headline=draft.headline,
                    so_what=draft.so_what,
                    evidence=good,
                    dropped_evidence=[e for e in ev if e not in valid_ids],
                    confidence=draft.confidence,
                    counterpoint=draft.counterpoint,
                    would_change_my_mind=draft.would_change_my_mind,
                    suggested_next_step=draft.suggested_next_step,
                )
            )
        self._record("Write insights", "smart", started, usage, calls,
                     f"{len(insights)} insights, {dropped} dropped for missing evidence")
        if insights:
            self.critique(insights, research)
        return insights

    def critique(self, insights: list[Insight], research: ResearchResult) -> None:
        started = time.perf_counter()
        facts = "\n".join(f"{c.id} | {c.competitor} | {c.statement} | quote: \"{c.quote}\"" for c in research.verified)
        items = json.dumps(
            [{"insight_id": i.id, "headline": i.headline, "so_what": i.so_what, "evidence": i.evidence} for i in insights],
            indent=1,
        )
        user = prompts.CRITIQUE.format(claims=facts, insights=items)
        out, usage, calls = self.llm.chat_json(_msgs(user), _CritiqueOut, tier="fast", task_key="critique")
        reviews = {r.insight_id: r for r in out.reviews}
        lowered = 0
        for ins in insights:
            r = reviews.get(ins.id)
            if not r:
                ins.critic_support, ins.critic_note = "partial", "The reviewer did not check this one; read the evidence yourself."
                r_support = "partial"
            else:
                ins.critic_support, ins.critic_note = r.support, r.note
                r_support = r.support
            cap = SUPPORT_CAP[r_support]
            if CONF_RANK[cap] < CONF_RANK[ins.confidence]:
                ins.confidence = cap
                lowered += 1
        self._record("Second look (self-critique)", "fast", started, usage, calls,
                     f"{lowered} confidence levels lowered")


# ---------------- Memo (only what the founder accepted) ----------------


def build_memo(
    brief: FounderBrief,
    insights: list[Insight],
    decisions: list[Decision],
    claims: list[Claim],
    log: RunLog,
    review_seconds: Optional[float] = None,
    baseline_minutes: float = 95.0,
) -> str:
    by_claim = {c.id: c for c in claims}
    by_dec = {d.insight_id: d for d in decisions}
    today = datetime.now(timezone.utc).strftime("%d %b %Y")
    lines = [f"# Competitor memo: {brief.company}", f"_{today}. Question: {brief.question}_", ""]
    accepted = [(i, by_dec[i.id]) for i in insights if i.id in by_dec and by_dec[i.id].verdict != "reject"]
    rejected = [i for i in insights if i.id in by_dec and by_dec[i.id].verdict == "reject"]
    if not accepted:
        lines += ["No insights were accepted this week.", ""]
    for n, (ins, dec) in enumerate(accepted, start=1):
        headline = dec.edited_headline.strip() or ins.headline
        lines += [f"## {n}. {headline}", "", ins.so_what, ""]
        if dec.note.strip():
            lines += [f"**Founder's call:** {dec.note.strip()}", ""]
        lines += [f"Confidence: {ins.confidence}. Reviewer: {ins.critic_support or 'n/a'}. {ins.critic_note}", ""]
        lines += ["Evidence:"]
        for cid in ins.evidence:
            c = by_claim.get(cid)
            if c:
                lines.append(f"- {c.competitor}: \"{c.quote}\" ([source]({c.source_url}))")
        if ins.counterpoint:
            lines += ["", f"Could be wrong because: {ins.counterpoint}"]
        lines.append("")
    if rejected:
        lines += ["## Set aside by the founder", ""]
        for ins in rejected:
            note = by_dec[ins.id].note.strip()
            lines.append(f"- {ins.headline}" + (f" ({note})" if note else ""))
        lines.append("")
    lines += [
        "---",
        f"Run: {log.calls} model calls, about {log.tokens:,} tokens, {log.seconds:.0f}s of agent time"
        + (f", {review_seconds / 60:.1f} min of founder review" if review_seconds else "")
        + f". Manual baseline: about {baseline_minutes:.0f} min.",
        "Drafted by Second Look on free models. Every quote was checked against its source page; "
        "the founder chose what went into this memo.",
    ]
    return "\n".join(lines)
