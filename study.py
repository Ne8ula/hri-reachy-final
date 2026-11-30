"""Two-mission study state machine, transfer probes, and durable trial records.

One team is one trial. This module has no robot or external-service dependency.
"""

import json
import random
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from game import Game, Speak, Pulse, Reaction, Stage, Rate, make_signals
from planets import TOPICS, make_planets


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
        self.transfer_planet = make_planets(seed, transfer=True)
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
        self.planet_hints = 0
        self.planet_replays = 0
        self.planet_disclosed = False
        self.inspected = set()
        self.selected = None
        self.assessment = {}
        self.ended = False

    @property
    def current(self):
        return self.game.current

    @property
    def answer_slot(self):
        if self.stage == Stage.MISSION_1:
            return self.game.answer_slot
        return 1 if self.stage in (Stage.FOLLOWUP_1, Stage.MISSION_2, Stage.FOLLOWUP_2) else None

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
                    self.stage = Stage.RATING_1
                    self._log("followup_skipped", 1, item="pulse-transfer-v1")
                    return events[:-1] + [Speak("Code accepted. Navigation restored! "
                        "Before the next mission, rate how helpful my feedback was from 1 to 5, or skip.")]
                self.stage = Stage.FOLLOWUP_1
                self._log("followup_started", 1, item="pulse-transfer-v1", interval=self.transfer_interval)
                # Replace the old handoff with the assessment before Mission 2.
                events = events[:-1] + [Speak("Navigation restored. Now answer one new rhythm without help. "
                    "Choose A, B, or C once. Your answer will be recorded without correction."),
                    Pulse(self.transfer_interval)]
            return events
        if self.stage in (Stage.FOLLOWUP_1, Stage.FOLLOWUP_2):
            return self._followup(command, answers)
        if self.stage in (Stage.RATING_1, Stage.RATING_2):
            return self._rating(command, answers)
        return self._mission_two(command, answers)

    def _followup(self, command, answers):
        mission = 1 if self.stage == Stage.FOLLOWUP_1 else 2
        if command not in ("answer", "submit", "choose") or len(answers) != 1 or answers[0] not in ("A", "B", "C"):
            self._log("followup_action_rejected", mission, command=command)
            return [Speak("For this unaided question, enter one A, B, or C. Hints, replay, and retries are disabled.")]
        expected = self.transfer_rate.name if mission == 1 else self.transfer_planet.answer
        correct = answers[0] == expected
        self.assessment[mission] = correct
        self._log("followup_answer", mission, answer=answers[0], expected=expected, correct=correct,
                  unaided=True)
        self.stage = Stage.RATING_1 if mission == 1 else Stage.RATING_2
        return [Speak("Answer recorded. How helpful was Reachy's feedback in this mission? "
                      "Enter rate 1 (not helpful) through rate 5 (very helpful), or skip.")]

    def _rating(self, command, answers):
        mission = 1 if self.stage == Stage.RATING_1 else 2
        value = answers[0] if len(answers) == 1 else None
        if command != "skip" and (command != "rate" or value not in ("1", "2", "3", "4", "5")):
            return [Speak("Enter rate 1 through rate 5, or skip.")]
        self._log("helpfulness_rating", mission, value=None if command == "skip" else int(value))
        if mission == 1:
            return self._start_mission_two()
        self.stage = Stage.RESULTS
        only_one_followup = self.starting_mission == 2 or self.skip_mission_1_followup
        self._log("trial_completed", followup_correct=sum(self.assessment.values()),
                  followup_total=1 if only_one_followup else 2)
        if self.starting_mission == 2:
            return [Speak("Your mission and follow-up question are complete. Thank you, crew!")]
        if self.skip_mission_1_followup:
            return [Speak("Both missions are complete. Thank you, crew!")]
        return [Speak("Both missions and follow-up questions are complete. Thank you, crew!")]

    def _start_mission_two(self):
        self.stage = Stage.MISSION_2
        self.planet_started_at = self.clock()
        self._log("mission_2_started", 2, puzzle=self.planet.version,
                  candidates=self.planet.candidates, target=self.planet.target)
        return [Speak("Mission 2: Find My Home Planet. These planets are fictional game worlds. "
                      + self.planet.brief()),
                Speak("Investigate with inspect atmosphere, inspect temperature, inspect density, "
                      "and inspect orbit. Choose a planet and two matching properties, for example "
                      "choose A atmosphere density. You can also show an A, B, or C card, "
                      "then type evidence followed by two properties.")]

    def _mission_two(self, command, answers):
        if command == "inspect" and len(answers) == 1 and answers[0] in TOPICS:
            topic = answers[0]
            self.inspected.add(topic)
            self._log("planet_inspected", 2, topic=topic)
            return [Speak(f"{topic.capitalize()}. {self.planet.clue(topic)}.")]
        if command == "help":
            self.planet_hints += 1
            self._log("help_requested", 2)
            return [Speak("Compare each candidate with the home profile. Rule out any planet with a mismatch. "
                          "Support your choice with two properties you investigated.")]
        if command == "replay":
            self.planet_replays += 1
            self._log("replay", 2)
            return [Speak(self.planet.brief()), *[Speak(self.planet.clue(t)) for t in TOPICS if t in self.inspected]]
        if command == "answer" and len(answers) == 1 and answers[0] in ("A", "B", "C"):
            self.selected = answers[0]
            return [Speak(f"Planet {self.selected} selected. Enter evidence and two investigated properties.")]
        if command == "evidence" and self.selected:
            answers = (self.selected, *answers)
            command = "choose"
        if command != "choose":
            return [Speak("Use inspect atmosphere, temperature, density, or orbit; then choose A, B, or C "
                          "with two evidence properties. Help and replay are available.")]
        if (len(answers) != 3 or answers[0] not in ("A", "B", "C") or
                len(set(answers[1:])) != 2 or any(t not in self.inspected for t in answers[1:])):
            self._log("submission_rejected", 2, reason="need_planet_and_two_distinct_investigated_properties")
            return [Speak("Choose one planet with two different properties you already investigated, "
                          "for example choose A atmosphere density.")]
        letter, *topics = answers
        self.planet_attempts += 1
        correct = letter == self.planet.answer and self.planet.evidence_matches(letter, topics)
        self._log("submission", 2, attempt=self.planet_attempts, answers=[letter], evidence=topics,
                  correct_count=int(correct), disclosed=self.planet_disclosed)
        if not correct:
            if self.planet_first_error is None:
                self.planet_first_error = self.clock()
            self.planet_exposures += 1
            self.planet_disclosed = self.condition == "direct"
            self._log("feedback", 2, disclosed=self.planet_disclosed)
            text = (f"The home planet is {self.planet.answer}; all four properties match the profile."
                    if self.planet_disclosed else
                    "At least one property of that planet does not match the home profile. Compare the evidence again.")
            return [Reaction(False), Speak(text + " Choose again with two matching properties.")]
        recovery = None if self.planet_first_error is None else round(self.clock() - self.planet_first_error, 3)
        outcome = ("first_attempt_correct" if self.planet_first_error is None else
                   "assisted_after_disclosure" if self.planet_disclosed else "corrected_without_disclosure")
        self._log("mission_2_completed", 2, attempts=self.planet_attempts, exposures=self.planet_exposures,
                  replays=self.planet_replays, outcome=outcome, recovery_seconds=recovery,
                  duration_seconds=round(self.clock() - self.planet_started_at, 3))
        self.stage = Stage.FOLLOWUP_2
        self._log("followup_started", 2, item=self.transfer_planet.version)
        return [Reaction(True), Speak("Home planet found! One new case now, without help. "
                    + self.transfer_planet.brief()),
                *[Speak(f"{topic.capitalize()}. {self.transfer_planet.clue(topic)}.") for topic in TOPICS],
                Speak("Which new planet matches all four properties? Enter A, B, or C once. No hints or retries.")]
