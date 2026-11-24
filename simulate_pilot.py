"""Run paired scripted trials through the real study state machine, then analyze logs."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from analyze_trials import analyze
from game import Stage
from planets import TOPICS
from study import StudySession, TrialLog


class SimulationClock:
    def __init__(self):
        self.seconds = 0.0

    def __call__(self):
        return self.seconds

    def step(self):
        # Explicitly simulated command intervals, never wall-clock human timing.
        self.seconds += 2.0


def scripted_trial(session, scenario, clock, output=None):
    from astrobot import play

    def show(events):
        if output is not None:
            play(events, output)

    def act(command, answers=(), slot=None):
        clock.step()
        show(session.handle(command, tuple(answers), slot))

    show(session.start())
    for _ in range(len(session.game.signals)-1):
        act("scan")
    code = tuple(rate.name for rate in session.game.signals)
    if scenario != "first_correct":
        wrong = tuple("B" if letter == "A" else "A" for letter in code)
        act("submit", wrong)
        act("replay")
        act("help")
        if scenario == "multiple_errors":
            act("submit", wrong)
    act("ready")
    for letter in code:
        act("answer", (letter,))
    assert session.stage == Stage.FOLLOWUP_1
    act("help")  # Must be rejected; actual test suite verifies the rejection.
    answer = session.transfer_rate.name
    if scenario == "multiple_errors":
        answer = "B" if answer == "A" else "A"
    act("answer", (answer,))
    act("skip")  # A scripted team cannot provide a subjective rating.
    assert session.stage == Stage.MISSION_2
    for topic in TOPICS:
        act("inspect", (topic,))
    correct = session.planet.answer
    if scenario != "first_correct":
        wrong = next(letter for letter in "ABC" if letter != correct)
        act("choose", (wrong, "atmosphere", "density"))
        act("help")
        act("replay")
        if scenario == "multiple_errors":
            act("choose", (wrong, "atmosphere", "density"))
    act("answer", (correct,))
    act("evidence", ("atmosphere", "density"))
    assert session.stage == Stage.FOLLOWUP_2
    act("replay")
    if scenario == "aborted_followup":
        session.end("scripted_abort")
        return
    answer = session.transfer_planet.answer
    if scenario == "multiple_errors":
        answer = next(letter for letter in "ABC" if letter != answer)
    act("answer", (answer,))
    act("skip")
    assert session.stage == Stage.RESULTS


def run_pilot(output):
    output = Path(output)
    # Exclusive directory creation keeps earlier evidence intact.
    output.mkdir(parents=True, exist_ok=False)
    logs = output / "logs"
    for seed in (11, 22, 33):
        for scenario in ("first_correct", "recover", "multiple_errors", "aborted_followup"):
            for condition in ("guided", "direct"):
                path = logs / f"seed-{seed}-{scenario}-{condition}.jsonl"
                with TrialLog(path, condition=condition, seed=seed, mode="scripted_simulation",
                              team_id=f"SIM-{seed}-{scenario}", scenario=scenario) as log:
                    clock = SimulationClock()
                    game = StudySession(condition=condition, seed=seed, record=log.record, clock=clock)
                    scripted_trial(game, scenario, clock)
    summary = analyze(sorted(logs.glob("*.jsonl")), output)
    manifest = {"utc": datetime.now(timezone.utc).isoformat(), "trials": 24,
                "design": "3 matched seeds x 4 scripted scenarios x 2 conditions",
                "clock": "virtual clock advances two seconds per command; no participant timing",
                "source_sha256": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
                                  for p in ("game.py", "planets.py", "study.py", "simulate_pilot.py", "analyze_trials.py")},
                "logs_sha256": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(logs.glob("*.jsonl"))}}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="new output directory")
    args = parser.parse_args()
    print(json.dumps(run_pilot(args.output), indent=2))
