"""Small HTML helpers for the Streamlit app. Every dynamic string is escaped,
because page text and model output are untrusted."""
from __future__ import annotations

import html
from urllib.parse import urlparse

CSS = """
<style>
.block-container {padding-top: 1.6rem; max-width: 1180px;}
.sl-hero {background: linear-gradient(120deg,#4F46E5 0%,#7C3AED 60%,#DB2777 100%);
  color:#fff; border-radius:18px; padding:26px 30px; margin-bottom:18px;}
.sl-hero h1 {color:#fff; font-size:2.1rem; margin:0 0 4px 0; padding:0;}
.sl-hero p {color:#EEF0FF; font-size:1.05rem; margin:0 0 12px 0;}
.sl-pill {display:inline-block; background:rgba(255,255,255,.18); border:1px solid rgba(255,255,255,.35);
  color:#fff; border-radius:999px; padding:3px 12px; margin:0 6px 4px 0; font-size:.82rem;}
.sl-steps {display:flex; gap:8px; margin:4px 0 20px 0; flex-wrap:wrap;}
.sl-step {flex:1; min-width:150px; border-radius:12px; padding:10px 12px; background:#F5F6FB;
  border:1px solid #E5E7EB; color:#6B7280; font-size:.9rem;}
.sl-step b {display:block; font-size:.95rem;}
.sl-step.done {background:#ECFDF5; border-color:#A7F3D0; color:#065F46;}
.sl-step.now {background:#EEF2FF; border-color:#4F46E5; color:#312E81; box-shadow:0 0 0 2px #C7D2FE;}
.sl-check {border-radius:12px; padding:12px 16px; margin:6px 0 14px 0; background:#FFFBEB;
  border:1px solid #FCD34D; color:#78350F;}
.sl-check b {color:#92400E;}
.sl-card {border:1px solid #E5E7EB; border-radius:14px; padding:16px 18px; margin-bottom:10px; background:#fff;}
.sl-metric {border:1px solid #E5E7EB; border-radius:14px; padding:12px 14px; background:#FAFAFF;}
.sl-metric .n {font-size:1.7rem; font-weight:700; color:#111827; line-height:1.1;}
.sl-metric .l {font-size:.8rem; color:#6B7280;}
.sl-badge {display:inline-block; border-radius:999px; padding:2px 10px; font-size:.78rem; font-weight:600;
  margin:0 6px 4px 0; border:1px solid transparent;}
.b-green {background:#ECFDF5; color:#047857; border-color:#A7F3D0;}
.b-amber {background:#FFFBEB; color:#B45309; border-color:#FCD34D;}
.b-red {background:#FEF2F2; color:#B91C1C; border-color:#FECACA;}
.b-gray {background:#F3F4F6; color:#4B5563; border-color:#E5E7EB;}
.b-indigo {background:#EEF2FF; color:#4338CA; border-color:#C7D2FE;}
.b-blue {background:#EFF6FF; color:#1D4ED8; border-color:#BFDBFE;}
.sl-quote {border-left:3px solid #A5B4FC; background:#F8F9FF; padding:8px 12px; margin:6px 0;
  border-radius:0 10px 10px 0; font-size:.92rem; color:#374151;}
.sl-quote a {font-size:.8rem; color:#4F46E5; text-decoration:none; margin-left:6px;}
.sl-diff {font-size:.92rem; margin:4px 0;}
.sl-old {text-decoration:line-through; color:#B91C1C; background:#FEF2F2; padding:1px 6px; border-radius:6px;}
.sl-new {color:#047857; background:#ECFDF5; padding:1px 6px; border-radius:6px; font-weight:600;}
.sl-muted {color:#6B7280; font-size:.86rem;}
.sl-warn {border-radius:12px; padding:10px 14px; margin:6px 0; background:#FEF2F2; border:1px solid #FECACA; color:#7F1D1D; font-size:.9rem;}
.sl-ins-high {border-left:5px solid #10B981;}
.sl-ins-medium {border-left:5px solid #F59E0B;}
.sl-ins-low {border-left:5px solid #EF4444;}
.sl-ins h3 {margin:0 0 6px 0; padding:0; font-size:1.15rem;}
.sl-two {display:flex; gap:10px; flex-wrap:wrap; margin-top:6px;}
.sl-two div {flex:1; min-width:220px; background:#F9FAFB; border-radius:10px; padding:8px 12px; font-size:.88rem;}
.sl-next {background:#EEF2FF; border-radius:10px; padding:8px 12px; margin-top:8px; font-size:.9rem; color:#312E81;}
.sl-memo {border:1px solid #E5E7EB; border-radius:14px; padding:6px 22px 14px 22px; background:#fff;}
</style>
"""

CONF = {"high": ("High confidence", "b-green"), "medium": ("Medium confidence", "b-amber"), "low": ("Low confidence", "b-red")}
SUPPORT = {"strong": ("Second look: strong", "b-green"), "partial": ("Second look: partial", "b-amber"),
           "weak": ("Second look: weak", "b-red"), None: ("Not reviewed", "b-gray")}
CHANGE = {"new": ("New", "b-blue"), "changed": ("Changed", "b-indigo"), "unchanged": ("Unchanged", "b-gray"),
          "unknown": ("First scan", "b-gray")}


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


def hero() -> str:
    pills = "".join(f'<span class="sl-pill">{p}</span>' for p in
                    ("Free models only", "2 founder checkpoints", "Every quote checked", "Nothing sent anywhere"))
    return ('<div class="sl-hero"><h1>🔎 Second Look</h1>'
            "<p>Your weekly competitor scan, with proof. The agent reads the pages you approve and checks "
            "every fact. You make the call.</p>" + pills + "</div>")


def stepper(current: int) -> str:
    steps = [("1", "Brief", "What to watch"), ("2", "Checkpoint 1", "Approve the plan"),
             ("3", "Checkpoint 2", "Decide on insights"), ("4", "Memo", "Share and track")]
    out = []
    for i, (n, title, sub) in enumerate(steps):
        cls = "done" if i < current else "now" if i == current else ""
        mark = "✓" if i < current else n
        out.append(f'<div class="sl-step {cls}"><b>{mark} · {title}</b>{sub}</div>')
    return '<div class="sl-steps">' + "".join(out) + "</div>"


def checkpoint(title: str, body: str) -> str:
    return f'<div class="sl-check"><b>✋ {esc(title)}</b><br>{esc(body)}</div>'


def metric(number, label: str) -> str:
    return f'<div class="sl-metric"><div class="n">{esc(number)}</div><div class="l">{esc(label)}</div></div>'


def quote_block(claim) -> str:
    chip = badge(*CHANGE[claim.change])
    diff = ""
    if claim.change == "changed" and claim.previous_statement:
        diff = (f'<div class="sl-diff"><span class="sl-old">{esc(claim.previous_statement)}</span> → '
                f'<span class="sl-new">{esc(claim.statement)}</span></div>')
    return (f'<div class="sl-quote">{chip}<b>{esc(claim.competitor)}</b> “{esc(claim.quote)}”'
            f"{safe_link(claim.source_url)}{diff}</div>")
