import sqlite3
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from planets import CATALOG, DATABASE, make_planets
from scoreboard import FlightScore, Scoreboard


class ScoreboardTests(unittest.TestCase):
    def test_each_four_crews_share_a_shuffle_with_no_repeat_at_the_boundary(self):
        with TemporaryDirectory() as folder:
            order = []
            for crew in range(20):
                board = Scoreboard(Path(folder), "Class")
                key = f"flight-{crew}"
                board.start(key, "", 1)
                index = board.assign_set(key, 14)
                self.assertEqual(board.assign_set(key, 99), index)
                order.append(index)
            for start in range(0, len(order), 4):
                self.assertEqual(set(order[start:start + 4]), {0, 1, 2, 3})
                if start:
                    self.assertNotEqual(order[start - 1], order[start])

    def test_only_decisions_and_delivered_hints_affect_bonuses(self):
        with TemporaryDirectory() as folder:
            board = Scoreboard(Path(folder), "club")
            now = [0]
            fast = FlightScore(board, "one", "Moons", 2, lambda: now[0])
            slow = FlightScore(board, "two", "Suns", 2, lambda: now[0])
            for flight, elapsed in [(fast, 10), (slow, 100)]:
                flight.time_decisions("mission_2")
                now[0] += elapsed
                flight.time_decisions()
                now[0] += 900  # Robot narration or facilitator pause.
                flight.record({"event": "replay", "mission": 2})
            slow.record({"event": "help_requested", "mission": 2})
            complete = {"event": "mission_2_completed", "mission": 2}
            a, b = fast.record(complete), slow.record(complete)
            self.assertEqual((a["decision_seconds"], b["decision_seconds"]), (10, 100))
            self.assertEqual(a["completion"], b["completion"])
            self.assertGreater(a["discovery"], b["discovery"])
            self.assertGreater(a["pace"], b["pace"])
            self.assertIsNone(slow.record(complete))
            reopened = Scoreboard(Path(folder), "club")
            self.assertEqual([r["crew"] for r in reopened.standings()], ["Moons", "Suns"])
            self.assertEqual(Scoreboard(Path(folder), "another class").standings(), [])
            self.assertEqual(FlightScore(reopened, "three", "", 1).crew, "Crew 03")

    def test_every_wrong_choice_counts_only_toward_its_own_round(self):
        with TemporaryDirectory() as folder:
            board = Scoreboard(Path(folder), "club")
            for misses in (0, 1, 2, 61, 100, 110):
                with self.subTest(misses=misses):
                    flight = FlightScore(board, str(misses), "Crew", 1)
                    first = flight.record({"event": "mission_1_completed", "mission": 1, "attempts": misses + 1})
                    self.assertEqual(first["points"], max(0, 100 - misses))
                    self.assertEqual(first["wrong_choices"], misses)
                    self.assertEqual(sum(first[k] for k in ("completion", "discovery", "pace")), first["points"])
                    second = flight.record({"event": "mission_2_completed", "mission": 2, "attempts": 2})
                    self.assertEqual(second["points"], 99)
                    standing = next(r for r in board.standings() if r["flight"] == flight.flight)
                    self.assertEqual(standing["points"], first["points"] + 99)

    def test_openings_are_qualitative_and_catalog_source_matches_database(self):
        with sqlite3.connect(":memory:") as copy:
            copy.executescript(DATABASE.with_name("catalog.sql").read_text(encoding="utf-8"))
            self.assertEqual(dict(copy.execute("SELECT name, story FROM planets")),
                             {name: row["story"] for name, row in CATALOG.items()})
        for seed in range(100):
            puzzle = make_planets(seed)
            self.assertNotRegex(puzzle.brief(), r"\d")
            self.assertNotIn(puzzle.names[puzzle.answer], puzzle.brief())
