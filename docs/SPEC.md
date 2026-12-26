# AI agent ROI tracker

## Problem
Leaders ask whether AI agents pay for themselves. Usage counts alone do not answer that.

## Users
| Who | Needs |
|---|---|
| Analytics or AI leader | Value, cost, payback and where to invest next, with the assumptions in plain sight |
| Agent owner | Which kinds of questions save time and which fail |

## Inputs
1. Usage events as CSV: the SequelAgent adoption export, plus generated sample events for other fictional agents.
2. An assumptions file the user edits: minutes a task takes by hand, hourly cost, how much of the saved time is really reused,
   build cost, monthly running cost and model prices.

## What is in scope
1. **Task classification** with the OpenAI API: each question is put into one use-case category from a fixed list, as structured
   output, scored on a labelled test set.
2. **Value model** in plain, tested Python: successful tasks, hours saved, gross value, cost, net value, return on investment,
   payback month and cost per successful answer, with low, base and high scenarios.
3. **Executive brief** written with the OpenAI API from the computed figures only. A check rejects the brief if it contains a
   number that is not in those figures.
4. **Dashboard** with the figures, sensitivity controls and a download.

## Out of scope
Connections to real company systems, measuring time saved by observation, and accounting-grade financials.

## Honesty rules
- Savings are estimates from stated assumptions, labelled as such everywhere.
- Example prices and wages are placeholders the user must replace.
- All bundled data is generated.

## Done when
- Every figure is reproducible from the inputs and covered by a unit test.
- Classification accuracy is reported from a live run.
- A brief with an unsupported number is rejected.
- Unit tests, the dependency audit and the code scan pass.
