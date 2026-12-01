"""Card facts and spoken evidence for the twelve classroom worlds."""

from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations


CARD_ROWS = {
    # Atmosphere, temperature, average density and composition, one local year.
    "Mercury": ("Almost airless", "Scorching days, icy nights", "Dense rock, huge iron core", "88 Earth days"),
    "Venus": ("Stifling carbon dioxide. About 90× Earth’s surface pressure.", "Scorching, even at night", "Dense rock and metal", "225 Earth days"),
    "Mars": ("Thin, dusty carbon dioxide", "Mostly freezing, sometimes mild", "Rock over a metal core", "Nearly 2 Earth years"),
    "Jupiter": ("Deep gas layers. A storm wider than Earth.", "Frigid upper clouds", "Hydrogen and helium. Denser than water.", "About 12 Earth years"),
    "Saturn": ("Deep, windswept gas layers", "Frigid upper clouds", "Hydrogen and helium. Less dense than water.", "About 29 Earth years"),
    "Uranus": ("Windy air with methane", "Frigid upper clouds", "Ice-rich interior, rocky core", "84 Earth years. Sideways tilt, decades of polar daylight."),
    "Neptune": ("Methane clouds. Winds faster than jets.", "Frigid upper clouds", "Ice-rich interior, rocky core", "About 165 Earth years"),
    "Ceres": ("Barely any air. Traces of water vapor.", "Bitterly cold, icy underground", "Rock and ice. Salt in craters.", "About 4½ Earth years"),
    "Pluto": ("Thin nitrogen air", "Frigid, with nitrogen glaciers", "Rock mixed with lighter ice", "About 250 Earth years"),
    "Haumea": ("No thick atmosphere detected", "Icy, even in sunlight", "Ice-covered rock, stretched by spin", "About 285 Earth years"),
    "Makemake": ("Traces of methane", "Frigid, with methane frost", "Likely rock and ice", "About 310 Earth years"),
    "Eris": ("Sparse air that may freeze", "Deeply frozen", "Dense rock mixed with ice", "About 560 Earth years"),
}

DENSITY_TIP = ("Rock and metal pack a lot of mass into a small space. Even giant planets can have a lower "
               "average density because so much of their mass comes from light gases or ice-rich material.")


@dataclass(frozen=True)
class Reading:
    topic: str
    text: str
    worlds: frozenset[str]


def reading(topic, worlds, text):
    return Reading(topic, text, frozenset(worlds.split()))


ROCK = "Mercury Venus Mars"
GIANTS = "Jupiter Saturn Uranus Neptune"
DWARFS = "Ceres Pluto Haumea Makemake Eris"
COLD = "Mars " + GIANTS + " " + DWARFS
THIN = "Mercury Mars " + DWARFS

# The second sentence is an observation that still fits two cards in the deal.
OPENINGS = (
    reading("temperature", "Mars " + GIANTS, "Ice crept across my sealed water bottle while the wind swung it from its strap."),
    reading("atmosphere", "Mercury " + DWARFS, "My landing plan had a parachute, until I saw how little air there was to catch it."),
    reading("density", ROCK, "My scan shows layers of rock around a metal core."),
    reading("orbit", "Mercury Venus Mars Ceres", "My flight log shows that this world takes less than five Earth years to go around the Sun."),
    reading("orbit", "Mercury Venus Mars Ceres Jupiter Saturn", "I checked my telescope log and found that one trip around the Sun takes less than thirty Earth years here."),
    reading("orbit", GIANTS + " Pluto Haumea Makemake Eris", "Ten Earth years went by, and this world still hadn’t finished one trip around the Sun."),
    reading("temperature", "Mercury Venus", "I set a metal lunchbox in the sunshine and soon needed my insulated glove to pick it up."),
    reading("atmosphere", "Venus " + GIANTS, "As I descended through the thick atmosphere, my pressure gauge kept climbing."),
    reading("temperature", COLD, "I packed water for the trip, but at the usual temperature here I’d be unpacking ice."),
    reading("temperature", "Mercury " + COLD, "In one spot, my thermometer dropped well below freezing."),
    reading("density", GIANTS + " " + DWARFS, "My scanner found that gas or ice makes up a big part of this world."),
)

SHARED_HINTS = (
    reading("density", ROCK + " " + DWARFS, "I can set my lander down on solid ground here and chip a sample from the surface."),
    reading("temperature", "Mercury " + COLD, "My water tank needs insulation here because temperatures can drop far below freezing."),
    reading("atmosphere", THIN, "I packed landing engines because a parachute alone can’t slow my spacecraft enough in air this thin."),
    reading("atmosphere", "Venus " + GIANTS, "I reached Earth’s sea-level air pressure while I was still descending, and the pressure kept climbing."),
    reading("atmosphere", "Mars Venus", "My air sampler filled up mostly with carbon dioxide, the same gas that puts the fizz in soda."),
    reading("atmosphere", GIANTS, "I could descend through layer after layer of clouds here without finding a solid place to park."),
    reading("temperature", COLD, "The usual cold here would freeze the water in my sample box. I packed a heater to keep it liquid."),
    reading("temperature", "Mercury Venus", "I landed in daylight, when the ground here is scorching hot."),
    reading("temperature", GIANTS, "I’m up in the frigid clouds, where a droplet of water would freeze into an ice crystal."),
    reading("density", ROCK, "Beneath my lander, this world is made mostly of rock and metal."),
    reading("density", GIANTS + " " + DWARFS, "Look for hydrogen and helium, or for ice, among the main materials in my world."),
    reading("density", DWARFS, "My readings point to a mix of rock and ice."),
    reading("density", "Jupiter Saturn", "This enormous world is mostly hydrogen and helium, the two lightest elements."),
    reading("density", "Uranus Neptune", "My scan reaches through an ice-rich interior to a rocky core."),
    reading("orbit", "Mercury Venus", "One trip around the Sun here takes less than one Earth year."),
    reading("orbit", "Mercury Venus Mars Ceres", "Five Earth years gave me enough time to follow this world all the way around the Sun."),
    reading("orbit", GIANTS + " Pluto Haumea Makemake Eris", "After ten Earth years, this world is still partway through one trip around the Sun."),
    reading("orbit", "Mars Ceres " + GIANTS + " Pluto Haumea Makemake Eris", "I could spend an entire Earth year here and still be partway through my first trip around the Sun."),
    reading("orbit", "Mercury Venus Mars Ceres Jupiter Saturn Uranus", "One trip around the Sun here takes less than a hundred Earth years."),
    reading("orbit", "Neptune Pluto Haumea Makemake Eris", "Imagine someone marked this world’s position on a star map a hundred Earth years ago. Since then, it still hasn’t finished one trip around the Sun."),
)

# Late clues can give away a world. Each has a detail visible on its card.
SIGNATURES = (
    reading("density", "Mercury", "My scan shows a huge iron core beneath the rocky surface."),
    reading("atmosphere", "Venus", "My gauge reads about ninety times Earth’s air pressure at the surface."),
    reading("atmosphere", "Mars", "A gust sent dust skittering past my wheels, but the air was so thin my landing parachute needed help from rockets."),
    reading("atmosphere", "Jupiter", "I tried to fit one spinning storm into my camera frame. The storm alone was wide enough to fit Earth inside."),
    reading("density", "Saturn", "My instruments show that this planet is mostly hydrogen and helium. Its average density is lower than water’s."),
    reading("orbit", "Uranus", "Pitch a tent at the summer pole and you could wait decades for sunset, because this planet goes around the Sun tipped on its side."),
    reading("atmosphere", "Neptune", "Picture a jet airliner racing a cloud across my sky. A gust here can carry the cloud past the jet."),
    reading("density", "Ceres", "The bright patches in some craters look like snow from above. Up close you’d find salt left behind by salty water."),
    reading("temperature", "Pluto", "Imagine a glacier creeping down a slope, but the ice is frozen nitrogen. That’s the same stuff that fills most of the air in your classroom."),
    reading("density", "Haumea", "From my ship I saw a stretched-out world. Its rocky body is covered in ice and spins very fast."),
    reading("temperature", "Makemake", "Some of the frozen grains here may be methane pellets as big as peas. Back on Earth that methane would be gas."),
    reading("atmosphere", "Eris", "As this world travels farther from the Sun, it can get so cold that parts of its thin atmosphere may freeze onto the ground."),
)

YEAR_HINTS = {
    "Mercury": "One trip around the Sun takes just eighty-eight Earth days here. That’s about the length of a summer break.",
    "Venus": "My local year lasts about two hundred and twenty-five Earth days, so I’d need a new calendar well before December on Earth.",
    "Mars": "A baby born on Earth could be learning to walk by the time this world finished one orbit, almost two Earth years later.",
    "Jupiter": "One trip around the Sun takes about twelve Earth years here.",
    "Saturn": "One lap takes about twenty-nine Earth years. A student who started a telescope log here could be showing it to their own kids by the end.",
    "Uranus": "If you started watching this world as a teenager, you’d be close to a hundred by the end of its eighty-four-year orbit.",
    "Neptune": "One local birthday candle stands for about a hundred and sixty-five Earth years.",
    "Ceres": "My flight log shows about four and a half Earth years for one trip around the Sun.",
    "Pluto": "If I wrote the first entry in a local yearbook today, the last entry would come about two hundred and fifty Earth years later.",
    "Haumea": "One lap around the Sun takes about two hundred and eighty-five Earth years here.",
    "Makemake": "One trip around the Sun takes about three hundred and ten Earth years here.",
    "Eris": "Imagine keeping one calendar for about five hundred and sixty Earth years. Here, that marks a single year.",
}

# A second close-up keeps the last hint concrete even when an early clue
# already used the orbital period or the topic of the world's signature.
CLOSE_UPS = (
    reading("temperature", "Mercury", "The same landing pad can bake in the sunshine and turn icy after dark."),
    reading("temperature", "Venus", "I waited until midnight to fix my landing gear. The ground was still scorching hot."),
    reading("temperature", "Mars", "I usually have to scrape ice off my equipment, but a mild afternoon here can get warm enough for it to thaw."),
    reading("temperature", GIANTS, "My thermometer dropped far below freezing in the upper clouds."),
    reading("temperature", "Ceres", "It’s bitterly cold on the surface, and there’s water ice tucked beneath the soil."),
    reading("atmosphere", "Pluto", "Above the frozen ground I found a thin blanket of nitrogen, the same gas that makes up most of Earth’s air."),
    reading("temperature", "Haumea", "Even in sunlight the water ice on this fast-spinning world stays frozen."),
    reading("atmosphere", "Makemake", "Astronomers picked up the signal of methane gas above this frosty world. They’re still working out how far it spreads."),
    reading("temperature", "Eris", "The surface stays deeply frozen even on the warmer part of this world’s long trip around the Sun."),
)

@lru_cache(maxsize=512)
def round_readings(orbit_order, target, visiting):
    deal = frozenset(orbit_order)
    shared = [h for h in SHARED_HINTS if target in h.worlds and len(deal & h.worlds) >= 2]
    signature = next(h for h in SIGNATURES if target in h.worlds)
    year = reading("orbit", target, YEAR_HINTS[target])
    close_up = next(h for h in CLOSE_UPS if target in h.worlds)
    details = [signature, year, close_up] + [h for h in SHARED_HINTS if target in h.worlds]
    best = None
    best_score = None
    for opening in OPENINGS:
        compatible = deal & opening.worlds
        if target not in compatible or len(compatible) < 2:
            continue
        for first, second in permutations(shared, 2):
            if first.topic == second.topic or len(compatible & first.worlds) < 2:
                continue
            remaining = {"atmosphere", "temperature", "density", "orbit"} - {first.topic, second.topic}
            for third in details:
                if third.topic not in remaining or len(deal & third.worlds) != 1:
                    continue
                fourth = min((h for h in details if h.topic in remaining and h.topic != third.topic),
                             key=lambda h: (len(deal & h.worlds), len(h.worlds)), default=None)
                if fourth is None or len(deal & fourth.worlds) != 1:
                    continue
                score = (len(compatible) == 2, len(deal & first.worlds) == 2,
                         len(deal & second.worlds) == 2, signature in (third, fourth),
                         sum(h in (signature, year, close_up) for h in (third, fourth)),
                         year in (third, fourth),
                         opening.topic not in (first.topic, second.topic),
                         opening.topic != first.topic, third == signature,
                         -len(first.worlds) - len(second.worlds))
                if best_score is None or score > best_score:
                    best_score = score
                    best = opening, (first, second, third, fourth)
    if best is None:
        raise ValueError(f"No fair clue sequence for {target} among {orbit_order}")
    opening, hints = best
    intro = "Here’s a moment from my trip." if visiting else "Let me tell you what it’s like back home."
    return Reading(opening.topic, f"{intro} {opening.text}", opening.worlds), hints
