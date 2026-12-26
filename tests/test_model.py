import json
from datetime import date

import httpx
import pytest

from conftest import FakeModel
from roi import assumptions, brief, classify, formats, sample, value
from roi.config import RECORDED_CATEGORIES
from roi.llm import ModelError, OpenAIModel, ReplayModel
from roi.privacy import redact


def items(*categories):
    return {"items": [{"id": i, "category": c} for i, c in enumerate(categories)]}


def test_identical_questions_are_sent_once_and_remembered():
    model, cache = FakeModel(items("lookup", "policy")), {}
    assert classify.classify(["How many?", "how many?  ", "What is the rule?"], model, cache) == 2
    assert cache[classify.key_of("HOW MANY?")] == "lookup"
    assert classify.classify(["How many?"], model, cache) == 0 and len(model.seen) == 1


def test_questions_are_cleaned_before_they_are_sent():
    model = FakeModel(items("processing"))
    classify.classify(["Refund jane@example.com on 4111 1111 1111 1111"], model, {})
    sent = model.seen[0][2]
    assert "jane@" not in sent and "4111" not in sent and "[email]" in sent


def test_large_sets_go_in_batches():
    n = classify.BATCH + 3
    model, cache, seen = FakeModel(items(*["lookup"] * classify.BATCH), items(*["policy"] * 3)), {}, []
    classify.classify([f"question {i}" for i in range(n)], model, cache, on_batch=lambda d, t: seen.append((d, t)))
    assert len(cache) == n and seen == [(classify.BATCH, n), (n, n)]


@pytest.mark.parametrize("bad", [{"items": []}, {"items": [{"id": 0, "category": "invented"}]}, {"nothing": 1}, {"items": [{"id": "x"}]}])
def test_an_incomplete_reply_is_retried_then_refused(bad):
    good = FakeModel(bad, items("lookup"))
    assert classify.classify(["q"], good, {}) == 1 and len(good.seen) == 2
    cache = {}
    with pytest.raises(ModelError):
        classify.classify(["q"], FakeModel(bad, bad), cache)
    assert cache == {}


def test_the_cache_ignores_damage_and_unknown_categories(tmp_path):
    (tmp_path / "bad.json").write_text("{oops")
    (tmp_path / "list.json").write_text("[1]")
    (tmp_path / "nested.json").write_text('{"a": {"b": 1}}')
    classify.save_cache(tmp_path / "ok.json", {"a": "lookup", "b": "made-up"})
    files = [tmp_path / name for name in ("bad.json", "list.json", "nested.json", "ok.json", "none.json")]
    assert classify.load_cache(*files) == {"a": "lookup"}
    assert (tmp_path / "ok.json").stat().st_mode & 0o777 == 0o600


def test_bundled_sample_questions_are_all_classified():
    cache = classify.load_cache(RECORDED_CATEGORIES)
    assert all(classify.key_of(q) in cache for q in sample.sample_questions())


def test_dates_survive_cleaning():
    assert redact("sales from 2026-07-01 to 2026-09-30 above 250000") == "sales from 2026-07-01 to 2026-09-30 above 250000"


FACTS = "Net value: a gain of $28,403\nReturn on investment: 58%\nPayback: paid back in October 2026\nCost: $35.40"


@pytest.mark.parametrize("text, bad", [
    ("Gain of $28,403 and a 58% return, paid back in October 2026; cost $35.40.", []),
    ("A gain of 28403.", []),
    ("A gain of about $28k.", ["28"]),
    ("Return of 60% within 30 days.", ["30", "60"]),
    ("Value could double.", ["double"]),
    ("Fix two agents next quarter.", ["two"]),
    ("Roughly $28.4 thousand.", ["28.4", "thousand"]),
])
def test_figures_not_in_the_facts_are_found(text, bad):
    assert brief.unsupported(text, FACTS) == bad


def draft(headline, *steps):
    return {"headline": headline, "working": [], "not_working": [], "next_steps": list(steps)}


FALLBACK = draft("built in")


def test_a_supported_brief_is_accepted():
    made = brief.write(FakeModel(draft("A gain of $28,403")), FACTS, FALLBACK)
    assert made["source"] == "model" and made["drafts"] == 1


def test_a_made_up_figure_gets_one_rewrite_with_the_reason():
    model = FakeModel(draft("A gain of $99,999"), draft("A gain of $28,403"))
    made = brief.write(model, FACTS, FALLBACK)
    assert made["source"] == "model" and made["drafts"] == 2 and made["rejected"] == ["99,999"]
    assert "99,999" in model.seen[1][2]


def test_two_bad_drafts_fall_back_to_the_built_in_summary():
    bad = draft("ok", "Save $5 more")
    made = brief.write(FakeModel(bad, bad), FACTS, FALLBACK)
    assert made["source"] == "template" and made["brief"] == FALLBACK and made["rejected"] == ["5"]


@pytest.mark.parametrize("reply", [{}, {"headline": 3}, {"headline": "h", "working": "x", "not_working": [], "next_steps": []}])
def test_a_badly_shaped_brief_is_an_error(reply):
    with pytest.raises(ModelError):
        brief.write(FakeModel(reply), FACTS, FALLBACK)


def test_the_built_in_summary_only_uses_computed_figures(shipped):
    events = classify.apply(sample.sample_events(date(2026, 11, 27)), classify.load_cache(RECORDED_CATEGORIES))
    results = {s: value.compute(events, shipped, s) for s in assumptions.SCENARIOS}
    for scenario in assumptions.SCENARIOS:
        text = brief.facts(results, scenario, shipped, value.sensitivity(events, shipped, scenario))
        assert brief.unsupported(brief.text_of(brief.template(results, scenario)), text) == []


def test_downloaded_brief_cannot_carry_links_or_markup():
    text = brief.markdown(draft("![x](https://evil.example) <img>", "line\n# heading"))
    assert "](https" not in text and "<img>" not in text.replace("\\<img\\>", "") and "\n# heading" not in text


@pytest.mark.parametrize("amount, shown", [(0, "$0.00"), (5.5, "$5.50"), (12482.4, "$12,482"), (-6860, "-$6,860"), (None, "–")])
def test_money(amount, shown):
    assert formats.money(amount) == shown


def test_payback_words():
    assert formats.payback(None, float("nan")) == "does not pay back at the recent rate"
    assert formats.payback(None, 0.2) == "not yet paid back, about 1 more month at the recent rate"
    assert formats.payback("2026-10-01", 0) == "paid back in October 2026"


def reply(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def client(*responses):
    queue = list(responses)
    return httpx.Client(transport=httpx.MockTransport(lambda r: queue.pop(0)))


def test_the_openai_client_asks_for_the_schema_records_and_replays(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr("roi.llm.time.sleep", lambda s: None)
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        return httpx.Response(429) if len(seen) == 1 else reply('{"a": 1}')

    path = tmp_path / "r.json"
    model = OpenAIModel("m", record_to=path, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert model.ask_json("t", "sys", "user", {"type": "object"}) == {"a": 1}
    assert seen[1]["response_format"]["json_schema"]["strict"] is True and "test-key" not in path.read_text()
    assert ReplayModel(path).ask_json("t", "other words", "user", {}) == {"a": 1}
    with pytest.raises(ModelError):
        ReplayModel(path).ask_json("t", "sys", "different", {})


@pytest.mark.parametrize("response", [reply("not json"), reply("[1]"), httpx.Response(200, content=b"<html>"),
                                      httpx.Response(200, json={"choices": []})])
def test_unreadable_replies_are_plain_errors(response, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    with pytest.raises(ModelError):
        OpenAIModel("m", client=client(response)).ask_json("t", "s", "u", {})


def test_errors_never_repeat_the_provider_message(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    refused = httpx.Response(401, json={"error": {"message": "Incorrect API key provided: test-k**y"}})
    with pytest.raises(ModelError) as caught:
        OpenAIModel("m", client=client(refused)).ask_json("t", "s", "u", {})
    assert "401" in str(caught.value) and "test-k" not in str(caught.value)


@pytest.mark.parametrize("address", ["http://example.com/v1", "example.com"])
def test_the_key_is_only_sent_over_https(address, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", address)
    with pytest.raises(ModelError):
        OpenAIModel("m")
