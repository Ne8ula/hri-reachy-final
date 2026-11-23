"""Run ASTROBOT with a terminal or Reachy Mini."""

import argparse
import json
import queue
import re
import sys
import threading
import time
from contextlib import contextmanager, nullcontext
from pathlib import Path

from astro_cards import CardAction
from game import Game, Pulse, Reaction, Speak, Stage, make_signals, opening_dialogue


COMMANDS = 'next, replay [number], help, ready, A/B/C, submit ABC, quit.'


class TerminalOutput:
    def __init__(self, fast):
        self.fast = fast

    def speak(self, text, emotion):
        pass  # The runner displays dialogue in both modes.

    def signal(self, interval, pulses):
        if self.fast:
            print(f"[{pulses} pulses, {interval:.2f} s apart]")
            return
        for index in range(pulses):
            if index:
                time.sleep(interval)
            print("\a●", end=" ", flush=True)
        print()

    def feedback(self, correct):
        pass  # The next line of dialogue describes the outcome.

    def card_scanned(self):
        bell = "" if self.fast else "\a"
        print(f"{bell}[Card scanned]", flush=True)


def keyboard_action(line):
    parts = line.strip().split()
    if not parts:
        return None
    phrase = " ".join(re.findall(r"[a-z0-9]+", line.lower().replace("'", "").replace("’", "")))
    if phrase in ("ready", "im ready to answer", "i am ready to answer"):
        return ("ready", (), None)
    command = parts[0].lower()
    if command in ("quit", "q", "exit"):
        return ("quit", (), None)
    if command in ("a", "b", "c") and len(parts) == 1:
        return ("answer", (command.upper(),), None)
    if command in ("help", "scan", "next") and len(parts) == 1:
        return ("scan" if command == "next" else command, (), None)
    if command == "replay" and len(parts) == 1:
        return (command, (), None)
    if command == "replay" and len(parts) == 2:
        try:
            return (command, (), int(parts[1]))
        except ValueError:
            pass
    if command == "submit":
        answers = tuple("".join(parts[1:]).replace(",", "").upper())
        return (command, answers, None)
    print(f"Commands: {COMMANDS}")
    return None


def keyboard_commands():
    while True:
        try:
            line = input("Command > ")
        except EOFError:
            yield ("quit", (), None)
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
            pending.put(("quit", (), None))

    print(f"Camera active. Keyboard backup: {COMMANDS}")
    threading.Thread(target=read_keyboard, daemon=True).start()
    while True:
        try:
            yield pending.get_nowait()
        except queue.Empty:
            yield from scanner.scan(get_frame())
            time.sleep(0.04)


def play(events, output):
    for event in events:
        if isinstance(event, Speak):
            print(f"ASTROBOT: {event.text}", flush=True)
            output.speak(event.spoken_text or event.text, event.emotion)
        elif isinstance(event, Pulse):
            output.signal(event.interval, event.count)
        elif isinstance(event, Reaction):
            output.feedback(event.correct)


def run(game, output, commands):
    play(game.start(), output)
    print(f"Commands: {COMMANDS}")
    for entry in commands:
        if isinstance(entry, CardAction):
            if entry.command == "answer" and game.answer_slot is None:
                continue
            output.card_scanned()
            command, answers, slot = entry.command, entry.answers, None
        else:
            command, answers, slot = entry
        if command == "quit":
            game.record({"event": "session_ended", "stage": game.stage.value})
            return
        play(game.handle(command, answers=answers, slot=slot), output)
        if game.stage == Stage.MISSION_2:
            print("Mission 1 complete. Mission 2 is pending implementation.")
            return


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--sim", action="store_true", help="use the local Reachy Mini simulator")
    target.add_argument("--robot", action="store_true", help="use a physical Reachy Mini for output")
    connection = parser.add_mutually_exclusive_group()
    connection.add_argument("--host", help="Wireless Reachy Mini hostname or IP address")
    connection.add_argument("--local", action="store_true", help="use a local daemon for a USB robot")
    parser.add_argument("--port", type=int, help="daemon port, default 8010 for sim or 8000 for robot")
    parser.add_argument("--camera", choices=("webcam", "robot"), help="read QR or ArUco cards with this camera")
    parser.add_argument("--webcam-index", type=int, default=0, help="OpenCV webcam number")
    parser.add_argument("--reverse-cards", action="store_true", help="reverse the camera's card order")
    speech = parser.add_mutually_exclusive_group()
    speech.add_argument("--terminal-speech", action="store_true", help="show dialogue as text while playing beeps")
    speech.add_argument("--elevenlabs", action="store_true", help="use the configured ElevenLabs voice for dialogue")
    parser.add_argument("--demo", action="store_true", help="play three signals instead of six")
    parser.add_argument("--presentation", choices=("step", "broadcast"), default="step")
    parser.add_argument("--condition", choices=("guided", "direct"), default="guided")
    parser.add_argument("--seed", type=int, help="repeat the same signal order in matched sessions")
    parser.add_argument("--log", type=Path, help="save one session's events to a new JSONL path")
    parser.add_argument("--fast", action="store_true", help="show pulse timings instantly in terminal mode")
    args = parser.parse_args(argv)
    if not args.robot and (args.host or args.local or args.camera == "robot"):
        parser.error("--host, --local, and --camera robot require --robot")
    if args.port is not None and (not (args.robot or args.sim) or not 1 <= args.port <= 65535):
        parser.error("--port requires --sim or --robot and a port from 1 to 65535")
    if args.reverse_cards and not args.camera:
        parser.error("--reverse-cards requires --camera")
    if args.fast and (args.robot or args.sim):
        parser.error("--fast is for terminal mode")
    if args.elevenlabs and not (args.robot or args.sim):
        parser.error("--elevenlabs requires --sim or --robot")

    count = 3 if args.demo else 6
    if args.robot or args.sim:
        from reachy_output import open_reachy

        port = args.port or (8010 if args.sim else 8000)
        output_context = open_reachy(host=args.host, local=args.local, port=port,
                                     sim=args.sim, speech=not args.terminal_speech, elevenlabs=args.elevenlabs,
                                     opening=opening_dialogue())
    else:
        output_context = nullcontext(TerminalOutput(args.fast))

    try:
        log_context = args.log.open("x", encoding="utf-8", buffering=1) if args.log else nullcontext()
        camera_context = webcam_frames(args.webcam_index) if args.camera == "webcam" else nullcontext()
        with log_context as log, output_context as output, camera_context as get_frame:
            if args.camera == "robot":
                get_frame = output.mini.media.get_frame
            commands = keyboard_commands()
            if get_frame:
                from astro_cards import CardScanner

                scanner = CardScanner(answer_count=count, reverse_order=args.reverse_cards)
                commands = camera_commands(get_frame, scanner)
            def record(event):
                if log:
                    log.write(json.dumps(event) + "\n")

            game = Game(make_signals(count, args.seed), args.condition, args.presentation, record)
            try:
                run(game, output, commands)
            except (RuntimeError, OSError, KeyboardInterrupt):
                record({"event": "session_interrupted", "stage": game.stage.value})
                raise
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
