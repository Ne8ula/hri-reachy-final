"""Shared stages and output events for ASTROBOT."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


GREETING = "Hi, crew! I’m Astrobot."
RADIO_INTRO = (f"{GREETING} I can talk, but my radio receiver is broken, so I can’t hear you. "
               "Later, when I ask for your help, hold up a card so I can see its QR code.")

# Each slide has one caption and one matching, uninterrupted voice recording.
ROUND_GUIDES = {
    1: (
        ("Find out where I am", "Hi, crew! I’m Astrobot. My radio receiver is broken, so later, when I ask for help, show me the QR code on your card. First, listen for clues about the world I’m visiting."),
        ("Compare the three worlds", "You’ll see three world cards. If I tell you ice formed on my spacecraft, for example, which temperatures could explain it? Keep every world that fits."),
        ("Choose as a crew", "Talk it over with your crew. When my story ends, show me A, B, or C. If you want another detail, use Hint. To hear the story again, use Listen Again."),
    ),
    2: (
        ("Find my home planet", "Your next mission is to find my home world. You’ll get three new cards and a story about a place I know by heart."),
        ("Follow the evidence", "This time, try matching two details from my story to the same card. A world might have the right temperature, but does it also have the right kind of air?"),
        ("Send me home", "When I finish, choose together and show me the letter for my home world. You can still ask for a hint or play my story again before you decide."),
    ),
}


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
