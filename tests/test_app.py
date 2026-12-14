"""Click through the Streamlit app in demo mode."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def test_app_demo_flow():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    next(b for b in at.button if b.label.startswith("Propose a research plan")).click().run()
    assert at.session_state.stage == "plan" and not at.exception
    next(b for b in at.button if b.label == "Approve plan and run the scan").click().run()
    assert at.session_state.stage == "review" and not at.exception
    for key, choice in (("v_I1", "Accept"), ("v_I2", "Accept"), ("v_I3", "Accept"), ("v_I4", "Reject")):
        at.radio(key=key).set_value(choice)
    at.run()
    next(b for b in at.button if b.label == "Write the memo with my decisions").click().run()
    assert at.session_state.stage == "memo" and not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Competitor memo: Tallyo" in text and "Set aside by the founder" in text
