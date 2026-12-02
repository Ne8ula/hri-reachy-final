"""Two-round planet game and durable trial records.

One team is one trial. This module has no robot or external-service dependency.
"""

import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from game import Emotion, Speak, Reaction, Stage
from planets import TOPICS, first_set, make_planet_rounds, set_rounds


MATCHING_GUESS = "That card still fits. Let’s hear the next clue."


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


def opening_dialogue(seed=0):
    return tuple(Speak(planet.brief()) for planet in make_planet_rounds(seed))


class StudySession:
    """Adapter shared by terminal, browser, robot output, and scripted tests."""

    def __init__(self, *, condition="guided", seed=0, set_index=None, record=None, clock=time.monotonic):
        if condition not in ("guided", "direct"):
            raise ValueError("condition must be guided or direct")
        self.condition, self.seed, self.clock = condition, seed, clock
        self.record = record or (lambda event: None)
        self.set_index = first_set(seed) if set_index is None else set_index
        self.rounds = set_rounds(self.set_index)
        self.mission = 1
        self.stage = Stage.WELCOME
        self.started_at = None
        self.inspected = []
        self.ended = False

    @property
    def planet(self):
        return self.rounds[self.mission - 1]

    @property
    def answer_slot(self):
        return 1 if self.stage in (Stage.MISSION_1, Stage.MISSION_2) else None

    def opening_story(self):
        return self.planet.brief()

    def _log(self, event, mission=None, **fields):
        self.record(dict(event=event, mission=mission,
                         elapsed_seconds=round(self.clock() - self.started_at, 3), **fields))

    def start(self, *, mission=1):
        if self.started_at is not None:
            raise RuntimeError("A trial can only be started once")
        if mission not in (1, 2):
            raise ValueError("Choose Game 1 or Game 2")
        self.started_at = self.clock()
        return self._start_round(mission)

    def end(self, reason="quit"):
        if self.started_at is not None and not self.ended and self.stage != Stage.RESULTS:
            self._log("trial_aborted", stage=self.stage.value, reason=reason)
            self.ended = True

    def handle(self, command, answers=()):
        if self.started_at is None:
            raise RuntimeError("Start the trial first")
        if self.ended or self.stage == Stage.RESULTS:
            return []
        return self._play_round(command, answers)

    def _start_round(self, mission):
        self.mission = mission
        self.stage = Stage.MISSION_1 if mission == 1 else Stage.MISSION_2
        self.inspected.clear()
        opening, hints = self.planet.readings
        self.possible_worlds = set(self.planet.names.values()) & opening.worlds
        self.planet_started_at = self.clock()
        self.planet_first_error = None
        self.planet_attempts = self.planet_exposures = self.planet_replays = 0
        self.planet_disclosed = False
        self._log(f"mission_{mission}_started", mission, puzzle=self.planet.version,
                  candidates=self.planet.candidates, target=self.planet.target,
                  names=self.planet.names, flight_set=self.set_index + 1, followup_expected=False)
        return [Speak(self.opening_story(), lead_effect="round")]

    def _reveal_hint(self, hint):
        self.inspected.append(hint.topic)
        self.possible_worlds.intersection_update(hint.worlds)
        return Speak(hint.text, lead_effect="hint")

    def _play_round(self, command, answers):
        if command == "help" or (command == "inspect" and len(answers) == 1 and answers[0] in TOPICS):
            if len(self.inspected) == len(TOPICS):
                return [Speak("Those are all four hints. Which planet fits my story?")]
            hint = self.planet.readings[1][len(self.inspected)]
            self._log("help_requested", self.mission, topic=hint.topic)
            return [self._reveal_hint(hint)]
        if command == "replay":
            self.planet_replays += 1
            self._log("replay", self.mission, scope="opening_story")
            return [Speak(self.opening_story())]
        if command not in ("answer", "choose") or len(answers) != 1 or answers[0] not in ("A", "B", "C"):
            return [Speak("Pick A, B, or C, or ask me for a hint.")]
        letter = answers[0]
        world = self.planet.names[letter]
        if letter != self.planet.answer and world in self.possible_worlds:
            hint = self.planet.readings[1][len(self.inspected)]
            self._log("compatible_guess", self.mission, letter=letter, world=world, free_hint=hint.topic)
            return [Speak(MATCHING_GUESS), self._reveal_hint(hint)]
        self.planet_attempts += 1
        correct = letter == self.planet.answer
        self._log("submission", self.mission, attempt=self.planet_attempts, answers=[letter],
                  correct_count=int(correct), disclosed=self.planet_disclosed)
        if not correct:
            if self.planet_first_error is None:
                self.planet_first_error = self.clock()
            self.planet_exposures += 1
            self.planet_disclosed = self.condition == "direct"
            self._log("feedback", self.mission, disclosed=self.planet_disclosed)
            if self.planet_disclosed:
                name = self.planet.names[self.planet.answer]
                text = f"My world is {name} on card {self.planet.answer}."
                self.possible_worlds = {name}
            else:
                text = f"Check {world} against the clues you’ve heard. Try another card."
            return [Reaction(False), Speak(text)]
        recovery = None if self.planet_first_error is None else round(self.clock() - self.planet_first_error, 3)
        outcome = ("first_attempt_correct" if self.planet_first_error is None else
                   "assisted_after_disclosure" if self.planet_disclosed else "corrected_without_disclosure")
        self._log(f"mission_{self.mission}_completed", self.mission, attempts=self.planet_attempts, exposures=self.planet_exposures,
                  replays=self.planet_replays, outcome=outcome, recovery_seconds=recovery,
                  duration_seconds=round(self.clock() - self.planet_started_at, 3))
        name = self.planet.names[letter]
        if self.mission == 1:
            return [Reaction(True), Speak(f"You found me on {name}, crew!", Emotion.CELEBRATING),
                    *self._start_round(2)]
        self.stage = Stage.RESULTS
        self._log("trial_completed", followup_correct=0, followup_total=0)
        return [Reaction(True), Speak(f"Congratulations, crew! You found my home planet, {name}!",
                                      Emotion.CELEBRATING)]
