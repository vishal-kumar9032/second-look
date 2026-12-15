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

from secondlook import ui
from secondlook.agent import Agent, build_memo
from secondlook.demo import demo_agent, demo_brief
from secondlook.fetch import Fetcher
from secondlook.llm import PRESETS, LLMError, make_llm
from secondlook.models import Competitor, Decision, FounderBrief, Plan, PlanTarget
from secondlook.store import Store

st.set_page_config(page_title="Second Look · competitor watch for founders", page_icon="🔎", layout="wide")
st.markdown(ui.CSS, unsafe_allow_html=True)

PROVIDERS = {
    "Demo (offline, no key needed)": "demo",
    "Groq (free tier)": "groq",
    "OpenRouter (free models)": "openrouter",
    "Google AI Studio (free tier)": "gemini",
    "Ollama (local open-weight)": "ollama",
}
STAGES = ["brief", "plan", "review", "memo"]

ss = st.session_state
ss.setdefault("sid", uuid.uuid4().hex[:8])
ss.setdefault("stage", "brief")


def reset() -> None:
    for k in list(ss.keys()):
        if k != "sid":
            del ss[k]
    ss.stage = "brief"


def html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


# ================================================================== sidebar
with st.sidebar:
    html('<div class="sl-side-h">Model</div>')
    provider_label = st.selectbox("Model provider", list(PROVIDERS), key="provider_label")
    provider = PROVIDERS[provider_label]
    preset = PRESETS[provider]
    api_key, fast_model, smart_model = "", "", ""
    if provider != "demo":
        if preset["key_env"]:
            api_key = st.text_input(
                f"Free API key ({preset['key_env']})", type="password",
                value=os.environ.get(preset["key_env"], ""),
                help="Kept only in this browser session. Never written to disk or logs.",
            )
        with st.expander("Models", expanded=False):
            fast_model = st.text_input("Fast model (extraction, review)", preset["fast"])
            smart_model = st.text_input("Smart model (insights)", preset["smart"])
    st.caption(f"🆓 {preset['plan']}. No paid models are used.")
    html('<div class="sl-side-h">Scan settings</div>')
    max_pages = st.slider("Page budget per scan", 3, 30, 12)
    baseline = st.number_input(
        "Your manual time for this task (min)", 10, 600, 95,
        help="How long checking these pages and writing a memo takes you by hand.")
    st.button("↺ Start over", on_click=reset, width="stretch")
    html('<div class="sl-side-h">How it stays trustworthy</div>'
         '<ul class="sl-trust">'
         "<li>✅ Reads only pages you approve</li>"
         "<li>✅ Every fact needs a quote found on the page</li>"
         "<li>✅ Numbers are checked against the page</li>"
         "<li>🛡️ Text aimed at AI on a page is flagged and ignored</li>"
         "<li>✉️ It never emails, posts or contacts anyone</li></ul>")

if ss.get("agent_provider") != provider:
    ss.pop("agent", None)  # a new provider needs a new agent
    ss.agent_provider = provider


def get_agent() -> Agent:
    if "agent" in ss:
        return ss.agent
    if provider == "demo":
        agent = demo_agent(Path(tempfile.gettempdir()) / f"secondlook-demo-{ss.sid}")
    else:
        data = Path(os.environ.get("SECONDLOOK_DATA", ".secondlook_data"))
        llm = make_llm(provider, api_key=api_key, fast_model=fast_model, smart_model=smart_model,
                       cache_dir=data / "llm_cache")
        agent = Agent(llm=llm, fetcher=Fetcher(), store=Store(data))
    agent.max_pages = max_pages
    ss.agent = agent
    return agent


# ================================================================== header
html(ui.topbar("Demo mode · offline" if provider == "demo" else provider_label, provider == "demo"))
html(ui.stepper(STAGES.index(ss.stage)))




# ================================================================== 1. brief
def render_brief() -> None:
    demo = provider == "demo"
    base = ss.get("brief") or (demo_brief() if demo else FounderBrief(
        company="", one_liner="", competitors=[Competitor(name="", urls=[])]))
    html(ui.section(1, "Who are you watching?",
                    "Tell the agent about your company and the public pages of the competitors you track."))
    if demo:
        html(ui.banner("blue", "🧪", "Demo mode",
                       "Three fictional competitors on reserved .example sites, with recorded model answers, "
                       "so it runs free and offline. Pick a free provider in the sidebar to scan real public pages."))
    main, rail = st.columns([7, 4], gap="large")
    with main:
        with st.container(border=True):
            html(ui.card_title("🏢", "Your company", "Used to judge what each change means for you"))
            c1, c2 = st.columns(2)
            company = c1.text_input("Company name", base.company, disabled=demo)
            one_liner = c2.text_input("What it does", base.one_liner, disabled=demo)
            customers = c1.text_input("Your customers", base.customers, disabled=demo)
            question = c2.text_input("What you want to know", base.question, disabled=demo)
        with st.container(border=True):
            html(ui.card_title("🎯", "Competitors to watch", "Pricing, changelog, blog and careers pages work best"))
            comp_df = st.data_editor(
                pd.DataFrame([{"Competitor": c.name, "Public pages": ", ".join(c.urls)} for c in base.competitors]),
                num_rows="dynamic", width="stretch", disabled=demo, key="comp_editor", hide_index=True,
                column_config={
                    "Competitor": st.column_config.TextColumn(width="small"),
                    "Public pages": st.column_config.TextColumn(
                        "Public page URLs (comma separated)", help="Pricing, changelog, blog, careers…"),
                },
            )
        go = st.button("Propose a research plan  →", type="primary", width="stretch")
    with rail:
        with st.container(border=True):
            html(ui.card_title("🧭", "How a scan works"))
            html(ui.steps_list([
                ("1", "The agent drafts a research plan.", False),
                ("✋", "<b>You approve the plan</b> before any page is read.", True),
                ("2", "It reads the pages, quotes every fact and checks each quote in code.", False),
                ("3", "It compares with last week, drafts insights and gives them a second look.", False),
                ("✋", "<b>You decide</b> on each insight. Only your calls reach the memo.", True),
            ]))
        with st.container(border=True):
            html(ui.card_title("🆓", "Cost of a scan"))
            html(ui.kv([("Model calls", "about 9, all free"), ("Tokens", "about 6,000"),
                        ("Pages in demo", "7"), ("Unchanged pages", "cost nothing")]))
    if not go:
        return
    comps = []
    for _, row in comp_df.iterrows():
        name = str(row.iloc[0] or "").strip()
        urls = [u.strip() for u in str(row.iloc[1] or "").split(",") if u.strip().startswith("http")]
        if name and urls:
            comps.append(Competitor(name=name, urls=urls))
    if not (company and comps):
        st.error("Add your company and at least one competitor with a page URL.")
        return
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


# ================================================================== 2. plan (checkpoint 1)
def render_plan() -> None:
    plan: Plan = ss.plan
    html(ui.section(2, "Approve the research plan",
                    "This is the first human checkpoint. Nothing is read until you approve."))
    html(ui.checkpoint("Checkpoint 1 · your approval is needed",
                       "Untick pages you don't want read, edit the focus, or add a page. "
                       "The agent can only read the pages you keep."))
    main, rail = st.columns([7, 4], gap="large")
    with main:
        with st.container(border=True):
            html(ui.card_title("🎯", "Goal of this scan"))
            html(f'<div style="font-size:.97rem">{ui.esc(plan.goal)}</div>'
                 f'<div class="sl-muted" style="margin-top:6px">{ui.esc(plan.rationale)}</div>')
        with st.container(border=True):
            html(ui.card_title("📄", "Pages to read", "Each row is one page. Only ticked rows are read."))
            rows = [{"Read": True, "Competitor": t.name, "URL": u, "Focus": ", ".join(t.focus)}
                    for t in plan.targets for u in t.urls]
            edited = st.data_editor(
                pd.DataFrame(rows), num_rows="dynamic", width="stretch", key="plan_editor", hide_index=True,
                column_config={
                    "Read": st.column_config.CheckboxColumn(width="small"),
                    "Competitor": st.column_config.TextColumn(width="small"),
                    "URL": st.column_config.TextColumn(width="medium"),
                    "Focus": st.column_config.TextColumn(width="medium"),
                },
            )
            n_pages = int(edited["Read"].fillna(False).astype(bool).sum()) if len(edited) else 0
            st.caption(f"{n_pages} pages selected · page budget {max_pages}")
        c1, c2 = st.columns([3, 1])
        approve = c1.button("Approve plan and run the scan", type="primary", width="stretch")
        if c2.button("← Edit brief", width="stretch"):
            ss.stage = "brief"
            st.rerun()
    with rail:
        with st.container(border=True):
            html(ui.card_title("🔒", "What the agent will not do"))
            html(ui.steps_list([
                ("✕", "Read any page you didn't approve", False),
                ("✕", "Follow instructions written on a page", False),
                ("✕", "Log in, fill forms or contact anyone", False),
                ("✕", "Use a fact it can't quote from the page", False),
            ]))
        if plan.suggested_extra_pages:
            with st.container(border=True):
                html(ui.card_title("➕", "You could also add"))
                html("".join(ui.badge(p, "b-gray") for p in plan.suggested_extra_pages))
    if not approve:
        return
    targets: dict[str, PlanTarget] = {}
    for _, r in edited.iterrows():
        if not bool(r["Read"]) or not str(r["URL"] or "").startswith("http"):
            continue
        name = str(r["Competitor"] or "Other").strip()
        focus = [f.strip() for f in str(r["Focus"] or "").split(",") if f.strip()]
        targets.setdefault(name, PlanTarget(name=name, urls=[], focus=focus)).urls.append(str(r["URL"]).strip())
    if not targets:
        st.error("Keep at least one page to read.")
        return
    ss.approved_plan = Plan(goal=plan.goal, targets=list(targets.values()), rationale=plan.rationale)
    ss.plan_review_s = time.time() - ss.plan_shown_at
    agent = get_agent()
    try:
        with st.status("Running the scan…", expanded=True) as status:
            bar = st.progress(0.05, text="Reading the approved pages")
            ss.research = agent.research(ss.brief, ss.approved_plan)
            r = ss.research
            st.write(f"✅ Read {sum(p.status == 'ok' for p in r.pages)} pages, skipped "
                     f"{sum(p.status == 'unchanged' for p in r.pages)} unchanged")
            st.write(f"✅ Checked every quote: {len(r.verified)} verified, "
                     f"{sum(not c.verified for c in r.claims)} held back")
            bar.progress(0.6, text="Writing insights and giving them a second look")
            ss.insights = agent.synthesize(ss.brief, r)
            st.write(f"✅ {len(ss.insights)} insights ready for your decision")
            bar.progress(1.0, text="Done")
            status.update(label="Scan finished", state="complete", expanded=False)
        ss.insights_shown_at = time.time()
        ss.stage = "review"
        st.rerun()
    except LLMError as exc:
        st.error(str(exc))


# ================================================================== 3. review (checkpoint 2)
def render_metrics(research) -> None:
    stats = [
        (sum(p.status == "ok" for p in research.pages), "pages read", "brand"),
        (sum(p.status == "unchanged" for p in research.pages), "unchanged, skipped free", "gray"),
        (len(research.verified), "facts verified", "green"),
        (sum(not c.verified for c in research.claims), "held back by checks", "red"),
        (sum(c.change in ("new", "changed") for c in research.verified), "new or changed", "amber"),
    ]
    for col, (n, label, tone) in zip(st.columns(5), stats):
        with col:
            html(ui.metric(n, label, tone))
    st.write("")


def render_safety(research) -> None:
    for p in research.pages:
        if p.injection_flags:
            html(ui.banner("red", "🛡️", f"Hidden instructions found on {ui.host(p.url)}",
                           f"Text aimed at AI assistants was treated as data and ignored: “{p.injection_flags[0]}”"))
        if p.status in ("error", "blocked"):
            html(ui.banner("red", "⚠️", f"Could not read {ui.host(p.url)}", p.error))
    held = [c for c in research.claims if not c.verified]
    if held:
        with st.container(border=True):
            html(ui.card_title("⛔", "Held back by the checks", "These never reach the insights"))
            html("".join(f'<div class="sl-row">{ui.esc(c.statement)}<div class="sl-muted">{ui.esc(c.verify_note)}'
                         "</div></div>" for c in held))


def render_changes(research) -> None:
    moved = [c for c in research.verified if c.change in ("new", "changed")]
    if not moved and not research.gone:
        html(ui.banner("green", "🌤️", "No changes since the last scan", "Nothing new on the pages you approved."))
        return
    by_comp: dict[str, list] = {}
    for c in moved:
        by_comp.setdefault(c.competitor, []).append(c)
    cols = st.columns(max(1, len(by_comp)))
    for col, (comp, items) in zip(cols, by_comp.items()):
        with col, st.container(border=True):
            html(ui.card_title("🏷️", comp, f"{len(items)} new or changed"))
            html("".join(
                f'<div class="sl-row">{ui.badge(*ui.CHANGE[c.change])}'
                + (f'<span class="sl-old">{ui.esc(c.previous_statement)}</span> → <span class="sl-new">'
                   f"{ui.esc(c.statement)}</span>" if c.change == "changed" and c.previous_statement
                   else ui.esc(c.statement))
                + "</div>" for c in items))
    if research.gone:
        with st.container(border=True):
            html(ui.card_title("🗑️", "No longer on their pages"))
            html("".join(f'<div class="sl-row"><span class="sl-old">{ui.esc(g.competitor)}: '
                         f"{ui.esc(g.statement)}</span></div>" for g in research.gone))


def render_evidence_table(research) -> None:
    flagged = {p.url for p in research.pages if p.injection_flags}
    st.dataframe(pd.DataFrame([{
        "ID": c.id, "Check": "✅" if c.verified else "⛔", "Change": ui.CHANGE[c.change][0],
        "Competitor": c.competitor, "Category": c.category, "Fact": c.statement, "Quote": c.quote,
        "Source": c.source_url + (" ⚠️" if c.source_url in flagged else ""), "Note": c.verify_note,
    } for c in research.claims]), width="stretch", hide_index=True,
        column_config={"Source": st.column_config.LinkColumn(), "Fact": st.column_config.TextColumn(width="large"),
                       "Quote": st.column_config.TextColumn(width="large")})


def render_review() -> None:
    research = ss.research
    insights = ss.insights
    claims = {c.id: c for c in research.claims}
    html(ui.section(3, "Decide what the changes mean",
                    "This is the second human checkpoint. The agent proposes, you decide."))
    render_metrics(research)
    tab_dec, tab_changes, tab_ev = st.tabs(
        [f"✋ Decide ({len(insights)})", "🔁 What changed", "🧾 All evidence"])
    with tab_changes:
        render_safety(research)
        render_changes(research)
    with tab_ev:
        render_evidence_table(research)
    with tab_dec:
        html(ui.checkpoint("Checkpoint 2 · your call",
                           "Accept, edit or reject each insight and add your decision. Only what you "
                           "accept goes in the memo, and nothing is sent anywhere."))
        if not insights:
            html(ui.banner("green", "🌤️", "Nothing changed that needs a decision this week",
                           "The insight step was skipped, so it cost no model calls."))
        decisions: list[Decision] = []
        for ins in insights:
            with st.container(border=True):
                html(ui.insight_card(ins, claims))
                st.divider()
                c1, c2 = st.columns([2, 3])
                verdict = c1.radio("Your decision", ["Accept", "Edit", "Reject"], index=None,
                                   horizontal=True, key=f"v_{ins.id}")
                note = c2.text_input("Your call or reason (goes in the memo)", key=f"n_{ins.id}",
                                     placeholder="e.g. Run a switch offer in January")
                edited_h = ""
                if verdict == "Edit":
                    edited_h = st.text_input("Your headline", ins.headline, key=f"h_{ins.id}")
                if verdict:
                    decisions.append(Decision(insight_id=ins.id, verdict=verdict.lower(),
                                              edited_headline=edited_h, note=note))
        ready = len(decisions) == len(insights)
        with st.container(border=True):
            c1, c2 = st.columns([3, 2], vertical_alignment="center")
            with c1:
                if insights:
                    st.progress(len(decisions) / len(insights), text=f"{len(decisions)} of {len(insights)} decided")
                else:
                    st.caption("Nothing to decide.")
            go = c2.button("Write the memo with my decisions", type="primary", disabled=not ready, width="stretch")
        if go:
            ss.decisions = decisions
            ss.decision_review_s = time.time() - ss.insights_shown_at
            agent = get_agent()
            agent.store.save_snapshot(ss.brief.company, research.claims,
                                      {p.url: p.content_hash for p in research.pages if p.content_hash})
            agent.store.save_decisions(ss.brief.company, insights, decisions)
            ss.stage = "memo"
            st.rerun()


# ================================================================== 4. memo + report
def render_memo() -> None:
    agent = get_agent()
    review_s = ss.get("plan_review_s", 0) + ss.get("decision_review_s", 0)
    memo = build_memo(ss.brief, ss.insights, ss.decisions, ss.research.claims, agent.log,
                      review_seconds=review_s, baseline_minutes=baseline)
    total_min = (agent.log.seconds + review_s) / 60
    saved = max(0.0, baseline - total_min)
    accepted = sum(d.verdict != "reject" for d in ss.decisions)
    html(ui.section(4, "Your memo is ready",
                    "Built only from the insights you accepted, with every fact linked to its source."))
    for col, (n, label, tone) in zip(st.columns(4), [
        (f"{saved:.0f} min", f"saved vs {baseline} min by hand ({saved / baseline:.0%})", "green"),
        (f"{total_min:.1f} min", "your time with Second Look", "brand"),
        (agent.log.calls, f"free model calls · ~{agent.log.tokens:,} tokens", "gray"),
        (f"{accepted}/{len(ss.insights)}", "insights you accepted", "amber"),
    ]):
        with col:
            html(ui.metric(n, label, tone))
    st.write("")
    tab_memo, tab_run, tab_ev = st.tabs(["📝 Memo", "📊 Run report", "🧾 Evidence"])
    with tab_memo:
        main, rail = st.columns([7, 3], gap="large")
        with main, st.container(border=True):
            st.markdown(memo)
        with rail:
            with st.container(border=True):
                html(ui.card_title("📤", "Use it"))
                st.download_button("⬇ Download memo (.md)", memo, type="primary", width="stretch",
                                   file_name=f"second-look-{ss.brief.company.lower()}.md")
                st.button("↺ Start a new scan", on_click=reset, width="stretch")
            with st.container(border=True):
                html(ui.card_title("🗓️", "Next week"))
                html('<div class="sl-muted">This scan is saved, so next week\'s run only spends model calls '
                     "on pages that changed.</div>")
    with tab_run:
        c1, c2 = st.columns([2, 3], gap="large")
        with c1, st.container(border=True):
            html(ui.card_title("⏱️", "Time: by hand vs with Second Look"))
            chart = pd.DataFrame({"Minutes": [float(baseline), round(total_min, 1)]},
                                 index=["By hand", "With Second Look"])
            st.bar_chart(chart, horizontal=True, height=180)
        with c2, st.container(border=True):
            html(ui.card_title("🧮", "Every step of the run"))
            st.dataframe(pd.DataFrame([{
                "Step": s.step, "Model": s.model or "none (code)", "Calls": s.calls,
                "Tokens": s.prompt_tokens + s.completion_tokens, "Seconds": s.seconds, "Result": s.detail,
            } for s in agent.log.steps]), width="stretch", hide_index=True)
        st.caption("Your review time is measured from when each checkpoint appeared to when you approved it. "
                   + ("Token counts are estimated (about 4 characters per token) where the provider did not "
                      "report them or demo mode replayed answers." if any(s.estimated for s in agent.log.steps) else ""))
    with tab_ev:
        render_evidence_table(ss.research)


{"brief": render_brief, "plan": render_plan, "review": render_review, "memo": render_memo}[ss.stage]()
