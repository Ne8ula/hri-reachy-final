"""Reproducible Solar System puzzles for ASTROBOT's second mission."""

import random
from bisect import bisect_right
from dataclasses import dataclass
from itertools import combinations

TOPICS = ("atmosphere", "temperature", "density", "orbit")

# NASA Planetary Fact Sheet (metric). Atmosphere labels summarize NASA
# Science planet facts. Giant planet temperatures refer to the one-bar level.
# Each row gives atmosphere, mean °C, bulk kg/m³, and orbital period in Earth days.
PLANET_FACTS = {
    "Mercury": ("Thin", 167, 5429, 88),
    "Venus": ("Thick", 464, 5243, 224.7),
    "Earth": ("Medium", 15, 5514, 365.2),
    "Mars": ("Thin", -65, 3934, 687),
    "Jupiter": ("Deep", -110, 1326, 4331),
    "Saturn": ("Deep", -140, 687, 10747),
    "Uranus": ("Deep", -195, 1270, 30589),
    "Neptune": ("Deep", -200, 1638, 59800),
}


@dataclass(frozen=True)
class PlanetPuzzle:
    candidates: dict
    target: dict
    answer: str
    version: str
    names: dict[str, str]

    def brief(self):
        return "Here is my home profile. " + ". ".join(
            f"{topic.capitalize()} is {self.target[topic].lower()}" for topic in TOPICS
        ) + "."


def _clues(planet):
    atmosphere, temperature, density, orbit = PLANET_FACTS[planet]
    years = orbit / 365.25
    return {
        "atmosphere": atmosphere,
        "temperature": ("Cold", "Warm", "Hot")[bisect_right((0, 100), temperature)],
        "density": ("Low", "Medium", "High")[bisect_right((1000, 3000), density)],
        "orbit": ("Short", "Medium", "Long", "Longer", "Longest")[bisect_right((1, 10, 30, 100), years)],
    }


def _diverse_trio(profiles):
    for left, right in combinations(profiles, 2):
        if sum(left[topic] != right[topic] for topic in TOPICS) < 2:
            return False
    return all(len({profile[topic] for profile in profiles}) > 1 for topic in TOPICS)


def make_planets(seed=0):
    rng = random.Random(seed)
    profiles = {planet: _clues(planet) for planet in PLANET_FACTS}
    trios = [trio for trio in combinations(profiles, 3)
             if _diverse_trio(tuple(profiles[planet] for planet in trio))]
    names = dict(zip("ABC", rng.sample(rng.choice(trios), k=3)))
    answer = rng.choice("ABC")
    candidates = {letter: profiles[planet] for letter, planet in names.items()}
    return PlanetPuzzle(candidates, candidates[answer].copy(), answer, "solar-system-v3", names)
