"""Export per-mission rows and descriptive summaries from ASTROBOT JSONL trials."""

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path


def read_trial(path):
    events = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    if not events or events[0].get("event") != "trial_started":
        raise ValueError(f"{path}: missing trial header")
    first = events[0]
    if first.get("schema_version") != 1:
        raise ValueError(f"{path}: unsupported schema")
    keys = ("trial_id", "condition", "seed", "mode", "team_id", "schema_version")
    for i, event in enumerate(events, 1):
        if event.get("sequence") != i or any(event.get(k) != first.get(k) for k in keys):
            raise ValueError(f"{path}: inconsistent trial metadata or sequence")
    for mission in (1, 2):
        for name in ("followup_answer", f"mission_{mission}_completed", "helpfulness_rating"):
            if sum(e.get("mission") == mission and e["event"] == name for e in events) > 1:
                raise ValueError(f"{path}: repeated {name}")
    return events


def trial_rows(events):
    meta = events[0]
    session = next((e for e in events if e["event"] == "session_started"), {})
    result = []
    for mission in (1, 2):
        selected = [e for e in events if e.get("mission") == mission]
        submissions = [e for e in selected if e["event"] == "submission"]
        followup = next((e for e in selected if e["event"] == "followup_answer"), None)
        completion = next((e for e in selected if e["event"] == f"mission_{mission}_completed"), None)
        rating = next((e for e in selected if e["event"] == "helpfulness_rating"), None)
        start_names = {f"mission_{mission}_started"}
        if mission == 1:
            start_names.add("session_started")  # Archived rhythm trials.
        start = next((e for e in selected if e["event"] in start_names), None)
        followup_expected = (start is not None and start.get("followup_expected", True)
                             and not any(e["event"] == "followup_skipped" for e in selected))
        first_accuracy = None
        if submissions:
            denominator = start.get("signal_count", 1)
            first_accuracy = submissions[0]["correct_count"] / denominator
        feedback = [e for e in selected if e["event"] == "feedback"]
        result.append(dict(trial_id=meta["trial_id"], team_id=meta["team_id"],
            seed=meta["seed"], condition=meta["condition"], mode=meta["mode"], scenario=meta.get("scenario"),
            mission=mission, started=start is not None, completed=completion is not None,
            presentation=session.get("presentation"), signal_count=session.get("signal_count"),
            trial_completed=any(e["event"] == "trial_completed" for e in events),
            aborted=any(e["event"] == "trial_aborted" for e in events),
            attempts=len(submissions), retries=max(0, len(submissions)-1),
            first_attempt_accuracy=first_accuracy, feedback_exposures=len(feedback),
            answer_disclosed=any(bool(e.get("disclosed") or e.get("disclosed_slots")) for e in feedback),
            help_requests=sum(e["event"] == "help_requested" for e in selected),
            replays=sum(e["event"] == "replay" for e in selected),
            outcome=completion["outcome"] if completion else None,
            recovery_seconds=completion.get("recovery_seconds") if completion else None,
            duration_seconds=(completion.get("duration_seconds", completion["elapsed_seconds"])) if completion else None,
            followup_expected=followup_expected,
            followup_correct=followup["correct"] if followup else None,
            helpfulness=rating["value"] if rating else None))
    return result


def average(values):
    valid = [v for v in values if v is not None]
    return round(statistics.mean(valid), 4) if valid else None


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        groups[(row["mode"], row["condition"], row["mission"], row["presentation"] or "unknown",
                row["signal_count"] or 0)].append(row)
    summaries = []
    for (mode, condition, mission, presentation, signal_count), group in sorted(groups.items()):
        started = [r for r in group if r["started"]]
        answered = [r for r in started if r["followup_correct"] is not None]
        exposed = [r for r in answered if r["feedback_exposures"] > 0]
        summaries.append(dict(mode=mode, condition=condition, mission=mission,
            presentation=presentation, signal_count=signal_count,
            trials=len(group), started=len(started), completed=sum(r["completed"] for r in started),
            first_attempt_n=sum(r["first_attempt_accuracy"] is not None for r in started),
            mean_first_attempt_accuracy=average(r["first_attempt_accuracy"] for r in started),
            followup_n=len(answered), followup_correct=sum(r["followup_correct"] for r in answered),
            followup_accuracy=average(r["followup_correct"] for r in answered),
            exposed_followup_n=len(exposed), exposed_followup_accuracy=average(r["followup_correct"] for r in exposed),
            missing_followups=sum(r.get("followup_expected", True) and r["followup_correct"] is None
                                  for r in started),
            feedback_exposed_n=sum(r["feedback_exposures"] > 0 for r in started),
            answer_disclosed_n=sum(r["answer_disclosed"] for r in started),
            mean_retries=average(r["retries"] for r in started),
            mean_help_requests=average(r["help_requests"] for r in started),
            mean_recovery_seconds=average(r["recovery_seconds"] for r in started),
            rating_n=sum(r["helpfulness"] is not None for r in started),
            mean_helpfulness=average(r["helpfulness"] for r in started)))
    return {"interpretation": "Descriptive pipeline output. Scripted answers are software fixtures, not learning evidence. "
            "Timing includes feedback playback; accelerated simulation times are not participant completion times. "
            "Conditions are grouped by mode. Missing follow-ups are excluded from accuracy and counted separately.",
            "groups": summaries}


def analyze(paths, output):
    rows, seen = [], set()
    for path in paths:
        events = read_trial(path)
        trial_id = events[0]["trial_id"]
        if trial_id in seen:
            raise ValueError("Duplicate trial ID; refusing to count a copied log twice")
        seen.add(trial_id)
        rows.extend(trial_rows(events))
    if not rows:
        raise ValueError("No trial logs found")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with (output / "missions.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    summary = summarize(rows)
    (output / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, help="directory containing trial JSONL files")
    parser.add_argument("--output", type=Path, default=Path("results"))
    args = parser.parse_args()
    try:
        summary = analyze(sorted(args.logs.glob("*.jsonl")), args.output)
    except (ValueError, KeyError, OSError) as error:
        parser.exit(1, f"Analysis failed: {error}\n")
    print(json.dumps(summary, indent=2))
