"""The decision about an agent must agree with the value model it is built from."""
from datetime import date
from types import SimpleNamespace

import pytest

from conftest import make_events
from roi import assumptions, classify, decide, decision, sample, value
from roi.config import ASSUMPTIONS_PATH, RECORDED_CATEGORIES

TODAY = date(2026, 9, 30)


@pytest.fixture(scope="module")
def data():
    return classify.apply(sample.sample_events(TODAY), classify.load_cache(RECORDED_CATEGORIES)), assumptions.load(ASSUMPTIONS_PATH)


def usual(d, **changes):
    return SimpleNamespace(**{**{i.key: i.mid for i in d.inputs}, **changes})


def test_a_year_is_worth_what_the_value_model_says_for_recent_weeks(data):
    events, a = data
    for agent in events["agent"].unique():
        mine = events[events["agent"] == agent]
        recent = mine[mine["asked_at"] > mine["asked_at"].max() - decision.timedelta(days=decision.RECENT_DAYS)]
        scored = value.score(recent, a)
        year = (scored["value"].sum() - scored["model_cost"].sum()) * 365 / decision.RECENT_DAYS - 12 * a.costs_for(agent).monthly_run_cost
        d = decision.build(events, a, agent)
        stop = next(c for c in d.choices if c.key == "stop")
        assert -stop.value(usual(d, harm=0.0)) == pytest.approx(year, abs=0.08 * abs(year) + 800)


def test_the_agent_that_loses_money_is_switched_off_and_the_best_one_is_not(data):
    events, a = data
    best = {n: decide.solve(decision.build(events, a, n)).best.choice.key for n in events["agent"].unique()}
    assert best["NotesAgent"] == "stop" and best["SequelAgent"] != "stop"


def test_one_unanswered_question_is_enough_to_draw_the_page():
    events = make_events({"agent": "New", "status": "refused"})
    d = decision.build(events, assumptions.load(ASSUMPTIONS_PATH), "New")
    assert decide.solve(d).verdict and d.inputs[0].strength == 1
