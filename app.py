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
    st.markdown("### ⚙️ Settings")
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
    baseline = st.number_input(
        "Your manual time for this task (min)", 10, 600, 95,
        help="How long checking these pages and writing a memo takes you by hand.")
    max_pages = st.slider("Page budget per scan", 3, 30, 12)
    st.button("↺ Start over", on_click=reset, width="stretch")
    st.divider()
    st.markdown(
        "**How it stays trustworthy**\n\n"
        "- Reads only pages you approve\n"
        "- Every fact needs a quote found on the page\n"
        "- Numbers are checked against the page\n"
        "- Text aimed at AI on a page is flagged and ignored\n"
        "- It never emails, posts or contacts anyone"
    )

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
html(ui.hero())
html(ui.stepper(STAGES.index(ss.stage)))


# ================================================================== 1. brief
def render_brief() -> None:
    demo = provider == "demo"
    base = ss.get("brief") or (demo_brief() if demo else FounderBrief(
        company="", one_liner="", competitors=[Competitor(name="", urls=[])]))
    left, right = st.columns([3, 2], gap="large")
    with left:
        st.subheader("Who are you watching?")
        if demo:
            st.info("**Demo mode.** Three fictional competitors on reserved .example sites, with recorded "
                    "model answers, so it runs free and offline. Pick a free provider in the sidebar to "
                    "scan real public pages.", icon="🧪")
        c1, c2 = st.columns(2)
        company = c1.text_input("Your company", base.company, disabled=demo)
        one_liner = c2.text_input("What it does", base.one_liner, disabled=demo)
        customers = c1.text_input("Your customers", base.customers, disabled=demo)
        question = c2.text_input("What you want to know", base.question, disabled=demo)
        comp_df = st.data_editor(
            pd.DataFrame([{"Competitor": c.name, "Public pages": ", ".join(c.urls)} for c in base.competitors]),
            num_rows="dynamic", width="stretch", disabled=demo, key="comp_editor",
            column_config={
                "Competitor": st.column_config.TextColumn(width="small"),
                "Public pages": st.column_config.TextColumn(
                    "Public page URLs (comma separated)", help="Pricing, changelog, blog, careers…"),
            },
        )
        go = st.button("Propose a research plan  →", type="primary")
    with right:
        html('<div class="sl-card"><b>What happens next</b><ol class="sl-muted" style="margin:8px 0 0 0">'
             "<li>The agent drafts a plan. <b>You approve it</b> before anything is read.</li>"
             "<li>It reads the pages, quotes every fact and checks each quote in code.</li>"
             "<li>It compares with last week and drafts insights, then gives them a second look.</li>"
             "<li><b>You decide</b> what each change means. Only your accepted calls reach the memo.</li>"
             "</ol></div>")
        html('<div class="sl-card"><b>Typical cost</b><div class="sl-muted">About 9 free model calls and '
             "6,000 tokens for 7 pages. Pages that didn't change cost nothing.</div></div>")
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
    html(ui.checkpoint("Checkpoint 1 · your approval is needed",
                       "Nothing is read until you approve. Untick pages you don't want read, edit the "
                       "focus, or add a page."))
    html(f'<div class="sl-card"><b>Goal</b><br>{ui.esc(plan.goal)}'
         f'<div class="sl-muted" style="margin-top:6px">{ui.esc(plan.rationale)}</div></div>')
    rows = [{"Read": True, "Competitor": t.name, "URL": u, "Focus": ", ".join(t.focus)}
            for t in plan.targets for u in t.urls]
    edited = st.data_editor(
        pd.DataFrame(rows), num_rows="dynamic", width="stretch", key="plan_editor",
        column_config={
            "Read": st.column_config.CheckboxColumn(width="small"),
            "Competitor": st.column_config.TextColumn(width="small"),
            "URL": st.column_config.TextColumn(width="medium"),
            "Focus": st.column_config.TextColumn(width="medium"),
        },
    )
    if plan.suggested_extra_pages:
        html('<div class="sl-muted">The agent suggests you could also add: '
             + "".join(ui.badge(p, "b-gray") for p in plan.suggested_extra_pages) + "</div>")
    n_pages = int(edited["Read"].fillna(False).astype(bool).sum()) if len(edited) else 0
    st.caption(f"{n_pages} pages selected, page budget {max_pages}.")
    c1, c2, _ = st.columns([2, 1, 3])
    approve = c1.button("Approve plan and run the scan", type="primary")
    if c2.button("← Edit brief"):
        ss.stage = "brief"
        st.rerun()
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
def render_summary(research) -> None:
    cols = st.columns(5)
    stats = [
        (sum(p.status == "ok" for p in research.pages), "pages read"),
        (sum(p.status == "unchanged" for p in research.pages), "unchanged, skipped free"),
        (len(research.verified), "facts verified"),
        (sum(not c.verified for c in research.claims), "held back by checks"),
        (sum(c.change in ("new", "changed") for c in research.verified), "new or changed"),
    ]
    for col, (n, label) in zip(cols, stats):
        with col:
            html(ui.metric(n, label))
    for p in research.pages:
        if p.injection_flags:
            html(f'<div class="sl-warn">🛡️ <b>{ui.esc(ui.host(p.url))}</b> has text aimed at AI assistants. '
                 f'It was treated as data and ignored: “{ui.esc(p.injection_flags[0])}”</div>')
        if p.status in ("error", "blocked"):
            html(f'<div class="sl-warn">Could not read <b>{ui.esc(ui.host(p.url))}</b>: {ui.esc(p.error)}</div>')
    held = [c for c in research.claims if not c.verified]
    if held:
        html('<div class="sl-card"><b>Held back by the checks</b><div class="sl-muted">These never reach the '
             "insights.</div>" + "".join(
                 f'<div class="sl-diff">⛔ {ui.esc(c.statement)} <span class="sl-muted">· {ui.esc(c.verify_note)}'
                 f"</span></div>" for c in held) + "</div>")


def render_changes(research) -> None:
    moved = [c for c in research.verified if c.change in ("new", "changed")]
    if not moved and not research.gone:
        st.success("No changes since the last scan.")
        return
    by_comp: dict[str, list] = {}
    for c in moved:
        by_comp.setdefault(c.competitor, []).append(c)
    cols = st.columns(max(1, len(by_comp)))
    for col, (comp, items) in zip(cols, by_comp.items()):
        with col:
            body = "".join(
                f'<div class="sl-diff">{ui.badge(*ui.CHANGE[c.change])}'
                + (f'<span class="sl-old">{ui.esc(c.previous_statement)}</span> → <span class="sl-new">'
                   f"{ui.esc(c.statement)}</span>" if c.change == "changed" and c.previous_statement
                   else ui.esc(c.statement))
                + "</div>" for c in items)
            html(f'<div class="sl-card"><b>{ui.esc(comp)}</b>{body}</div>')
    if research.gone:
        html('<div class="sl-card"><b>No longer on their pages</b>' + "".join(
            f'<div class="sl-diff"><span class="sl-old">{ui.esc(g.competitor)}: {ui.esc(g.statement)}</span></div>'
            for g in research.gone) + "</div>")


def render_evidence_table(research) -> None:
    flagged = {p.url for p in research.pages if p.injection_flags}
    st.dataframe(pd.DataFrame([{
        "ID": c.id, "Check": "✅" if c.verified else "⛔", "Change": ui.CHANGE[c.change][0],
        "Competitor": c.competitor, "Category": c.category, "Fact": c.statement, "Quote": c.quote,
        "Source": c.source_url + (" ⚠️" if c.source_url in flagged else ""), "Note": c.verify_note,
    } for c in research.claims]), width="stretch", hide_index=True,
        column_config={"Source": st.column_config.LinkColumn()})


def render_review() -> None:
    research = ss.research
    insights = ss.insights
    claims = {c.id: c for c in research.claims}
    tab_dec, tab_changes, tab_ev = st.tabs(
        [f"✋ Decide ({len(insights)})", "🔁 What changed", "🧾 All evidence"])
    with tab_changes:
        render_summary(research)
        render_changes(research)
    with tab_ev:
        render_evidence_table(research)
    with tab_dec:
        html(ui.checkpoint("Checkpoint 2 · your call",
                           "Accept, edit or reject each insight and add your decision. Only what you "
                           "accept goes in the memo, and nothing is sent anywhere."))
        if not insights:
            html('<div class="sl-card">🌤️ <b>Nothing changed that needs a decision this week.</b>'
                 '<div class="sl-muted">The insight step was skipped, so it cost no model calls.</div></div>')
        decisions: list[Decision] = []
        for ins in insights:
            with st.container(border=True):
                html(f'<div class="sl-ins sl-ins-{ins.confidence}" style="padding-left:12px">'
                     f"<h3>{ui.esc(ins.id)} · {ui.esc(ins.headline)}</h3>"
                     + ui.badge(*ui.CONF[ins.confidence]) + ui.badge(*ui.SUPPORT[ins.critic_support])
                     + (ui.badge(f"Removed unknown source {', '.join(ins.dropped_evidence)}", "b-gray")
                        if ins.dropped_evidence else "")
                     + (f'<div class="sl-muted">Second look: {ui.esc(ins.critic_note)}</div>' if ins.critic_note else "")
                     + f'<p style="margin:8px 0 4px 0">{ui.esc(ins.so_what)}</p>'
                     + "".join(ui.quote_block(claims[cid]) for cid in ins.evidence if cid in claims)
                     + f'<div class="sl-two"><div><b>Could be wrong because</b><br>{ui.esc(ins.counterpoint)}</div>'
                     f"<div><b>Would change the call</b><br>{ui.esc(ins.would_change_my_mind)}</div></div>"
                     f'<div class="sl-next">💡 <b>Suggested next step, yours to decide:</b> '
                     f"{ui.esc(ins.suggested_next_step)}</div></div>")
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
        if insights:
            st.progress(len(decisions) / len(insights), text=f"{len(decisions)} of {len(insights)} decided")
        if st.button("Write the memo with my decisions", type="primary", disabled=not ready):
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
    cols = st.columns(4)
    for col, (n, label) in zip(cols, [
        (f"{saved:.0f} min", f"saved vs {baseline} min by hand ({saved / baseline:.0%})"),
        (f"{total_min:.1f} min", "your time with Second Look"),
        (agent.log.calls, f"free model calls · ~{agent.log.tokens:,} tokens"),
        (f"{accepted}/{len(ss.insights)}", "insights you accepted"),
    ]):
        with col:
            html(ui.metric(n, label))
    st.write("")
    tab_memo, tab_run, tab_ev = st.tabs(["📝 Memo", "📊 Run report", "🧾 Evidence"])
    with tab_memo:
        with st.container(border=True):
            st.markdown(memo)
        c1, c2, _ = st.columns([2, 2, 3])
        c1.download_button("⬇ Download memo (.md)", memo, type="primary",
                           file_name=f"second-look-{ss.brief.company.lower()}.md")
        c2.button("↺ Start a new scan", on_click=reset)
        st.caption("This scan is saved, so next week's run only spends model calls on pages that changed.")
    with tab_run:
        chart = pd.DataFrame({"Minutes": [float(baseline), round(total_min, 1)]},
                             index=["By hand", "With Second Look"])
        st.bar_chart(chart, horizontal=True, height=180)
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
