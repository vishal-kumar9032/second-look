# Second Look

**A competitor-watch agent for early-stage founders that shows its work.**
Built for the AI Agents for Founders Challenge (HETIC 2026).

Every week a founder opens competitors' pricing pages, changelogs, blogs and careers pages, tries to remember what they said last week, and writes a note to the team. Second Look does the reading, checks every fact against its source, and shows only what changed. The founder approves what gets read and decides what each change means. Nothing leaves the app.

![Architecture](docs/architecture.png)

## What it does

1. **Plan.** A fast free model turns the founder's brief into a research plan: which of the listed pages to read and what to look for. It cannot add URLs; any URL it invents is removed in code.
2. **Checkpoint 1: the founder approves the plan.** Untick pages, change the focus, add a page. Nothing is fetched before this.
3. **Fetch.** Only approved URLs, robots.txt respected, honest user agent. Pages whose text is identical to last week's scan are skipped, so they cost zero model calls.
4. **Injection guard.** Text that looks like instructions aimed at an AI (for example hidden "ignore previous instructions" text) is flagged to the founder. Page text is always passed to the model inside `<page>` tags as data.
5. **Extract.** One fast-model call per changed page lists facts, each with a word-for-word quote.
6. **Verify (code, no model).** The quote must appear on the page. Numbers in the quote must match the page, and numbers in the fact must be in the quote or right next to it. Anything that fails is held back and shown as held back.
7. **Compare (code).** Facts are marked new, changed (with the old value) or unchanged against last week's snapshot. A fact only counts as gone if its quote has really left the page.
8. **Insights.** The smart free model writes up to 4 insights. Each must cite fact IDs; unknown IDs are removed and insights with no verified evidence are dropped. Each insight carries a counterpoint and "what would change my mind". If nothing changed, this step is skipped.
9. **Second look.** A critic call rates whether the evidence supports each insight (strong, partial, weak). Code caps the confidence to match, so a weak insight can never show as high confidence.
10. **Checkpoint 2: the founder decides.** Accept, edit or reject each insight and write their own call. Review time is measured.
11. **Memo and run report.** A Markdown memo with only accepted insights, quotes and source links, plus a report of model calls, tokens, agent time, founder time and time saved.

## Try it in 1 minute (no key, no network)

```bash
git clone https://github.com/vishal-kumar9032/second-look && cd second-look
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Leave the provider on **Demo (offline, no key needed)** and click through. The demo uses three fictional competitors on reserved `.example` domains (LedgerLeaf, PayNest, Quillbooks) with a saved "last week" scan, so you will see:

- a price change caught ($19 to $29), new launches, a free plan ending, new hiring;
- one page skipped because nothing changed;
- one model slip held back (a quote with a wrong price);
- a hidden prompt injection flagged and ignored;
- an over-reaching insight downgraded to low confidence by the second look.

Command-line version: `python cli.py --demo` (asks for both checkpoints in the terminal).

## Run it on real public pages with a free model

Pick one free option in the sidebar, or set it in `.env` (see `.env.example`):

| Provider | Free plan | Default models |
|---|---|---|
| Groq | free tier, key from console.groq.com | `llama-3.1-8b-instant` (fast), `llama-3.3-70b-versatile` (smart) |
| OpenRouter | `:free` models | `meta-llama/llama-3.3-70b-instruct:free` |
| Google AI Studio | free tier | `gemini-2.0-flash-lite`, `gemini-2.0-flash` |
| Ollama | local open-weight, no key | `llama3.2:3b`, `qwen2.5:7b` |

Free-tier model names change over time; every model name can be changed in the sidebar or with `SECONDLOOK_FAST_MODEL` / `SECONDLOOK_SMART_MODEL`. Keys typed in the sidebar stay in the browser session and are never written to disk or logs. No key is stored in this repository.

Scans are saved in `.secondlook_data/` (or `SECONDLOOK_DATA`), so the next run compares against the last one and only spends calls on pages that changed.

## Deploy (free)

The included `Dockerfile` runs on Hugging Face Spaces (Docker, port 7860) or Render's free web service (`$PORT`). Demo mode works without any secret, which gives judges free test access. To enable a live provider on a deployment, add the key as a platform secret (for example `GROQ_API_KEY`), never in the code.

## Tests

```bash
pytest -q
```

21 tests cover the quote and number checks, change detection, plan sanitising, the injection guard, HTML escaping in the UI, the full demo pipeline, the HTTP client against a local fake OpenAI-compatible server (including JSON retry and caching), and a click-through of the Streamlit app.

## Project layout

```
app.py                 Streamlit app (the two checkpoints, evidence view, memo, run report)
cli.py                 Terminal version
secondlook/agent.py    Plan, research, insights, self-critique, memo
secondlook/verify.py   Quote, number and change checks (no model)
secondlook/fetch.py    Approved-URL fetcher, robots.txt, text cleaning, injection guard
secondlook/llm.py      Free OpenAI-compatible providers, JSON validation and retry, cache, replay
secondlook/store.py    Local JSON snapshots and decision log
data/demo/             Fictional sites (week 1, week 2), recorded answers, baseline scan
docs/                  Architecture diagram
tests/                 pytest suite
```

## Human judgment by design

| The agent does | The founder decides | Why |
|---|---|---|
| Proposes which listed pages to read and what to look for | Which pages are read at all, and the focus | Reading a site is an action on the founder's behalf; the founder knows which competitors matter this month |
| Reads pages, extracts quoted facts, checks them, compares with last week | Nothing, but sees every held-back fact and every injection flag | Mechanical work with deterministic checks; full transparency instead of trust |
| Drafts insights with counterpoints and a self-critique | Accept, edit or reject each insight, and writes the actual call | What a competitor move means for the company is a judgment call that depends on strategy the agent does not know |
| Suggests a next step | Whether to act on it | The agent never emails, posts, changes prices or contacts anyone |

## Time-Saved Report

Task: weekly check of 3 competitors across 7 public pages and a short memo to the team.

| | Before (manual, estimated) | After (Second Look) |
|---|---|---|
| Open and read 7 pages | 35 min | agent, about 1 to 2 min on Groq free tier (measure in the run report) |
| Compare with last week's notes | 20 min | agent, instant (code) |
| Decide what matters | 15 min | founder reviews 4 insights with quotes: about 8 to 12 min (measured in the app) |
| Write and format the memo | 25 min | generated from the founder's decisions: under 1 min |
| **Total** | **about 95 min** | **about 10 to 15 min** |

That is roughly 80 minutes a week back, about 85%. The manual figures are estimates; the app measures the founder's review time and the agent's run time on every run and shows the saving against a baseline the founder sets in the sidebar. A week with no changes costs one model call and a minute of the founder's time.

## AI Disclosure Statement

| Model / tool | Provider | Role | Plan | Calls / tokens per run |
|---|---|---|---|---|
| Llama 3.1 8B Instant (`llama-3.1-8b-instant`) | Groq | plan, fact extraction, second-look critic | free tier | 1 plan + 1 per changed page + 1 critic; demo run: 8 calls |
| Llama 3.3 70B Versatile (`llama-3.3-70b-versatile`) | Groq | insights | free tier | 1 call (0 if nothing changed) |
| Alternatives supported | OpenRouter `:free`, Google AI Studio, Ollama | same roles | free tier / open-weight local | same |
| Demo mode | none | recorded answers replayed | no model | 0 |

A typical weekly scan of 7 pages uses about 9 calls and about 6,000 tokens (estimate from the demo run; the app reports real counts per run from the provider). No paid model, paid API plan or premium subscription is used at runtime.

**AI assistance in building:** the code, tests and documentation were written with the help of Claude (Anthropic), an AI assistant, and reviewed and run by the team. Claude is not used at runtime.

**Open-source components (declared):** Streamlit, Requests, Beautiful Soup, Pydantic, pandas, pytest (all open source). No templates.

## Responsible AI

- **Data.** The agent reads only public pages the founder approves, respects robots.txt and stores results locally as JSON. It collects no personal data; the demo uses fictional companies on reserved `.example` domains. Founders should not point it at pages about private individuals.
- **Privacy.** API keys stay in the browser session or a local `.env` and are never logged. Page text goes only to the model provider the founder picked; with Ollama nothing leaves the machine.
- **Reliability.** Facts without a matching quote, or with numbers that do not match the page, are held back and shown. Insights must cite verified facts. A critic step and a code-enforced confidence cap stop over-reach.
- **Security.** Page text is treated as data. Instruction-like text aimed at AI is flagged to the founder. The model cannot choose URLs and cannot take any action outside the app.
- **Limitations.** Pages that need JavaScript or a login are not read. Small free models miss facts sometimes (a miss is safer than an invented fact, but it is still a miss). Change detection compares wording, so a full page redesign can show many facts as new. Job ads and marketing claims are signals of intent, not proof; the critic is told to say so, but it can be wrong.
- **Bias.** The agent only sees what competitors publish about themselves, which is one-sided by nature. It sees only the pages the founder lists, so its picture is only as wide as that list.
- **Failure cases.** Free-tier rate limits (handled with waits and one retry), endpoints without JSON mode (falls back to plain text and re-validates), invalid JSON (one retry with the error, then a clear error message), unreachable pages (reported, never treated as "gone").

## License

MIT
