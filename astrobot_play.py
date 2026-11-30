"""Play both ASTROBOT missions in a browser with Reachy Mini or the simulator."""

import argparse
import json
import queue
import threading
import uuid
import time
from contextlib import nullcontext, suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from astrobot import keyboard_action, TerminalOutput
from study import StudySession, TrialLog
from game import Game, Pulse, Reaction, Speak, Stage, make_signals, opening_dialogue
from reachy_output import open_reachy


GAME_SHORTCUTS = {"game 1": 1, "game 2": 2}


class BrowserOutput(TerminalOutput):
    voice_status = "Read Reachy's messages and listen in your browser"

    def signal(self, interval, pulses):
        # Browser audio uses cue events; keep controls locked until it finishes.
        time.sleep((pulses - 1) * interval + 0.7)


class PlayerSession:
    def __init__(self, output, count, card_scanner=None, *, presentation="step",
                 condition="guided", seed=0, log_dir=Path("trials"), mode="mujoco", team_id="anonymous",
                 scenario=None, robot_camera=None, skip_mission_1_followup=True, robot_voice=None):
        self.output = output
        self.count = count
        self.card_scanner = card_scanner
        self.robot_camera = robot_camera
        self.last_robot_frame = float("-inf")
        self.last_robot_audio = float("-inf")
        self.presentation = presentation
        self.skip_mission_1_followup = skip_mission_1_followup
        self.condition, self.seed, self.log_dir, self.mode = condition, seed, Path(log_dir), mode
        self.team_id, self.scenario = team_id, scenario
        self.browser_audio = isinstance(output, BrowserOutput)
        self.trial_log = None
        self.game = None
        self.stage = Stage.WELCOME.value
        self.cues = []
        self.cue_sequence = 0
        self.view = {}
        self.phase = "ready"
        self.resume_phase = None
        self.pending_shortcut = None
        self.slot = 0
        self.answer_slot = None
        self.ready_to_answer = False
        self.lines = []
        self.lock = threading.Lock()
        self.phase_changed = threading.Condition(self.lock)
        self.camera_lock = threading.Lock()
        self.commands = queue.SimpleQueue()
        self.input_stop = threading.Event()
        self.worker = threading.Thread(target=self._play, daemon=True)
        self.worker.start()
        self.camera_worker = None
        if self.robot_camera is not None:
            self.camera_worker = threading.Thread(target=self._scan_robot_camera, daemon=True)
            self.camera_worker.start()
        self.voice_worker = None
        if robot_voice is not None:
            self.voice_worker = threading.Thread(target=self._listen_robot, args=robot_voice, daemon=True)
            self.voice_worker.start()

    def snapshot(self):
        with self.lock:
            return {"phase": self.phase, "count": self.count, "slot": self.slot,
                    "answer_slot": self.answer_slot,
                    "camera": self.card_scanner is not None and self.robot_camera is None,
                    "robot_camera": self.robot_camera is not None,
                    "robot_camera_ready": time.monotonic() - self.last_robot_frame < 2,
                    "robot_voice_ready": time.monotonic() - self.last_robot_audio < 2,
                    "ready_to_answer": self.ready_to_answer, "presentation": self.presentation,
                    "voice": self.output.voice_status, "lines": self.lines.copy(), "stage": self.stage,
                    "view": self.view.copy(), "cues": self.cues[-20:], "browser_audio": self.browser_audio}

    def submit(self, text, *, from_card=False, voice_game=None):
        text = text.strip()
        command = text.lower()
        with self.lock:
            if self.input_stop.is_set():
                return 409, "The game is shutting down."
            if voice_game is not None and (self.game is not voice_game or self.phase != "playing"
                                           or not self.ready_to_answer):
                return 409, "Reachy is not waiting for the readiness phrase."
            if command == "pause":
                if self.phase in ("paused", "pausing"):
                    return 200, None
                if self.phase not in ("playing", "busy"):
                    return 409, "Start a game before pausing."
                self.resume_phase = self.phase
                self.phase = "pausing" if self.phase == "busy" else "paused"
                return 200, None
            if command == "resume":
                if self.phase not in ("paused", "pausing"):
                    return 409, "The game is already running."
                self.phase, self.resume_phase = self.resume_phase, None
                self.phase_changed.notify_all()
                return 200, None

            cue_in_progress = self.phase == "busy" or self.resume_phase == "busy"
            if command == "restart":
                if cue_in_progress:
                    self.phase = "restarting"
                    self.phase_changed.notify_all()
                elif self.phase != "restarting":
                    self._reset()
                return 200, None
            if self.phase == "restarting":
                return 409, "Wait for Reachy to finish before entering another command."
            if command in GAME_SHORTCUTS:
                if cue_in_progress:
                    self.pending_shortcut = command
                    self.phase = "restarting"
                    self.phase_changed.notify_all()
                    return 200, None
                self._reset(reason="game_shortcut")
                action = (command, (), None)
            elif self.phase in ("paused", "pausing"):
                return 409, "Resume the game to enter a command."
            elif self.phase == "busy":
                return 409, "Wait for Reachy to finish before entering another command."
            elif self.phase == "ready" and command == "start":
                action = ("start", (), None)
            elif self.phase == "playing":
                action = keyboard_action(text)
                if action is None or action[0] == "quit":
                    return 400, "Enter next, replay, help, I'm ready to answer, or a card letter when prompted."
                self.lines.append({"speaker": "You", "text": text})
            else:
                return 409, "Start a new game to enter commands."
            self.phase = "busy"
            self.commands.put((action, from_card))
            return 200, None

    def _reset(self, reason="restart"):
        if self.game is not None:
            self.game.end(reason)
        if self.trial_log is not None:
            self.trial_log.close()
            self.trial_log = None
        self.game = None
        self.stage = Stage.WELCOME.value
        self.view = {}
        self.phase, self.slot = "ready", 0
        self.resume_phase = None
        self.answer_slot = None
        self.ready_to_answer = False
        self.lines.clear()
        self.cues.clear()

    def _finish_restart(self):
        shortcut = self.pending_shortcut
        self.pending_shortcut = None
        if shortcut is None:
            self._reset()
            return
        self._reset(reason="game_shortcut")
        self.phase = "busy"
        self.commands.put(((shortcut, (), None), False))

    def _wait_while_paused(self):
        if self.phase == "pausing":
            self.phase = "paused"
        self.phase_changed.wait_for(lambda: self.phase != "paused" or self.input_stop.is_set())

    def scan_card_frame(self, jpeg):
        if self.card_scanner is None:
            return 503, "Card scanning is unavailable. Type the command instead."
        if self.robot_camera is not None:
            return 409, "Show the card to Reachy's camera."

        import cv2
        import numpy as np

        try:
            frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        except cv2.error:
            return 400, "The camera image could not be read."
        if frame is None or frame.size > 2_100_000:
            return 400, "The camera image could not be read."
        return self._scan_card_image(frame)

    def _scan_robot_camera(self):
        warned = False
        while not self.input_stop.wait(0.12):
            try:
                frame = self.robot_camera()
            except (OSError, RuntimeError, ValueError) as error:
                if not warned:
                    print(f"Reachy's card camera could not be read. {error}", flush=True)
                    warned = True
                self.input_stop.wait(1)
                continue
            if frame is not None:
                warned = False
                with self.lock:
                    self.last_robot_frame = time.monotonic()
            self._scan_card_image(frame)

    def _listen_robot(self, media, detector):
        active_game = None
        listen_after = 0.0
        try:
            media.start_recording()
            while not self.input_stop.is_set():
                # Drain the input buffer while Reachy speaks so its own prompt
                # cannot be recognized as the player's answer.
                samples = media.get_audio_sample()
                now = time.monotonic()
                with self.lock:
                    if samples is not None:
                        self.last_robot_audio = now
                    waiting = self.game if self.phase == "playing" and self.ready_to_answer else None
                if waiting is not active_game:
                    detector.reset()
                    active_game = waiting
                    listen_after = now + 0.25
                if samples is None:
                    self.input_stop.wait(0.02)
                elif active_game is not None and now >= listen_after and detector.feed(samples):
                    self.submit("I'm ready to answer", voice_game=active_game)
                    detector.reset()
        except (OSError, RuntimeError, ValueError) as error:
            print(f"Reachy's voice input is unavailable. {error}", flush=True)
        finally:
            with self.lock:
                self.last_robot_audio = float("-inf")
            with suppress(OSError, RuntimeError):
                media.stop_recording()

    def _scan_card_image(self, frame):
        import cv2

        with self.camera_lock:
            with self.lock:
                if self.phase not in ("playing", "busy", "pausing", "paused"):
                    return 200, None
                accepting_actions = self.phase == "playing"
                accepting_answer = self.answer_slot is not None
            try:
                actions = self.card_scanner.scan(frame, accept_answer=accepting_answer,
                                                 accept_actions=accepting_actions)
            except cv2.error:
                return 400, "The camera image could not be read."

            for action in actions:
                if action.command == "answer":
                    return self.submit(action.answers[0], from_card=True)
                elif action.command == "submit":
                    return self.submit(f"submit {''.join(action.answers)}", from_card=True)
                elif action.command == "inspect":
                    return self.submit(f"inspect {action.answers[0]}", from_card=True)
                else:
                    return self.submit("next" if action.command == "scan" else action.command, from_card=True)
        return 200, None

    def _play(self):
        game = None
        for (command, answers, slot), from_card in iter(self.commands.get, None):
            try:
                with self.lock:
                    self._wait_while_paused()
                    if self.input_stop.is_set():
                        return
                    if self.phase == "restarting":
                        self._finish_restart()
                        continue
                if from_card:
                    self.output.card_scanned()
                if command == "start" or command in GAME_SHORTCUTS:
                    mission = GAME_SHORTCUTS.get(command, 1)
                    is_shortcut = command in GAME_SHORTCUTS
                    log_dir = self.log_dir / "shortcuts" if is_shortcut else self.log_dir
                    scenario = f"game_{mission}_shortcut" if is_shortcut else self.scenario
                    self.trial_log = TrialLog(log_dir / f"trial-{uuid.uuid4().hex}.jsonl",
                                              condition=self.condition, seed=self.seed, mode=self.mode,
                                              team_id=self.team_id, scenario=scenario)
                    game = self.game = StudySession(self.count, self.condition, self.presentation,
                                                   self.seed, self.trial_log.record,
                                                   skip_mission_1_followup=self.skip_mission_1_followup)
                    events = game.start(mission=mission)
                    with self.lock:
                        self.stage = game.stage.value
                        self.view = self._public_view(game)
                else:
                    events = game.handle(command, answers=answers, slot=slot)
                    with self.lock:
                        if (self.phase != "restarting" and game.stage == Stage.MISSION_2
                                and self.stage != Stage.MISSION_2.value):
                            self.stage = game.stage.value
                            self.view = self._public_view(game)
                            self.answer_slot = None
                            self.ready_to_answer = False
                for event in events:
                    with self.lock:
                        self._wait_while_paused()
                        if self.input_stop.is_set():
                            return
                        if self.phase == "restarting":
                            break
                        if isinstance(event, Speak):
                            self.lines.append({"speaker": "Reachy", "text": event.text})
                    interruptions = getattr(self.output, "motion_interruptions", 0)
                    if isinstance(event, Speak):
                        self.output.speak(event.spoken_text or event.text, event.emotion)
                    elif isinstance(event, Pulse):
                        with self.lock:
                            self.cue_sequence += 1
                            self.cues.append({"id": self.cue_sequence, "interval": event.interval, "count": event.count})
                        self.output.signal(event.interval, event.count)
                    elif isinstance(event, Reaction):
                        self.output.feedback(event.correct)
                    if getattr(self.output, "motion_interruptions", 0) > interruptions:
                        self.trial_log.record({"event": "motion_interrupted", "stage": game.stage.value,
                                               "cue": type(event).__name__})
                with self.lock:
                    if self.phase == "restarting":
                        self._finish_restart()
                        continue
                    self.slot = game.current + 1
                    self.answer_slot = game.answer_slot
                    self.ready_to_answer = game.ready_to_answer
                    self.stage = game.stage.value
                    self.view = self._public_view(game)
                    if self.phase == "pausing" and game.stage != Stage.RESULTS:
                        self.phase, self.resume_phase = "paused", "playing"
                    else:
                        self.phase = "complete" if game.stage == Stage.RESULTS else "playing"
                        self.resume_phase = None
                    if self.phase == "complete" and self.trial_log is not None:
                        self.trial_log.close()
                        self.trial_log = None
            except Exception as error:
                print(f"Player session failed: {error}", flush=True)
                with self.lock:
                    if self.game is not None:
                        self.game.end("output_error")
                    if self.phase == "restarting":
                        self._finish_restart()
                        continue
                    self.lines.append({"speaker": "Game", "text": "Reachy could not finish that action. Try restarting the game."})
                    self.phase = "error"
                    self.resume_phase = None

    @staticmethod
    def _public_view(game):
        # Explicit allowlist: never serialize answer keys or hidden candidate values.
        view = {"stage": game.stage.value, "inspected": sorted(game.inspected)}
        if game.stage == Stage.MISSION_2:
            puzzle = game.planet
            view["target"] = puzzle.target.copy()
            view["names"] = puzzle.names.copy()
            view["candidates"] = {letter: {t: values[t] for t in game.inspected}
                                  for letter, values in puzzle.candidates.items()}
        return view

    def close(self):
        with self.phase_changed:
            self.input_stop.set()
            self.phase_changed.notify_all()
        if self.camera_worker is not None:
            self.camera_worker.join()
        if self.voice_worker is not None:
            self.voice_worker.join()
        self.commands.put(None)
        self.worker.join()
        if self.game is not None:
            self.game.end("server_closed")
        if self.trial_log is not None:
            self.trial_log.close()


class PlayerHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.respond(200, self.server.page, "text/html; charset=utf-8")
        elif self.path in ("/orbital.css", "/orbital-art.js"):
            filename = self.path[1:]
            mime = "text/css" if filename.endswith(".css") else "text/javascript"
            self.respond(200, Path(__file__).with_name(filename).read_bytes(), mime)
        elif self.path == "/facilitator":
            self.respond(200, Path(__file__).with_name("player.html").read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self.json_response(200, self.server.session.snapshot())
        else:
            self.send_error(404)

    def do_POST(self):
        if self.path == "/api/cards":
            self.scan_card_frame()
            return
        if self.path != "/api/command":
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            if self.headers.get_content_type() != "application/json" or not 0 < length <= 1024:
                raise ValueError
            data = json.loads(self.rfile.read(length))
            command = data.get("command") if isinstance(data, dict) else None
            if not isinstance(command, str) or not command.strip():
                raise ValueError
        except (ValueError, UnicodeError):
            self.json_response(400, {"ok": False, "error": "Enter a command to continue."})
            return
        status, error = self.server.session.submit(command)
        self.json_response(status, {"ok": True} if error is None else {"ok": False, "error": error})

    def scan_card_frame(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if self.headers.get_content_type() != "image/jpeg" or not 0 < length <= 2_000_000:
                raise ValueError
            jpeg = self.rfile.read(length)
        except ValueError:
            self.json_response(400, {"ok": False, "error": "Send a JPEG camera frame."})
            return
        status, error = self.server.session.scan_card_frame(jpeg)
        self.json_response(status, {"ok": True} if error is None else {"ok": False, "error": error})

    def json_response(self, status, payload):
        self.respond(status, json.dumps(payload).encode(), "application/json; charset=utf-8")

    def respond(self, status, body, content_type):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        pass  # The browser polls for new dialogue.


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="the browser console port")
    parser.add_argument("--sim-port", type=int, help="the MuJoCo simulator port (default: 8010)")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--text-only", action="store_true", help="run both missions without a robot daemon")
    target.add_argument("--robot", action="store_true", help="use a physical Reachy Mini for sound and motion")
    connection = parser.add_mutually_exclusive_group()
    connection.add_argument("--host", help="the intended Wireless Reachy Mini's hostname or IP address")
    connection.add_argument("--local", action="store_true", help="use a local daemon for a USB robot")
    parser.add_argument("--robot-port", type=int, help="physical Reachy Mini daemon port (default: 8000)")
    parser.add_argument("--card-camera", choices=("robot", "webcam"),
                        help="camera for QR cards (defaults to Reachy's camera in physical mode)")
    parser.add_argument("--full", action="store_true", help="play all six signals")
    followup = parser.add_mutually_exclusive_group()
    followup.add_argument("--mission-1-followup", dest="skip_mission_1_followup", action="store_false",
                          help="ask one extra rhythm question before Mission 2")
    followup.add_argument("--skip-mission-1-followup", action="store_true", help=argparse.SUPPRESS)
    parser.set_defaults(skip_mission_1_followup=True)
    parser.add_argument("--condition", choices=("guided", "direct"), default="guided")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--log-dir", type=Path, default=Path("trials"))
    parser.add_argument("--team-id", default="anonymous")
    parser.add_argument("--scripted", action="store_true", help="label browser automation as scripted simulation")
    speech = parser.add_mutually_exclusive_group()
    speech.add_argument("--terminal-speech", action="store_true", help="display dialogue without reading it aloud")
    speech.add_argument("--elevenlabs", action="store_true", help="use the configured ElevenLabs voice for dialogue")
    args = parser.parse_args(argv)
    if not args.robot and (args.host or args.local or args.robot_port is not None):
        parser.error("--host, --local, and --robot-port require --robot")
    if args.card_camera == "robot" and not args.robot:
        parser.error("--card-camera robot requires --robot")
    if args.robot and not (args.host or args.local):
        parser.error("--robot requires --host with your robot's address or --local for USB")
    if args.robot and args.sim_port is not None:
        parser.error("use --robot-port to set the port for --robot")
    if args.robot_port is not None and not 1 <= args.robot_port <= 65535:
        parser.error("--robot-port must be between 1 and 65535")
    if args.robot and args.scripted:
        parser.error("--scripted labels simulation runs and cannot be used with --robot")
    count = 6 if args.full else 3
    try:
        from astro_cards import CardScanner

        card_scanner = CardScanner(answer_count=count, hint_only=True)
    except (ImportError, RuntimeError) as error:
        print(f"Camera card scanning is unavailable. {error}", flush=True)
        card_scanner = None
    if args.text_only:
        output_context = nullcontext(BrowserOutput(False))
    else:
        if args.robot:
            daemon_port = args.robot_port or 8000
        else:
            daemon_port = 8010 if args.sim_port is None else args.sim_port
        output_context = open_reachy(host=args.host, local=args.local, port=daemon_port,
                                     sim=not args.robot, speech=not args.terminal_speech,
                                     elevenlabs=args.elevenlabs, opening=opening_dialogue())
    if args.scripted:
        mode = "scripted_simulation"
    elif args.robot:
        mode = "robot"
    else:
        mode = "terminal" if args.text_only else "mujoco"
    try:
        with ThreadingHTTPServer(("127.0.0.1", args.port), PlayerHandler) as server, output_context as output:
            robot_camera = None
            robot_voice = None
            if args.robot and args.card_camera != "webcam" and card_scanner is not None:
                robot_camera = output.mini.media.get_frame
            if args.robot:
                try:
                    from astro_voice import ReadyPhraseDetector

                    media = output.mini.media
                    robot_voice = (media, ReadyPhraseDetector(media.get_input_audio_samplerate()))
                except (ImportError, RuntimeError, ValueError) as error:
                    print(f"Reachy's voice input is unavailable. {error}", flush=True)
            server.page = Path(__file__).with_name("kids.html").read_bytes()
            server.session = PlayerSession(output, count, card_scanner,
                                           presentation="step" if args.full else "broadcast",
                                           condition=args.condition, seed=args.seed, log_dir=args.log_dir,
                                           mode=mode,
                                           team_id=args.team_id, scenario="browser_automation" if args.scripted else None,
                                           robot_camera=robot_camera,
                                           skip_mission_1_followup=args.skip_mission_1_followup,
                                           robot_voice=robot_voice)
            if args.robot:
                print(f"Connected to physical Reachy Mini at {args.host or '127.0.0.1'}:{daemon_port}", flush=True)
            print(f"Player console ready at http://127.0.0.1:{args.port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.session.close()
    except (ImportError, OSError, RuntimeError) as error:
        parser.exit(1, f"ASTROBOT could not start: {error}\n")


if __name__ == "__main__":
    main()
