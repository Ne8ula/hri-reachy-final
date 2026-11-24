"""Fictional, reproducible planet puzzles for ASTROBOT's second mission."""

import random
from dataclasses import dataclass

TOPICS = ("atmosphere", "temperature", "density", "orbit")


@dataclass(frozen=True)
class PlanetPuzzle:
    candidates: dict
    target: dict
    answer: str
    version: str

    def clue(self, topic):
        return "; ".join(f"Planet {letter}: {values[topic]}" for letter, values in self.candidates.items())

    def brief(self):
        return "Home profile: " + "; ".join(f"{topic}: {self.target[topic]}" for topic in TOPICS) + "."

    def evidence_matches(self, letter, topics):
        return all(self.candidates[letter][topic] == self.target[topic] for topic in topics)


def make_planets(seed=0, *, transfer=False):
    # These are authored game values, not observations about real planets.
    target = dict(zip(TOPICS, ("thin", "cool", "high", "long")))
    if transfer:
        target = dict(zip(TOPICS, ("thick", "warm", "low", "short")))
    rows = [target.copy(), target.copy(), target.copy()]
    rows[1].update(temperature="hot", density="low" if target["density"] == "high" else "high")
    rows[2].update(atmosphere="none", orbit="medium")
    order = [0, 1, 2]
    random.Random(seed + (917 if transfer else 0)).shuffle(order)
    candidates = {letter: rows[index] for letter, index in zip("ABC", order)}
    return PlanetPuzzle(candidates, target, "ABC"[order.index(0)],
                        "planet-transfer-v1" if transfer else "planet-training-v1")
