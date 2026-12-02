"""Reproducible Solar System puzzles for ASTROBOT's second mission."""

import random
import sqlite3
from functools import lru_cache
from pathlib import Path
from bisect import bisect_right
from dataclasses import dataclass

from planet_readings import CARD_ROWS, FLIGHT_SETS, OPENINGS, SIGNATURES, Reading, reading


TOPICS = ("atmosphere", "temperature", "density", "orbit")

# The local catalog includes the four study properties, story and model for each world.
DATABASE = Path(__file__).parent / "assets" / "planets" / "catalog.sqlite3"


def _load_catalog():
    db = sqlite3.connect(DATABASE.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        db.row_factory = sqlite3.Row
        return {row["name"]: dict(row) for row in db.execute("SELECT * FROM planets ORDER BY rowid")}
    finally:
        db.close()


CATALOG = _load_catalog()


def card_facts(name):
    return dict(zip(TOPICS, CARD_ROWS[name], strict=True))


@dataclass(frozen=True)
class PlanetPuzzle:
    candidates: dict
    target: dict
    answer: str
    version: str
    names: dict[str, str]
    readings: tuple[Reading, tuple[Reading, ...]]

    def brief(self):
        return self.readings[0].text


def _clues(planet):
    world = CATALOG[planet]
    atmosphere, temperature, density, orbit = (world[key] for key in ("atmosphere", "celsius", "kg_m3", "earth_days"))
    years = orbit / 365.25
    return {
        "atmosphere": atmosphere,
        "temperature": "Cold" if temperature is None else ("Cold", "Warm", "Hot")[bisect_right((0, 100), temperature)],
        "density": ("Low", "Medium", "High")[bisect_right((1000, 3000), density)],
        "orbit": ("Short", "Medium", "Long", "Longer", "Longest")[bisect_right((1, 10, 30, 100), years)],
    }


def first_set(seed):
    return random.Random(seed).randrange(len(FLIGHT_SETS))


@lru_cache(maxsize=len(FLIGHT_SETS))
def set_rounds(set_index):
    puzzles = []
    for mission, (worlds, target, first, second) in enumerate(FLIGHT_SETS[set_index], 1):
        names = dict(zip("ABC", worlds, strict=True))
        answer = next(letter for letter, name in names.items() if name == target)
        candidates = {letter: _clues(name) for letter, name in names.items()}
        opening = Reading("story", OPENINGS[mission - 1], frozenset(worlds))
        topic, detail = SIGNATURES[target]
        year = CARD_ROWS[target][3].replace(" ", " Earth ", 1)
        hints = (first, second, reading(topic, target, detail),
                 reading("orbit", target, f"One lap around the Sun here takes about {year}."))
        puzzles.append(PlanetPuzzle(candidates, candidates[answer], answer, f"flight-set-{set_index + 1}-v1",
                                    names, (opening, hints)))
    return tuple(puzzles)


def make_planet_rounds(seed=0):
    return set_rounds(first_set(seed))


def make_planets(seed=0):
    return make_planet_rounds(seed)[0]
