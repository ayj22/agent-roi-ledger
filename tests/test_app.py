from pathlib import Path

from streamlit.testing.v1 import AppTest

from roi import llm

APP = str(Path(__file__).resolve().parent.parent / "roi" / "app.py")


def start() -> AppTest:
    screen = AppTest.from_file(APP, default_timeout=90).run()
    assert not screen.exception, [e.value for e in screen.exception]
    return screen


def test_the_sample_dashboard_renders_and_is_labelled():
    screen = start()
    assert "Sample data" in screen.info[0].value and not screen.warning and len(screen.dataframe) >= 1


def test_every_scenario_and_slider_extreme_renders():
    screen = start()
    for scenario in ("low", "high"):
        screen.radio(key="scenario").set_value(scenario).run()
        assert not screen.exception
    screen.slider[0].set_value(0).run()
    screen.number_input[0].set_value(0.0).run()
    assert not screen.exception, [e.value for e in screen.exception]


def test_without_a_key_the_brief_button_shows_the_built_in_summary(monkeypatch):
    monkeypatch.setattr("roi.config.load_env", lambda: None)
    screen = start()
    screen.button(key="write-brief").click().run()
    assert not screen.exception and "OPENAI_API_KEY" in screen.error[0].value
    assert any("built-in summary" in c.value for c in screen.caption)


def test_text_from_the_model_is_shown_as_text(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    evil = {"headline": "<img src=x onerror=alert(1)>", "working": ["![t](https://evil.example)"], "not_working": [], "next_steps": []}
    monkeypatch.setattr(llm.OpenAIModel, "ask_json", lambda self, *a: evil)
    screen = start()
    screen.button(key="write-brief").click().run()
    assert not screen.exception
    assert not any("evil.example" in m.value for m in screen.markdown)


def test_uploading_nothing_asks_for_a_file():
    screen = start()
    screen.radio(key="source").set_value("Upload CSV").run()
    assert not screen.exception and "Upload a usage file" in screen.info[0].value


def test_new_questions_are_classified_once_and_remembered(monkeypatch, private_cache):
    from roi import sample

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    asked = []

    def reply(self, name, system, user, schema):
        asked.append(user)
        return {"items": [{"id": 0, "category": "lookup"}]}

    monkeypatch.setattr(llm.OpenAIModel, "ask_json", reply)
    real = sample.sample_events

    def with_one_new(today, seed=3):
        frame = real(today, seed)
        frame.loc[0, "question"] = "Something brand new to classify"
        return frame

    monkeypatch.setattr(sample, "sample_events", with_one_new)
    import streamlit as st
    st.cache_data.clear()
    try:
        screen = start()
        assert "1 questions are not classified" in screen.warning[0].value
        screen.button(key="classify").click().run()
        assert not screen.exception and len(asked) == 1 and private_cache.exists()
        screen.run()
        assert not screen.warning and len(asked) == 1
    finally:
        st.cache_data.clear()


def test_the_results_download_keeps_numbers_and_defuses_formulas():
    from conftest import make_events
    from roi import assumptions, value
    from roi.app_export import results_export
    from roi.config import ASSUMPTIONS_PATH

    r = value.compute(make_events({"agent": "=cmd|' /C calc'!A0"}), assumptions.load(ASSUMPTIONS_PATH))
    row = results_export(r).iloc[0]
    assert row["agent"].startswith("'=") and row["net"] < 0
