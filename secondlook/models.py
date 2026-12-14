"""Data shapes shared by the agent, the UI and the tests."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Category = Literal["pricing", "product", "hiring", "positioning", "partnership", "other"]
Confidence = Literal["low", "medium", "high"]
Support = Literal["strong", "partial", "weak"]
Change = Literal["new", "changed", "unchanged", "unknown"]


class Competitor(BaseModel):
    name: str
    urls: list[str] = Field(default_factory=list)


class FounderBrief(BaseModel):
    company: str
    one_liner: str
    customers: str = ""
    question: str = "What changed at my competitors this week, and does any of it need a decision from me?"
    competitors: list[Competitor]


class PlanTarget(BaseModel):
    name: str
    urls: list[str]
    focus: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    goal: str
    targets: list[PlanTarget]
    rationale: str = ""
    suggested_extra_pages: list[str] = Field(default_factory=list)

    def url_count(self) -> int:
        return sum(len(t.urls) for t in self.targets)


class Page(BaseModel):
    url: str
    competitor: str
    title: str = ""
    text: str = ""
    content_hash: str = ""
    status: Literal["ok", "unchanged", "error", "blocked"] = "ok"
    error: str = ""
    injection_flags: list[str] = Field(default_factory=list)


class Claim(BaseModel):
    id: str
    competitor: str
    category: Category = "other"
    statement: str
    quote: str
    source_url: str
    verified: bool = False
    match_score: float = 0.0
    verify_note: str = ""
    change: Change = "unknown"
    previous_statement: Optional[str] = None


class Insight(BaseModel):
    id: str
    headline: str
    so_what: str
    evidence: list[str] = Field(default_factory=list)
    confidence: Confidence = "medium"
    counterpoint: str = ""
    would_change_my_mind: str = ""
    suggested_next_step: str = ""
    critic_support: Optional[Support] = None
    critic_note: str = ""
    dropped_evidence: list[str] = Field(default_factory=list)


class Decision(BaseModel):
    insight_id: str
    verdict: Literal["accept", "edit", "reject"]
    edited_headline: str = ""
    note: str = ""


class StepLog(BaseModel):
    step: str
    model: str = ""
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    seconds: float = 0.0
    estimated: bool = False
    detail: str = ""


class RunLog(BaseModel):
    provider: str = ""
    steps: list[StepLog] = Field(default_factory=list)

    @property
    def calls(self) -> int:
        return sum(s.calls for s in self.steps)

    @property
    def tokens(self) -> int:
        return sum(s.prompt_tokens + s.completion_tokens for s in self.steps)

    @property
    def seconds(self) -> float:
        return round(sum(s.seconds for s in self.steps), 2)
