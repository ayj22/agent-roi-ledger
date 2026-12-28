# 📊 AI Agent ROI Ledger

**Do your AI agents pay for themselves? Upload their usage, state your assumptions, and see hours saved, net value, return,
payback and the assumption the answer depends on most. The OpenAI API sorts questions into kinds of task and writes an
executive brief that may only use the computed figures.**

**Business problem:** Teams launch AI agents and cannot say whether they are worth what they cost.

**Method:** **ROI modelling** with low, base and high scenarios, payback, and a sensitivity check on every assumption.

![Walkthrough: the decision, the results, a cautious scenario, agents compared and drivers](docs/demo.gif)

*Recorded from the running app. All data shown is generated for four fictional agents.*

> Every result is an **estimate from stated assumptions**, not measured savings. The bundled prices, wages and costs are
> examples. Change them before drawing any conclusion.

## What you see

**The answer first**: net value with its low and high range, return, payback, and the running total month by month.

![Headline figures and running total](docs/overview.png)

**A cautious scenario** can turn the same usage into a loss, so the range is shown next to every headline.

![The low scenario](docs/low.png)

**Which agent earns its keep**, what kind of task the value comes from, and which assumption moves the answer most.

![Agents compared](docs/agents.png)

**A brief for leaders**, written with the OpenAI API and checked figure by figure.

![The executive brief](docs/brief.png)

## Help on the screen

- **Every "i"** says what a figure or section is, why it matters and how it helps.
- **Ask Scout AI** answers questions about the page, such as "How sure are you?". Without an OpenAI key it uses fixed rules and
  sends nothing. With a key, your question and the page's figures go to the OpenAI API, and an answer with any other figure is rejected.

## The decision page

One page answers whether to keep, improve, grow or stop an agent. It shows:

- the suggestion, its likely range, the strongest reason not to follow it, and what would change the answer
- every choice against changing nothing, tried on the same 2,000 possible futures, including any choice a rule blocks and what that rule costs
- each input with its source and strength. Move a slider, or enter a test result, and the page recalculates
- which test is worth its cost before you commit
- your decision, kept with its forecast, so you can enter the real result later and see how good the forecasts are

Usage, ratings and model costs come from the data; minutes and reuse come from your assumptions file. Costs and other inputs marked **Weak** are starting assumptions in `decision.py`. Replace them with yours before using a result.

![The decision page](docs/decide.png)

## Latest evaluation (`gpt-6-luna`)

| Measure | Result |
|---|---|
| Questions put in the right kind of task | 54 of 56 (96.4%) |
| Briefs with every figure supported | 3 of 3 |

Read these with care: the 56 test questions are short, clear-cut and written by the author of the category
definitions, so real questions will be harder. Live runs while building scored between 54 and 55 of 56. Details and misses:
[SCORECARD.md](evals/results/SCORECARD.md).

## How it works

```mermaid
flowchart LR
    U[Usage CSV] --> C{Known question?}
    C -->|no| O1[OpenAI: kind of task<br/>structured output]
    C -->|yes| V[Value model<br/>plain Python]
    O1 --> V
    A[Your assumptions] --> V
    V --> D[Dashboard]
    V --> F[Facts as text]
    F --> O2[OpenAI: draft brief]
    O2 --> K{Every number in the facts?}
    K -->|yes| B[Brief]
    K -->|no, twice| T[Built-in summary]
```

- **The model never does the arithmetic.** All figures come from [`value.py`](roi/value.py); definitions are in
  [docs/MODEL.md](docs/MODEL.md) and the scope in [docs/SPEC.md](docs/SPEC.md).
- **Honest by construction**: time spent checking answers is charged in full, unhelpful answers have negative value,
  follow-ups count only part of a task, and unclassified questions count for nothing.
- **The brief check** rejects any digit or number word that is not in the facts, allows one rewrite, then falls back to a
  built-in summary. It cannot tell whether a correct figure is attached to the wrong agent, so the facts are shown beside it.
- **Cost control**: each distinct question is classified once and remembered.

## Use your own data

Upload one or more CSV files with these columns. The adoption download from
[SequelAgent](https://github.com/ayj22/sequelagent) works as it is.

| Column | Required | Meaning |
|---|---|---|
| `agent`, `event_id` | yes | Which agent, and a unique id for the question |
| `asked_at` | yes | ISO date or date and time |
| `question` | yes | The text, used only to find the kind of task |
| `status` | yes | `answered`, `refused`, `blocked` or `failed` |
| `follow_up` | no | `1` for a follow-up |
| `input_tokens`, `output_tokens` | no | For model cost |
| `helpful` | no | `1`, `0` or empty |

Set minutes by hand, hourly cost, reuse, build and running costs and model prices in [`assumptions.yaml`](assumptions.yaml),
or upload your own copy in the app. Only upload data you are allowed to send to your model provider ([SECURITY.md](SECURITY.md)).

## Run it

Needs Python 3.12 or 3.13. An OpenAI API key is needed only to classify new questions and to write briefs.

```bash
make setup
cp .env.example .env    # add OPENAI_API_KEY
make app                # http://localhost:8501
```

```bash
make test       # unit and screen tests, no key needed
make replay     # re-score the recorded model replies, no key needed
make eval       # live evaluation
make security   # dependency audit and code scan
make demo       # re-record the walkthrough
```

## Limitations and next steps

- Time saved is assumed per kind of task. The natural next step is timing a sample of tasks by hand.
- Only time is valued: not better decisions or fewer errors, and not costs such as risk review.
- It measures the past period and does not forecast adoption.
- No login: keep it on your own computer.
