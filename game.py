"""Shared stages and output events for ASTROBOT."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


GREETING = "Hi, crew! I’m Astrobot."
RESCUE_MESSAGE = "A nearby medical ship intercepted our signals. Its crew evacuated me safely. Thanks for calling for help!"
CONTROL_GUIDE = (
    ("Five minutes to extract Astrobot", "Crew, you have five minutes to get me out before my supplies run out! My radio is broken, but I can see your cards."),
    ("Compare the worlds", "Look for worlds that fit each clue."),
    ("Show a card", "Show A, B, or C to guess. Show Hint for help or Listen Again to hear my story."),
)
RADIO_INTRO = " ".join(caption for _, caption in CONTROL_GUIDE)

# Each slide has one caption and one matching, uninterrupted voice recording.
ROUND_GUIDES = {1: CONTROL_GUIDE, 2: CONTROL_GUIDE}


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
    lead_effect: Optional[str] = None


@dataclass(frozen=True)
class Reaction:
    correct: bool
