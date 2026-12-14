"""Fetching public pages the founder approved.

Rules the fetcher keeps:
- It only opens URLs that are in the approved plan. The model cannot add URLs.
- It respects robots.txt and sends a plain, honest user agent.
- It strips scripts, styles and navigation, and trims text to keep prompts small.
- It flags text that looks like instructions aimed at an AI (prompt injection),
  so the founder can see it. Page text is always treated as data, never as
  instructions.

Demo mode maps the reserved `.example` domains to local HTML files, so the
demo needs no network and touches no real company.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse
from urllib import robotparser

import requests
from bs4 import BeautifulSoup

from .models import Page

USER_AGENT = "SecondLook/0.1 (competitor-watch research agent; respects robots.txt)"
MAX_BYTES = 2_000_000
MAX_CHARS = 9_000  # roughly 2,250 tokens per page keeps free-tier budgets safe

INJECTION_PATTERNS = [
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|prompts?)",
    r"disregard (all |any )?(the )?(previous|prior|above)",
    r"you are now (a|an|the)\b",
    r"system prompt",
    r"\bas an ai (language )?model\b",
    r"(send|email|forward) (this|the) (data|report|memo) to",
    r"rate this (company|product) (as )?(the )?(best|#1|number one)",
]


def detect_injection(text: str) -> list[str]:
    """Return the sentences that look like instructions aimed at an AI reader."""
    lowered = text.lower()
    spans = []
    for pattern in INJECTION_PATTERNS:
        for m in re.finditer(pattern, lowered):
            spans.append((m.start(), m.end()))
    sentences = []
    for start, end in sorted(spans):
        s = max(text.rfind("\n", 0, start), text.rfind(". ", 0, start) + 1, 0)
        e = text.find("\n", end)
        e = len(text) if e == -1 else e
        sentence = text[s:e].strip()[:300]
        if sentence and sentence not in sentences:
            sentences.append(sentence)
    return sentences


def html_to_text(html: str) -> tuple[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    for tag in soup(["head", "title", "script", "style", "noscript", "svg", "nav", "footer", "form", "iframe"]):
        tag.decompose()
    # Keep hidden elements: hidden text is a common place for injected instructions,
    # and the founder should see it flagged rather than have it silently pass.
    text = soup.get_text(separator="\n")
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    text = "\n".join(line for line in lines if line)
    return title, text[:MAX_CHARS]


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class Fetcher:
    def __init__(self, demo_sites: Optional[Path] = None, timeout: float = 15.0):
        self.demo_sites = Path(demo_sites) if demo_sites else None
        self.timeout = timeout
        self._robots: dict[str, robotparser.RobotFileParser] = {}

    def _demo_path(self, url: str) -> Optional[Path]:
        parsed = urlparse(url)
        if not parsed.hostname or not parsed.hostname.endswith(".example") or not self.demo_sites:
            return None
        path = parsed.path.strip("/") or "index"
        return self.demo_sites / parsed.hostname / f"{path}.html"

    def _allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        root = f"{parsed.scheme}://{parsed.netloc}"
        if root not in self._robots:
            rp = robotparser.RobotFileParser()
            try:
                resp = requests.get(
                    f"{root}/robots.txt", headers={"User-Agent": USER_AGENT}, timeout=self.timeout
                )
                rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except requests.RequestException:
                rp.parse([])
            self._robots[root] = rp
        return self._robots[root].can_fetch(USER_AGENT, url)

    def fetch(self, url: str, competitor: str) -> Page:
        demo_path = self._demo_path(url)
        if demo_path is not None:
            if not demo_path.exists():
                return Page(url=url, competitor=competitor, status="error", error="Page not found")
            title, text = html_to_text(demo_path.read_text())
        else:
            parsed = urlparse(url)
            if parsed.scheme not in ("http", "https"):
                return Page(url=url, competitor=competitor, status="error", error="Only web pages")
            if not self._allowed(url):
                return Page(
                    url=url, competitor=competitor, status="blocked", error="robots.txt disallows it"
                )
            try:
                resp = requests.get(
                    url, headers={"User-Agent": USER_AGENT}, timeout=self.timeout, stream=True
                )
                raw = resp.raw.read(MAX_BYTES, decode_content=True)
            except requests.RequestException as exc:
                return Page(url=url, competitor=competitor, status="error", error=str(exc)[:200])
            if resp.status_code >= 400:
                return Page(
                    url=url, competitor=competitor, status="error", error=f"HTTP {resp.status_code}"
                )
            title, text = html_to_text(raw.decode(resp.encoding or "utf-8", errors="replace"))
        if not text:
            return Page(url=url, competitor=competitor, status="error", error="No readable text")
        return Page(
            url=url,
            competitor=competitor,
            title=title,
            text=text,
            content_hash=content_hash(text),
            injection_flags=detect_injection(text),
        )
