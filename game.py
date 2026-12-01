"""Shared stages and output events for ASTROBOT."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Stage(str, Enum):
    WELCOME = "welcome"
    MISSION_1 = "mission_1"
    MISSION_2 = "mission_2"
    RESULTS = "results"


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
class Reaction:
    correct: bool
