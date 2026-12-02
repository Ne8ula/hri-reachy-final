"""Local classroom scoreboard. One flight is one team's run through the game."""

import sqlite3
import time
import random
from contextlib import closing
from planet_readings import FLIGHT_SETS


def mission_award(mission, hints, seconds, wrong_choices=0):
    independent = round(20 / (1 + hints * 0.5))
    pace = round(20 / (1 + seconds / 90))
    points = max(0, 60 + independent + pace - wrong_choices)
    # Apply misses to completion first. Keep the earned breakdown positive and additive.
    pace = min(pace, points)
    independent = min(independent, points - pace)
    return {"mission": mission, "completion": points - independent - pace, "discovery": independent,
            "pace": pace, "wrong_choices": wrong_choices, "points": points}


class FlightScore:
    """Time the intervals in which a crew can act, and award each completed mission once."""

    def __init__(self, board, flight, crew, first_mission, clock=time.monotonic):
        self.board, self.flight, self.clock = board, flight, clock
        self.crew = board.start(flight, crew, first_mission)
        self.decision_start = None
        self.seconds = {1: 0.0, 2: 0.0}
        self.hints = {1: 0, 2: 0}
        self.awards = []

    def time_decisions(self, stage=None):
        now = self.clock()
        if self.decision_start is not None:
            mission, start = self.decision_start
            self.seconds[mission] += now - start
            self.decision_start = None
        if stage in ("mission_1", "mission_2"):
            self.decision_start = (1 if stage == "mission_1" else 2, now)

    def record(self, event):
        mission = event.get("mission")
        if event["event"] == "help_requested":
            self.hints[mission] += 1
        if event["event"] not in ("mission_1_completed", "mission_2_completed"):
            return None
        if any(a["mission"] == mission for a in self.awards):
            return None
        # The completion attempt is correct. Every earlier accepted choice was a miss.
        wrong_choices = event.get("attempts", 1) - 1
        award = mission_award(mission, self.hints[mission], self.seconds[mission], wrong_choices)
        self.board.award(self.flight, mission, award["points"])
        self.awards.append(award)
        return {"event": "points_earned", **award, "session": self.board.session,
                "hints": self.hints[mission], "decision_seconds": round(self.seconds[mission], 2)}


class Scoreboard:
    def __init__(self, folder, session):
        self.path = folder / "scoreboard.sqlite3"
        self.session = session

    def start(self, flight, callsign, first_mission):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS flights (
                flight TEXT PRIMARY KEY, session TEXT NOT NULL, crew TEXT NOT NULL,
                first_mission INTEGER NOT NULL, rhythm INTEGER, planet INTEGER)""")
            db.execute("BEGIN IMMEDIATE")
            if not callsign:
                count, = db.execute("SELECT count(*) FROM flights WHERE session=?", (self.session,)).fetchone()
                callsign = f"Crew {count + 1:02d}"
            db.execute("INSERT INTO flights VALUES (?, ?, ?, ?, NULL, NULL)",
                       (flight, self.session, callsign, first_mission))
        return callsign

    def award(self, flight, mission, points):
        column = {1: "rhythm", 2: "planet"}[mission]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(f"UPDATE flights SET {column}=? WHERE flight=? AND session=? AND {column} IS NULL",
                       (points, flight, self.session))

    def assign_set(self, flight, seed):
        """Deal without replacement per session, including after reopening its scoreboard."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("""CREATE TABLE IF NOT EXISTS flight_sets (
                flight TEXT PRIMARY KEY, session TEXT NOT NULL, set_index INTEGER NOT NULL)""")
            existing = db.execute("SELECT set_index FROM flight_sets WHERE flight=?", (flight,)).fetchone()
            if existing:
                return existing[0]
            history = [row[0] for row in db.execute(
                "SELECT set_index FROM flight_sets WHERE session=? ORDER BY rowid", (self.session,))]
            choices = list(range(len(FLIGHT_SETS)))
            used = len(history) % len(choices)
            if history:
                excluded = history[-used:] if used else history[-1:]
                choices = [index for index in choices if index not in excluded]
            rng = random.Random(f"{seed}/{len(history)}" if history else seed)
            index = rng.choice(choices)
            db.execute("INSERT INTO flight_sets VALUES (?, ?, ?)", (flight, self.session, index))
            return index

    def standings(self):
        if not self.path.exists():
            return []
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute("""SELECT flight, crew, first_mission, planet IS NOT NULL AS finished,
                       COALESCE(rhythm, 0) + COALESCE(planet, 0) AS points
                FROM flights WHERE session=? ORDER BY first_mission, finished DESC, points DESC, rowid""",
                              (self.session,))
            return [dict(row) for row in rows]
