"""Run ASTROBOT with a terminal or Reachy Mini."""

import argparse
import json
import queue
import secrets
import sys
import threading
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

from astro_cards import CardAction
from background_music import BackgroundMusic
from scoreboard import FlightScore, Scoreboard
from game import GREETING, RADIO_INTRO, Reaction, Speak, Stage
from study import StudySession, TrialLog
from reachy_output import play_host_sound
from sound_effects import GameSoundOutput
from voice_library import VoiceLibrary
from planets import CATALOG, card_facts
from planet_readings import FUN_FACTS


COMMANDS = "A, B, C, help, replay, quit."


class TerminalOutput(GameSoundOutput):
    voice_status = "Terminal output"
    def __init__(self, fast, voice=None):
        self.effects_enabled = not fast
        self.voice = voice
        if voice:
            self.voice_status = "Recorded ElevenLabs voice"

    def speak(self, text, emotion):
        if self.voice:
            path, duration = self.voice.clip(text, emotion)
            with self.duck_music(), play_host_sound(path):
                time.sleep(duration)

    def feedback(self, correct):
        self.play_effect("correct" if correct else "retry")

    def card_scanned(self):
        print("[Card scanned]", flush=True)
        self.play_effect("scan")

    def _effect_playback(self, name, path):
        return play_host_sound(path)


def keyboard_action(line):
    parts = line.strip().split()
    if not parts:
        return None
    command = parts[0].lower()
    if command in ("quit", "q", "exit"):
        return ("quit", ())
    if command == "inspect":
        return (command, tuple(p.lower() for p in parts[1:]))
    if command == "choose":
        return (command, tuple(p.upper() for p in parts[1:]))
    if command in ("a", "b", "c") and len(parts) == 1:
        return ("answer", (command.upper(),))
    if command in ("help", "replay") and len(parts) == 1:
        return (command, ())
    print(f"Commands: {COMMANDS}")
    return None


def keyboard_commands():
    while True:
        try:
            line = input("Command > ")
        except EOFError:
            yield ("quit", ())
            return
        action = keyboard_action(line)
        if action:
            yield action


@contextmanager
def webcam_frames(index):
    import cv2

    camera = cv2.VideoCapture(index)
    try:
        if not camera.isOpened():
            print(f"Could not open webcam {index}. Check camera permissions. Using keyboard input.",
                  file=sys.stderr)
            yield None
        else:
            def get_frame():
                ok, frame = camera.read()
                return frame if ok else None

            yield get_frame
    finally:
        camera.release()


def camera_commands(get_frame, scanner):
    pending = queue.Queue()

    def read_keyboard():
        for line in sys.stdin:
            action = keyboard_action(line)
            if action:
                pending.put(action)
        if not sys.stdin.isatty():
            pending.put(("quit", ()))

    print(f"Camera active. Keyboard backup: {COMMANDS}")
    threading.Thread(target=read_keyboard, daemon=True).start()
    while True:
        try:
            yield pending.get_nowait()
        except queue.Empty:
            yield from scanner.scan(get_frame())
            time.sleep(0.04)


def speak_cue(event, output):
    if event.lead_effect:
        output.play_effect(event.lead_effect)
    output.speak(event.spoken_text or event.text, event.emotion)


def play(events, output):
    for event in events:
        if isinstance(event, Speak):
            print(f"ASTROBOT: {event.text}", flush=True)
            speak_cue(event, output)
        elif isinstance(event, Reaction):
            output.feedback(event.correct)


def show_planets(game):
    print("Find the Planet I’m On" if game.mission == 1 else "Find My Home Planet")
    for letter, name in game.planet.names.items():
        facts = card_facts(name)
        print(f"{letter} · {name} ({CATALOG[name]['kind']}) | Air: {facts['atmosphere']} | "
              f"Hot or cold? {facts['temperature']} | Made of: {facts['density']} | Year: {facts['orbit']}")
    print(f"Did you know? {FUN_FACTS[0]}")


def run(game, output, commands, scoring=None, *, intro=GREETING):
    opening = game.start()
    show_planets(game)
    play([Speak(intro), *opening], output)
    print(f"Commands: {COMMANDS}")
    if scoring:
        scoring.time_decisions(game.stage.value)
    for entry in commands:
        if isinstance(entry, CardAction):
            if entry.command == "answer" and game.answer_slot is None:
                continue
            command, answers = entry.command, entry.answers
        else:
            command, answers = entry
        if scoring:
            scoring.time_decisions()
        if isinstance(entry, CardAction):
            output.card_scanned()
        if command == "quit":
            game.end("quit")
            return
        previous_stage = game.stage
        events = game.handle(command, answers=answers)
        if game.stage == Stage.MISSION_2 and previous_stage != Stage.MISSION_2:
            show_planets(game)
        play(events, output)
        if scoring:
            scoring.time_decisions(game.stage.value)
        if game.stage == Stage.RESULTS:
            if scoring:
                print("Session leaderboard · Two-mission flights")
                for row in scoring.board.standings():
                    if row["first_mission"] == 1 and row["finished"]:
                        print(f"{row['crew']}  {row['points']} pts")
            print("Both missions complete. Trial saved.")
            output.play_effect("complete")
            return
    game.end("input_exhausted")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--sim", action="store_true", help="use the local Reachy Mini simulator")
    target.add_argument("--robot", action="store_true", help="use a physical Reachy Mini for output")
    connection = parser.add_mutually_exclusive_group()
    connection.add_argument("--host", help="Wireless Reachy Mini hostname or IP address")
    connection.add_argument("--local", action="store_true", help="use a local daemon for a USB robot")
    parser.add_argument("--port", type=int, help="daemon port, default 8010 for sim or 8000 for robot")
    parser.add_argument("--camera", choices=("webcam", "robot"), help="read the five QR cards with this camera")
    parser.add_argument("--webcam-index", type=int, default=0, help="OpenCV webcam number")
    speech = parser.add_mutually_exclusive_group()
    speech.add_argument("--terminal-speech", action="store_true", help="display the planet stories as text")
    speech.add_argument("--elevenlabs", action="store_true", help="play the recorded ElevenLabs voice (default)")
    parser.add_argument("--condition", choices=("guided", "direct"), default="guided")
    parser.add_argument("--seed", type=int, help="reproduce the crew set rotation")
    parser.add_argument("--session-id", help="classroom session name shared with the browser leaderboard")
    parser.add_argument("--team-id", default="anonymous", help="anonymous team code, not participant names")
    parser.add_argument("--log", type=Path, help="save one session's events to a new JSONL path")
    parser.add_argument("--fast", action="store_true", help="skip terminal sound effects")
    parser.add_argument("--no-sfx", action="store_true", help="mute game effects independently of speech")
    parser.add_argument("--no-music", action="store_true", help="mute the background music")
    args = parser.parse_args(argv)
    if args.seed is None:
        args.seed = secrets.randbits(32)
    if not args.robot and (args.host or args.local or args.camera == "robot"):
        parser.error("--host, --local, and --camera robot require --robot")
    if args.robot and not (args.host or args.local):
        parser.error("--robot requires --host with your robot's address or --local for USB")
    if args.port is not None and (not (args.robot or args.sim) or not 1 <= args.port <= 65535):
        parser.error("--port requires --sim or --robot and a port from 1 to 65535")
    if args.fast and (args.robot or args.sim):
        parser.error("--fast is for terminal mode")
    if args.robot or args.sim:
        from reachy_output import open_reachy

        port = args.port or (8010 if args.sim else 8000)
        output_context = open_reachy(host=args.host, local=args.local, port=port,
                                     sim=args.sim, speech=not args.terminal_speech)
    else:
        try:
            voice = None if args.terminal_speech else VoiceLibrary()
        except (RuntimeError, OSError) as error:
            parser.exit(1, f"ASTROBOT could not start: {error}\n")
        output_context = nullcontext(TerminalOutput(args.fast, voice))

    try:
        import uuid
        log_path = args.log or Path("trials") / f"trial-{uuid.uuid4().hex}.jsonl"
        mode = "robot" if args.robot else "mujoco" if args.sim else "terminal"
        log_context = TrialLog(log_path, condition=args.condition, seed=args.seed, mode=mode, team_id=args.team_id)
        camera_context = webcam_frames(args.webcam_index) if args.camera == "webcam" else nullcontext()
        with (
            log_context as log, output_context as output, camera_context as get_frame,
            BackgroundMusic(not args.no_music and not args.fast) as music,
        ):
            output.music = music
            if args.no_sfx:
                output.effects_enabled = False
            if args.camera == "robot":
                get_frame = output.mini.media.get_frame
            commands = keyboard_commands()
            if get_frame:
                from astro_cards import CardScanner

                scanner = CardScanner()
                commands = camera_commands(get_frame, scanner)
            board = Scoreboard(log_path.parent, args.session_id or uuid.uuid4().hex[:12])
            crew = "" if args.team_id == "anonymous" else args.team_id
            scoring = FlightScore(board, log.meta["trial_id"], crew, 1)

            def record(event):
                log.record(event)
                points = scoring.record(event)
                if points:
                    log.record(points)
                    print(f"{scoring.crew} earned +{points['points']} points!")

            set_index = board.assign_set(scoring.flight, args.seed)
            game = StudySession(condition=args.condition, seed=args.seed, set_index=set_index, record=record)
            try:
                music.set_active(True)
                run(game, output, commands, scoring, intro=RADIO_INTRO if get_frame else GREETING)
            except (RuntimeError, OSError, KeyboardInterrupt):
                game.end("interrupted")
                raise
            finally:
                print(f"Trial log: {log_path}")
    except FileExistsError as error:
        parser.exit(1, f"Log already exists. Use a new path. {error}\n")
    except (RuntimeError, ImportError, OSError) as error:
        parser.exit(1, f"ASTROBOT could not continue: {error}\n")
    except KeyboardInterrupt:
        print("\nSession interrupted.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
