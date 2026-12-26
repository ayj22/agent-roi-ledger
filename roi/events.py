"""Read usage events from CSV (the SequelAgent export, or any file with the same columns) and check them."""
from __future__ import annotations

import pandas as pd

REQUIRED = ["agent", "event_id", "asked_at", "question", "status"]
OPTIONAL = {"session": "", "follow_up": 0, "input_tokens": 0, "output_tokens": 0, "helpful": ""}
COLUMNS = REQUIRED + list(OPTIONAL)
STATUSES = ("answered", "refused", "blocked", "failed")
MAX_ROWS = 100_000
TRUE, FALSE = {"1", "1.0", "true", "yes"}, {"0", "0.0", "false", "no"}


class InputError(ValueError):
    """The file cannot be used; the message says why in words a person can act on."""


def load(source) -> pd.DataFrame:
    """A checked table with one row per question. `source` is a path or an open file."""
    try:
        raw = pd.read_csv(source, dtype=str, keep_default_na=False, nrows=MAX_ROWS + 1)
    except (ValueError, OSError, UnicodeError) as exc:           # pandas' parser errors are ValueErrors
        raise InputError("The file could not be read as a CSV.") from exc
    return clean(raw)


def clean(raw: pd.DataFrame) -> pd.DataFrame:
    raw = raw.rename(columns=lambda c: str(c).strip().lower())
    if raw.columns.duplicated().any():
        raise InputError(f"The file has the same column twice: {', '.join(sorted(set(raw.columns[raw.columns.duplicated()])))}.")
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise InputError(f"The file is missing the column(s): {', '.join(missing)}.")
    if len(raw) == 0:
        raise InputError("The file has no rows.")
    if len(raw) > MAX_ROWS:
        raise InputError(f"The file has more than {MAX_ROWS:,} rows. Split it into shorter periods.")
    frame = pd.DataFrame(index=raw.index)
    for column in COLUMNS:
        values = raw[column] if column in raw.columns else pd.Series(OPTIONAL[column], index=raw.index)
        frame[column] = values.fillna("").astype(str).str.strip()

    def reject(bad: pd.Series, why: str) -> None:
        if bad.any():
            first = int(bad.to_numpy().argmax())
            raise InputError(f"Row {first + 2}: {why}")                # the header is row 1

    reject(frame["agent"] == "", "the agent name is empty.")
    reject(frame["event_id"] == "", "the event_id is empty.")
    frame["agent"] = frame["agent"].str.slice(0, 60)
    frame["question"] = frame["question"].str.slice(0, 500)
    frame["status"] = frame["status"].str.lower()
    reject(~frame["status"].isin(STATUSES), f"status must be one of {', '.join(STATUSES)}.")
    asked = pd.to_datetime(frame["asked_at"], errors="coerce", utc=True, format="ISO8601")
    reject(asked.isna(), "asked_at must be a date such as 2026-11-27 or 2026-11-27T14:05:00+00:00.")
    frame["asked_at"] = asked
    flag = frame["follow_up"].str.lower()
    reject(~flag.isin(TRUE | FALSE | {""}), "follow_up must be 0 or 1.")
    frame["follow_up"] = flag.isin(TRUE)
    vote = frame["helpful"].str.lower()
    reject(~vote.isin(TRUE | FALSE | {""}), "helpful must be 1, 0 or empty.")
    frame["helpful"] = pd.array([1 if v in TRUE else 0 if v in FALSE else pd.NA for v in vote], dtype="Int64")
    for column in ("input_tokens", "output_tokens"):
        number = pd.to_numeric(frame[column].replace("", "0"), errors="coerce")
        reject(number.isna() | (number < 0) | (number > 10_000_000), f"{column} must be a whole number from 0.")
        frame[column] = number.astype("int64")
    # the same question exported twice counts once; the later row wins because it may carry feedback
    return frame.drop_duplicates(["agent", "event_id"], keep="last").sort_values("asked_at", kind="stable").reset_index(drop=True)
