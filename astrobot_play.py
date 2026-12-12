"""Play both ASTROBOT missions in a browser with Reachy Mini or the simulator."""

import argparse
import math
import secrets
import sys
import json
import queue
import threading
import uuid
import time
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from astrobot import keyboard_action, speak_cue, TerminalOutput
from background_music import BackgroundMusic
from planets import CATALOG, card_facts, first_set
from planet_readings import FUN_FACTS
from scoreboard import Scoreboard, FlightScore
from study import StudySession, TrialLog
from game import RADIO_INTRO, RESCUE_MESSAGE, ROUND_GUIDES, Reaction, Speak, Stage
from reachy_output import open_reachy
from voice_library import VoiceLibraryError


GAME_SHORTCUTS = {"game 1": 1, "game 2": 2}
SELECTION_SECONDS = 2.5
FACT_SECONDS = 10
FLIGHT_SECONDS = 5 * 60
WARNING_SECONDS = (10, 6, 2)


class BrowserOutput(TerminalOutput):
    voice_status = "Dialogue shown as text in the browser"


class PlayerSession:
    def __init__(self, output, card_scanner=None, *,
                 condition="guided", seed=0, log_dir=Path("trials"), mode="mujoco", team_id="anonymous",
                 scenario=None, robot_camera=None,
                 session_id=None, score_clock=time.monotonic, music=None):
        self.output = output
        self.music = output.music = music
        self.card_scanner = card_scanner
        self.robot_camera = robot_camera
        self.last_robot_frame = float("-inf")
        self.condition, self.seed, self.log_dir, self.mode = condition, seed, Path(log_dir), mode
        self.team_id, self.scenario = team_id, scenario
        self.scoreboard = Scoreboard(self.log_dir, session_id or uuid.uuid4().hex[:12])
        self.standings = self.scoreboard.standings()
        self.standings_checked = time.monotonic()
        self.score_clock = score_clock
        self.flight_seconds_left = FLIGHT_SECONDS
        self.clock_started_at = None
        self.warning_played = set()
        self.flight_won = False
        self.rescue_pending = False
        self.scoring = None
        self.next_callsign = None
        self.trial_log = None
        self.game = None
        self.facts_started_at = None
        self.stage = Stage.WELCOME.value
        self.view = {}
        self.selection = None
        self.speaking_guide = False
        self.guide_direction = 1
        self.tutorial_token = None
        self.phase = "ready"
        self.resume_phase = None
        self.pending_shortcut = None
        self.tutorial_step = 0
        self.answer_slot = None
        self.lines = []
        self.lock = threading.RLock()
        self.phase_changed = threading.Condition(self.lock)
        self.camera_lock = threading.Lock()
        self.commands = queue.SimpleQueue()
        self.input_stop = threading.Event()
        self.worker = threading.Thread(target=self._play, daemon=True)
        self.worker.start()
        self.timer_worker = threading.Thread(target=self._watch_clock, daemon=True)
        self.timer_worker.start()
        self.camera_worker = None
        if self.robot_camera is not None:
            self.camera_worker = threading.Thread(target=self._scan_robot_camera, daemon=True)
            self.camera_worker.start()

    @property
    def phase(self):
        return self._phase

    @phase.setter
    def phase(self, value):
        running = self.scoring is not None and not self.flight_won and value in ("busy", "tutorial", "playing", "pausing")
        if self.clock_started_at is not None and not running:
            self.flight_seconds_left = max(0, self.flight_seconds_left - (self.score_clock() - self.clock_started_at))
            self.clock_started_at = None
        elif self.clock_started_at is None and running:
            self.clock_started_at = self.score_clock()
        if self.scoring:
            self.scoring.time_decisions(self.stage if value == "playing" else None)
        self._phase = value
        if self.music:
            self.music.set_active(value in ("busy", "playing", "tutorial"))
        if value == "tutorial" and not self.speaking_guide:
            self._start_tutorial_slide(self.tutorial_step)

    def _record_event(self, event):
        self.trial_log.record(event)
        if event["event"] in ("help_requested", "mission_1_completed", "mission_2_completed"):
            with self.lock:
                points = self.scoring.record(event)
                if points:
                    self.trial_log.record(points)
                    self.standings = self.scoreboard.standings()

    def _flight_remaining(self):
        elapsed = self.score_clock() - self.clock_started_at if self.clock_started_at is not None else 0
        return max(0, self.flight_seconds_left - elapsed)

    def _expire_if_due(self):
        if self.game is None or self.clock_started_at is None or self._flight_remaining() > 0:
            return
        self.phase = "rescued"
        self.game.end("flight_timeout")
        self.selection = self.answer_slot = self.resume_phase = None
        self.view = {}
        self.stage = Stage.RESULTS.value
        self.rescue_pending = True
        self.commands.put((("rescue", ()), False))
        self.phase_changed.notify_all()

    def _watch_clock(self):
        while not self.input_stop.wait(.1):
            with self.lock:
                self._expire_if_due()
                if self.clock_started_at is None:
                    continue
                seconds = math.ceil(self._flight_remaining())
                if seconds not in WARNING_SECONDS or seconds in self.warning_played:
                    continue
                self.warning_played.add(seconds)
            # One classroom cue for every connected view, through the host speaker.
            try:
                self.output.play_effect("hint")
            except Exception as error:
                print(f"Flight warning sound unavailable: {error}", file=sys.stderr, flush=True)

    def snapshot(self):
        with self.lock:
            self._expire_if_due()
            now = time.monotonic()
            if self.phase in ("ready", "complete") and now - self.standings_checked >= 2:
                self.standings = self.scoreboard.standings()
                self.standings_checked = now
            score = self.scoring
            budget = self._flight_remaining()
            view = self.view.copy()
            if self.stage in (Stage.MISSION_1.value, Stage.MISSION_2.value):
                elapsed = 0 if self.facts_started_at is None else now - self.facts_started_at
                view["density_tip"] = FUN_FACTS[int(elapsed // FACT_SECONDS) % len(FUN_FACTS)]
            tutorial = None
            if self.phase == "tutorial" or (self.phase == "pausing" and self.speaking_guide):
                title, caption = self._guide_copy()
                tutorial = {"step": self.tutorial_step, "token": self.tutorial_token,
                            "title": title, "caption": caption}
            return {"selection": self.selection, "intro": RADIO_INTRO, "tutorial": tutorial, "score": {"session": self.scoreboard.session, "flight": score.flight if score else None,
                              "crew": score.crew if score else "", "awards": score.awards.copy() if score else [],
                              "standings": self.standings, "default_crew": self.team_id if self.team_id != "anonymous" and not self.standings else ""},
                    "phase": self.phase, "seconds_left": math.ceil(budget),
                    "rescue_pending": self.rescue_pending,
                    "rescue_message": RESCUE_MESSAGE if self.phase == "rescued" else None,
                    "effects_enabled": self.output.effects_enabled,
                    "music_enabled": self.music.enabled if self.music else None,
                    "music_available": bool(self.music and self.music.available),
                    "answer_slot": self.answer_slot,
                    "camera": self.card_scanner is not None and self.robot_camera is None,
                    "robot_camera": self.robot_camera is not None,
                    "robot_camera_ready": time.monotonic() - self.last_robot_frame < 2,
                    "voice": self.output.voice_status, "lines": self.lines.copy(), "stage": self.stage,
                    "view": view}

    def _guide_copy(self):
        return ROUND_GUIDES[self.game.mission][self.tutorial_step - 1]

    def _start_tutorial_slide(self, step):
        self.tutorial_step = step
        self.tutorial_token = uuid.uuid4().hex
        self.guide_direction = 1
        if getattr(self.output, "voice", None) is not None:
            self.commands.put((("narrate guide", (self.tutorial_token,)), False))

    def _advance_guide(self, direction):
        step = max(1, self.tutorial_step + direction)
        if step <= len(ROUND_GUIDES[self.game.mission]):
            self._start_tutorial_slide(step)
        else:
            self.phase = "busy"
            self.commands.put((("begin story", ()), False))

    def _narrate_guide(self, token):
        with self.lock:
            if self.input_stop.is_set() or self.phase != "tutorial" or self.tutorial_token != token:
                return
            _, caption = self._guide_copy()
            self.speaking_guide = True
            self.lines.append({"speaker": "Reachy", "text": caption})
        try:
            speak_cue(Speak(caption), self.output)
        except Exception:
            with self.lock:
                self.speaking_guide = False
            raise
        with self.lock:
            self.speaking_guide = False
            if self.input_stop.is_set():
                return
            if self.phase == "restarting":
                self._finish_restart()
            elif self.phase == "pausing":
                self.phase = "paused"
            elif self.phase == "tutorial" and self.tutorial_token == token:
                self._advance_guide(self.guide_direction)

    def submit(self, text, *, from_card=False, callsign=None, tutorial_token=None):
        text = text.strip()
        command = text.lower()
        with self.lock:
            self._expire_if_due()
            if self.input_stop.is_set():
                return 409, "The game is shutting down."
            if command in ("effects on", "effects off"):
                self.output.effects_enabled = command == "effects on"
                return 200, None
            if self.music and command in ("music on", "music off"):
                self.music.set_enabled(command == "music on")
                return 200, None
            if self.rescue_pending:
                return 409, "Reachy is finishing the rescue message."
            if callsign is not None:
                if not isinstance(callsign, str) or len(callsign) > 24 or not all(c.isprintable() for c in callsign):
                    return 400, "Use a team name of up to 24 characters."
                if command not in GAME_SHORTCUTS and not (command == "start" and self.phase == "ready"):
                    return 409, "Choose the team name before starting a flight."
            if command == "pause":
                if self.phase in ("paused", "pausing"):
                    return 200, None
                if self.phase not in ("playing", "busy", "tutorial"):
                    return 409, "Start a game before pausing."
                self.resume_phase = self.phase
                self.phase = "pausing" if self.phase == "busy" or self.speaking_guide else "paused"
                return 200, None
            if command == "resume":
                if self.phase not in ("paused", "pausing"):
                    return 409, "The game is already running."
                self.phase, self.resume_phase = self.resume_phase, None
                self.phase_changed.notify_all()
                return 200, None

            cue_in_progress = self.speaking_guide or self.phase == "busy" or self.resume_phase == "busy"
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
                self.next_callsign = callsign
                if cue_in_progress:
                    self.pending_shortcut = command
                    self.phase = "restarting"
                    self.phase_changed.notify_all()
                    return 200, None
                self._reset(reason="game_shortcut")
                action = (command, ())
            elif self.phase == "tutorial":
                if command not in ("guide back", "guide next") or from_card:
                    return 409, "Finish the round guide first."
                if tutorial_token != self.tutorial_token:
                    return 409, "The guide has moved to another step."
                direction = -1 if command == "guide back" else 1
                if self.speaking_guide:
                    self.guide_direction = direction
                else:
                    self._advance_guide(direction)
                return 200, None
            elif self.phase in ("paused", "pausing"):
                return 409, "Resume the game to enter a command."
            elif self.phase == "busy":
                return 409, "Wait for Reachy to finish before entering another command."
            elif self.phase == "ready" and command == "start":
                self.next_callsign = callsign
                action = ("start", ())
            elif self.phase == "playing":
                action = keyboard_action(text)
                if action is None or action[0] not in ("answer", "choose", "help", "inspect", "replay"):
                    return 400, "Choose A, B, or C, ask for a hint, or listen again."
                self.lines.append({"speaker": "You", "text": text})
                if action[0] in ("answer", "choose") and tuple(action[1]) == (self.game.planet.answer,):
                    # Score the instant the crew answers, before scan or celebration audio.
                    self.flight_won = self.game.mission == 2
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
        self.facts_started_at = None
        self.stage = Stage.WELCOME.value
        self.view = {}
        self.selection = None
        self.phase = "ready"
        self.flight_seconds_left = FLIGHT_SECONDS
        self.warning_played.clear()
        self.flight_won = False
        self.resume_phase = None
        self.scoring = None
        self.answer_slot = None
        self.lines.clear()
        self.phase_changed.notify_all()

    def _finish_restart(self):
        shortcut = self.pending_shortcut
        self.pending_shortcut = None
        if shortcut is None:
            self._reset()
            return
        self._reset(reason="game_shortcut")
        self.phase = "busy"
        self.commands.put(((shortcut, ()), False))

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
                return self.submit(action.command, from_card=True)
        return 200, None

    def _play(self):
        game = None
        opening_cue = None
        for (command, answers), from_card in iter(self.commands.get, None):
            try:
                if command == "rescue":
                    try:
                        with self.lock:
                            self.lines.append({"speaker": "Reachy", "text": RESCUE_MESSAGE})
                        speak_cue(Speak(RESCUE_MESSAGE), self.output)
                    finally:
                        with self.lock:
                            if self.trial_log:
                                self.trial_log.close()
                                self.trial_log = None
                            self.rescue_pending = False
                    continue
                if command == "narrate guide":
                    self._narrate_guide(answers[0])
                    continue
                with self.lock:
                    self._wait_while_paused()
                    if self.input_stop.is_set():
                        return
                    if self.phase in ("error", "rescued"):
                        continue
                    if self.phase == "restarting":
                        self._finish_restart()
                        continue
                if from_card:
                    self.output.card_scanned()
                entering_round = command == "start" or command in GAME_SHORTCUTS
                if entering_round:
                    mission = GAME_SHORTCUTS.get(command, 1)
                    is_shortcut = command in GAME_SHORTCUTS
                    log_dir = self.log_dir / "shortcuts" if is_shortcut else self.log_dir
                    scenario = f"game_{mission}_shortcut" if is_shortcut else self.scenario
                    with self.lock:
                        flight = uuid.uuid4().hex
                        callsign = self.next_callsign
                        self.next_callsign = None
                        if callsign is None and self.team_id != "anonymous":
                            callsign = self.team_id
                        self.scoring = FlightScore(self.scoreboard, flight, (callsign or "").strip(), mission, self.score_clock)
                        set_index = (first_set(self.seed) if is_shortcut else
                                     self.scoreboard.assign_set(flight, self.seed))
                        if self.phase in ("busy", "pausing"):
                            self.clock_started_at = self.score_clock()
                        self.standings = self.scoreboard.standings()
                    self.trial_log = TrialLog(log_dir / f"trial-{flight}.jsonl",
                                              condition=self.condition, seed=self.seed, mode=self.mode,
                                              team_id=self.team_id if self.team_id != "anonymous" else self.scoring.crew, scenario=scenario)
                    game = self.game = StudySession(condition=self.condition, seed=self.seed, set_index=set_index,
                                                   record=self._record_event)
                    events = game.start(mission=mission)
                elif command == "begin story":
                    events = [opening_cue]
                    opening_cue = None
                    game.planet_started_at = game.clock()
                    with self.lock:
                        if self.facts_started_at is None:
                            self.facts_started_at = time.monotonic()
                        self.view = self._public_view(game)
                else:
                    puzzle = game.planet
                    with self.lock:
                        self._expire_if_due()
                        if self.phase == "rescued":
                            continue
                        events = game.handle(command, answers=answers)
                    entering_round = game.stage == Stage.MISSION_2 and self.stage != Stage.MISSION_2.value
                    reaction = next((event for event in events if isinstance(event, Reaction)), None)
                    if reaction is not None:
                        letter = answers[0]
                        with self.lock:
                            if self.phase == "rescued":
                                continue
                            self.selection = {"letter": letter, "name": puzzle.names[letter],
                                              "correct": reaction.correct,
                                              "message": next(event.text for event in events if isinstance(event, Speak))}
                            selection_until = time.monotonic() + SELECTION_SECONDS
                if entering_round:
                    # The round's final cue is its opening story. Release it after the guide.
                    opening_cue = events.pop()
                for event in events:
                    with self.lock:
                        self._wait_while_paused()
                        if self.input_stop.is_set():
                            return
                        if self.phase in ("restarting", "rescued"):
                            break
                        if isinstance(event, Speak):
                            self.lines.append({"speaker": "Reachy", "text": event.text})
                    interruptions = getattr(self.output, "motion_interruptions", 0)
                    if isinstance(event, Speak):
                        speak_cue(event, self.output)
                    elif isinstance(event, Reaction):
                        self.output.feedback(event.correct)
                    if getattr(self.output, "motion_interruptions", 0) > interruptions:
                        self.trial_log.record({"event": "motion_interrupted", "stage": game.stage.value,
                                               "cue": type(event).__name__})
                with self.phase_changed:
                    if self.selection:
                        self.phase_changed.wait_for(lambda: self.phase in ("restarting", "rescued") or self.input_stop.is_set(),
                                                    timeout=max(0, selection_until - time.monotonic()))
                        self.selection = None
                    if self.input_stop.is_set():
                        return
                    self._expire_if_due()
                    if self.phase == "rescued":
                        continue
                    if self.phase == "restarting":
                        self._finish_restart()
                        continue
                    self.answer_slot = None if entering_round else game.answer_slot
                    self.stage = game.stage.value
                    self.view = self._public_view(game, include_opening=not entering_round)
                    if entering_round:
                        if command == "start" or command in GAME_SHORTCUTS:
                            self.tutorial_step = 1
                            next_phase = "tutorial"
                        else:
                            next_phase = "busy"
                            self.commands.put((("begin story", ()), False))
                    else:
                        next_phase = "complete" if game.stage == Stage.RESULTS else "playing"
                    if self.phase == "pausing" and next_phase != "complete":
                        self.phase, self.resume_phase = "paused", next_phase
                    else:
                        self.phase = next_phase
                        self.resume_phase = None
                    completed = self.phase == "complete"
                    if completed and self.trial_log is not None:
                        self.trial_log.close()
                        self.trial_log = None
                if completed:
                    self.output.play_effect("complete")
            except Exception as error:
                print(f"Player session failed: {error}", flush=True)
                with self.lock:
                    if self.phase == "rescued":
                        continue
                    if self.game is not None:
                        self.game.end("output_error")
                    if self.phase == "restarting":
                        self._finish_restart()
                        continue
                    detail = str(error) if isinstance(error, VoiceLibraryError) else "Reachy could not finish that action."
                    self.lines.append({"speaker": "Game", "text": f"{detail} Try restarting the game."})
                    self.selection = None
                    self.phase = "error"
                    self.resume_phase = None

    @staticmethod
    def _public_view(game, *, include_opening=True):
        # Explicit allowlist: keep the answer key and upcoming hints private.
        view = {"stage": game.stage.value, "inspected": game.inspected.copy()}
        if game.stage in (Stage.MISSION_1, Stage.MISSION_2):
            puzzle = game.planet
            if include_opening:
                view["opening"] = game.opening_story()
            view["names"] = puzzle.names.copy()
            view["kinds"] = {letter: CATALOG[name]["kind"] for letter, name in puzzle.names.items()}
            view["candidates"] = {letter: card_facts(name) for letter, name in puzzle.names.items()}
            view["models"] = {letter: "/assets/planets/" + CATALOG[name]["model"]
                              for letter, name in puzzle.names.items()}
        return view

    def close(self):
        with self.phase_changed:
            self.input_stop.set()
            if self.music:
                self.music.set_active(False)
            self.phase_changed.notify_all()
        if self.camera_worker is not None:
            self.camera_worker.join()
        self.commands.put(None)
        self.worker.join()
        self.timer_worker.join()
        if self.game is not None:
            self.game.end("server_closed")
        if self.trial_log is not None:
            self.trial_log.close()


class PlayerHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/projector"):
            self.respond(200, self.server.page, "text/html; charset=utf-8")
        elif self.path in ("/orbital.css", "/flight-kit.css", "/flight-score.js", "/interface-text.js", "/projector-glass.js"):
            filename = self.path[1:]
            mime = "text/css" if filename.endswith(".css") else "text/javascript"
            self.respond(200, Path(__file__).with_name(filename).read_bytes(), mime)
        elif self.path == "/assets/viewer/studio.hdr":
            self.respond(200, (Path(__file__).parent / self.path[1:]).read_bytes(), "application/octet-stream")
        elif self.path == "/assets/viewer/model-viewer.min.js":
            self.respond(200, (Path(__file__).parent / self.path[1:]).read_bytes(), "text/javascript")
        elif self.path.startswith("/assets/planets/"):
            filename = self.path.removeprefix("/assets/planets/")
            models = {planet["model"] for planet in CATALOG.values()}
            posters = {model.replace(".glb", ".webp") for model in models}
            if filename not in models | posters:
                self.send_error(404)
                return
            asset = Path(__file__).parent / "assets" / "planets" / filename
            mime = "model/gltf-binary" if filename in models else "image/webp"
            if asset.is_file():
                self.respond(200, asset.read_bytes(), mime)
            else:
                self.send_error(404)
        elif self.path in ("/facilitator", "/controller"):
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
        status, error = self.server.session.submit(command, callsign=data.get("crew"), tutorial_token=data.get("guide"))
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
    parser.add_argument("--lan", action="store_true", help="allow other devices on the local network to open the controller and projector")
    parser.add_argument("--open-controller", action="store_true", help="open the controller once the game is ready")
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
    parser.add_argument("--condition", choices=("guided", "direct"), default="guided")
    parser.add_argument("--seed", type=int, help="reproduce the crew set rotation")
    parser.add_argument("--log-dir", type=Path, default=Path("trials"))
    parser.add_argument("--session-id", help="classroom session name; reuse it with the same log directory to reopen its leaderboard")
    parser.add_argument("--team-id", default="anonymous")
    parser.add_argument("--scripted", action="store_true", help="label browser automation as scripted simulation")
    parser.add_argument("--no-sfx", action="store_true", help="start with game sound effects muted")
    parser.add_argument("--no-music", action="store_true", help="start with background music muted")
    speech = parser.add_mutually_exclusive_group()
    speech.add_argument("--terminal-speech", action="store_true", help="display dialogue without reading it aloud")
    speech.add_argument("--elevenlabs", action="store_true", help="play the recorded ElevenLabs voice (default)")
    args = parser.parse_args(argv)
    if args.seed is None:
        args.seed = secrets.randbits(32)
    if args.text_only and args.elevenlabs:
        parser.error("choose --text-only for written dialogue or omit it for ElevenLabs speech")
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
    try:
        from astro_cards import CardScanner

        card_scanner = CardScanner()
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
                                     sim=not args.robot, speech=not args.terminal_speech)
    if args.scripted:
        mode = "scripted_simulation"
    elif args.robot:
        mode = "robot"
    else:
        mode = "terminal" if args.text_only else "mujoco"
    try:
        with (
            ThreadingHTTPServer(("0.0.0.0" if args.lan else "127.0.0.1", args.port), PlayerHandler) as server,
            output_context as output, BackgroundMusic(not args.no_music) as music,
        ):
            if args.no_sfx:
                output.effects_enabled = False
            robot_camera = None
            if args.robot and args.card_camera != "webcam" and card_scanner is not None:
                robot_camera = output.mini.media.get_frame
            server.page = Path(__file__).with_name("kids.html").read_bytes()
            server.session = PlayerSession(output, card_scanner,
                                           condition=args.condition, seed=args.seed, log_dir=args.log_dir,
                                           mode=mode, session_id=args.session_id,
                                           team_id=args.team_id, scenario="browser_automation" if args.scripted else None,
                                           robot_camera=robot_camera, music=music)
            if args.robot:
                print(f"Connected to physical Reachy Mini at {args.host or '127.0.0.1'}:{daemon_port}", flush=True)
            print(f"Leaderboard session: {server.session.scoreboard.session}", flush=True)
            print(f"PC controller: http://127.0.0.1:{args.port}/controller", flush=True)
            print(f"Student projector: http://127.0.0.1:{args.port}/projector", flush=True)
            if args.lan:
                print(f"Phone access enabled: open http://<this computer's Wi-Fi IP>:{args.port}/controller on the same network.", flush=True)
            try:
                if args.open_controller:
                    import webbrowser
                    webbrowser.open(f"http://127.0.0.1:{args.port}/controller")
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.session.close()
    except (ImportError, OSError, RuntimeError) as error:
        parser.exit(1, f"ASTROBOT could not start: {error}\n")


if __name__ == "__main__":
    main()
