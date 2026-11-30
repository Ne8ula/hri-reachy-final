"""Two-mission study state machine, transfer probes, and durable trial records.

One team is one trial. This module has no robot or external-service dependency.
"""

import json
import random
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from game import Emotion, Game, Speak, Pulse, Reaction, Stage, Rate, make_signals
from planets import TOPICS, make_planets


PLANET_HINTS = {
    "atmosphere": "A planet’s atmosphere is the layer of gases around it.",
    "temperature": "Mean temperature tells us how hot or cold a planet is on average.",
    "density": "Density tells us how much matter is packed into a given amount of space.",
    "orbit": "A planet’s orbital period is the time it takes to go around the Sun once.",
}


class TrialLog:
    def __init__(self, path, *, condition, seed, mode, team_id="anonymous", scenario=None):
        if mode not in ("scripted_simulation", "terminal", "mujoco", "robot"):
            raise ValueError("Unknown trial mode")
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.file = self.path.open("x", encoding="utf-8", buffering=1)
        self.sequence = 0
        self.meta = dict(schema_version=1, trial_id=uuid.uuid4().hex, team_id=team_id,
                         condition=condition, seed=seed, mode=mode, scenario=scenario)
        self.record(dict(event="trial_started", utc=datetime.now(timezone.utc).isoformat()))

    def record(self, event):
        self.sequence += 1
        self.file.write(json.dumps({**event, **self.meta, "sequence": self.sequence}) + "\n")

    def close(self):
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class StudySession:
    """Adapter shared by terminal, browser, robot output, and scripted tests."""

    def __init__(self, count=3, condition="guided", presentation="step", seed=0,
                 record=None, clock=time.monotonic, *, skip_mission_1_followup=False):
        if condition not in ("guided", "direct"):
            raise ValueError("condition must be guided or direct")
        self.condition, self.seed, self.clock = condition, seed, clock
        self.record = record or (lambda event: None)
        self.game = Game(make_signals(count, seed), condition, presentation,
                         lambda event: self.record({**event, "mission": 1}), clock=clock)
        self.planet = make_planets(seed)
        self.planet_hint_order = random.Random(seed + 1759).sample(TOPICS, k=len(TOPICS))
        rng = random.Random(seed + 401)
        self.transfer_rate = rng.choice(list(Rate))
        self.transfer_interval = self.transfer_rate.interval * rng.choice((0.90, 1.10))
        self.stage = Stage.WELCOME
        self.started_at = None
        self.starting_mission = 1
        self.skip_mission_1_followup = skip_mission_1_followup
        self.planet_started_at = None
        self.planet_first_error = None
        self.planet_attempts = 0
        self.planet_exposures = 0
        self.planet_replays = 0
        self.planet_disclosed = False
        self.inspected = set()
        self.followup_correct = False
        self.ended = False

    @property
    def current(self):
        return self.game.current

    @property
    def answer_slot(self):
        if self.stage == Stage.MISSION_1:
            return self.game.answer_slot
        return 1 if self.stage in (Stage.FOLLOWUP_1, Stage.MISSION_2) else None

    @property
    def ready_to_answer(self):
        return self.stage == Stage.MISSION_1 and self.game.ready_to_answer

    def _log(self, event, mission=None, **fields):
        self.record(dict(event=event, mission=mission,
                         elapsed_seconds=round(self.clock() - self.started_at, 3), **fields))

    def start(self, *, mission=1):
        if self.started_at is not None:
            raise RuntimeError("A trial can only be started once")
        if mission not in (1, 2):
            raise ValueError("Choose Game 1 or Game 2")
        self.started_at = self.clock()
        self.starting_mission = mission
        if mission == 2:
            return self._start_mission_two()
        self.stage = Stage.MISSION_1
        return self.game.start()

    def end(self, reason="quit"):
        if self.started_at is not None and not self.ended and self.stage != Stage.RESULTS:
            self._log("trial_aborted", stage=self.stage.value, reason=reason)
            self.ended = True

    def handle(self, command, answers=(), slot=None):
        if self.started_at is None:
            raise RuntimeError("Start the trial first")
        if self.ended or self.stage == Stage.RESULTS:
            return []
        if self.stage == Stage.MISSION_1:
            events = self.game.handle(command, answers, slot)
            if self.game.stage == Stage.MISSION_2:
                if self.skip_mission_1_followup:
                    self._log("followup_skipped", 1, item="pulse-transfer-v1")
                    return events + self._start_mission_two()
                self.stage = Stage.FOLLOWUP_1
                self._log("followup_started", 1, item="pulse-transfer-v1", interval=self.transfer_interval)
                # Replace the old handoff with the assessment before Mission 2.
                events = events[:-1] + [Speak("Navigation restored. Now answer one new rhythm without help. "
                    "Choose A, B, or C once. Your answer will be recorded without correction."),
                    Pulse(self.transfer_interval)]
            return events
        if self.stage == Stage.FOLLOWUP_1:
            return self._followup(command, answers)
        return self._mission_two(command, answers)

    def _followup(self, command, answers):
        if command not in ("answer", "submit", "choose") or len(answers) != 1 or answers[0] not in ("A", "B", "C"):
            self._log("followup_action_rejected", 1, command=command)
            return [Speak("For this unaided question, enter one A, B, or C. Hints, replay, and retries are disabled.")]
        expected = self.transfer_rate.name
        self.followup_correct = answers[0] == expected
        self._log("followup_answer", 1, answer=answers[0], expected=expected, correct=self.followup_correct,
                  unaided=True)
        return [Speak("Answer recorded."), *self._start_mission_two()]

    def _start_mission_two(self):
        self.stage = Stage.MISSION_2
        self.planet_started_at = self.clock()
        self._log("mission_2_started", 2, puzzle=self.planet.version,
                  candidates=self.planet.candidates, target=self.planet.target,
                  names=self.planet.names, followup_expected=False)
        return [Speak("Mission 2. Find My Home Planet. These planets are in our Solar System. "
                      + self.planet.brief()),
                Speak("Show the Hint card or ask me for a clue to reveal one property for all three planets. "
                      "Then choose the planet that matches my home.")]

    def _mission_two(self, command, answers):
        if command == "help" or (command == "inspect" and len(answers) == 1 and answers[0] in TOPICS):
            if len(self.inspected) == len(TOPICS):
                return [Speak("You’ve revealed all four clues, so compare them with my home profile.")]
            topic = self.planet_hint_order[len(self.inspected)]
            self.inspected.add(topic)
            self._log("help_requested", 2, topic=topic)
            return [Speak(PLANET_HINTS[topic])]
        if command == "replay":
            self.planet_replays += 1
            topic = self.planet_hint_order[len(self.inspected) - 1] if self.inspected else None
            self._log("replay", 2, topic=topic)
            return [Speak(PLANET_HINTS[topic] if topic else self.planet.brief())]
        if command not in ("answer", "choose") or len(answers) != 1 or answers[0] not in ("A", "B", "C"):
            return [Speak("Ask for a clue or choose one planet, A, B, or C.")]
        letter = answers[0]
        self.planet_attempts += 1
        correct = letter == self.planet.answer
        self._log("submission", 2, attempt=self.planet_attempts, answers=[letter],
                  correct_count=int(correct), disclosed=self.planet_disclosed)
        if not correct:
            if self.planet_first_error is None:
                self.planet_first_error = self.clock()
            self.planet_exposures += 1
            self.planet_disclosed = self.condition == "direct"
            self._log("feedback", 2, disclosed=self.planet_disclosed)
            text = (f"My home is planet {self.planet.answer}, {self.planet.names[self.planet.answer]}."
                    if self.planet_disclosed else
                    "At least one property of that planet does not match the home profile.")
            return [Reaction(False), Speak(text + " Compare the clues and try again.")]
        recovery = None if self.planet_first_error is None else round(self.clock() - self.planet_first_error, 3)
        outcome = ("first_attempt_correct" if self.planet_first_error is None else
                   "assisted_after_disclosure" if self.planet_disclosed else "corrected_without_disclosure")
        self._log("mission_2_completed", 2, attempts=self.planet_attempts, exposures=self.planet_exposures,
                  replays=self.planet_replays, outcome=outcome, recovery_seconds=recovery,
                  duration_seconds=round(self.clock() - self.planet_started_at, 3))
        self.stage = Stage.RESULTS
        self._log("trial_completed", followup_correct=int(self.followup_correct),
                  followup_total=int(self.starting_mission == 1 and not self.skip_mission_1_followup))
        name = self.planet.names[letter]
        if self.starting_mission == 1:
            message = (f"Congratulations, crew! You cracked the cosmic code and found my home planet, {name}. "
                       "You completed both missions!")
        else:
            message = f"Congratulations, crew! You found my home planet, {name}, and completed Mission Two!"
        return [Reaction(True), Speak(message, Emotion.CELEBRATING)]
