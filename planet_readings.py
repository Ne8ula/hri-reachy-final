"""Card facts and spoken evidence for the twelve classroom worlds."""

from dataclasses import dataclass

CARD_ROWS = {
    "Mercury": ("Almost no air", "Hot days, icy nights", "Rock, big iron center", "88 days"),
    "Venus": ("Thick clouds", "Hot day and night", "Rock and metal", "225 days"),
    "Mars": ("Thin, dusty air", "Mostly cold", "Rock and metal", "2 years"),
    "Jupiter": ("Thick clouds, giant red storm", "Freezing clouds", "Mostly gas", "12 years"),
    "Saturn": ("Thick, windy clouds", "Freezing clouds", "Mostly gas, less dense than water", "29 years"),
    "Uranus": ("Thick, windy clouds", "Freezing clouds, years of polar sunlight", "Ice deep inside, rocky center", "84 years"),
    "Neptune": ("Thick clouds, winds faster than jets", "Freezing clouds", "Ice deep inside, rocky center", "165 years"),
    "Ceres": ("Almost no air", "Cold, ice underground", "Rock, ice, salty spots", "4½ years"),
    "Pluto": ("Thin air", "Cold, rivers of nitrogen ice", "Rock and ice", "250 years"),
    "Haumea": ("Little or no air", "Icy even in sunlight", "Egg-shaped rock covered in ice", "285 years"),
    "Makemake": ("Little or no air", "Cold, methane frost", "Likely rock and ice", "310 years"),
    "Eris": ("Thin air may freeze", "Deeply frozen", "Rock and ice", "560 years"),
}

FUN_FACTS = (
    "An iron ball weighs more than an ice ball the same size.",
    "A world can spin many times during one trip around the Sun.",
    "A parachute needs air to slow a spacecraft down.",
    "A thick blanket of carbon dioxide can keep a planet hot overnight.",
    "Worlds farther from the Sun take longer to circle it.",
    "A gas giant can have freezing clouds above a blazing hot center.",
    "One year means one trip around the Sun, measured here in Earth days or years.",
)


@dataclass(frozen=True)
class Reading:
    topic: str
    text: str
    worlds: frozenset[str]


def reading(topic, worlds, text):
    return Reading(topic, text, frozenset(worlds.split()))



# These sets describe the evidence a student can actually find on the cards.
ICE = reading("density", "Mercury Ceres Pluto Haumea Makemake Eris", "My scanner found ice on or under the ground.")
BIRTHDAY = reading("orbit", "Mars Ceres Jupiter Saturn Uranus Neptune Pluto Haumea Makemake Eris",
                   "On Earth, I’d have a birthday before this world finished one lap around the Sun.")
FREEZING = reading("temperature", "Mercury Mars Ceres Jupiter Saturn Uranus Neptune Pluto Haumea Makemake Eris",
                   "It gets cold enough here to freeze water.")
TEN_YEARS = reading("orbit", "Jupiter Saturn Uranus Neptune Pluto Haumea Makemake Eris",
                    "Ten Earth years went by, and my world was still on the same lap.")
HOT = reading("temperature", "Venus Mercury", "The ground gets scorching hot in the sunshine.")
SHORT_YEAR = reading("orbit", "Mercury Venus Mars Ceres", "My world finishes a lap around the Sun in under five Earth years.")
CLOUDS = reading("atmosphere", "Venus Jupiter Saturn Uranus Neptune", "I had to fly through thick clouds to see what was below.")
GROUND = reading("density", "Mercury Venus Mars Ceres Pluto Haumea Makemake Eris", "I found solid ground where I could park my ship.")

SIGNATURES = {
    "Haumea": ("density", "From my ship, this world looks like a spinning egg."),
    "Makemake": ("temperature", "I found frost made of methane on the ground."),
    "Venus": ("temperature", "I waited until midnight, but the ground was still scorching hot."),
    "Pluto": ("temperature", "I found a slow river of ice made from nitrogen."),
    "Jupiter": ("atmosphere", "I spotted a giant red storm swirling below my ship."),
    "Ceres": ("density", "Those bright spots in the rock turned out to be salt."),
    "Neptune": ("atmosphere", "A cloud here could race a jet and win."),
    "Mercury": ("temperature", "My boots would bake here by day and freeze here at night."),
}

# Each row gives the A/B/C cards, target, then the two shared clues in delivery order.
FLIGHT_SETS = (
    ((("Haumea", "Ceres", "Mercury"), "Haumea", ICE, BIRTHDAY),
     (("Makemake", "Venus", "Jupiter"), "Makemake", FREEZING, TEN_YEARS)),
    ((("Mercury", "Venus", "Eris"), "Venus", HOT, SHORT_YEAR),
     (("Ceres", "Saturn", "Pluto"), "Pluto", ICE, BIRTHDAY)),
    ((("Neptune", "Jupiter", "Mars"), "Jupiter", CLOUDS, TEN_YEARS),
     (("Mercury", "Pluto", "Ceres"), "Ceres", ICE, BIRTHDAY)),
    ((("Uranus", "Neptune", "Venus"), "Neptune", FREEZING, TEN_YEARS),
     (("Mars", "Haumea", "Mercury"), "Mercury", GROUND, SHORT_YEAR)),
)

OPENINGS = ("Crew, my map went dark just as I reached this world. Where am I?",
            "Time to fly home, crew! Which of these three worlds is mine?")
