"""What each figure and section on the screen is, why it matters and how it helps."""
from roi.explain import md

PROBLEM = "Teams launch AI agents and cannot say whether they are worth what they cost."

NOTES = {
    "Key assumptions": ("The values you believe, used in every figure.",
        "The result is an estimate, so it is only as good as these.",
        "Change one and see whether the answer still holds."),
    "Cost of an hour": ("What an hour of staff time costs the company.",
        "It turns saved time into money.",
        "Ask Finance for the figure they accept."),
    "Saved time really reused": ("Share of saved time that goes into other useful work.",
        "Time saved and then wasted is worth nothing.",
        "Keep it low unless you can show the reuse."),
    "Minutes to check an answer": ("Time a person spends checking each answer.",
        "It is a hidden cost of every AI agent.",
        "Raise it to see when checking eats the benefit."),
    "Cost of each agent": ("What each agent cost to build and costs each month.",
        "Without the full cost, any agent looks good.",
        "Enter your own figures here."),
    "Estimated net value": ("Value of the time saved, minus all costs.",
        "It answers whether the agents pay for themselves.",
        "Look at the low case before you promise it to anyone."),
    "Return on investment": ("Net value as a share of what was spent.",
        "It lets you compare agents of different sizes.",
        "Below zero means it costs more than it brings."),
    "Payback": ("When the total value covers the total cost.",
        "A long wait means the money may be better used elsewhere.",
        "Use it to plan the next budget review."),
    "Net hours saved": ("Hours saved after checking time and unused time are taken off.",
        "Raw hours saved are always too high.",
        "Compare it with the size of the team."),
    "Cost per successful answer": ("All cost divided by the answers that worked.",
        "A cheap agent that often fails is not cheap.",
        "Compare it with the cost of a person doing the task."),
    "Answer rate": ("Share of questions that got an answer.",
        "People stop using an agent that often says no.",
        "If it is low, add the missing data or definitions."),
    "Running total: value minus all cost": ("Value so far minus cost so far, month by month.",
        "It shows when the agents started to pay back.",
        "The month the bars rise above zero is the payback month."),
    "By agent": ("The same result for each agent.",
        "A good total can hide one agent that loses money.",
        "Decide agent by agent: grow, fix or stop."),
    "Value by kind of task": ("Which kinds of question bring the value.",
        "Most of the value usually comes from a few tasks.",
        "Train people on the tasks at the top."),
    "What moves the answer": ("How the result changes when each assumption moves by 25%.",
        "One or two assumptions decide everything.",
        "Check the longest bar first."),
    "Executive brief": ("A short summary of the figures on this page, in plain words.",
        "Leaders need the point first, not a chart to decode.",
        "Copy it into a message. Any figure that is not in the facts is rejected."),
}


def tip(name: str) -> str:
    """For the `help` of a Streamlit element."""
    return md(NOTES[name])
