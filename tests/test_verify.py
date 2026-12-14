from secondlook.models import Claim, Page
from secondlook.verify import compare_with_previous, verify_claims

PAGE = Page(url="u", competitor="X", text="Pro costs $29 per month, billed monthly.\n8 Dec 2026\nNew: AI reminders ship today.")


def claim(statement, quote, url="u", **kw):
    return Claim(id=kw.pop("id", "c"), competitor="X", statement=statement, quote=quote, source_url=url, **kw)


def test_exact_quote_verifies():
    c = verify_claims([claim("Pro is $29 a month", "Pro costs $29 per month, billed monthly.")], [PAGE])[0]
    assert c.verified and c.match_score == 1.0


def test_small_punctuation_drift_still_verifies():
    c = verify_claims([claim("Pro is $29", "Pro costs $29 per month billed monthly")], [PAGE])[0]
    assert c.verified


def test_invented_quote_is_held_back():
    c = verify_claims([claim("Pro has a lifetime deal", "Lifetime deal available for early users")], [PAGE])[0]
    assert not c.verified and "not found" in c.verify_note


def test_changed_number_in_quote_is_held_back():
    c = verify_claims([claim("Pro is $39", "Pro costs $39 per month, billed monthly.")], [PAGE])[0]
    assert not c.verified


def test_number_only_in_statement_is_held_back():
    c = verify_claims([claim("Pro costs $35 per month", "billed monthly")], [PAGE])[0]
    assert not c.verified


def test_nearby_date_is_allowed():
    c = verify_claims([claim("AI reminders launched 8 Dec 2026", "New: AI reminders ship today.")], [PAGE])[0]
    assert c.verified


def test_unfetched_source_is_held_back():
    c = verify_claims([claim("x", "Pro costs $29 per month", url="other")], [PAGE])[0]
    assert not c.verified


def test_compare_marks_changed_new_and_gone():
    prev = [claim("Pro costs $19 per month.", "q", id="p1", category="pricing"),
            claim("Hiring 2 engineers in Lisbon.", "q", id="p2", category="hiring")]
    now = [claim("Pro costs $29 per month.", "q", category="pricing"),
           claim("Launched AI reminders.", "q", category="product")]
    out, gone = compare_with_previous(now, prev)
    assert out[0].change == "changed" and out[0].previous_statement == "Pro costs $19 per month."
    assert out[1].change == "new"
    assert [g.id for g in gone] == ["p2"]


def test_compare_unchanged():
    prev = [claim("Pro costs $19 per month.", "q", id="p1", category="pricing")]
    out, gone = compare_with_previous([claim("Pro costs $19 per month.", "q", category="pricing")], prev)
    assert out[0].change == "unchanged" and not gone
