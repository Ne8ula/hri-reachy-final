"""Reproducible Solar System puzzles for ASTROBOT's second mission."""

import random
import sqlite3
from functools import lru_cache
from pathlib import Path
from bisect import bisect_right
from dataclasses import dataclass
from itertools import combinations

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
    world = CATALOG[name]
    days = world["earth_days"]
    period = f"{days:,g} Earth days"
    if world["kind"] == "Dwarf planet":
        period = f"About {days / 365.25:.1f} Earth years" if days < 3652.5 else f"About {round(days / 365.25)} Earth years"
    elif days >= 365:
        period += f" (about {round(days / 365.25)} years)"
    return {
        "atmosphere": f"{world['atmosphere']} · {world['gases']}",
        "temperature": world["temperature_description"] or f"{world['celsius']:,} °C",
        "density": f"{world['density_qualifier']}{world['kg_m3']:,} kg/m³",
        "orbit": period,
    }


@dataclass(frozen=True)
class PlanetPuzzle:
    candidates: dict
    target: dict
    answer: str
    version: str
    names: dict[str, str]
    visiting: bool = False

    def brief(self):
        field = "arrival_story" if self.visiting else "story"
        return CATALOG[self.names[self.answer]][field]

    def choice_clue(self, letter, disclose=False):
        chosen = CATALOG[self.names[letter]]
        target = CATALOG[self.names[self.answer]]
        subject = f"{target['name']} on card {self.answer}" if disclose else "The world in my story"
        # Use a qualitative difference children can check against the two cards.
        if self.candidates[letter]["temperature"] != self.target["temperature"] and all(
                world["celsius"] is not None for world in (chosen, target)):
            warmer = target["celsius"] > chosen["celsius"]
            return f"{chosen['name']} is {'cooler' if warmer else 'warmer'} than my world. {subject} has a {'higher' if warmer else 'lower'} temperature."
        if self.candidates[letter]["orbit"] != self.target["orbit"]:
            longer = target["earth_days"] > chosen["earth_days"]
            return f"{chosen['name']} takes {'less' if longer else 'more'} time to circle the Sun. {subject} has a {'longer' if longer else 'shorter'} year."
        denser = target["kg_m3"] > chosen["kg_m3"]
        return f"A scoop of {chosen['name']} would weigh {'less' if denser else 'more'} than a scoop of my world. {subject} has a {'higher' if denser else 'lower'} average density."

    def hint(self, topic):
        world = CATALOG[self.names[self.answer]]
        if topic == "atmosphere":
            return world["air_hint"]
        if topic == "temperature":
            if world["temperature_hint"]:
                return world["temperature_hint"]
            degrees = str(world["celsius"]).replace("-", "minus ")
            if world["atmosphere"] == "Deep":
                return f"Where the air pressure matches Earth’s at sea level, it’s about {degrees} degrees Celsius."
            return f"The surface averages about {degrees} degrees Celsius."
        if topic == "density":
            qualifier = world["density_qualifier"].lower() or "about "
            return (f"Picture a box a meter on each side. A typical boxful of this world’s material "
                    f"weighs {qualifier}{world['kg_m3']:,} kilograms.")
        if world["kind"] == "Dwarf planet":
            period = card_facts(world["name"])["orbit"].removeprefix("About ")
            return f"One trip around the Sun takes about {period} here."
        return f"One trip around the Sun takes about {world['earth_days']:,g} Earth days here."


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
    candidates = {letter: _clues(name) for letter, name in names.items()}
    return PlanetPuzzle(candidates, candidates[answer].copy(), answer, "solar-system-story-v8", names, visiting)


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
