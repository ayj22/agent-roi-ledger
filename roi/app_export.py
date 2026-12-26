"""The results download."""
import pandas as pd

from roi import formats as f
from roi import value


def results_export(r: value.Result) -> pd.DataFrame:
    """The figures per agent as numbers, for a spreadsheet; only text cells need protecting."""
    columns = ["agent", "questions", "answer_rate_pct", "hours", "value", "model_cost", "run_cost", "build_cost", "cost", "net",
               "roi_pct", "cost_per_success", "paid_back", "months_left"]
    frame = r.agents[columns].copy()
    frame["paid_back"] = [None if f.missing(v) else pd.Timestamp(v).strftime("%Y-%m") for v in frame["paid_back"]]
    numbers = frame.select_dtypes("number").columns
    frame[numbers] = frame[numbers].round(2)
    return frame.assign(scenario=r.scenario).map(f.spreadsheet_safe)
