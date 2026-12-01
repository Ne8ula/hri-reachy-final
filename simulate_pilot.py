"""Run paired scripted trials through the real study state machine, then analyze logs."""

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from analyze_trials import analyze
from game import Stage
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

    def act(command, answers=()):
        clock.step()
        show(session.handle(command, tuple(answers)))

    show(session.start())
    for mission in (1, 2):
        assert session.mission == mission
        if mission == 2 and scenario == "aborted_round_two":
            session.end("scripted_abort")
            return
        correct = session.planet.answer
        if scenario != "first_correct":
            while all(name in session.possible_worlds for name in session.planet.names.values()):
                act("help")
            wrong = next(letter for letter, name in session.planet.names.items()
                         if name not in session.possible_worlds)
            act("choose", (wrong,))
            act("help")
            act("replay")
            if scenario == "multiple_errors":
                act("choose", (wrong,))
        act("answer", (correct,))
    assert session.stage == Stage.RESULTS


def run_pilot(output):
    output = Path(output)
    # Exclusive directory creation keeps earlier evidence intact.
    output.mkdir(parents=True, exist_ok=False)
    logs = output / "logs"
    for seed in (11, 22, 33):
        for scenario in ("first_correct", "recover", "multiple_errors", "aborted_round_two"):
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
