"""Streamlit front end: streamlit run roi/app.py"""
import hashlib
import html
import io
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import altair as alt
import pandas as pd
import streamlit as st

from roi import assumptions, board, brief, chat, classify, decision, events, explain, sample, value
from roi import formats as f
from roi.app_export import results_export
from roi.config import ASSUMPTIONS_PATH, RECORDED_CATEGORIES, ROOT, load_env, local_categories, model_name
from roi.llm import ModelError, OpenAIModel
from roi.notes import NOTES, PROBLEM, tip

GAIN, LOSS = "#d93a10", "#2b4c7e"
MAX_PER_CLICK = 2000          # new questions sent for classification in one click
MAX_BRIEFS = 10               # briefs written in one visit, so a stuck finger cannot run up the bill

STYLE = """
<style>
.block-container {max-width: 1100px; padding-top: 2.2rem; padding-bottom: 3rem;}
header[data-testid="stHeader"] {background: transparent;}
.title {font-size: 1.7rem; font-weight: 750; color: #140e0c;} .sub {color: #5b5552; margin-bottom: 14px;}
.kpis {display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 12px; margin-bottom: 12px;}
.kpi {background: #fff; border: 1px solid #e4dfdc; border-radius: 14px; padding: 14px 16px;}
.kpi .l {color: #5b5552; font-size: .8rem;} .kpi .n {font-size: 1.55rem; font-weight: 750; color: #140e0c; line-height: 1.3;}
.kpi .d {font-size: .78rem; color: #5b5552;}
.brief {background: #fff; border: 1px solid #e4dfdc; border-left: 6px solid #d93a10; border-radius: 16px; padding: 18px 24px;}
.brief h3 {margin: 0 0 8px 0; font-size: 1.2rem;} .brief h4 {margin: 12px 0 4px 0; font-size: .95rem; color: #a82c08;}
.brief li {margin-bottom: 4px;}
.hero {background: #ff4a1c; border-radius: 16px; padding: 26px 32px; margin-bottom: 14px;}
.hero .title, .hero .sub {color: #160a06; margin: 0;}
.title {font-family: "Sofia Sans Condensed", sans-serif; font-weight: 800; font-size: 2.6rem; line-height: 1.1;}
.kpi {border: 2px solid #140e0c;} .kpi .n {font-family: "Sofia Sans Condensed", sans-serif; font-weight: 800; color: #c93308; font-size: 2rem;}
</style>
"""


@st.cache_data
def sample_data(day: date) -> pd.DataFrame:
    return sample.sample_events(day)


@st.cache_data(max_entries=20, show_spinner="Calculating…")
def analyse(frame: pd.DataFrame, _a: assumptions.Assumptions, assumption_key: str, scenario: str):
    """The three scenarios and the sensitivity table. `assumption_key` identifies `_a` for the cache."""
    results = {s: value.compute(frame, _a, s) for s in assumptions.SCENARIOS}
    return results, value.sensitivity(frame, _a, scenario)


def read_inputs() -> tuple[pd.DataFrame, assumptions.Assumptions, str, bool]:
    side = st.sidebar
    side.markdown("## 📊 AI Agent ROI Ledger")
    source = side.radio("Usage data", ["Sample data", "Upload CSV"], key="source")
    uploads = []
    if source == "Upload CSV":
        uploads = side.file_uploader("One or more usage files", type=["csv"], accept_multiple_files=True, key="usage",
                                     help="Needs the columns agent, event_id, asked_at, question and status. "
                                          "The SequelAgent adoption download works as it is.")
    own = side.file_uploader("Your assumptions (optional)", type=["yaml", "yml"], key="assumptions")
    side.download_button("Download assumptions template", ASSUMPTIONS_PATH.read_bytes(), "assumptions.yaml", "text/yaml")
    try:
        text = own.getvalue().decode("utf-8") if own else ASSUMPTIONS_PATH.read_text()
        a = assumptions.load(text)
        if source == "Sample data":
            frame, is_sample = sample_data(date.today()), True
        elif uploads:
            loaded = pd.concat([events.load(io.BytesIO(u.getvalue())) for u in uploads], ignore_index=True)
            frame = loaded.drop_duplicates(["agent", "event_id"], keep="last").sort_values("asked_at").reset_index(drop=True)
            is_sample = False
        else:
            st.info("Upload a usage file in the sidebar, or choose the sample data.")
            st.stop()
    except (events.InputError, assumptions.AssumptionError, UnicodeDecodeError) as exc:
        st.error(str(exc) if not isinstance(exc, UnicodeDecodeError) else "The assumptions file is not plain text.")
        st.stop()

    version = hashlib.sha256(text.encode()).hexdigest()[:8]          # a new file resets the controls to its values
    scenario = side.radio("Scenario", list(assumptions.SCENARIOS), index=1, horizontal=True, key="scenario",
                          format_func=str.capitalize)
    side.markdown("#### Key assumptions", help=tip("Key assumptions"))
    hourly = side.number_input("Cost of an hour ($)", 0.0, 100000.0, a.hourly_cost, 5.0, key=f"hourly-{version}", help=tip("Cost of an hour"))
    realization = side.slider("Saved time really reused (%)", 0, 100, round(a.realization * 100), 5, key=f"real-{version}",
                              help=tip("Saved time really reused"))
    review = side.slider("Minutes to check an answer", 0.0, 15.0, min(15.0, a.review_minutes), 0.5, key=f"review-{version}",
                         help=tip("Minutes to check an answer"))
    agents = sorted(frame["agent"].unique())
    side.markdown("#### Cost of each agent (\\$)", help=tip("Cost of each agent"))
    table = pd.DataFrame({"Agent": agents, "Build": [a.costs_for(n).build_cost for n in agents],
                          "Per month": [a.costs_for(n).monthly_run_cost for n in agents]})
    edited = side.data_editor(table, hide_index=True, disabled=["Agent"], key=f"costs-{version}-{'|'.join(agents)}",
                              column_config={c: st.column_config.NumberColumn(min_value=0, max_value=1e12) for c in ("Build", "Per month")})
    costs = {row["Agent"]: assumptions.Costs(
        float(row["Build"]) if pd.notna(row["Build"]) else a.costs_for(row["Agent"]).build_cost,
        float(row["Per month"]) if pd.notna(row["Per month"]) else a.costs_for(row["Agent"]).monthly_run_cost)
        for row in edited.to_dict("records")}
    a = a.changed(hourly_cost=float(hourly), realization=realization / 100, review_minutes=float(review), agents={**a.agents, **costs})
    return frame, a, scenario, is_sample


def classification(frame: pd.DataFrame) -> pd.DataFrame:
    """Add each question's kind of task, offering to classify the new ones with the model."""
    cache = classify.load_cache(RECORDED_CATEGORIES, local_categories())
    tagged = classify.apply(frame, cache)
    unknown = tagged.loc[(tagged["category"] == classify.UNCLASSIFIED) & (tagged["question"] != ""), "question"]
    waiting = list(dict.fromkeys(unknown))
    if waiting:
        batch = waiting[:MAX_PER_CLICK]
        st.warning(f"{len(unknown):,} questions are not classified yet, so no value is counted for them.")
        st.caption("Classifying sends the question text to the OpenAI API. Email addresses and card, phone and long numbers are "
                   "removed first; names cannot be recognised.")
        if st.button(f"Classify {len(batch):,} different questions with OpenAI", type="primary", key="classify"):
            bar = st.progress(0.0, "Classifying…")
            added: dict[str, str] = classify.load_cache(local_categories())
            try:
                classify.classify(batch, OpenAIModel(model_name()), added,
                                  on_batch=lambda done, total: bar.progress(done / total, f"Classified {done:,} of {total:,}"))
            except ModelError as exc:
                st.error(str(exc))
            if added:                                                   # keep what was paid for, even after an error
                try:
                    classify.save_cache(local_categories(), added)
                except OSError:
                    st.error("The categories could not be saved, so these questions will be sent again next time.")
            tagged = classify.apply(frame, {**classify.load_cache(RECORDED_CATEGORIES), **added})
    return tagged


def tiles(items: list[tuple[str, str, str]]) -> None:
    st.html('<div class="kpis">' + "".join(
        f'<div class="kpi"><div class="l">{html.escape(label)}{explain.html(label, NOTES[label])}</div><div class="n">{html.escape(number)}</div>'
        f'<div class="d">{html.escape(note)}</div></div>' for label, number, note in items) + "</div>")


def headline(results, scenario: str) -> dict[str, str]:
    """Draws the tiles and returns {label: figure} for the chat."""
    t, low, high = results[scenario].totals, results["low"].totals, results["high"].totals
    paid = f.month(t["paid_back"]) if not f.missing(t["paid_back"]) else (
        "Not at this rate" if f.missing(t["months_left"]) else f"{max(1, round(t['months_left'])):,} months to go")
    items = [("Estimated net value", f.money(t["net"]), f"low {f.money(low['net'])} · high {f.money(high['net'])}"),
             ("Return on investment", f.percent(t["roi_pct"]), f"value {f.money(t['value'])} · cost {f.money(t['cost'])}"),
             ("Payback", paid, "running total stays at or above zero" if not f.missing(t["paid_back"])
              else f.payback(t["paid_back"], t["months_left"])),
             ("Net hours saved", f.count(t["hours"]), "after checking time and reuse"),
             ("Cost per successful answer", f.money(t["cost_per_success"]), f"{f.count(t['questions'])} questions asked"),
             ("Answer rate", f.percent(t["answer_rate_pct"]), "answered ÷ asked")]
    tiles(items)
    return {label: f"{number} ({note})" for label, number, note in items}


def signed_bars(frame: pd.DataFrame, label: str, horizontal: bool) -> alt.LayerChart:
    """Bars above and below zero. Colour shows gain or loss, and the printed figure says the same."""
    data = frame.assign(Result=["Gain" if v >= 0 else "Loss" for v in frame["net"]], shown=[f.money(v) for v in frame["net"]])
    colour = alt.Color("Result:N", scale=alt.Scale(domain=["Gain", "Loss"], range=[GAIN, LOSS]), legend=alt.Legend(orient="top", title=None))
    name = alt.X(f"{label}:N", sort=None, title=None, axis=alt.Axis(labelAngle=0))
    amount = alt.Y("net:Q", title="Net value", axis=alt.Axis(format="$~s", gridColor="#f0ebe8"))
    if horizontal:
        name = alt.Y(f"{label}:N", sort="-x", title=None, axis=alt.Axis(labelLimit=160, labelOverlap=False))
        amount = alt.X("net:Q", title="Net value", axis=alt.Axis(format="$~s", gridColor="#f0ebe8"))
    base = alt.Chart(data).encode(tooltip=[alt.Tooltip(f"{label}:N"), alt.Tooltip("shown:N", title="Net value")])
    bars = base.mark_bar(cornerRadius=3).encode(color=colour, **({"y": name, "x": amount} if horizontal else {"x": name, "y": amount}))
    zero = alt.Chart(pd.DataFrame({"zero": [0]})).mark_rule(color="#140e0c")
    zero = zero.encode(x="zero:Q") if horizontal else zero.encode(y="zero:Q")
    return alt.layer(bars, zero).properties(height=max(200, 52 * len(data)) if horizontal else 280)


def tornado(swing: pd.DataFrame, net: float) -> alt.LayerChart:
    data = swing.assign(lowered_shown=swing["lowered"].map(f.money), raised_shown=swing["raised"].map(f.money))
    order = list(data["assumption"])
    bars = alt.Chart(data).mark_bar(color=GAIN, height=14, cornerRadius=3).encode(
        y=alt.Y("assumption:N", sort=order, title=None, axis=alt.Axis(labelLimit=190)),
        x=alt.X("lowered:Q", title="Net value, assumption changed by ±25%", axis=alt.Axis(format="$~s", gridColor="#f0ebe8")),
        x2="raised:Q", tooltip=[alt.Tooltip("assumption:N", title="Assumption"), alt.Tooltip("lowered_shown:N", title="Lowered"),
                                alt.Tooltip("raised_shown:N", title="Raised")])
    now = alt.Chart(pd.DataFrame({"net": [net]})).mark_rule(color="#140e0c", strokeDash=[4, 3]).encode(x="net:Q")
    return alt.layer(bars, now).properties(height=290)


def agent_table(r: value.Result) -> pd.DataFrame:
    return pd.DataFrame([{"Agent": row["agent"], "Questions": f.count(row["questions"]), "Answer rate": f.percent(row["answer_rate_pct"]),
                          "Hours saved": f.count(row["hours"]), "Value": f.money(row["value"]), "Cost": f.money(row["cost"]),
                          "Net": f.money(row["net"]), "Return": f.percent(row["roi_pct"]),
                          "Payback": f.payback(row["paid_back"], row["months_left"])} for row in r.agents.to_dict("records")])


def brief_section(results, scenario: str, a, swing) -> None:
    st.markdown("#### Executive brief", help=tip("Executive brief"))
    text = brief.facts(results, scenario, a, swing)
    key = hashlib.sha256(text.encode()).hexdigest()              # changed figures make an earlier brief out of date
    st.caption("Written with the OpenAI API from the figures on this page. A draft containing any other number is rejected.")
    if st.button("Write brief with OpenAI", key="write-brief"):
        used = st.session_state.get("briefs_written", 0)
        if used >= MAX_BRIEFS:
            st.warning("That is enough briefs for one visit. Reload the page to continue.")
        else:
            st.session_state.briefs_written = used + 1
            try:
                with st.spinner("Writing and checking the brief…"):
                    st.session_state.brief = (key, brief.write(OpenAIModel(model_name()), text, brief.template(results, scenario)))
            except ModelError as exc:
                st.error(str(exc))
                st.session_state.brief = (key, {"brief": brief.template(results, scenario), "source": "template", "rejected": []})
    saved = st.session_state.get("brief")
    if saved and saved[0] == key:
        made = saved[1]
        b = made["brief"]
        sections = "".join(f"<h4>{title}</h4><ul>{''.join(f'<li>{html.escape(item)}</li>' for item in b[k])}</ul>"
                           for k, title in brief.SECTIONS)
        st.html(f'<div class="brief"><h3>{html.escape(b["headline"])}</h3>{sections}</div>')
        if made["source"] == "model":
            st.caption(f"✓ Every figure appears in the facts below. {brief.DISCLAIMER} Check that each figure is used in the right place.")
        else:
            reason = f" Rejected figures: {', '.join(made['rejected'])}." if made["rejected"] else ""
            st.caption(f"This is the built-in summary, not a model draft.{reason} {brief.DISCLAIMER}")
        st.download_button("Download brief", brief.markdown(b), "agent-roi-brief.md", "text/markdown")
    with st.expander("The facts given to the model"):
        st.text(text)


def main() -> None:
    frame, a, scenario, is_sample = read_inputs()
    st.html('<div class="hero"><div class="title">Do your AI agents pay for themselves?</div>'
            '<div class="sub">Estimates from usage data and your stated assumptions, not measured savings.</div>'
            f'<div class="sub"><b>Business problem:</b> {html.escape(PROBLEM)}</div></div>' + explain.STYLE)
    scout = st.container()
    if is_sample:
        st.info("**Sample data**: generated usage for four fictional agents. Upload your own file to replace it.")
    if a.prices_are_examples:
        st.caption("Model prices and costs are examples. Set yours in the assumptions file.")
    tagged = classification(frame)
    results, swing = analyse(tagged, a, repr(a), scenario)
    r = results[scenario]
    figures = headline(results, scenario)

    decide_tab, results_tab = st.tabs(["Decide", "Results in detail"])
    with decide_tab:
        agent = st.selectbox("Decide about", sorted(tagged["agent"].unique()), key="decide-agent")
        solved = board.board(decision.build(tagged, a, agent))
    with results_tab:
        st.markdown("#### Running total: value minus all cost", help=tip("Running total: value minus all cost"))
        running = r.monthly.groupby("month", as_index=False)["net"].sum()
        running["net"] = running["net"].cumsum()
        running["Month"] = running["month"].dt.strftime("%b %Y")
        st.altair_chart(signed_bars(running, "Month", horizontal=False), width="stretch")

        st.markdown("#### By agent", help=tip("By agent"))
        st.altair_chart(signed_bars(r.agents[["agent", "net"]].rename(columns={"agent": "Agent"}), "Agent", horizontal=True), width="stretch")
        st.dataframe(agent_table(r), hide_index=True, width="stretch")
        st.download_button("Download results CSV", results_export(r).to_csv(index=False),
                           f"agent-roi-{scenario}.csv", "text/csv")

        left, right = st.columns(2)
        with left:
            st.markdown("#### Value by kind of task", help=tip("Value by kind of task"))
            kinds = r.categories.assign(Task=r.categories["category"].str.capitalize(), shown=r.categories["value"].map(f.money))
            st.altair_chart(alt.Chart(kinds).mark_bar(color=GAIN, cornerRadius=3).encode(
                y=alt.Y("Task:N", sort="-x", title=None), x=alt.X("value:Q", title="Value of time saved", axis=alt.Axis(format="$~s")),
                tooltip=["Task:N", alt.Tooltip("shown:N", title="Value"), alt.Tooltip("questions:Q", title="Questions")]
            ).properties(height=290), width="stretch")
        with right:
            st.markdown("#### What moves the answer", help=tip("What moves the answer"))
            st.altair_chart(tornado(swing, r.totals["net"]), width="stretch")

        brief_section(results, scenario, a, swing)
        with st.expander("How it is calculated"):
            st.markdown((ROOT / "docs" / "MODEL.md").read_text())
    with scout:
        facts = brief.facts(results, scenario, a, swing).splitlines()
        chat.render(solved, NOTES, figures, PROBLEM, facts, chat.connect(OpenAIModel, model_name()))


st.set_page_config(page_title="AI Agent ROI Ledger", page_icon="📊", layout="wide", initial_sidebar_state="auto")
load_env()
st.html(STYLE)
main()
