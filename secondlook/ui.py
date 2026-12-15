"""HTML helpers and styles for the Streamlit app. Every dynamic string is escaped,
because page text and model output are untrusted."""
from __future__ import annotations

import html
from urllib.parse import urlparse

CSS = """
<style>
:root {
  --sl-ink:#0F172A; --sl-body:#334155; --sl-muted:#64748B; --sl-line:#E2E8F0; --sl-soft:#F1F5F9;
  --sl-brand:#4F46E5; --sl-brand-soft:#EEF2FF; --sl-brand-line:#C7D2FE;
  --sl-green:#059669; --sl-green-soft:#ECFDF5; --sl-amber:#B45309; --sl-amber-soft:#FFFBEB;
  --sl-red:#B91C1C; --sl-red-soft:#FEF2F2;
}
.block-container {padding-top:1.2rem; padding-bottom:3rem; max-width:1240px;}
header[data-testid="stHeader"] {background:transparent;}
h1, h2, h3 {letter-spacing:-0.01em;}

/* bordered containers become white cards */
div[data-testid="stVerticalBlockBorderWrapper"]:has(> div > div[data-testid="stVerticalBlock"]) {
  background:#fff; border-radius:14px; box-shadow:0 1px 2px rgba(15,23,42,.04);}

/* top bar */
.sl-top {display:flex; align-items:center; justify-content:space-between; gap:16px; flex-wrap:wrap;
  background:#fff; border:1px solid var(--sl-line); border-radius:16px; padding:14px 20px; margin-bottom:14px;}
.sl-brand {display:flex; align-items:center; gap:14px;}
.sl-logo {width:44px; height:44px; border-radius:12px; display:flex; align-items:center; justify-content:center;
  background:linear-gradient(135deg,#4F46E5,#7C3AED); color:#fff; font-size:22px; font-weight:800;}
.sl-name {font-size:1.35rem; font-weight:750; color:var(--sl-ink); line-height:1.1;}
.sl-tag {font-size:.9rem; color:var(--sl-muted);}
.sl-chips {display:flex; gap:6px; flex-wrap:wrap;}

/* stepper */
.sl-steps {display:grid; grid-template-columns:repeat(4,1fr); gap:0; margin:0 0 18px 0;
  background:#fff; border:1px solid var(--sl-line); border-radius:16px; padding:14px 18px;}
.sl-step {display:flex; align-items:center; gap:10px; position:relative; color:var(--sl-muted); font-size:.85rem;}
.sl-step:not(:last-child)::after {content:""; flex:1; height:2px; background:var(--sl-line); margin:0 12px;}
.sl-step.done:not(:last-child)::after {background:#A7F3D0;}
.sl-dot {flex:none; width:30px; height:30px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  font-weight:700; font-size:.85rem; background:var(--sl-soft); color:var(--sl-muted); border:1px solid var(--sl-line);}
.sl-step.done .sl-dot {background:var(--sl-green-soft); color:var(--sl-green); border-color:#A7F3D0;}
.sl-step.now .sl-dot {background:var(--sl-brand); color:#fff; border-color:var(--sl-brand); box-shadow:0 0 0 4px var(--sl-brand-soft);}
.sl-step b {display:block; color:var(--sl-ink); font-size:.9rem; white-space:nowrap;}
.sl-step.now b {color:var(--sl-brand);}
.sl-step span.sub {white-space:nowrap;}

/* section header */
.sl-section {margin:4px 0 14px 0;}
.sl-eyebrow {font-size:.75rem; font-weight:700; letter-spacing:.08em; text-transform:uppercase; color:var(--sl-brand);}
.sl-section h2 {font-size:1.6rem; margin:2px 0 4px 0; padding:0; color:var(--sl-ink);}
.sl-section p {margin:0; color:var(--sl-muted); font-size:.97rem;}

/* card titles inside st.container(border=True) */
.sl-ct {display:flex; align-items:center; gap:10px; margin:0 0 6px 0;}
.sl-ct .ic {width:32px; height:32px; border-radius:9px; background:var(--sl-brand-soft); display:flex;
  align-items:center; justify-content:center; font-size:16px; flex:none;}
.sl-ct b {font-size:1.02rem; color:var(--sl-ink);}
.sl-ct span {display:block; font-size:.83rem; color:var(--sl-muted);}

/* banners */
.sl-banner {display:flex; gap:12px; align-items:flex-start; border-radius:14px; padding:14px 18px; margin:0 0 14px 0;
  border:1px solid; font-size:.93rem;}
.sl-banner .ic {font-size:20px; line-height:1.2;}
.sl-banner b {display:block; font-size:1rem; margin-bottom:2px;}
.sl-banner.amber {background:var(--sl-amber-soft); border-color:#FCD34D; color:#78350F;}
.sl-banner.green {background:var(--sl-green-soft); border-color:#A7F3D0; color:#065F46;}
.sl-banner.red {background:var(--sl-red-soft); border-color:#FECACA; color:#7F1D1D;}
.sl-banner.blue {background:var(--sl-brand-soft); border-color:var(--sl-brand-line); color:#312E81;}

/* metrics */
.sl-metric {background:#fff; border:1px solid var(--sl-line); border-radius:14px; padding:14px 16px; height:100%;
  border-top:4px solid var(--sl-line);}
.sl-metric .n {font-size:1.75rem; font-weight:750; color:var(--sl-ink); line-height:1.15;}
.sl-metric .l {font-size:.82rem; color:var(--sl-muted); margin-top:2px;}
.sl-metric.brand {border-top-color:var(--sl-brand);} .sl-metric.green {border-top-color:#10B981;}
.sl-metric.amber {border-top-color:#F59E0B;} .sl-metric.red {border-top-color:#EF4444;}
.sl-metric.gray {border-top-color:#94A3B8;}

/* badges */
.sl-badge {display:inline-block; border-radius:999px; padding:2px 10px; font-size:.76rem; font-weight:650;
  margin:0 6px 4px 0; border:1px solid transparent; white-space:nowrap;}
.b-green {background:var(--sl-green-soft); color:#047857; border-color:#A7F3D0;}
.b-amber {background:var(--sl-amber-soft); color:var(--sl-amber); border-color:#FCD34D;}
.b-red {background:var(--sl-red-soft); color:var(--sl-red); border-color:#FECACA;}
.b-gray {background:var(--sl-soft); color:#475569; border-color:var(--sl-line);}
.b-indigo {background:var(--sl-brand-soft); color:#4338CA; border-color:var(--sl-brand-line);}
.b-blue {background:#EFF6FF; color:#1D4ED8; border-color:#BFDBFE;}

/* lists and timelines */
.sl-list {margin:6px 0 0 0; padding:0; list-style:none;}
.sl-list li {display:flex; gap:10px; padding:8px 0; border-top:1px solid var(--sl-soft); font-size:.9rem; color:var(--sl-body);}
.sl-list li:first-child {border-top:none;}
.sl-list .n {flex:none; width:22px; height:22px; border-radius:50%; background:var(--sl-soft); color:var(--sl-muted);
  font-size:.75rem; font-weight:700; display:flex; align-items:center; justify-content:center;}
.sl-list .n.you {background:var(--sl-amber-soft); color:var(--sl-amber); border:1px solid #FCD34D;}
.sl-kv {display:flex; justify-content:space-between; padding:6px 0; border-top:1px solid var(--sl-soft); font-size:.9rem;}
.sl-kv:first-child {border-top:none;} .sl-kv span {color:var(--sl-muted);} .sl-kv b {color:var(--sl-ink);}

/* evidence */
.sl-label {font-size:.72rem; font-weight:700; letter-spacing:.07em; text-transform:uppercase; color:var(--sl-muted); margin:12px 0 4px 0;}
.sl-quote {border-left:3px solid #A5B4FC; background:#F8FAFF; padding:9px 12px; margin:6px 0;
  border-radius:0 10px 10px 0; font-size:.9rem; color:var(--sl-body);}
.sl-quote a {font-size:.8rem; color:var(--sl-brand); text-decoration:none; margin-left:6px; white-space:nowrap;}
.sl-quote .who {font-weight:650; color:var(--sl-ink); margin-right:4px;}
.sl-diff {font-size:.9rem; margin:6px 0; line-height:1.6;}
.sl-old {text-decoration:line-through; color:var(--sl-red); background:var(--sl-red-soft); padding:1px 6px; border-radius:6px;}
.sl-new {color:#047857; background:var(--sl-green-soft); padding:1px 6px; border-radius:6px; font-weight:600;}
.sl-muted {color:var(--sl-muted); font-size:.86rem;}
.sl-row {padding:8px 0; border-top:1px solid var(--sl-soft); font-size:.9rem;}
.sl-row:first-of-type {border-top:none;}

/* insight card */
.sl-ins {border-left:5px solid var(--sl-line); padding-left:14px;}
.sl-ins.high {border-left-color:#10B981;} .sl-ins.medium {border-left-color:#F59E0B;} .sl-ins.low {border-left-color:#EF4444;}
.sl-ins .id {display:inline-block; font-size:.75rem; font-weight:700; color:var(--sl-brand); background:var(--sl-brand-soft);
  border-radius:6px; padding:1px 7px; margin-right:6px; vertical-align:middle;}
.sl-ins h3 {margin:0 0 8px 0; padding:0; font-size:1.12rem; color:var(--sl-ink);}
.sl-ins p.sw {margin:6px 0 0 0; font-size:.97rem; color:var(--sl-body);}
.sl-two {display:grid; grid-template-columns:1fr 1fr; gap:10px; margin-top:10px;}
.sl-two div {background:#F8FAFC; border:1px solid var(--sl-soft); border-radius:10px; padding:9px 12px; font-size:.87rem; color:var(--sl-body);}
.sl-two b {display:block; color:var(--sl-ink); font-size:.82rem; margin-bottom:2px;}
.sl-next {background:var(--sl-brand-soft); border-radius:10px; padding:9px 12px; margin-top:10px; font-size:.9rem; color:#312E81;}
.sl-critic {font-size:.85rem; color:var(--sl-muted); margin-top:2px;}

/* memo paper */
.sl-paper-head {display:flex; justify-content:space-between; align-items:center; border-bottom:1px solid var(--sl-line);
  padding-bottom:10px; margin-bottom:6px;}

/* sidebar */
section[data-testid="stSidebar"] .sl-side-h {font-size:.72rem; font-weight:700; letter-spacing:.08em;
  text-transform:uppercase; color:var(--sl-muted); margin:14px 0 4px 0;}
section[data-testid="stSidebar"] .sl-trust {font-size:.86rem; color:var(--sl-body); margin:0; padding-left:0; list-style:none;}
section[data-testid="stSidebar"] .sl-trust li {padding:4px 0;}

@media (max-width: 900px) {
  .sl-steps {grid-template-columns:1fr 1fr; row-gap:12px;}
  .sl-step::after {display:none;}
  .sl-two {grid-template-columns:1fr;}
}
</style>
"""

CONF = {"high": ("High confidence", "b-green"), "medium": ("Medium confidence", "b-amber"), "low": ("Low confidence", "b-red")}
SUPPORT = {"strong": ("Second look: strong", "b-green"), "partial": ("Second look: partial", "b-amber"),
           "weak": ("Second look: weak", "b-red"), None: ("Not reviewed", "b-gray")}
CHANGE = {"new": ("New", "b-blue"), "changed": ("Changed", "b-indigo"), "unchanged": ("Unchanged", "b-gray"),
          "unknown": ("First scan", "b-gray")}

STEPS = [("Brief", "What to watch"), ("Checkpoint 1", "Approve the plan"),
         ("Checkpoint 2", "Decide on insights"), ("Memo", "Share and track")]


def esc(text) -> str:
    return html.escape(str(text or ""), quote=True)


def badge(label: str, cls: str) -> str:
    return f'<span class="sl-badge {cls}">{esc(label)}</span>'


def safe_link(url: str, label: str = "source ↗") -> str:
    if urlparse(str(url)).scheme not in ("http", "https"):
        return ""
    return f'<a href="{esc(url)}" target="_blank" rel="noopener noreferrer">{esc(label)}</a>'


def host(url: str) -> str:
    return urlparse(url).netloc + urlparse(url).path


def topbar(mode: str, demo: bool) -> str:
    chips = badge(mode, "b-amber" if demo else "b-green") + badge("Free models only", "b-indigo") \
        + badge("2 human checkpoints", "b-gray") + badge("Nothing sent anywhere", "b-gray")
    return ('<div class="sl-top"><div class="sl-brand"><div class="sl-logo">S</div><div>'
            '<div class="sl-name">Second Look</div>'
            '<div class="sl-tag">Weekly competitor watch for founders. Every fact quoted, every call yours.</div>'
            f'</div></div><div class="sl-chips">{chips}</div></div>')


def stepper(current: int) -> str:
    out = []
    for i, (title, sub) in enumerate(STEPS):
        cls = "done" if i < current else "now" if i == current else "todo"
        mark = "✓" if i < current else str(i + 1)
        out.append(f'<div class="sl-step {cls}"><div class="sl-dot">{mark}</div>'
                   f'<div><b>{title}</b><span class="sub">{sub}</span></div></div>')
    return '<div class="sl-steps">' + "".join(out) + "</div>"


def section(step: int, title: str, desc: str) -> str:
    return (f'<div class="sl-section"><div class="sl-eyebrow">Step {step} of 4</div>'
            f"<h2>{esc(title)}</h2><p>{esc(desc)}</p></div>")


def card_title(icon: str, title: str, sub: str = "") -> str:
    s = f"<span>{esc(sub)}</span>" if sub else ""
    return f'<div class="sl-ct"><div class="ic">{icon}</div><div><b>{esc(title)}</b>{s}</div></div>'


def banner(kind: str, icon: str, title: str, body: str) -> str:
    return (f'<div class="sl-banner {kind}"><div class="ic">{icon}</div>'
            f"<div><b>{esc(title)}</b>{esc(body)}</div></div>")


def checkpoint(title: str, body: str) -> str:
    return banner("amber", "✋", title, body)


def metric(number, label: str, tone: str = "brand") -> str:
    return (f'<div class="sl-metric {tone}"><div class="n">{esc(number)}</div>'
            f'<div class="l">{esc(label)}</div></div>')


def steps_list(items: list[tuple[str, str, bool]]) -> str:
    """items: (number, text, is_human_step). Text is trusted, fixed copy."""
    lis = "".join(f'<li><div class="n{" you" if you else ""}">{n}</div><div>{t}</div></li>' for n, t, you in items)
    return f'<ul class="sl-list">{lis}</ul>'


def kv(rows: list[tuple[str, str]]) -> str:
    return "".join(f'<div class="sl-kv"><span>{esc(k)}</span><b>{esc(v)}</b></div>' for k, v in rows)


def quote_block(claim) -> str:
    chip = badge(*CHANGE[claim.change])
    diff = ""
    if claim.change == "changed" and claim.previous_statement:
        diff = (f'<div class="sl-diff"><span class="sl-old">{esc(claim.previous_statement)}</span> → '
                f'<span class="sl-new">{esc(claim.statement)}</span></div>')
    return (f'<div class="sl-quote">{chip}<span class="who">{esc(claim.competitor)}</span>“{esc(claim.quote)}”'
            f"{safe_link(claim.source_url)}{diff}</div>")


def insight_card(ins, claims: dict) -> str:
    dropped = badge(f"Removed unknown source {', '.join(ins.dropped_evidence)}", "b-gray") if ins.dropped_evidence else ""
    critic = f'<div class="sl-critic">Second look: {esc(ins.critic_note)}</div>' if ins.critic_note else ""
    quotes = "".join(quote_block(claims[cid]) for cid in ins.evidence if cid in claims)
    return (f'<div class="sl-ins {esc(ins.confidence)}">'
            f'<h3><span class="id">{esc(ins.id)}</span>{esc(ins.headline)}</h3>'
            + badge(*CONF[ins.confidence]) + badge(*SUPPORT[ins.critic_support]) + dropped + critic
            + f'<p class="sw">{esc(ins.so_what)}</p>'
            + '<div class="sl-label">Evidence, quoted from the page</div>' + quotes
            + f'<div class="sl-two"><div><b>Could be wrong because</b>{esc(ins.counterpoint)}</div>'
            f"<div><b>Would change the call</b>{esc(ins.would_change_my_mind)}</div></div>"
            f'<div class="sl-next">💡 <b>Suggested next step, yours to decide:</b> {esc(ins.suggested_next_step)}</div>'
            "</div>")
