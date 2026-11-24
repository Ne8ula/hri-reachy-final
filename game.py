"""Mission rules and session state for ASTROBOT."""

import random
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Stage(str, Enum):
    WELCOME = "welcome"
    MISSION_1 = "mission_1"
    MISSION_1_VALIDATION = "mission_1_validation"
    MISSION_2 = "mission_2"
    MISSION_2_VALIDATION = "mission_2_validation"
    RESULTS = "results"
    FOLLOWUP_1 = "followup_1"
    RATING_1 = "rating_1"
    FOLLOWUP_2 = "followup_2"
    RATING_2 = "rating_2"


class Rate(Enum):
    A = ("slow", 0.75)
    B = ("medium", 0.45)
    C = ("fast", 0.27)

    def __init__(self, label, interval):
        self.label = label
        self.interval = interval


class Emotion(str, Enum):
    NEUTRAL = "neutral"
    WELCOMING = "welcoming"
    ATTENTIVE = "attentive"
    ENCOURAGING = "encouraging"
    CELEBRATING = "celebrating"


@dataclass(frozen=True)
class Speak:
    text: str
    emotion: Emotion = Emotion.NEUTRAL
    spoken_text: Optional[str] = None


@dataclass(frozen=True)
class Pulse:
    interval: float
    count: int = 4


@dataclass(frozen=True)
class Reaction:
    correct: bool


def opening_dialogue() -> tuple[Speak, ...]:
    return (
        Speak(
            "Earth crew, can you hear me? It’s Astro Bot! I flew through a cloud of sparkling space dust. "
            "My lights flickered, and my map went dark. Can you help me get home?",
            Emotion.WELCOMING,
        ),
        Speak(
            "My radio still works. It turns signals from a spinning star called a pulsar into beeps. "
            "In Crack the Cosmic Code, you’ll use those rhythms to figure out the code that gets my map "
            "working again.",
            Emotion.ATTENTIVE,
        ),
        Speak(
            "Then, in Find My Home Planet, we’ll compare clues about three planets and work together "
            "to figure out which one is mine.",
            Emotion.ATTENTIVE,
        ),
        Speak(
            "Crew, we’re starting Game One now! Let’s practice. Listen to the gaps between the beeps.",
            Emotion.ATTENTIVE,
        ),
        Speak("The letter A is for slow. Listen for the long gaps.", Emotion.ATTENTIVE),
    )


def make_signals(count, seed=None):
    if count not in (3, 6):
        raise ValueError("A mission needs three or six signals.")
    signals = list(Rate) * (count // len(Rate))
    random.Random(seed).shuffle(signals)
    return tuple(signals)


class Game:
    def __init__(self, signals, condition="guided", presentation="step", record=None, *, clock=time.monotonic):
        self.signals = tuple(signals)
        if len(self.signals) not in (3, 6):
            raise ValueError("A mission needs three or six signals.")
        if condition not in ("guided", "direct") or presentation not in ("step", "broadcast"):
            raise ValueError("Unknown feedback condition or presentation")
        if any(not isinstance(rate, Rate) for rate in self.signals):
            raise ValueError("Signals must be Rate values")
        self.clock = clock
        self.condition = condition
        self.presentation = presentation
        self.record = record or (lambda event: None)
        self.stage = Stage.WELCOME
        self.current = 0
        self.presented = set()
        self.hints = {}
        self.wrong = ()
        self.disclosed = set()
        self.attempts = 0
        self.replays = 0
        self.exposures = 0
        self.started_at = None
        self.first_error_at = None
        self.answers_in_progress = None

    @property
    def answer_slot(self):
        return len(self.answers_in_progress) + 1 if self.answers_in_progress is not None else None

    @property
    def ready_to_answer(self):
        return (self.stage == Stage.MISSION_1 and len(self.presented) == len(self.signals)
                and self.answer_slot is None)

    def _log(self, event, **fields):
        elapsed = self.clock() - self.started_at
        self.record({"event": event, "elapsed_seconds": round(elapsed, 3), **fields})

    def _transition(self, stage):
        self.stage = stage
        self._log("stage", stage=stage.value)

    def start(self):
        self.started_at = self.clock()
        self._log("session_started", condition=self.condition, presentation=self.presentation,
                  signal_count=len(self.signals))
        self._transition(Stage.WELCOME)
        self._transition(Stage.MISSION_1)
        count = "three" if len(self.signals) == 3 else "six"
        practice = (
            Pulse(Rate.A.interval),
            Speak("The letter B is for medium. The beeps are a little closer together.", Emotion.ATTENTIVE),
            Pulse(Rate.B.interval),
            Speak("The letter C is for fast. The beeps come close together!", Emotion.ATTENTIVE),
            Pulse(Rate.C.interval),
        )
        if self.presentation == "step":
            signal_intro = f"Now let’s hear {count} mystery signals, one at a time."
            card_options = ("Show me the Next Signal card to keep going, the Replay card to hear the current "
                            "signal again, or the Help card for a clue.")
        else:
            signal_intro = f"Now I’ll play {count} mystery signals in a row."
            card_options = (f"Before you answer, you can show me the Replay card to hear all {count} again "
                            "or the Help card for a clue.")
        instructions = Speak(
            f"{signal_intro} Pick one letter for each signal and keep the letters in the order you hear "
            f"the signals. {card_options} Ready? Listen closely.",
            Emotion.ATTENTIVE,
        )
        first = self._play(0) if self.presentation == "step" else self._broadcast()
        return [*opening_dialogue(), *practice, instructions, *first]

    def _play(self, index):
        was_ready = self.ready_to_answer
        self.current = index
        self.presented.add(index)
        self._log("signal_presented", slot=index + 1)
        events = [Speak(f"Signal {index + 1}."), Pulse(self.signals[index].interval)]
        if self.ready_to_answer and not was_ready:
            events.append(self._ready_prompt())
        return events

    def _broadcast(self):
        return [event for index in range(len(self.signals)) for event in self._play(index)]

    def _ready_prompt(self, *, retry=False):
        lead_in = ("When you have a new code, " if retry else
                   "Talk it over with your crew. When you agree on your code, ")
        return Speak(f'{lead_in}say "I’m ready to answer."', Emotion.ATTENTIVE)

    def handle(self, command, answers=(), slot=None):
        if self.stage != Stage.MISSION_1:
            return []
        if command == "scan":
            if self.answer_slot is not None:
                return [Speak(f"Show one answer card for signal {self.answer_slot}.")]
            if self.presentation == "broadcast":
                return [self._ready_prompt()]
            if len(self.presented) < len(self.signals):
                return self._play(len(self.presented))
            if not self.wrong:
                return [self._ready_prompt()]
            next_slot = next((index for index in self.wrong if index > self.current), self.wrong[0])
            return self._play(next_slot)
        if command == "replay":
            return self._replay(slot)
        if command == "help":
            return self._help()
        if command == "answer":
            return self._answer(answers)
        if command == "ready":
            return self._submit(())
        if command == "submit":
            return self._submit(answers)
        return []

    def _replay(self, slot):
        if slot is None:
            slot = self.answer_slot
        if slot is not None and slot - 1 not in self.presented:
            return [Speak("You can replay any signal you have already heard.", Emotion.ATTENTIVE)]
        self.replays += 1
        if slot is None and self.presentation == "broadcast":
            self._log("replay", scope="broadcast")
            return self._broadcast()
        index = self.current if slot is None else slot - 1
        self._log("replay", slot=index + 1)
        return self._play(index)

    def _help(self):
        index = self.wrong[0] if self.wrong else self.current
        if self.answer_slot is not None:
            index = self.answer_slot - 1
        level = min(self.hints.get(index, 0) + 1, 3)
        self.hints[index] = level
        self._log("help_requested", slot=index + 1, level=level)
        clues = (
            "Try tapping along with the beeps. A longer wait between taps means a slower rhythm.",
            "Slow pulses have the longest gaps. Fast pulses have the shortest gaps.",
            "Compare the gaps with all three practice rhythms before choosing a letter.",
        )
        return [Speak(f"Here's a hint for signal {index + 1}. {clues[level - 1]}", Emotion.ENCOURAGING)]

    def _answer(self, answers):
        slot = self.answer_slot
        if slot is None:
            return [self._ready_prompt()] if self.ready_to_answer else [
                Speak("Listen to all the signals before giving your answers.", Emotion.ATTENTIVE)
            ]
        if len(answers) != 1 or answers[0] not in Rate.__members__:
            return [Speak(f"Show one A, B, or C card for signal {slot}.")]

        letter = answers[0]
        self.answers_in_progress.append(letter)
        self._log("answer_collected", slot=slot, answer=letter)
        if slot == len(self.signals):
            return self._submit(self.answers_in_progress)
        confirmation = (f"I got the letter {letter} for signal {slot}. "
                        f"Now show me your card for signal {self.answer_slot}.")
        spoken_text = confirmation.replace("letter A ", "letter ay ") if letter == "A" else None
        return [Speak(confirmation, Emotion.ATTENTIVE, spoken_text=spoken_text)]

    def _submit(self, answers):
        if len(self.presented) != len(self.signals):
            self._log("submission_rejected", reason="signals_remaining")
            return [Speak("Listen to all the signals before submitting your code.", Emotion.ATTENTIVE)]
        if not answers:
            if self.answers_in_progress is None:
                self.answers_in_progress = []
                self._log("guided_submission_started")
            return [Speak(f"Show me your letter card for signal {self.answer_slot}. "
                          "Face the QR code toward my camera. You can lower the card when you hear the chime.",
                          Emotion.ATTENTIVE)]
        if len(answers) != len(self.signals) or any(answer not in Rate.__members__ for answer in answers):
            self._log("submission_rejected", reason="invalid_answer_row")
            return [Speak(f"The full code needs {len(self.signals)} letters. Choose A, B, or C for each one.",
                          Emotion.ATTENTIVE)]

        self.answers_in_progress = None
        self._transition(Stage.MISSION_1_VALIDATION)
        self.attempts += 1
        self.wrong = tuple(index for index, (answer, rate) in enumerate(zip(answers, self.signals))
                           if answer != rate.name)
        slots = [index + 1 for index in self.wrong]
        self._log("submission", attempt=self.attempts, answers=list(answers), incorrect_slots=slots,
                  correct_count=len(self.signals) - len(slots),
                  disclosed_slots=sorted(index + 1 for index in self.disclosed))
        readback_line = "Here’s the code I read. {}. Let’s check it."
        spoken_code = ", ".join("ay" if letter == "A" else letter for letter in answers)
        readback = Speak(readback_line.format(", ".join(answers)), Emotion.ATTENTIVE,
                         spoken_text=readback_line.format(spoken_code))
        if not self.wrong:
            return [readback, *self._complete_mission()]

        if self.first_error_at is None:
            self.first_error_at = self.clock()
        self.current = self.wrong[0]
        self.exposures += 1
        self._transition(Stage.MISSION_1)
        return [readback, Reaction(False), self._incorrect_feedback(slots), self._ready_prompt(retry=True)]

    def _incorrect_feedback(self, slots):
        slot_list = ", ".join(str(slot) for slot in slots)
        signal_label = "signal" if len(slots) == 1 else "signals"
        if self.condition == "direct":
            self.disclosed.update(self.wrong)
            self._log("feedback", condition=self.condition, incorrect_slots=slots, disclosed_slots=slots)
            revisions = " ".join(
                f"Signal {index + 1} is {self.signals[index].name}, {self.signals[index].label}."
                for index in self.wrong
            )
        else:
            self._log("feedback", condition=self.condition, incorrect_slots=slots, disclosed_slots=[])
            revisions = "Pay attention to how long you wait between beeps."
        replay = ("Show the Replay card to hear all the signals again." if self.presentation == "broadcast" else
                  "Use Replay to hear a signal again.")
        return Speak(f"Good try, crew! Let’s listen again to {signal_label} {slot_list}. {revisions} {replay}",
                     Emotion.ENCOURAGING)

    def _complete_mission(self):
        recovery_seconds = None
        outcome = "first_attempt_correct"
        if self.first_error_at is not None:
            recovery_seconds = round(self.clock() - self.first_error_at, 3)
            outcome = "assisted_after_disclosure" if self.disclosed else "corrected_without_disclosure"
        self._log("mission_1_completed", attempts=self.attempts, replays=self.replays,
                  exposures=self.exposures, outcome=outcome, recovery_seconds=recovery_seconds)
        self._transition(Stage.MISSION_2)
        return [Reaction(True), Speak("You did it, crew! Game One is complete.", Emotion.WELCOMING),
                Speak("Code accepted. Navigation restored! Next mission: Find My Home Planet.",
                      Emotion.CELEBRATING)]
