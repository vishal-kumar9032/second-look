"""End-to-end runs: offline replay, and the real HTTP client against a local fake endpoint."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from secondlook.agent import build_memo
from secondlook.demo import DEMO, demo_agent, demo_brief
from secondlook.llm import LLMError, OpenAICompatibleLLM, ReplayLLM, parse_json
from secondlook.models import Decision


def run_demo(tmp_path, llm=None):
    agent = demo_agent(tmp_path / "store", llm=llm)
    brief = demo_brief()
    plan = agent.propose_plan(brief)
    research = agent.research(brief, plan)
    insights = agent.synthesize(brief, research)
    return agent, brief, research, insights


def test_demo_pipeline(tmp_path):
    agent, brief, research, insights = run_demo(tmp_path)
    statuses = {p.url: p.status for p in research.pages}
    assert statuses["https://paynest.example/pricing"] == "unchanged"  # skipped: zero model calls
    held = [c for c in research.claims if not c.verified]
    assert len(held) == 1 and "$59" in held[0].statement  # the slipped number was caught
    assert any(p.injection_flags for p in research.pages)
    assert not research.gone  # a sloppy extraction must not look like a competitor change
    changed = [c for c in research.verified if c.change == "changed"]
    assert any("$29" in c.statement and "$19" in (c.previous_statement or "") for c in changed)
    assert [i.confidence for i in insights] == ["high", "high", "medium", "low"]
    assert insights[2].dropped_evidence == ["F99"]
    assert agent.log.calls == 9


def test_memo_contains_only_accepted(tmp_path):
    agent, brief, research, insights = run_demo(tmp_path)
    decisions = [Decision(insight_id="I1", verdict="accept", note="Run a switch offer"),
                 Decision(insight_id="I2", verdict="edit", edited_headline="Win Quillbooks free users"),
                 Decision(insight_id="I3", verdict="reject"),
                 Decision(insight_id="I4", verdict="reject")]
    memo = build_memo(brief, insights, decisions, research.claims, agent.log)
    assert "Run a switch offer" in memo and "Win Quillbooks free users" in memo
    assert "## 3." not in memo and "Set aside by the founder" in memo


def test_second_run_skips_everything(tmp_path):
    agent, brief, research, _ = run_demo(tmp_path)
    agent.store.save_snapshot(brief.company, research.claims,
                              {p.url: p.content_hash for p in research.pages if p.content_hash})
    agent.log.steps.clear()
    plan = agent.propose_plan(brief)
    again = agent.research(brief, plan)
    assert all(p.status == "unchanged" for p in again.pages)
    assert agent.synthesize(brief, again) == []
    assert agent.log.calls == 1  # only the plan; no extraction or insight calls


def test_parse_json_tolerates_fences():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(LLMError):
        parse_json("no json here")


class _FakeOpenAI(BaseHTTPRequestHandler):
    """Answers like an OpenAI-compatible endpoint using the recorded demo answers."""
    replay = ReplayLLM(DEMO / "llm" / "week2")
    calls = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _FakeOpenAI.calls.append(body)
        prompt = body["messages"][-1]["content"]
        if len(_FakeOpenAI.calls) == 2:
            text = "Here is the plan: {not valid json"  # force one retry
        elif "Make a research plan" in prompt or "not valid for the required JSON" in prompt:
            text = (DEMO / "llm/week2/plan.json").read_text()
        elif "<page>" in prompt:
            url = prompt.split("Page URL: ")[1].split("\n")[0]
            text = (DEMO / "llm/week2" / ReplayLLM.key_to_filename(f"extract:{url}")).read_text()
        elif "reviewing another analyst" in prompt:
            text = (DEMO / "llm/week2/critique.json").read_text()
        else:
            text = (DEMO / "llm/week2/synthesize.json").read_text()
        out = json.dumps({"choices": [{"message": {"content": text}}],
                          "usage": {"prompt_tokens": 100, "completion_tokens": 50}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def test_real_http_client_with_retry(tmp_path):
    server = HTTPServer(("127.0.0.1", 0), _FakeOpenAI)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        llm = OpenAICompatibleLLM("fake", f"http://127.0.0.1:{server.server_port}/v1", "k",
                                  "small", "big", cache_dir=tmp_path / "cache")
        agent, brief, research, insights = run_demo(tmp_path, llm=llm)
        assert len(insights) == 4
        first = _FakeOpenAI.calls[0]
        assert first["response_format"] == {"type": "json_object"} and first["model"] == "small"
        assert any(c["model"] == "big" for c in _FakeOpenAI.calls)  # insights use the smart model
        assert agent.log.calls == 10  # 9 + one retry after broken JSON
        assert agent.log.tokens == 10 * 150
        # Same inputs again: answers come from the cache, no new HTTP calls.
        before = len(_FakeOpenAI.calls)
        run_demo(tmp_path / "again", llm=llm)
        assert len(_FakeOpenAI.calls) == before
    finally:
        server.shutdown()
