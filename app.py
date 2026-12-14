"""Second Look: Streamlit app.

Run:  streamlit run app.py
"""
from __future__ import annotations

import os
import tempfile
import time
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

from secondlook.agent import Agent, build_memo
from secondlook.demo import DEMO, demo_agent, demo_brief
from secondlook.fetch import Fetcher
from secondlook.llm import PRESETS, LLMError, make_llm
from secondlook.models import Competitor, Decision, FounderBrief, Plan, PlanTarget
from secondlook.store import Store

st.set_page_config(page_title="Second Look", page_icon="🔎", layout="wide")

PROVIDERS = {
    "Demo (offline, no key needed)": "demo",
    "Groq (free tier)": "groq",
    "OpenRouter (free models)": "openrouter",
    "Google AI Studio (free tier)": "gemini",
    "Ollama (local open-weight)": "ollama",
}
CONF_ICON = {"high": "🟢 high", "medium": "🟡 medium", "low": "🔴 low"}
SUPPORT_ICON = {"strong": "✅ strong", "partial": "🟡 partial", "weak": "⚠️ weak", None: "not reviewed"}
CHANGE_ICON = {"new": "🆕 new", "changed": "🔁 changed", "unchanged": "· unchanged", "unknown": "first scan"}

ss = st.session_state
ss.setdefault("sid", uuid.uuid4().hex[:8])
ss.setdefault("stage", "brief")


def reset() -> None:
    for k in list(ss.keys()):
        if k not in ("sid",):
            del ss[k]
    ss.stage = "brief"


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Settings")
    provider_label = st.selectbox("Model provider", list(PROVIDERS), key="provider_label")
    provider = PROVIDERS[provider_label]
    preset = PRESETS[provider]
    api_key, fast_model, smart_model = "", "", ""
    if provider != "demo":
        if preset["key_env"]:
            api_key = st.text_input(
                f"Free API key ({preset['key_env']})",
                type="password",
                value=os.environ.get(preset["key_env"], ""),
                help="Kept only in this browser session. Never written to disk or logs.",
            )
        fast_model = st.text_input("Fast model (extraction, review)", preset["fast"])
        smart_model = st.text_input("Smart model (insights)", preset["smart"])
    st.caption(f"Plan: {preset['plan']}. No paid models are used.")
    baseline = st.number_input(
        "Your manual time for this task (minutes)", 10, 600, 95,
        help="How long checking these pages and writing a memo takes you by hand.",
    )
    max_pages = st.slider("Page budget per scan", 3, 30, 12)
    st.button("Start over", on_click=reset, use_container_width=True)
    st.divider()
    st.caption(
        "Second Look reads only the public pages you approve, checks every quote against "
        "its page, and never contacts anyone. You decide what goes into the memo."
    )


if ss.get("agent_provider") != provider:
    ss.pop("agent", None)  # a new provider needs a new agent
    ss.agent_provider = provider


def get_agent() -> Agent:
    if "agent" in ss:
        return ss.agent
    if provider == "demo":
        work = Path(tempfile.gettempdir()) / f"secondlook-demo-{ss.sid}"
        agent = demo_agent(work)
    else:
        data = Path(os.environ.get("SECONDLOOK_DATA", ".secondlook_data"))
        llm = make_llm(
            provider, api_key=api_key, fast_model=fast_model, smart_model=smart_model,
            cache_dir=data / "llm_cache",
        )
        agent = Agent(llm=llm, fetcher=Fetcher(), store=Store(data))
    agent.max_pages = max_pages
    ss.agent = agent
    return agent


# ------------------------------------------------------------------ header
st.title("🔎 Second Look")
st.markdown(
    "**A competitor-watch agent for founders that shows its work.** It plans the scan, you approve "
    "it, it reads the pages and checks every quote, then you decide what matters."
)
stages = ["brief", "plan", "review", "memo"]
labels = ["1. Brief", "2. Approve the plan", "3. Decide on insights", "4. Memo and report"]
current = stages.index(ss.stage)
st.progress((current + 1) / len(stages), text=" → ".join(
    f"**{l}**" if i == current else l for i, l in enumerate(labels)))

# ------------------------------------------------------------------ 1. brief
with st.expander("1. Founder brief", expanded=ss.stage == "brief"):
    demo = provider == "demo"
    base = ss.get("brief") or (demo_brief() if demo else FounderBrief(
        company="", one_liner="", competitors=[Competitor(name="", urls=[])]))
    if demo:
        st.info("Demo mode uses fictional companies on reserved .example sites and recorded "
                "model answers, so it runs free and offline. Pick a free provider in the sidebar "
                "to scan real public pages.")
    c1, c2 = st.columns(2)
    company = c1.text_input("Your company", base.company, disabled=demo)
    one_liner = c2.text_input("What it does", base.one_liner, disabled=demo)
    customers = c1.text_input("Who your customers are", base.customers, disabled=demo)
    question = c2.text_input("What you want to know", base.question, disabled=demo)
    comp_df = pd.DataFrame(
        [{"Competitor": c.name, "Public page URLs (comma separated)": ", ".join(c.urls)}
         for c in base.competitors]
    )
    comp_df = st.data_editor(comp_df, num_rows="dynamic", use_container_width=True,
                             disabled=demo, key="comp_editor")
    if st.button("Propose a research plan", type="primary", disabled=ss.stage != "brief"):
        comps = []
        for _, row in comp_df.iterrows():
            name = str(row.iloc[0] or "").strip()
            urls = [u.strip() for u in str(row.iloc[1] or "").split(",") if u.strip().startswith("http")]
            if name and urls:
                comps.append(Competitor(name=name, urls=urls))
        if not (company and comps):
            st.error("Add your company and at least one competitor with a page URL.")
        else:
            brief = FounderBrief(company=company, one_liner=one_liner, customers=customers,
                                 question=question or base.question, competitors=comps)
            try:
                with st.spinner("Drafting a research plan…"):
                    ss.brief = brief
                    ss.plan = get_agent().propose_plan(brief)
                ss.plan_shown_at = time.time()
                ss.stage = "plan"
                st.rerun()
            except LLMError as exc:
                ss.pop("agent", None)
                st.error(str(exc))

# ------------------------------------------------------------------ 2. plan (checkpoint 1)
if ss.stage in ("plan", "review", "memo"):
    with st.expander("2. Approve the research plan  ·  checkpoint 1", expanded=ss.stage == "plan"):
        plan: Plan = ss.plan
        st.markdown(f"**Goal:** {plan.goal}")
        if plan.rationale:
            st.caption(plan.rationale)
        st.markdown("Nothing is fetched until you approve. Untick pages you don't want read, "
                    "edit the focus, or add a page.")
        rows = [{"Read": True, "Competitor": t.name, "URL": u, "Focus": ", ".join(t.focus)}
                for t in plan.targets for u in t.urls]
        edited = st.data_editor(pd.DataFrame(rows), num_rows="dynamic", use_container_width=True,
                                disabled=ss.stage != "plan", key="plan_editor")
        if plan.suggested_extra_pages:
            st.caption("The agent suggests you could also add: " + "; ".join(plan.suggested_extra_pages))
        if ss.stage == "plan" and st.button("Approve plan and run the scan", type="primary"):
            targets: dict[str, PlanTarget] = {}
            for _, r in edited.iterrows():
                if not bool(r["Read"]) or not str(r["URL"] or "").startswith("http"):
                    continue
                name = str(r["Competitor"] or "Other").strip()
                focus = [f.strip() for f in str(r["Focus"] or "").split(",") if f.strip()]
                t = targets.setdefault(name, PlanTarget(name=name, urls=[], focus=focus))
                t.urls.append(str(r["URL"]).strip())
            if not targets:
                st.error("Keep at least one page to read.")
            else:
                ss.approved_plan = Plan(goal=plan.goal, targets=list(targets.values()),
                                        rationale=plan.rationale)
                ss.plan_review_s = time.time() - ss.plan_shown_at
                agent = get_agent()
                try:
                    with st.status("Running the scan…", expanded=True) as status:
                        st.write("Reading the approved pages and extracting quoted facts…")
                        ss.research = agent.research(ss.brief, ss.approved_plan)
                        st.write("Checking every quote and number against its page…")
                        st.write("Writing insights, then giving them a second look…")
                        ss.insights = agent.synthesize(ss.brief, ss.research)
                        status.update(label="Scan finished", state="complete")
                    ss.insights_shown_at = time.time()
                    ss.stage = "review"
                    st.rerun()
                except LLMError as exc:
                    st.error(str(exc))

# ------------------------------------------------------------------ 3. evidence + decisions (checkpoint 2)
if ss.stage in ("review", "memo"):
    research = ss.research
    with st.expander("Evidence the agent collected", expanded=False):
        m = st.columns(5)
        m[0].metric("Pages read", sum(p.status == "ok" for p in research.pages))
        m[1].metric("Unchanged, skipped", sum(p.status == "unchanged" for p in research.pages))
        m[2].metric("Facts verified", len(research.verified))
        m[3].metric("Held back", sum(not c.verified for c in research.claims))
        m[4].metric("Pages with AI-aimed text", sum(bool(p.injection_flags) for p in research.pages))
        for p in research.pages:
            if p.injection_flags:
                st.warning(f"**{p.url}** contains text aimed at AI assistants. It was treated as "
                           f"data and ignored as an instruction: “{p.injection_flags[0]}”")
            if p.status in ("error", "blocked"):
                st.error(f"Could not read {p.url}: {p.error}")
        flagged = {p.url for p in research.pages if p.injection_flags}
        st.dataframe(pd.DataFrame([{
            "ID": c.id, "Check": "✅" if c.verified else "⛔", "Change": CHANGE_ICON[c.change],
            "Competitor": c.competitor, "Category": c.category, "Fact": c.statement,
            "Quote": c.quote, "Source": c.source_url + (" ⚠️" if c.source_url in flagged else ""),
            "Note": c.verify_note,
        } for c in research.claims]), use_container_width=True, hide_index=True)
        if research.gone:
            st.markdown("**No longer on the pages since last scan:** " +
                        "; ".join(f"{g.competitor}: {g.statement}" for g in research.gone))

    with st.expander("3. Decide on the insights  ·  checkpoint 2", expanded=ss.stage == "review"):
        insights = ss.insights
        claims = {c.id: c for c in research.claims}
        if not insights:
            st.success("Nothing changed that needs a decision this week, so no insight step ran.")
        decisions: list[Decision] = []
        for ins in insights:
            with st.container(border=True):
                st.subheader(f"{ins.id}. {ins.headline}")
                b = st.columns(3)
                b[0].markdown(f"Confidence: **{CONF_ICON[ins.confidence]}**")
                b[1].markdown(f"Second look: **{SUPPORT_ICON[ins.critic_support]}**")
                if ins.dropped_evidence:
                    b[2].markdown(f"Removed unknown sources: {', '.join(ins.dropped_evidence)}")
                if ins.critic_note:
                    st.caption(f"Reviewer: {ins.critic_note}")
                st.write(ins.so_what)
                for cid in ins.evidence:
                    c = claims.get(cid)
                    if c:
                        st.markdown(f"- {CHANGE_ICON[c.change]} · *“{c.quote}”* — [{c.competitor}]({c.source_url})"
                                    + (f" (was: {c.previous_statement})" if c.previous_statement else ""))
                st.markdown(f"**Could be wrong because:** {ins.counterpoint}")
                st.markdown(f"**Would change the call:** {ins.would_change_my_mind}")
                st.markdown(f"**Suggested next step (yours to decide):** {ins.suggested_next_step}")
                verdict = st.radio("Your decision", ["Accept", "Edit", "Reject"], index=None,
                                   horizontal=True, key=f"v_{ins.id}", disabled=ss.stage != "review")
                edited_h = ""
                if verdict == "Edit":
                    edited_h = st.text_input("Your headline", ins.headline, key=f"h_{ins.id}")
                note = st.text_input("Your call or reason (goes in the memo)", key=f"n_{ins.id}",
                                     disabled=ss.stage != "review")
                if verdict:
                    decisions.append(Decision(insight_id=ins.id, verdict=verdict.lower(),
                                              edited_headline=edited_h, note=note))
        ready = len(decisions) == len(insights)
        if ss.stage == "review":
            if not ready:
                st.caption(f"Decide on all {len(insights)} insights to write the memo.")
            if st.button("Write the memo with my decisions", type="primary", disabled=not ready):
                ss.decisions = decisions
                ss.decision_review_s = time.time() - ss.insights_shown_at
                agent = get_agent()
                agent.store.save_snapshot(
                    ss.brief.company, research.claims,
                    {p.url: p.content_hash for p in research.pages if p.content_hash})
                agent.store.save_decisions(ss.brief.company, insights, decisions)
                ss.stage = "memo"
                st.rerun()

# ------------------------------------------------------------------ 4. memo + report
if ss.stage == "memo":
    agent = get_agent()
    review_s = ss.get("plan_review_s", 0) + ss.get("decision_review_s", 0)
    memo = build_memo(ss.brief, ss.insights, ss.decisions, ss.research.claims, agent.log,
                      review_seconds=review_s, baseline_minutes=baseline)
    st.header("4. Memo and run report")
    left, right = st.columns([3, 2])
    with left:
        st.markdown(memo)
        st.download_button("Download memo (Markdown)", memo,
                           file_name=f"second-look-{ss.brief.company.lower()}.md", type="primary")
    with right:
        total_min = (agent.log.seconds + review_s) / 60
        saved = max(0.0, baseline - total_min)
        c = st.columns(2)
        c[0].metric("Your time with Second Look", f"{total_min:.1f} min")
        c[1].metric("Time saved vs manual", f"{saved:.0f} min", f"{saved / baseline:.0%}")
        st.caption("Your review time is measured from when each checkpoint appeared to when you "
                   "approved it. The manual baseline is set in the sidebar.")
        st.metric("Model calls this run", agent.log.calls,
                  f"about {agent.log.tokens:,} tokens", delta_color="off")
        st.dataframe(pd.DataFrame([{
            "Step": s.step, "Model": s.model or "none (code)", "Calls": s.calls,
            "Tokens": s.prompt_tokens + s.completion_tokens, "Seconds": s.seconds, "Result": s.detail,
        } for s in agent.log.steps]), use_container_width=True, hide_index=True)
        if any(s.estimated for s in agent.log.steps):
            st.caption("Token counts are estimated (about 4 characters per token) where the "
                       "provider did not report them or demo mode replayed answers.")
        st.info("This scan is saved, so next week's run only spends model calls on pages that changed.")
