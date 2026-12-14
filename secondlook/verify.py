"""Deterministic checks that do not trust the model.

1. Quote check: every claim must carry a quote that really appears in the page
   it cites. Exact match after normalising, or a near match for small
   differences in punctuation or spacing.
2. Number check: every number in the claim's statement must appear in its
   quote, which catches the common failure of a model "remembering" a price.
3. Change check: claims are compared with the last saved scan, so the founder
   sees what is new or changed instead of the same facts every week.
"""
from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher

from .models import Claim, Page

VERIFY_THRESHOLD = 0.85
MIN_QUOTE_CHARS = 12
_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    text = text.replace("–", "-").replace("—", "-")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def numbers_in(text: str) -> set[str]:
    return {n.replace(",", "") for n in _NUM.findall(text)}


CONTEXT_CHARS = 150


def quote_score(quote: str, page_text: str) -> tuple[float, str, str]:
    """Return (similarity 0-1, the page text the quote matched, nearby page text)."""
    q, t = normalize(quote), normalize(page_text)
    if not q:
        return 0.0, "", ""
    start = t.find(q)
    if start >= 0:
        score, window = 1.0, q
    else:
        match = SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
        if match.size == 0:
            return 0.0, "", ""
        start = max(0, match.a - match.b)
        window = t[start : start + len(q) + 10]
        score = round(SequenceMatcher(None, window, q, autojunk=False).ratio(), 3)
    context = t[max(0, start - CONTEXT_CHARS) : start + len(window) + CONTEXT_CHARS]
    return score, window, context


def verify_claims(claims: list[Claim], pages: list[Page]) -> list[Claim]:
    by_url = {p.url: p for p in pages if p.text}
    out = []
    for claim in claims:
        page = by_url.get(claim.source_url)
        if page is None:
            claim.verified, claim.match_score = False, 0.0
            claim.verify_note = "Source page was not fetched in this run."
        elif len(normalize(claim.quote)) < MIN_QUOTE_CHARS:
            claim.verified, claim.match_score = False, 0.0
            claim.verify_note = "Quote too short to check."
        else:
            score, window, context = quote_score(claim.quote, page.text)
            claim.match_score = score
            # Numbers in the claim must be in the quote or right next to it on the page
            # (for example the date heading above a changelog entry).
            missing = numbers_in(claim.statement) - numbers_in(claim.quote) - numbers_in(context)
            altered = numbers_in(claim.quote) - numbers_in(window)
            if score < VERIFY_THRESHOLD:
                claim.verified = False
                claim.verify_note = f"Quote not found on the page (match {score:.0%})."
            elif altered:
                claim.verified = False
                claim.verify_note = "The quote's numbers differ from the page: " + ", ".join(sorted(altered))
            elif missing:
                claim.verified = False
                claim.verify_note = "Numbers in the claim are not in the quote: " + ", ".join(
                    sorted(missing)
                )
            else:
                claim.verified = True
                claim.verify_note = "Quote found on the page." if score == 1.0 else f"Quote matches ({score:.0%})."
        out.append(claim)
    return out


def _strip_numbers(text: str) -> str:
    return _NUM.sub("#", normalize(text))


def compare_with_previous(claims: list[Claim], previous: list[Claim]) -> tuple[list[Claim], list[Claim]]:
    """Mark each claim new, changed or unchanged. Return (claims, gone_claims)."""
    used: set[str] = set()
    for claim in claims:
        best, best_ratio = None, 0.0
        for old in previous:
            if old.id in used or old.competitor != claim.competitor or old.category != claim.category:
                continue
            ratio = SequenceMatcher(None, _strip_numbers(old.statement), _strip_numbers(claim.statement)).ratio()
            if ratio > best_ratio:
                best, best_ratio = old, ratio
        if best is not None and best_ratio >= 0.8:
            used.add(best.id)
            if numbers_in(best.statement) == numbers_in(claim.statement) and best_ratio >= 0.9:
                claim.change = "unchanged"
            else:
                claim.change = "changed"
                claim.previous_statement = best.statement
        else:
            claim.change = "new" if previous else "unknown"
    gone = [old for old in previous if old.id not in used]
    return claims, gone
