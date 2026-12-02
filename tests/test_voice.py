import unittest
from contextlib import nullcontext, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import astrobot
from astrobot_play import RADIO_INTRO
from game import GREETING, Emotion
from generate_voice import inventory, load_elevenlabs_voice, verify
from reachy_output import ReachyOutput
from study import StudySession
from voice_library import VoiceLibrary, VoiceLibraryError


class ElevenLabsTests(unittest.TestCase):
    def test_shared_settings_work_across_launches_and_environment_overrides_file(self):
        with TemporaryDirectory() as folder, patch.dict("os.environ", {}, clear=True):
            config = Path(folder) / "astrobot-voice.toml"
            with self.assertRaisesRegex(RuntimeError, "ELEVENLABS_API_KEY"):
                load_elevenlabs_voice(config)
            config.write_text('ELEVENLABS_API_KEY = "test-key"\n', encoding="utf-8")
            self.assertEqual(load_elevenlabs_voice(config), ("test-key", "JBFqnCBsd6RMkjVDRZzb"))
            with patch.dict("os.environ", {"ELEVENLABS_VOICE_ID": "team-voice"}):
                self.assertEqual(load_elevenlabs_voice(config), ("test-key", "team-voice"))

    def test_library_matches_all_deals_and_recordings(self):
        with patch("socket.socket.connect", side_effect=AssertionError("Unexpected network access")):
            verify(inventory())

    def test_normal_terminal_flight_uses_recordings_without_credentials_or_network(self):
        for condition in ("direct", "guided"):
            session = StudySession(seed=11, condition=condition)
            commands = []
            for puzzle in session.rounds:
                ruled_out = next(letter for letter, name in puzzle.names.items()
                                 if name not in (puzzle.readings[1][0].worlds & puzzle.readings[1][1].worlds))
                commands.extend([("help", ()), ("help", ()), ("replay", ()),
                                 ("answer", (ruled_out,)),
                                 ("answer", (puzzle.answer,))])
            with TemporaryDirectory() as folder, redirect_stdout(StringIO()), \
                    patch.dict("os.environ", {}, clear=True), \
                    patch("generate_voice.load_elevenlabs_voice", side_effect=AssertionError("Unexpected credentials")), \
                    patch("socket.socket.connect", side_effect=AssertionError("Unexpected network access")), \
                    patch("astrobot.keyboard_commands", return_value=commands), \
                    patch("astrobot.time.sleep"), patch("astrobot.play_host_sound", return_value=nullcontext()) as play:
                astrobot.main(["--condition", condition, "--seed", "11", "--no-music", "--log", str(Path(folder) / "trial.jsonl")])
                clips = [call.args[0] for call in play.call_args_list]
                self.assertTrue(all(path.is_file() for path in clips))
                self.assertEqual(clips[0], VoiceLibrary().clip(GREETING, Emotion.NEUTRAL)[0])
                self.assertEqual(sum(path.parent.name == "voice" for path in clips), 13)
                self.assertEqual([path.stem for path in clips if path.parent.name == "sfx"],
                                 ["round", "hint", "hint", "retry", "correct"] * 2 + ["complete"])

    def test_robot_and_simulator_share_the_offline_radio_recording(self):
        for sim in (True, False):
            with self.subTest(sim=sim), patch("socket.socket.connect", side_effect=AssertionError("Network access")):
                output = ReachyOutput(Mock(), sim=sim)
                with patch.object(output, "_speak_clip") as play:
                    output.speak(RADIO_INTRO)
                text, emotion, path, duration = play.call_args.args
                self.assertEqual((text, emotion), (RADIO_INTRO, Emotion.NEUTRAL))
                self.assertTrue(path.is_file())
                self.assertGreater(duration, 0)

    def test_missing_line_reports_an_offline_library_error(self):
        with self.assertRaisesRegex(VoiceLibraryError, "no recording"):
            VoiceLibrary().clip("A line outside the current game.", Emotion.NEUTRAL)

    def test_spoken_clips_duck_music_and_restore_it_after_a_speaker_error(self):
        for output in (astrobot.TerminalOutput(False, VoiceLibrary()), ReachyOutput(Mock())):
            with self.subTest(output=type(output).__name__):
                calls = []
                output.music = Mock()
                output.music.set_speaking.side_effect = calls.append

                def broken_speaker(path):
                    self.assertTrue(path.is_file())
                    calls.append("play")
                    raise OSError("speaker disconnected")

                route = (patch.object(output, "_play_sound", broken_speaker) if isinstance(output, ReachyOutput)
                         else patch("astrobot.play_host_sound", broken_speaker))
                with route, self.assertRaisesRegex(OSError, "speaker disconnected"):
                    output.speak(GREETING, Emotion.NEUTRAL)
                self.assertEqual(calls, [True, "play", False])
