# Devpost submission text (ready to paste)

Fields marked [FILL] need your team's details or links.

## Project name
Second Look

## Elevator pitch (under 200 characters)
A competitor-watch agent for founders that reads the pages you approve, checks every quote, shows only what changed, and lets you make the call. Free models only.

## Built with
python, streamlit, groq, llama, ollama, openrouter, gemini, beautifulsoup, pydantic, pytest, docker

## Try it out
- Code: https://github.com/vishal-kumar9032/second-look
- Live demo: [FILL: Hugging Face Space or Render link], or run locally in 1 minute with `streamlit run app.py` (demo mode needs no key)

## Video demo
[FILL: YouTube or Vimeo link, 3 minutes max]

## Image gallery
- docs/architecture.png (architecture diagram, required)
- [FILL: 3 or 4 screenshots: plan checkpoint, evidence table, decision cards, memo and run report]

---

## About the project

### Inspiration
Early-stage founders lose an hour or two every week opening competitors' pricing pages, changelogs and job boards, trying to remember what changed, and writing it up for the team. Generic AI summaries do not fix this: they invent prices, repeat last week's news, and follow whatever a web page tells them. We wanted an agent that does the reading but leaves the judgment, and the credibility, with the founder.

### What it does
Second Look runs a weekly competitor scan in four steps:
1. **Plan, then checkpoint 1.** A free model proposes which of the founder's listed pages to read and what to look for. The founder approves, edits or adds pages. Nothing is fetched before that, and the model cannot add URLs.
2. **Research with proof.** The agent reads the approved pages and extracts facts, each with a word-for-word quote. Plain code then checks every quote against the page and every number against the quote. Anything that fails is held back and shown. Facts are compared with last week's scan, so the founder sees what is new or changed (for example "Pro: $19 → $29"), and unchanged pages are skipped at zero cost.
3. **Insights with a second look.** A larger free model writes up to four insights. Each must cite verified facts, give its best counterpoint and say what would change its mind. A critic step rates the evidence and code caps the confidence to match.
4. **Checkpoint 2, then the memo.** The founder accepts, edits or rejects each insight and writes their own call. Only accepted insights reach the memo, with quotes and source links, plus a run report of model calls, tokens and time saved.

It never emails, posts or changes anything. Hidden text that tries to instruct AI readers is flagged and ignored.

### How we built it
Python with a small, explicit agent loop (no heavy framework), Streamlit for the interface, Beautiful Soup for page cleaning and Pydantic for strict JSON shapes. The model layer speaks to any OpenAI-compatible endpoint, so it runs on Groq's free tier (Llama 3.1 8B for extraction and review, Llama 3.3 70B for insights), OpenRouter free models, Google AI Studio's free tier or local Ollama. A replay mode with fictional companies lets judges run the whole flow offline with no key. 21 automated tests cover the checks, the pipeline, the HTTP client and the app itself.

### Challenges we ran into
- Small free models sometimes copy a quote with the wrong number. Fuzzy quote matching alone let these through, so we added a separate number check against the page.
- A sloppy extraction one week made old facts look "gone". We now only call a fact gone if its quote has really left the page.
- Changelog dates sit in headings, not in the sentence the model quotes, so the number check looks at the text right around the quote.

### Accomplishments that we're proud of
- No fact reaches the founder without a quote that code has found on the page.
- A week with no changes costs one model call.
- The critic and the confidence cap catch insights built on a competitor's own marketing.

### What we learned
Reliability for small models comes from code around the model, not from bigger prompts. And the most useful human checkpoint is the one that asks the founder for a decision, not for a rubber stamp.

### What's next
Scheduled weekly scans with a digest, more page types (app store notes, public roadmaps), and a shared team view where each accepted insight gets an owner.

---

## Human Judgment section
**What the agent does:** proposes which listed pages to read, reads and cleans them, extracts quoted facts, checks quotes and numbers, compares with last week, drafts insights with counterpoints, and critiques its own insights.

**What the human decides:** which pages are read at all (checkpoint 1); whether each insight is accepted, edited or rejected, and what the actual decision is (checkpoint 2); whether to act on any suggested next step.

**Why:** reading a site is an action taken on the founder's behalf, so it needs their approval first. What a competitor's move means for the company depends on strategy the agent cannot see, so the call belongs to the founder. The agent shows every held-back fact and every injection warning so the founder can trust or overrule it with full information. It takes no action outside the app.

## Time-Saved Report
Task: weekly check of 3 competitors across 7 public pages and a memo to the team.
- **Before (manual, estimated):** read 7 pages 35 min, compare with last week 20 min, decide what matters 15 min, write memo 25 min. Total about 95 min.
- **After:** agent run about 1 to 2 min on Groq's free tier, founder review about 8 to 12 min (both measured by the app on every run), memo generated instantly. Total about 10 to 15 min.
- **Saving:** about 80 min a week, roughly 85%. A week with no changes takes about a minute.
[FILL after your real run: "On our test run against [N] real pages the agent took [X] s and our review took [Y] min."]

## AI Disclosure Statement
- **Llama 3.1 8B Instant**, Groq, free tier: plan, fact extraction, critic. 1 + (1 per changed page) + 1 calls.
- **Llama 3.3 70B Versatile**, Groq, free tier: insights. 1 call per run, 0 if nothing changed.
- Supported alternatives with the same roles: OpenRouter `:free` models, Google AI Studio free tier, Ollama (local open-weight).
- Demo mode replays recorded answers: no model calls.
- Typical weekly run of 7 pages: about 9 calls and about 6,000 tokens (the app reports real counts each run).
- No paid model, paid plan or premium subscription is used at runtime.
- **AI assistance in building:** code, tests and documentation were written with help from Claude (Anthropic) as a coding assistant, then reviewed and run by the team. Claude is not used at runtime.
- **Open-source components:** Streamlit, Requests, Beautiful Soup, Pydantic, pandas, pytest.

## Responsible AI section
- **Data:** only public pages the founder approves; robots.txt respected; no personal data collected; demo uses fictional companies on reserved `.example` domains; results stored locally as JSON.
- **Privacy:** keys stay in the browser session or a local `.env` and are never logged; page text goes only to the provider the founder chose; with Ollama nothing leaves the machine.
- **Limitations:** no JavaScript-only or logged-in pages; small models can miss facts; a page redesign can show many facts as new; job ads and marketing are intent, not proof.
- **Bias:** competitors' pages are self-promotional by nature, and the agent only sees the pages the founder lists.
- **Failure cases and handling:** rate limits (wait and retry), endpoints without JSON mode (fallback and re-validation), invalid JSON (one retry, then a clear error), unreachable pages (reported, never counted as "gone"), prompt injection on pages (flagged, treated as data).
