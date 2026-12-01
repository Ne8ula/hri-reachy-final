"""Reproducible Solar System puzzles for ASTROBOT's second mission."""

import random
import sqlite3
from functools import lru_cache
from pathlib import Path
from bisect import bisect_right
from dataclasses import dataclass
from itertools import combinations

from planet_readings import CARD_ROWS, round_readings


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
    visiting: bool = False

    @property
    def readings(self):
        order = tuple(sorted(self.names.values(), key=lambda name: CATALOG[name]["earth_days"]))
        return round_readings(order, self.names[self.answer], self.visiting)

    def brief(self):
        return self.readings[0].text

    def choice_clue(self, letter, disclose=False):
        return self.choice_feedback(letter, disclose)[0]

    def choice_feedback(self, letter, disclose=False):
        chosen = CATALOG[self.names[letter]]
        target = CATALOG[self.names[self.answer]]
        subject = f"{target['name']} on card {self.answer}" if disclose else "The world in my story"
        # Use a qualitative difference children can check against the two cards.
        if self.candidates[letter]["temperature"] != self.target["temperature"] and all(
                world["celsius"] is not None for world in (chosen, target)):
            warmer = target["celsius"] > chosen["celsius"]
            text = f"{chosen['name']} is {'cooler' if warmer else 'warmer'} than my world. {subject} has a {'higher' if warmer else 'lower'} temperature."
            field = "celsius"
        elif self.candidates[letter]["orbit"] != self.target["orbit"]:
            longer = target["earth_days"] > chosen["earth_days"]
            text = f"{chosen['name']} takes {'less' if longer else 'more'} time to circle the Sun. {subject} has a {'longer' if longer else 'shorter'} year."
            field = "earth_days"
        else:
            materials = card_facts(target["name"])["density"]
            text = f"{subject} matches this density clue. {materials.rstrip('.')}."
            return text, {name for name in self.names.values()
                          if card_facts(name)["density"] == materials and (not disclose or name == target["name"])}
        if disclose:
            return text, {target["name"]}
        direction = target[field] - chosen[field]
        matches = {name for name in self.names.values() if CATALOG[name][field] is None
                   or (CATALOG[name][field] - chosen[field]) * direction > 0}
        return text, matches

    def hint(self, topic):
        return next(reading.text for reading in self.readings[1] if reading.topic == topic)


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


def _diverse_trio(profiles):
    for left, right in combinations(profiles, 2):
        if sum(left[topic] != right[topic] for topic in TOPICS) < 2:
            return False
    return all(len({profile[topic] for profile in profiles}) > 1 for topic in TOPICS)


@lru_cache(maxsize=1)
def _deals():
    profiles = {planet: _clues(planet) for planet in CATALOG}
    trios = [trio for trio in combinations(profiles, 3)
             if _diverse_trio(tuple(profiles[planet] for planet in trio))]
    return trios


def _draw(rng, trios, *, visiting=False):
    worlds = [name for name in CATALOG if any(name in trio for trio in trios)]
    target = rng.choice(worlds)
    trio = rng.choice([trio for trio in trios if target in trio])
    names = dict(zip("ABC", rng.sample(trio, k=3)))
    answer = next(letter for letter, name in names.items() if name == target)
    return planet_puzzle(names, answer, visiting=visiting)


def planet_puzzle(names, answer, *, visiting=False):
    candidates = {letter: _clues(name) for letter, name in names.items()}
    return PlanetPuzzle(candidates, candidates[answer].copy(), answer, "solar-system-story-v10", names, visiting)


def make_planets(seed=0):
    return _draw(random.Random(seed), _deals())


@lru_cache(maxsize=1)
def _round_pairs():
    pairs = {}
    for trio in _deals():
        other_deals = [other for other in _deals() if set(trio).isdisjoint(other)]
        if other_deals:
            pairs[trio] = other_deals
    return pairs


def make_planet_rounds(seed=0):
    rng = random.Random(seed)
    pairs = _round_pairs()
    arrival = _draw(rng, pairs, visiting=True)
    dealt = frozenset(arrival.names.values())
    choices = next(options for trio, options in pairs.items() if frozenset(trio) == dealt)
    return arrival, _draw(rng, choices)
