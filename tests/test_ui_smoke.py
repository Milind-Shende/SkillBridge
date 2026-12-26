"""Drives the real Streamlit script (with the real in-process backend) for each role."""
import os
from streamlit.testing.v1 import AppTest
from backend import main, seed

APP = os.path.join(os.path.dirname(os.path.dirname(__file__)), "streamlit_app.py")

def signed_in(who_substring):
    main.db.replace(seed.build_seed())
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception, at.exception
    sel = at.selectbox(key="who")
    sel.select(next(o for o in sel.options if who_substring in o)).run()
    next(b for b in at.button if b.label == "Sign in").click().run()
    assert not at.exception, at.exception
    return at

def test_home_shows_samples_and_badge_text():
    main.db.replace(seed.build_seed())
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    assert "Verified in demo" in text and "Fitter Apprentice - Assembly" in text

def test_candidate_sees_eligibility_and_applications():
    at = signed_in("C-001")
    text = " ".join(m.value for m in at.markdown)
    assert "You are eligible" in text
    assert [t.label for t in at.tabs][:3] == ["🔎 Find openings", "📋 My Applications", "👤 My profile"]
    assert not at.exception

def test_wrong_trade_candidate_sees_reason():
    at = signed_in("C-002")   # electrician looking at fitter jobs (trade filter defaults to electrician, so widen)
    at.selectbox[0].select("Fitter").run()          # first selectbox = Trade filter
    text = " ".join(m.value for m in at.markdown)
    assert "Not eligible yet" in text and "your trade is Electrician" in text
    assert not at.exception

def test_employer_dashboard():
    at = signed_in("E-001")
    text = " ".join(m.value for m in at.markdown)
    assert "Returned for changes" in text and "Stipend is below the demo minimum" in text
    assert not at.exception

def test_moderator_queue_flags_duplicate():
    at = signed_in("Moderator")
    text = " ".join(m.value for m in at.markdown)
    assert "Likely duplicate of L-001" in text
    assert not at.exception
