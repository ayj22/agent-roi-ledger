"""Score the two things the model does: sorting questions into kinds of task, and writing a brief with no invented figures."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from datetime import date

from roi import assumptions, brief, classify, sample, value
from roi.config import RECORDED_CATEGORIES, ROOT, load_env, model_name
from roi.llm import OpenAIModel, ReplayModel

EVALS = ROOT / "evals"
SAMPLE_DAY = date(2026, 11, 27)          # a fixed day, so the figures given to the model are the same on every run


def score_classification(model) -> dict:
    with open(EVALS / "labelled.csv", newline="") as handle:
        cases = list(csv.DictReader(handle))
    cache: dict[str, str] = {}
    classify.classify([c["question"] for c in cases], model, cache)
    misses = [{"question": c["question"], "expected": c["category"], "got": cache[classify.key_of(c["question"])]}
              for c in cases if cache[classify.key_of(c["question"])] != c["category"]]
    totals = Counter(c["category"] for c in cases)
    wrong = Counter(m["expected"] for m in misses)
    return {"cases": len(cases), "correct": len(cases) - len(misses), "accuracy_pct": round(100 * (len(cases) - len(misses)) / len(cases), 1),
            "by_category": {c: [totals[c] - wrong[c], totals[c]] for c in totals}, "misses": misses}


def sample_cache(model) -> dict[str, str]:
    cache: dict[str, str] = {}
    classify.classify(sample.sample_questions(), model, cache)
    return cache


def score_briefs(model, cache: dict[str, str]) -> list[dict]:
    a = assumptions.load(EVALS / "assumptions.yaml")
    events = classify.apply(sample.sample_events(SAMPLE_DAY), cache)
    results = {s: value.compute(events, a, s) for s in assumptions.SCENARIOS}
    out = []
    for scenario in assumptions.SCENARIOS:
        text = brief.facts(results, scenario, a, value.sensitivity(events, a, scenario))
        made = brief.write(model, text, brief.template(results, scenario))
        grounded = made["source"] == "model"
        out.append({"scenario": scenario, "grounded": grounded, "drafts": made["drafts"], "rejected": made["rejected"],
                    "brief": made["brief"]})
    return out


def report(r: dict) -> str:
    c = r["classification"]
    lines = [f"# Scorecard: `{r['model']}`", "", "| Measure | Result |", "|---|---|",
             f"| Questions put in the right kind of task | **{c['correct']} of {c['cases']} ({c['accuracy_pct']}%)** |",
             f"| Briefs with every figure supported | **{sum(b['grounded'] for b in r['briefs'])} of {len(r['briefs'])}** |",
             f"| Briefs that needed a second draft | {sum(b['drafts'] > 1 for b in r['briefs'])} |", "", "## By category", "",
             "| Category | Correct |", "|---|---|"]
    lines += [f"| {name} | {ok} of {n} |" for name, (ok, n) in c["by_category"].items()]
    lines += ["", "## Misses", ""]
    lines += [f"- \"{m['question']}\": expected {m['expected']}, got {m['got']}" for m in c["misses"]] or ["None in this run."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--replay", action="store_true", help="use recorded replies (no API key, no cost)")
    p.add_argument("--min-accuracy", type=float, default=0, help="exit 1 below this percentage")
    a = p.parse_args(argv)
    load_env()
    recordings = EVALS / "recordings" / "replies.json"
    if a.replay:
        saved = json.loads((EVALS / "results" / "latest.json").read_text())
        model = ReplayModel(recordings, model=saved["model"])
    else:
        recordings.unlink(missing_ok=True)
        model = OpenAIModel(model_name(), record_to=recordings)
    classification = score_classification(model)
    cache = sample_cache(model)
    briefs = score_briefs(model, cache)
    r = {"model": model.model, "classification": classification, "briefs": briefs}
    if not a.replay:
        classify.save_cache(RECORDED_CATEGORIES, cache)
        RECORDED_CATEGORIES.chmod(0o644)                      # bundled with the project, nothing private in it
        (EVALS / "results" / "latest.json").write_text(json.dumps(r, indent=1))
        (EVALS / "results" / "SCORECARD.md").write_text(report(r))
    for miss in classification["misses"]:
        print(f"MISS {miss['expected']} -> {miss['got']}: {miss['question']}")
    for b in briefs:
        print(f"brief {b['scenario']}: {'supported' if b['grounded'] else 'REJECTED'} after {b['drafts']} draft(s) {b['rejected']}")
    print(f"\nclassification {classification['accuracy_pct']}% ({classification['correct']}/{classification['cases']}), "
          f"briefs supported {sum(b['grounded'] for b in briefs)}/{len(briefs)}")
    return 0 if classification["accuracy_pct"] >= a.min_accuracy and all(b["grounded"] for b in briefs) else 1


if __name__ == "__main__":
    sys.exit(main())
