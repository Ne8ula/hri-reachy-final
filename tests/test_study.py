import json
import re
import tempfile
import time
import unittest
from itertools import combinations
from pathlib import Path
from threading import Event

from analyze_trials import analyze, read_trial, summarize, trial_rows
from astrobot import keyboard_action
from astrobot_play import PlayerSession, RADIO_INTRO
from game import Speak, Stage
from planets import CATALOG, TOPICS, card_facts, make_planets, make_planet_rounds
from simulate_pilot import SimulationClock, scripted_trial
from study import StudySession, TrialLog, opening_dialogue
from tests.guide_support import finish_guide


class StudyTests(unittest.TestCase):
    def new_session(self, condition="guided"):
        self.events = []
        self.clock = SimulationClock()
        return StudySession(condition=condition, seed=11, record=self.events.append, clock=self.clock)

    def to_planets(self, s):
        s.start()
        s.handle("answer", (s.planet.answer,))

    def test_scripted_flight_completes_both_rounds(self):
        s=self.new_session()
        scripted_trial(s,"recover",self.clock)
        self.assertEqual(s.stage,Stage.RESULTS)

    def test_mission_two_shortcut_completes_directly_with_congratulations(self):
        session = self.new_session()
        introduction = session.start(mission=2)
        self.assertEqual(session.stage, Stage.MISSION_2)
        self.assertEqual(introduction, [Speak(session.opening_story())])
        response = session.handle("choose", (session.planet.answer,))
        self.assertEqual(session.stage, Stage.RESULTS)
        self.assertIn("Congratulations", response[-1].text)
        self.assertNotIn("both missions", response[-1].text.lower())
        self.assertFalse(any(event.get("mission") == 1 for event in self.events))
        self.assertEqual(self.events[-1]["followup_total"], 0)

    def test_deals_are_disjoint_and_both_rounds_can_target_every_world(self):
        targets = [set(), set()]
        for seed in range(500):
            a, b = make_planet_rounds(seed)
            self.assertTrue(set(a.names.values()).isdisjoint(b.names.values()))
            self.assertEqual((a, b), make_planet_rounds(seed))
            for index, puzzle in enumerate((a, b)):
                name = puzzle.names[puzzle.answer]
                targets[index].add(name)
                self.assertNotIn(name, puzzle.brief())
                self.assertNotRegex(puzzle.brief(), r"\d")
        self.assertEqual(targets, [set(CATALOG), set(CATALOG)])

    def test_qr_planet_card_debounce_and_release(self):
        import cv2
        import numpy as np
        from astro_cards import CardScanner
        scanner=CardScanner()
        qr=cv2.QRCodeEncoder_create().encode("ASTROBOT:A")
        qr=cv2.copyMakeBorder(qr,6,6,6,6,cv2.BORDER_CONSTANT,value=255)
        frame=cv2.resize(qr,(450,450),interpolation=cv2.INTER_NEAREST)
        actions=[]
        for _ in range(6):actions.extend(scanner.scan(frame))
        self.assertEqual(len(actions),1)
        self.assertEqual((actions[0].command,actions[0].answers),("answer",("A",)))
        for _ in range(3):scanner.scan(np.full_like(frame,255))
        actions=[]
        for _ in range(3):actions.extend(scanner.scan(frame))
        self.assertEqual(len(actions),1)

    def test_invalid_configuration(self):
        with self.assertRaises(ValueError):
            StudySession(condition="typo")

    def test_one_matching_planet_and_distinct_seeded_names(self):
        assignments = set()
        for seed in range(50):
            puzzle = make_planets(seed)
            matches = [letter for letter, values in puzzle.candidates.items() if values == puzzle.target]
            self.assertEqual(matches, [puzzle.answer])
            self.assertEqual(len(set(puzzle.names.values())), 3)
            self.assertEqual(puzzle.names, make_planets(seed).names)
            for clues in puzzle.candidates.values():
                self.assertTrue(all(value.isalpha() for value in clues.values()))
            for left, right in combinations(puzzle.candidates.values(), 2):
                self.assertGreaterEqual(sum(left[topic] != right[topic] for topic in TOPICS), 2)
            for topic in TOPICS:
                self.assertGreater(len({clues[topic] for clues in puzzle.candidates.values()}), 1)
            assignments.add(frozenset(puzzle.names.values()))
        self.assertGreater(len(assignments), 1)

    def test_round_transition_resets_hints_attempts_and_story(self):
        s = self.new_session()
        opening = s.start()
        self.assertEqual(opening[0].text, CATALOG[s.planet.names[s.planet.answer]]["arrival_story"])
        s.handle("help")
        self.assertEqual(s.handle("replay"), opening)
        s.handle("answer", ("A", "B"))
        self.assertEqual(s.planet_attempts, 0)
        wrong = next(letter for letter in "ABC" if letter != s.planet.answer)
        s.handle("answer", (wrong,))
        s.handle("answer", (s.planet.answer,))
        self.assertEqual(s.stage, Stage.MISSION_2)
        self.assertEqual((s.inspected, s.planet_attempts, s.planet_replays), (set(), 0, 0))
        self.assertEqual(s.handle("replay")[0].text, CATALOG[s.planet.names[s.planet.answer]]["story"])
        s.handle("answer", (s.planet.answer,))
        self.assertEqual(s.stage, Stage.RESULTS)
        self.assertEqual([e["mission"] for e in self.events if e["event"].endswith("_completed")
                          and e.get("mission")], [1, 2])

    def test_guided_and_direct_disclosure_in_both_missions(self):
        for condition in ("guided","direct"):
            s=self.new_session(condition)
            scripted_trial(s,"recover",self.clock)
            feedback=[e for e in self.events if e["event"]=="feedback"]
            self.assertEqual(len(feedback),2)
            for event in feedback:
                self.assertEqual(bool(event.get("disclosed") or event.get("disclosed_slots")), condition=="direct")
            self.assertEqual(s.stage,Stage.RESULTS)

    def test_public_snapshot_has_complete_cards_before_any_hint(self):
        self.assertEqual(set(CATALOG), {"Mercury", "Venus", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune",
                                      "Ceres", "Pluto", "Haumea", "Makemake", "Eris"})
        targets = [make_planets(seed) for seed in range(500)]
        self.assertEqual({game.names[game.answer] for game in targets}, set(CATALOG))
        s = self.new_session()
        self.to_planets(s)
        view = PlayerSession._public_view(s)
        self.assertNotIn("answer", view)
        self.assertNotIn("target", view)
        self.assertEqual(view["names"], s.planet.names)
        for letter, name in view["names"].items():
            self.assertEqual(view["kinds"][letter], CATALOG[name]["kind"])
            self.assertEqual(view["candidates"][letter], card_facts(name))
            self.assertEqual(set(view["candidates"][letter]), set(TOPICS))
            self.assertTrue(view["models"][letter].endswith("/" + CATALOG[name]["model"]))
        s.handle("help")
        self.assertEqual(view["candidates"], PlayerSession._public_view(s)["candidates"])

    def test_planet_hints_reveal_one_new_property_and_replay_leaves_it_unchanged(self):
        session = self.new_session()
        session.start(mission=2)
        self.assertEqual(session.handle("replay"), [Speak(session.opening_story())])
        self.assertEqual(session.inspected, set())

        revealed = []
        for _ in TOPICS:
            hint = session.handle("help")
            topic, = session.inspected.difference(revealed)
            revealed.append(topic)
            self.assertEqual(len(hint), 1)
            self.assertIsInstance(hint[0], Speak)
            self.assertEqual(hint[0].text, session.planet.hint(topic))
            self.assertNotEqual(hint[0].text, session.planet.brief())
            self.assertEqual(session.handle("replay"), [Speak(session.opening_story())])
            self.assertEqual(session.inspected, set(revealed))

        self.assertEqual(set(revealed), set(TOPICS))
        session.handle("help")
        self.assertEqual(session.inspected, set(TOPICS))
        self.assertEqual([event["topic"] for event in self.events if event["event"] == "help_requested"], revealed)

        next_seed = StudySession(seed=session.seed + 1)
        next_seed.start(mission=2)
        self.assertNotEqual(session.planet_hint_order, next_seed.planet_hint_order)

    def test_abort_is_terminal_and_logged_once(self):
        s=self.new_session();s.start();s.end();s.end();s.handle("scan")
        self.assertEqual(sum(e["event"]=="trial_aborted" for e in self.events),1)
        self.assertEqual(s.planet_attempts, 0)

    def test_each_spoken_turn_is_one_or_two_sentences(self):
        seen = set()
        for seed in range(500):
            session = StudySession(seed=seed, condition="direct" if seed % 2 else "guided")
            cues = session.start()
            prewarmed = opening_dialogue(seed)
            for index in range(2):
                puzzle = session.planet
                name = puzzle.names[puzzle.answer]
                seen.add((index, name))
                opening = session.opening_story()
                self.assertEqual(prewarmed[index].text, opening)
                self.assertEqual(session.handle("replay")[0].text, opening)
                self.assertNotIn(name, opening)
                for _ in range(len(TOPICS) + 1):
                    cues.extend(session.handle("help"))
                cues.extend(session.handle("answer", ()))
                wrong = next(letter for letter in puzzle.names if letter != puzzle.answer)
                cues.extend(session.handle("answer", (wrong,)))
                cues.extend(session.handle("answer", (puzzle.answer,)))
            for cue in cues:
                if isinstance(cue, Speak):
                    for line in (cue.text, cue.spoken_text or cue.text):
                        sentences = re.findall(r"[.!?]+(?=\s|$)", line)
                        self.assertIn(len(sentences), (1, 2), line)
            if len(seen) == 2 * len(CATALOG):
                break
        self.assertEqual(len(seen), 2 * len(CATALOG))

    def test_double_start_rejected(self):
        s=self.new_session();s.start()
        with self.assertRaises(RuntimeError):s.start()

    def test_commands_parse(self):
        self.assertEqual(keyboard_action("choose b"),("choose",("B",)))

    def test_analysis_denominators_missing_and_disclosure(self):
        with tempfile.TemporaryDirectory() as d:
            paths=[]
            for scenario in ("recover","multiple_errors","aborted_round_two"):
                path=Path(d)/f"{scenario}.jsonl";paths.append(path)
                with TrialLog(path,condition="direct",seed=11,mode="scripted_simulation") as log:
                    clock=SimulationClock();s=StudySession(condition="direct",seed=11,clock=clock,record=log.record)
                    scripted_trial(s,scenario,clock)
            summary=analyze(paths,Path(d)/"analysis")
            m1=next(g for g in summary["groups"] if g["mission"]==1)
            m2=next(g for g in summary["groups"] if g["mission"]==2)
            self.assertEqual((m1["completed"],m1["followup_n"],m1["followup_correct"],m1["missing_followups"]),(3,0,0,0))
            self.assertIsNone(m1["followup_accuracy"])
            self.assertEqual((m2["completed"],m2["followup_n"],m2["missing_followups"]),(2,0,0))
            with self.assertRaises(ValueError):analyze(paths+[paths[0]],Path(d)/"duplicated")

    def test_existing_log_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"trial.jsonl"
            with TrialLog(p,condition="guided",seed=0,mode="terminal"):pass
            before=p.read_bytes()
            with self.assertRaises(FileExistsError):TrialLog(p,condition="guided",seed=0,mode="terminal")
            self.assertEqual(before,p.read_bytes())

    def test_corrupt_sequence_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"trial.jsonl"
            with TrialLog(p,condition="guided",seed=0,mode="terminal") as log:log.record({"event":"example"})
            lines=p.read_text().splitlines();event=json.loads(lines[1]);event["sequence"]=99
            p.write_text(lines[0]+"\n"+json.dumps(event))
            with self.assertRaises(ValueError):read_trial(p)

    def test_round_guides_hold_the_story_and_score_clock(self):
        from unittest.mock import Mock

        output = Mock(voice_status="Text", motion_interruptions=0)
        clock = SimulationClock()
        with tempfile.TemporaryDirectory() as folder:
            player = PlayerSession(output, log_dir=Path(folder), score_clock=clock)
            try:
                def wait_for(phase):
                    deadline = time.monotonic() + 3
                    while player.snapshot()["phase"] != phase and time.monotonic() < deadline:
                        time.sleep(.01)
                    self.assertEqual(player.snapshot()["phase"], phase)

                player.submit("start")
                for _ in range(2):
                    wait_for("tutorial")
                    opening = player.game.opening_story()
                    self.assertFalse(any(call.args[0] == opening for call in output.speak.call_args_list))
                    self.assertNotIn("opening", player.snapshot()["view"])
                    self.assertEqual(player.submit("help")[0], 409)
                    first = player.snapshot()["tutorial"]["token"]
                    player.submit("guide next", tutorial_token=first)
                    self.assertEqual(player.submit("guide next", tutorial_token=first)[0], 409)
                    current = player.snapshot()["tutorial"]["token"]
                    player.submit("guide back", tutorial_token=current)
                    self.assertNotEqual(player.snapshot()["tutorial"]["token"], first)
                    self.assertEqual(player.submit("guide next", tutorial_token=first)[0], 409)
                    clock.seconds += 600
                    finish_guide(player)
                    wait_for("playing")
                    self.assertEqual(sum(call.args[0] == opening for call in output.speak.call_args_list), 1)
                    player.submit(player.game.planet.answer)
                wait_for("complete")
                self.assertEqual([a["pace"] for a in player.snapshot()["score"]["awards"]], [20, 20])
            finally:
                player.close()

    def test_browser_restart_saves_abort(self):
        class Output:
            voice_status="Test output"
            def speak(self,*a):pass
            def feedback(self,*a):pass
        with tempfile.TemporaryDirectory() as d:
            player=PlayerSession(Output(),log_dir=Path(d),mode="terminal")
            try:
                self.assertEqual(player.submit("start")[0],200)
                finish_guide(player)
                deadline=time.monotonic()+3
                while player.snapshot()["phase"]=="busy" and time.monotonic()<deadline:time.sleep(.01)
                self.assertEqual(player.snapshot()["phase"],"playing")
                player.submit("restart")
                self.assertEqual(player.snapshot()["phase"],"ready")
            finally:player.close()
            events=read_trial(next(Path(d).glob("*.jsonl")))
            self.assertEqual(sum(e["event"]=="trial_aborted" for e in events),1)

    def test_browser_shortcut_switches_after_current_cue(self):
        cue_started, release_cue = Event(), Event()

        class Output:
            voice_status = "Test output"

            def speak(self, *_):
                cue_started.set()
                release_cue.wait(3)

        with tempfile.TemporaryDirectory() as directory:
            log_dir = Path(directory)
            player = PlayerSession(Output(), log_dir=log_dir)
            try:
                self.assertEqual(player.submit("game 1")[0], 200)
                finish_guide(player)
                self.assertTrue(cue_started.wait(3))
                self.assertEqual(player.submit("game 2")[0], 200)
                self.assertEqual(player.snapshot()["phase"], "restarting")
                release_cue.set()
                finish_guide(player)
                deadline = time.monotonic() + 3
                while player.snapshot()["phase"] != "playing" and time.monotonic() < deadline:
                    time.sleep(.01)
                state = player.snapshot()
                self.assertEqual((state["phase"], state["stage"]), ("playing", "mission_2"))
                self.assertEqual([len(facts) for facts in state["view"]["candidates"].values()], [4, 4, 4])
            finally:
                release_cue.set()
                player.close()

            logs = {events[0]["scenario"]: events for events in
                    (read_trial(path) for path in (log_dir / "shortcuts").glob("*.jsonl"))}
            self.assertEqual(logs["game_1_shortcut"][-1]["reason"], "game_shortcut")
            self.assertEqual(logs["game_2_shortcut"][1]["event"], "mission_2_started")

    def test_browser_pauses_at_cue_boundary_and_keeps_progress(self):
        speaking, release = Event(), Event()
        spoken = []

        class Output:
            voice_status = "Test output"

            def speak(self, text, _emotion):
                if text == RADIO_INTRO:
                    return
                spoken.append(text)
                speaking.set()
                release.wait(3)

        def await_phase(player, phase):
            deadline = time.monotonic() + 3
            while player.snapshot()["phase"] != phase and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(player.snapshot()["phase"], phase)

        with tempfile.TemporaryDirectory() as log_dir:
            player = PlayerSession(Output(), log_dir=log_dir)
            try:
                self.assertEqual(player.submit("start")[0], 200)
                finish_guide(player)
                self.assertTrue(speaking.wait(3))
                self.assertEqual(player.submit("pause")[0], 200)
                self.assertEqual(player.snapshot()["phase"], "pausing")
                release.set()
                await_phase(player, "paused")
                self.assertEqual(len(spoken), 1)
                self.assertEqual(player.submit("ready")[0], 409)

                self.assertEqual(player.submit("resume")[0], 200)
                await_phase(player, "playing")
                self.assertEqual(spoken.count(spoken[0]), 1)
                self.assertEqual(player.submit("replay")[0], 200)
                await_phase(player, "playing")
                answer = player.snapshot()["answer_slot"]
                self.assertEqual(answer, 1)
                self.assertEqual(player.submit("pause")[0], 200)
                await_phase(player, "paused")
                self.assertEqual(player.submit("A")[0], 409)
                self.assertEqual(player.submit("resume")[0], 200)
                self.assertEqual(player.snapshot()["answer_slot"], answer)
            finally:
                release.set()
                player.close()


if __name__=="__main__":unittest.main()
