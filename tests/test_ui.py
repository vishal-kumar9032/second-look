from secondlook import ui
from secondlook.models import Claim


def test_untrusted_text_is_escaped():
    c = Claim(id="F1", competitor="<b>X</b>", statement="s", quote='<script>alert(1)</script>',
              source_url="javascript:alert(1)", change="new")
    out = ui.quote_block(c)
    assert "<script>" not in out and "&lt;script&gt;" in out
    assert "javascript:" not in out  # unsafe links are dropped


def test_stepper_marks_progress():
    out = ui.stepper(2)
    assert out.count('class="sl-step done"') == 2 and 'class="sl-step now"' in out
