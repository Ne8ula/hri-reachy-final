import unittest
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tests.guide_support import finish_guide

import astrobot
import astrobot_play
from game import Emotion
from reachy_output import FACE_TRACKING_WEIGHT, ReachyOutput, _check_physical_robot, open_reachy


class HardwareLauncherTests(unittest.TestCase):
    def test_correct_planet_stays_on_projector_through_feedback(self):
        speaking, release = Event(), Event()

        class Output(astrobot_play.TerminalOutput):
            def speak(self, text, emotion):
                if "You found me on" in text:
                    speaking.set()
                    release.wait(3)

        with TemporaryDirectory() as log_dir, redirect_stdout(StringIO()):
            player = astrobot_play.PlayerSession(Output(fast=True), log_dir=log_dir, seed=11)
            try:
                self.assertEqual(player.submit("start")[0], 200)
                finish_guide(player)
                deadline = monotonic() + 3
                while player.snapshot()["phase"] != "playing" and monotonic() < deadline:
                    sleep(.01)
                answer = player.game.planet.answer
                self.assertEqual(player.submit(answer)[0], 200)
                self.assertTrue(speaking.wait(3))
                state = player.snapshot()
                self.assertEqual((state["phase"], state["stage"]), ("busy", "mission_1"))
                self.assertTrue(state["selection"]["correct"])
                self.assertEqual(state["selection"]["name"], state["view"]["names"][answer])
                self.assertEqual([len(facts) for facts in state["view"]["candidates"].values()], [4, 4, 4])
                release.set()
                deadline = monotonic() + 3
                while player.snapshot()["phase"] == "busy" and monotonic() < deadline:
                    sleep(.01)
                self.assertEqual(player.snapshot()["phase"], "playing")
            finally:
                release.set()
                player.close()

    def test_browser_physical_routes_and_log_mode(self):
        cases = (
            (["--local"], None, True, 8000, True),
            (["--host", "robot.local", "--robot-port", "9000"], "robot.local", False, 9000, True),
            (["--host", "robot.local", "--card-camera", "webcam"], "robot.local", False, 8000, False),
        )
        for flags, host, local, port, robot_camera in cases:
            with self.subTest(flags=flags), patch.object(astrobot_play, "ThreadingHTTPServer") as server_type:
                output = astrobot_play.TerminalOutput(fast=True)
                output.mini = Mock()
                with patch.object(astrobot_play, "open_reachy", return_value=nullcontext(output)) as connect, redirect_stdout(StringIO()):
                    astrobot_play.main(["--robot", *flags])
                connect.assert_called_once_with(host=host, local=local, port=port, sim=False,
                                                speech=True)
                server = server_type.return_value.__enter__.return_value
                self.assertIs(server.session.output, output)
                self.assertEqual(server.session.mode, "robot")
                state = server.session.snapshot()
                self.assertEqual(state["robot_camera"], robot_camera)
                self.assertEqual(state["camera"], not robot_camera)

    def test_robot_camera_reuses_the_hint_card_through_all_four_clues(self):
        import cv2
        import numpy as np

        from astro_cards import CardScanner

        code = cv2.QRCodeEncoder_create().encode("ASTROBOT:HELP")
        code = cv2.copyMakeBorder(code, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
        frame = cv2.resize(code, (300, 300), interpolation=cv2.INTER_NEAREST)
        output = astrobot_play.TerminalOutput(fast=True)
        blank = np.full_like(frame, 255)
        camera_frame = blank
        with TemporaryDirectory() as log_dir, redirect_stdout(StringIO()):
            player = astrobot_play.PlayerSession(output, CardScanner(),
                                                 log_dir=log_dir, robot_camera=lambda: camera_frame)
            try:
                self.assertEqual(player.submit("game 2")[0], 200)
                finish_guide(player)
                for expected in range(1, 5):
                    camera_frame = frame
                    deadline = monotonic() + 3
                    while len(player.snapshot()["view"].get("inspected", ())) < expected and monotonic() < deadline:
                        sleep(.01)
                    state = player.snapshot()
                    self.assertEqual(len(state["view"]["inspected"]), expected)
                    self.assertEqual({len(values) for values in state["view"]["candidates"].values()}, {4})
                    camera_frame = blank
                    sleep(.45)
                self.assertTrue(player.snapshot()["robot_camera_ready"])
            finally:
                player.close()

    def test_robot_can_accept_planet_cards_as_soon_as_the_story_finishes(self):
        output = astrobot_play.TerminalOutput(fast=True)
        with TemporaryDirectory() as log_dir, redirect_stdout(StringIO()):
            player = astrobot_play.PlayerSession(output, log_dir=log_dir)
            try:
                self.assertEqual(player.submit("start")[0], 200)
                finish_guide(player)
                deadline = monotonic() + 3
                while player.snapshot()["answer_slot"] is None and monotonic() < deadline:
                    sleep(.01)
                state = player.snapshot()
                self.assertEqual((state["stage"], state["answer_slot"]), ("mission_1", 1))
                self.assertEqual(player.submit("I’m ready to answer")[0], 400)
                self.assertEqual(player.submit("A", from_card=True)[0], 200)
            finally:
                player.close()

    def test_scan_uses_robot_and_round_effects_use_host(self):
        mini = Mock()
        mini.get_present_antenna_joint_positions.return_value = [-0.1, 0.1]
        output = ReachyOutput(mini, speech=False)
        with patch("sound_effects.time.sleep"), patch("reachy_output.play_host_sound", return_value=nullcontext()) as host:
            output.card_scanned()
            output.play_effect("round")
            output.play_effect("hint")
            output.feedback(False)
            output.feedback(True)
            output.play_effect("complete")
            output.effects_enabled = False
            output.card_scanned()
            output.feedback(True)
        paths = [Path(item.args[0]) for item in mini.media.play_sound.call_args_list]
        self.assertEqual([path.name for path in paths], ["scan.wav"])
        self.assertEqual([args.args[0].stem for args in host.call_args_list],
                         ["round", "hint", "retry", "correct", "complete"])
        self.assertTrue(all(path.is_file() for path in paths))
        self.assertEqual(mini.goto_target.call_count, 6)

    def test_mac_usb_launch_requires_detected_robot_speaker(self):
        mini = Mock()
        detect = Mock(return_value=None)
        sdk = {
            "reachy_mini": SimpleNamespace(ReachyMini=lambda **kwargs: nullcontext(mini)),
            "reachy_mini.media.device_detection": SimpleNamespace(get_audio_device=detect),
        }
        with patch.dict("sys.modules", sdk), patch("reachy_output._check_physical_robot"), \
                patch("reachy_output.sys.platform", "darwin"):
            with self.assertRaisesRegex(RuntimeError, "USB speaker was not detected"):
                with open_reachy(local=True, speech=False):
                    self.fail("Started a flight without Reachy's speaker")
        detect.assert_called_once_with("Sink")
        mini.goto_target.assert_not_called()

    def test_speech_continues_when_robot_motion_disconnects(self):
        mini = Mock()
        output = ReachyOutput(mini)
        with patch.object(output, "_express", side_effect=ConnectionError("socket lost")), \
                redirect_stderr(StringIO()):
            output._speak_clip("Navigation restored.", Emotion.CELEBRATING, Path("clip.wav"), .03)
        mini.media.play_sound.assert_called_once_with("clip.wav")
        mini.media.stop_playing.assert_not_called()
        self.assertEqual(output.motion_interruptions, 1)

    def test_physical_launch_requires_an_explicit_target(self):
        for launch in (astrobot.main, astrobot_play.main):
            with self.subTest(launch=launch), redirect_stderr(StringIO()) as error:
                with self.assertRaises(SystemExit) as result:
                    launch(["--robot"])
                self.assertEqual(result.exception.code, 2)
                self.assertIn("--robot requires --host", error.getvalue())
        with self.assertRaisesRegex(ValueError, "intended robot's address"):
            with open_reachy():
                self.fail("Opened a robot connection without an explicit target")

    def test_physical_session_centers_then_tracks_faces(self):
        head = object()
        antennas = [-0.1745, 0.1745]
        mini = Mock()
        mini.media.get_output_audio_samplerate.return_value = 16000
        sdk = {
            "reachy_mini": SimpleNamespace(ReachyMini=lambda **kwargs: nullcontext(mini)),
            "reachy_mini.reachy_mini": SimpleNamespace(
                INIT_HEAD_POSE=head, INIT_ANTENNAS_JOINT_POSITIONS=antennas,
            ),
        }
        with patch.dict("sys.modules", sdk), patch("reachy_output._check_physical_robot"), \
                patch("reachy_output._load_instruction_moves", return_value={}):
            with self.assertRaisesRegex(RuntimeError, "trial interrupted"):
                with open_reachy(host="robot.local", speech=False) as output:
                    self.assertEqual(output._rest_pose(), (head, antennas, 0.0))
                    raise RuntimeError("trial interrupted")

        self.assertEqual(mini.method_calls, [
            call.media.get_output_audio_samplerate(),
            call.goto_target(head=head, antennas=antennas, body_yaw=0.0, duration=2.5),
            call.start_head_tracking(weight=FACE_TRACKING_WEIGHT),
            call.stop_head_tracking(),
        ])

    def test_physical_status_guard(self):
        status = {"state": "running", "simulation_enabled": False, "mockup_sim_enabled": False}
        with patch("reachy_output._daemon_status", return_value=status):
            _check_physical_robot("robot.local", 8000)

        unavailable = (
            ({"simulation_enabled": True}, "not running a physical Reachy"),
            ({"mockup_sim_enabled": True}, "not running a physical Reachy"),
            ({"state": "stopped"}, "is not running"),
            ({"state": "error", "error": "No motors detected"}, "No motors detected"),
            ({"no_media": True}, "Media is disabled"),
            ({"backend_status": {"motor_control_mode": "disabled"}}, "motors .* are disabled"),
        )
        for fields, message in unavailable:
            with self.subTest(fields=fields), patch("reachy_output._daemon_status", return_value={**status, **fields}):
                with self.assertRaisesRegex(RuntimeError, message):
                    _check_physical_robot("robot.local", 8000)
