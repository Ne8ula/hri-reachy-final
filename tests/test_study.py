import json
import tempfile
import time
import unittest
from pathlib import Path
from threading import Event

from analyze_trials import analyze, read_trial, summarize, trial_rows
from astrobot import keyboard_action
from astrobot_play import PlayerSession
from game import Game, Rate, Speak, Stage, make_signals
from planets import TOPICS, make_planets
from simulate_pilot import SimulationClock, scripted_trial
from study import StudySession, TrialLog


class StudyTests(unittest.TestCase):
    def new_session(self, condition="guided"):
        self.events = []
        self.clock = SimulationClock()
        return StudySession(condition=condition, seed=11, record=self.events.append, clock=self.clock)

    def to_followup(self, s):
        s.start()
        s.handle("scan")
        s.handle("scan")
        s.handle("submit", tuple(r.name for r in s.game.signals))

    def to_planets(self, s):
        self.to_followup(s)
        s.handle("answer", ("A",))
        s.handle("skip")

    def test_seed_matches_and_signal_balance(self):
        for count in (3, 6):
            self.assertEqual(make_signals(count, 11), make_signals(count, 11))
            for rate in Rate:
                self.assertEqual(make_signals(count, 11).count(rate), count//3)

    def test_six_signal_broadcast_completes_both_missions(self):
        s=self.new_session()
        s=StudySession(count=6,presentation="broadcast",seed=11,record=self.events.append,clock=self.clock)
        scripted_trial(s,"recover",self.clock)
        self.assertEqual(s.stage,Stage.RESULTS)

    def test_start_at_mission_two_completes_with_one_followup(self):
        session = self.new_session()
        introduction = session.start(mission=2)
        self.assertEqual(session.stage, Stage.MISSION_2)
        self.assertTrue(introduction[0].text.startswith("Mission 2"))
        for topic in ("atmosphere", "density"):
            session.handle("inspect", (topic,))
        session.handle("choose", (session.planet.answer, "atmosphere", "density"))
        session.handle("answer", (session.transfer_planet.answer,))
        session.handle("skip")
        self.assertEqual(session.stage, Stage.RESULTS)
        self.assertFalse(any(event.get("mission") == 1 for event in self.events))
        self.assertEqual(self.events[-1]["followup_total"], 1)

    def test_correct_code_can_go_to_rating_without_extra_rhythm(self):
        events = []
        session = StudySession(presentation="broadcast", skip_mission_1_followup=True,
                               record=events.append)
        session.start()
        response = session.handle("submit", tuple(rate.name for rate in session.game.signals))
        self.assertEqual(session.stage, Stage.RATING_1)
        self.assertTrue(any(isinstance(line, Speak) and "Navigation restored" in line.text
                            for line in response))
        self.assertFalse(any(event["event"] == "followup_started" for event in events))
        session.handle("rate", ("4",))
        self.assertEqual(session.stage, Stage.MISSION_2)
        self.assertTrue(any(event["event"] == "helpfulness_rating" and event["mission"] == 1
                            and event["value"] == 4 for event in events))

    def test_qr_planet_card_debounce_and_release(self):
        import cv2
        import numpy as np
        from astro_cards import CardScanner
        scanner=CardScanner()
        qr=cv2.QRCodeEncoder_create().encode("ASTROBOT:ATMOSPHERE")
        qr=cv2.copyMakeBorder(qr,6,6,6,6,cv2.BORDER_CONSTANT,value=255)
        frame=cv2.resize(qr,(450,450),interpolation=cv2.INTER_NEAREST)
        actions=[]
        for _ in range(6):actions.extend(scanner.scan(frame))
        self.assertEqual(len(actions),1)
        self.assertEqual((actions[0].command,actions[0].answers),("inspect",("atmosphere",)))
        for _ in range(3):scanner.scan(np.full_like(frame,255))
        actions=[]
        for _ in range(3):actions.extend(scanner.scan(frame))
        self.assertEqual(len(actions),1)

    def test_invalid_configuration(self):
        for count in (0, 1, 4, 7):
            with self.assertRaises(ValueError):
                make_signals(count)
        with self.assertRaises(ValueError):
            StudySession(condition="typo")
        with self.assertRaises(ValueError):
            Game((Rate.A, Rate.B, Rate.C), presentation="typo")

    def test_only_one_matching_planet_in_each_version(self):
        for seed in range(50):
            for transfer in (False, True):
                p = make_planets(seed, transfer=transfer)
                matches = [k for k,v in p.candidates.items() if v == p.target]
                self.assertEqual(matches, [p.answer])

    def test_invalid_mission_one_submission_does_not_count(self):
        s=self.new_session();s.start();s.handle("submit", ("A","B","C"))
        self.assertEqual(s.game.attempts, 0)
        s.handle("scan");s.handle("scan");s.handle("submit", ("D","B","C"))
        self.assertEqual(s.game.attempts, 0)

    def test_unheard_replay_rejected(self):
        s=self.new_session();s.start();s.handle("replay",slot=3)
        self.assertEqual(s.game.replays,0)

    def test_unaided_question_blocks_hints_replay_and_multiple_answers(self):
        s=self.new_session();self.to_followup(s)
        for command,answers in (("help",()),("replay",()),("inspect",("density",)),("answer",("A","B")),("answer",("",))):
            s.handle(command,answers)
            self.assertEqual(s.stage,Stage.FOLLOWUP_1)
        self.assertFalse(any(e["event"]=="followup_answer" for e in self.events))

    def test_followup_records_once_without_correctness_feedback(self):
        s=self.new_session();self.to_followup(s)
        response=s.handle("answer",(s.transfer_rate.name,))
        s.handle("answer",("B",))
        self.assertEqual(sum(e["event"]=="followup_answer" for e in self.events),1)
        self.assertFalse(any("correct" in e.text.lower() for e in response if isinstance(e,Speak)))

    def test_new_rhythm_differs_from_training(self):
        s=self.new_session()
        self.assertNotIn(s.transfer_interval, [r.interval for r in Rate])

    def test_rating_validation_and_skip(self):
        s=self.new_session();self.to_followup(s);s.handle("answer",("A",))
        s.handle("rate",("0",));self.assertEqual(s.stage,Stage.RATING_1)
        s.handle("rate",("5",));self.assertEqual(s.stage,Stage.MISSION_2)
        self.assertEqual(next(e["value"] for e in self.events if e["event"]=="helpfulness_rating"),5)

    def test_planet_requires_distinct_inspected_evidence(self):
        s=self.new_session();self.to_planets(s)
        for values in ((s.planet.answer,"atmosphere","density"),(s.planet.answer,"atmosphere","atmosphere")):
            s.handle("choose", values)
        self.assertEqual(s.planet_attempts,0)
        s.handle("inspect",("atmosphere",));s.handle("inspect",("density",))
        s.handle("choose",(s.planet.answer,"atmosphere","density"))
        self.assertEqual(s.stage,Stage.FOLLOWUP_2)

    def test_guided_and_direct_disclosure_in_both_missions(self):
        for condition in ("guided","direct"):
            s=self.new_session(condition)
            scripted_trial(s,"recover",self.clock)
            feedback=[e for e in self.events if e["event"]=="feedback"]
            self.assertEqual(len(feedback),2)
            for event in feedback:
                self.assertEqual(bool(event.get("disclosed") or event.get("disclosed_slots")), condition=="direct")
            self.assertEqual(s.stage,Stage.RESULTS)

    def test_card_selection_and_evidence(self):
        s=self.new_session();self.to_planets(s)
        for topic in TOPICS:s.handle("inspect",(topic,))
        s.handle("answer",(s.planet.answer,))
        self.assertEqual(s.planet_attempts,0)
        s.handle("evidence",("temperature","orbit"))
        self.assertEqual(s.stage,Stage.FOLLOWUP_2)

    def test_public_snapshot_hides_answers_and_unseen_clues(self):
        s=self.new_session();self.to_planets(s)
        view=PlayerSession._public_view(s)
        self.assertNotIn("answer",view)
        self.assertEqual(view["candidates"],dict(A={},B={},C={}))
        s.handle("inspect",("density",))
        view=PlayerSession._public_view(s)
        self.assertEqual(set(view["candidates"]["A"]),{"density"})

    def test_abort_is_terminal_and_logged_once(self):
        s=self.new_session();s.start();s.end();s.end();s.handle("scan")
        self.assertEqual(sum(e["event"]=="trial_aborted" for e in self.events),1)
        self.assertEqual(s.game.presented,{0})

    def test_double_start_rejected(self):
        s=self.new_session();s.start()
        with self.assertRaises(RuntimeError):s.start()

    def test_commands_parse(self):
        self.assertEqual(keyboard_action("choose b Atmosphere Density"),("choose",("B","atmosphere","density"),None))
        self.assertEqual(keyboard_action("evidence orbit density"),("evidence",("orbit","density"),None))

    def test_analysis_denominators_missing_and_disclosure(self):
        with tempfile.TemporaryDirectory() as d:
            paths=[]
            for scenario in ("recover","multiple_errors","aborted_followup"):
                path=Path(d)/f"{scenario}.jsonl";paths.append(path)
                with TrialLog(path,condition="direct",seed=11,mode="scripted_simulation") as log:
                    clock=SimulationClock();s=StudySession(condition="direct",seed=11,clock=clock,record=log.record)
                    scripted_trial(s,scenario,clock)
            summary=analyze(paths,Path(d)/"analysis")
            m2=next(g for g in summary["groups"] if g["mission"]==2)
            self.assertEqual((m2["completed"],m2["followup_n"],m2["followup_correct"],m2["missing_followups"]),(3,2,1,1))
            self.assertEqual(m2["followup_accuracy"],.5)
            self.assertEqual(m2["rating_n"],0)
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

    def test_browser_restart_saves_abort(self):
        class Output:
            voice_status="Test output"
            def speak(self,*a):pass
            def signal(self,*a):pass
            def feedback(self,*a):pass
        with tempfile.TemporaryDirectory() as d:
            player=PlayerSession(Output(),3,log_dir=Path(d),mode="terminal")
            try:
                self.assertEqual(player.submit("start")[0],200)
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
            player = PlayerSession(Output(), 3, log_dir=log_dir)
            try:
                self.assertEqual(player.submit("game 1")[0], 200)
                self.assertTrue(cue_started.wait(3))
                self.assertEqual(player.submit("game 2")[0], 200)
                self.assertEqual(player.snapshot()["phase"], "restarting")
                release_cue.set()
                deadline = time.monotonic() + 3
                while player.snapshot()["phase"] != "playing" and time.monotonic() < deadline:
                    time.sleep(.01)
                state = player.snapshot()
                self.assertEqual((state["phase"], state["stage"]), ("playing", "mission_2"))
                self.assertEqual(state["view"]["candidates"], {"A": {}, "B": {}, "C": {}})
                self.assertEqual(state["cues"], [])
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
                spoken.append(text)
                speaking.set()
                release.wait(3)

            def signal(self, *_):
                pass

        def await_phase(player, phase):
            deadline = time.monotonic() + 3
            while player.snapshot()["phase"] != phase and time.monotonic() < deadline:
                time.sleep(.01)
            self.assertEqual(player.snapshot()["phase"], phase)

        with tempfile.TemporaryDirectory() as log_dir:
            player = PlayerSession(Output(), 3, log_dir=log_dir, presentation="broadcast")
            try:
                self.assertEqual(player.submit("start")[0], 200)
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
                self.assertEqual(player.submit("ready")[0], 200)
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
