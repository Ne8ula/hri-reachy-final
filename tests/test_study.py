import json
import re
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from analyze_trials import analyze, read_trial, summarize, trial_rows
from astrobot import keyboard_action, TerminalOutput
from astrobot_play import PlayerSession, RADIO_INTRO
from game import RESCUE_MESSAGE, ROUND_GUIDES, Speak, Stage
from planet_readings import FLIGHT_SETS, FUN_FACTS
from planets import CATALOG, TOPICS, card_facts, make_planets, make_planet_rounds, set_rounds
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
        self.assertEqual(introduction, [Speak(session.opening_story(), lead_effect="round")])
        response = session.handle("choose", (session.planet.answer,))
        self.assertEqual(session.stage, Stage.RESULTS)
        self.assertIn("Congratulations", response[-1].text)
        self.assertNotIn("both missions", response[-1].text.lower())
        self.assertFalse(any(event.get("mission") == 1 for event in self.events))
        self.assertEqual(self.events[-1]["followup_total"], 0)

    def test_four_flights_use_six_distinct_worlds_each(self):
        self.assertEqual(len(FLIGHT_SETS), 4)
        worlds, targets = set(), set()
        for index in range(4):
            first, second = set_rounds(index)
            self.assertTrue(set(first.names.values()).isdisjoint(second.names.values()))
            for puzzle in (first, second):
                worlds.update(puzzle.names.values())
                targets.add(puzzle.names[puzzle.answer])
        self.assertEqual(worlds, set(CATALOG))
        self.assertEqual(len(targets), 8)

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

    def test_seed_repeats_the_same_two_round_set(self):
        self.assertEqual(len({make_planets(seed).version for seed in range(100)}), 4)
        for seed in range(10):
            self.assertEqual(make_planet_rounds(seed), make_planet_rounds(seed))

    def test_round_transition_resets_hints_attempts_and_story(self):
        s = self.new_session()
        opening = s.start()
        self.assertEqual(opening[0].text, s.planet.brief())
        s.handle("help")
        self.assertEqual(s.handle("replay"), [Speak(opening[0].text)])
        s.handle("answer", ("A", "B"))
        self.assertEqual(s.planet_attempts, 0)
        wrong = next(letter for letter in "ABC" if letter != s.planet.answer)
        s.handle("answer", (wrong,))
        s.handle("answer", (s.planet.answer,))
        self.assertEqual(s.stage, Stage.MISSION_2)
        self.assertEqual((s.inspected, s.planet_attempts, s.planet_replays), ([], 0, 0))
        self.assertEqual(s.handle("replay")[0].text, s.planet.brief())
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

    def test_clues_in_order_and_replay_for_every_flight(self):
        for index in range(4):
            session = StudySession(set_index=index)
            session.start()
            for puzzle in session.rounds:
                opening, hints = puzzle.readings
                self.assertEqual(session.possible_worlds, set(puzzle.names.values()))
                for number, hint in enumerate(hints, 1):
                    self.assertEqual(session.handle("replay")[0].text, opening.text)
                    self.assertEqual(session.handle("help")[0].text, hint.text)
                    self.assertEqual(session.inspected, [h.topic for h in hints[:number]])
                    self.assertIn(puzzle.names[puzzle.answer], session.possible_worlds)
                    if number == 1:
                        self.assertGreaterEqual(len(session.possible_worlds), 2)
                    else:
                        self.assertEqual(len(session.possible_worlds), 2 if number == 2 else 1)
                self.assertIn("all four", session.handle("help")[0].text)
                session.handle("answer", (puzzle.answer,))

    def test_abort_is_terminal_and_logged_once(self):
        s=self.new_session();s.start();s.end();s.end();s.handle("scan")
        self.assertEqual(sum(e["event"]=="trial_aborted" for e in self.events),1)
        self.assertEqual(s.planet_attempts, 0)

    def test_compatible_guess_always_gives_only_the_next_clue_for_free(self):
        for index in range(4):
            for mission, puzzle in enumerate(set_rounds(index), 1):
                for count in range(3):
                    for letter, world in puzzle.names.items():
                        events = []
                        game = StudySession(set_index=index, record=events.append)
                        game.start(mission=mission)
                        for _ in range(count):
                            game.handle("help")
                        if letter == puzzle.answer or world not in game.possible_worlds:
                            continue
                        reply = game.handle("answer", (letter,))
                        self.assertEqual(reply[-1].text, puzzle.readings[1][count].text)
                        self.assertEqual(events[-1]["event"], "compatible_guess")
                        self.assertEqual(game.planet_attempts, 0)

    def test_each_spoken_turn_is_one_or_two_sentences(self):
        seen = set()
        for seed in range(30):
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
        self.assertEqual(len(seen), 8)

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

        output = Mock(voice=None, voice_status="Text", motion_interruptions=0)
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
                clock.seconds += 60
                self.assertEqual(player.snapshot()["seconds_left"], 240)
                finish_guide(player)
                wait_for("playing")
                self.assertEqual(sum(call.args[0] == opening for call in output.speak.call_args_list), 1)
                player.submit(player.game.planet.answer)
                wait_for("playing")
                self.assertEqual(player.snapshot()["stage"], "mission_2")
                player.submit(player.game.planet.answer)
                wait_for("complete")
                self.assertEqual([a["pace"] for a in player.snapshot()["score"]["awards"]], [20, 20])
            finally:
                player.close()

    def test_flight_countdown_spans_rounds_pauses_and_resets_for_next_crew(self):
        clock = SimulationClock()
        with tempfile.TemporaryDirectory() as folder:
            player = PlayerSession(TerminalOutput(fast=True), log_dir=Path(folder), score_clock=clock)
            def wait_for(phase):
                deadline = time.monotonic() + 4
                while player.snapshot()["phase"] != phase and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(player.snapshot()["phase"], phase)
            try:
                player.submit("start")
                finish_guide(player)
                wait_for("playing")
                clock.seconds += 65
                self.assertEqual(player.snapshot()["seconds_left"], 235)
                player.submit("pause")
                clock.seconds += 35
                self.assertEqual(player.snapshot()["seconds_left"], 235)
                player.submit("resume")
                player.submit(player.game.planet.answer)
                wait_for("playing")
                self.assertEqual(player.snapshot()["stage"], "mission_2")
                self.assertEqual(player.snapshot()["seconds_left"], 235)
                clock.seconds += 225
                self.assertEqual(player.snapshot()["seconds_left"], 10)
                player.submit(player.game.planet.answer)
                wait_for("complete")
                clock.seconds += 80
                self.assertEqual(player.snapshot()["seconds_left"], 10)
                second = player.snapshot()["score"]["awards"][1]
                self.assertEqual(second["completion"], 60)
                player.submit("restart")
                self.assertEqual(player.snapshot()["seconds_left"], 300)
            finally:
                player.close()

    def test_flight_clock_runs_during_speech_and_triggers_rescue(self):
        clock = SimulationClock()
        speaking, release, rescued = Event(), Event(), Event()
        class Output(TerminalOutput):
            def speak(self, text, emotion):
                if text == RESCUE_MESSAGE:
                    rescued.set()
                else:
                    speaking.set()
                    release.wait(4)
        with tempfile.TemporaryDirectory() as folder:
            player = PlayerSession(Output(fast=True), log_dir=Path(folder), score_clock=clock)
            try:
                player.submit("start")
                finish_guide(player)
                self.assertTrue(speaking.wait(2))
                clock.seconds = 119
                self.assertEqual(player.snapshot()["seconds_left"], 181)
                clock.seconds = 300
                self.assertEqual(player.submit("A")[0], 409)
                self.assertEqual(player.snapshot()["phase"], "rescued")
                release.set()
                self.assertTrue(rescued.wait(2))
                deadline = time.monotonic() + 2
                while player.snapshot()["rescue_pending"] and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(player.snapshot()["score"]["awards"], [])
                self.assertEqual(player.submit("restart")[0], 200)
                self.assertEqual(player.snapshot()["phase"], "ready")
                events = read_trial(next(Path(folder).glob("*.jsonl")))
                self.assertEqual(events[-1]["reason"], "flight_timeout")
            finally:
                release.set()
                player.close()

    def test_warning_pulses_once_per_threshold_and_expires_without_a_browser(self):
        clock = SimulationClock()
        rescued = Event()
        class Output(TerminalOutput):
            def speak(self, text, emotion):
                if text == RESCUE_MESSAGE:
                    rescued.set()
        with tempfile.TemporaryDirectory() as folder:
            output = Output(fast=True)
            player = PlayerSession(output, log_dir=Path(folder), score_clock=clock)
            try:
                player.submit("start")
                finish_guide(player)
                deadline = time.monotonic() + 2
                while player.snapshot()["phase"] != "playing" and time.monotonic() < deadline:
                    time.sleep(.01)
                with patch.object(output, "play_effect") as sound:
                    for i, second in enumerate((290, 294, 298), 1):
                        clock.seconds = second
                        deadline = time.monotonic() + 1
                        while sound.call_count < i and time.monotonic() < deadline:
                            time.sleep(.02)
                        self.assertEqual(sound.call_count, i)
                        self.assertEqual(sound.call_args.args, ("hint",))
                    clock.seconds = 299
                    self.assertEqual(player.snapshot()["seconds_left"], 1)
                    self.assertEqual(player.snapshot()["phase"], "playing")
                    clock.seconds = 300
                    self.assertTrue(rescued.wait(2))
                    self.assertEqual(sound.call_count, 3)
            finally:
                player.close()

    def test_projector_cycles_seven_short_facts_every_ten_seconds(self):
        self.assertEqual(len(set(FUN_FACTS)), 7)
        for fact in FUN_FACTS:
            self.assertRegex(fact, r"^[^.!?]+[.]$")
            self.assertLessEqual(len(fact.split()), 15)
        with tempfile.TemporaryDirectory() as folder:
            player = PlayerSession(TerminalOutput(fast=True), log_dir=Path(folder))
            try:
                self.assertNotIn("density_tip", player.snapshot()["view"])
                player.submit("start")
                finish_guide(player)
                deadline = time.monotonic() + 3
                while player.snapshot()["phase"] != "playing" and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(player.snapshot()["phase"], "playing")
                for tick in range(8):
                    for offset in (0, 9.99):
                        now = player.facts_started_at + 10 * tick + offset
                        with patch("astrobot_play.time.monotonic", return_value=now):
                            self.assertEqual(player.snapshot()["view"]["density_tip"], FUN_FACTS[tick % 7])
            finally:
                player.close()

    def test_launch_guide_advances_on_actual_speech_completion(self):
        from queue import Queue
        from threading import Semaphore

        started, finish = Queue(), Semaphore(0)
        captions = {caption for slides in ROUND_GUIDES.values() for _, caption in slides}

        class Output(TerminalOutput):
            def speak(self, text, emotion):
                if text in captions:
                    started.put(text)
                    finish.acquire(timeout=5)

        with tempfile.TemporaryDirectory() as folder:
            player = PlayerSession(Output(fast=True, voice=object()), log_dir=Path(folder))
            try:
                player.submit("start")
                for step, (title, caption) in enumerate(ROUND_GUIDES[1], 1):
                    self.assertEqual(started.get(timeout=4), caption)
                    info = player.snapshot()["tutorial"]
                    self.assertEqual((info["step"], info["title"], info["caption"]), (step, title, caption))
                    self.assertNotIn("duration", info)
                    self.assertEqual(player.submit("A")[0], 409)
                    if step == 1:
                        player.submit("pause")
                        finish.release()
                        deadline = time.monotonic() + 2
                        while player.snapshot()["phase"] != "paused" and time.monotonic() < deadline:
                            time.sleep(.01)
                        self.assertEqual(player.snapshot()["phase"], "paused")
                        player.submit("resume")
                        self.assertEqual(started.get(timeout=2), caption)
                    finish.release()
                deadline = time.monotonic() + 3
                while player.snapshot()["phase"] != "playing" and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertEqual(player.snapshot()["phase"], "playing")
            finally:
                finish.release()
                player.close()

    def test_browser_restart_saves_abort(self):
        class Output(TerminalOutput):
            voice_status="Test output"
            def speak(self,*a):pass
            def feedback(self,*a):pass
        with tempfile.TemporaryDirectory() as d:
            player=PlayerSession(Output(fast=True),log_dir=Path(d),mode="terminal")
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

        class Output(TerminalOutput):
            voice_status = "Test output"

            def speak(self, *_):
                cue_started.set()
                release_cue.wait(3)

        with tempfile.TemporaryDirectory() as directory:
            log_dir = Path(directory)
            player = PlayerSession(Output(fast=True), log_dir=log_dir)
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

        class Output(TerminalOutput):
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
            player = PlayerSession(Output(fast=True), log_dir=log_dir)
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
