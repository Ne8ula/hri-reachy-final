"""Open a card and keyboard console for the local Reachy Mini simulator."""

import argparse
import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from astrobot import keyboard_action
from game import Game, Pulse, Reaction, Speak, Stage, make_signals, opening_dialogue
from reachy_output import open_reachy


class PlayerSession:
    def __init__(self, output, count, card_scanner=None, *, presentation="step"):
        self.output = output
        self.count = count
        self.card_scanner = card_scanner
        self.presentation = presentation
        self.phase = "ready"
        self.slot = 0
        self.answer_slot = None
        self.ready_to_answer = False
        self.lines = []
        self.lock = threading.Lock()
        self.camera_lock = threading.Lock()
        self.commands = queue.SimpleQueue()
        self.worker = threading.Thread(target=self._play, daemon=True)
        self.worker.start()

    def snapshot(self):
        with self.lock:
            return {"phase": self.phase, "count": self.count, "slot": self.slot,
                    "answer_slot": self.answer_slot, "camera": self.card_scanner is not None,
                    "ready_to_answer": self.ready_to_answer, "presentation": self.presentation,
                    "voice": self.output.voice_status, "lines": self.lines.copy()}

    def submit(self, text, *, from_card=False):
        text = text.strip()
        command = text.lower()
        with self.lock:
            if command == "restart":
                if self.phase == "busy":
                    self.phase = "restarting"
                elif self.phase != "restarting":
                    self._reset()
                return 200, None
            if self.phase in ("busy", "restarting"):
                return 409, "Wait for Reachy to finish before entering another command."
            if self.phase == "ready" and command == "start":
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

    def _reset(self):
        self.phase, self.slot = "ready", 0
        self.answer_slot = None
        self.ready_to_answer = False
        self.lines.clear()

    def scan_card_frame(self, jpeg):
        if self.card_scanner is None:
            return 503, "Card scanning requires OpenCV on the game computer."

        import cv2
        import numpy as np

        with self.camera_lock:
            with self.lock:
                if self.phase != "playing":
                    return 200, None
                accepting_answer = self.answer_slot is not None
            try:
                frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
                if frame is None or frame.size > 2_100_000:
                    return 400, "The camera image could not be read."
                actions = self.card_scanner.scan(frame)
            except cv2.error:
                return 400, "The camera image could not be read."

            for action in actions:
                if action.command == "answer":
                    if accepting_answer:
                        return self.submit(action.answers[0], from_card=True)
                elif action.command == "submit":
                    return self.submit(f"submit {''.join(action.answers)}", from_card=True)
                else:
                    return self.submit("next" if action.command == "scan" else action.command, from_card=True)
        return 200, None

    def _play(self):
        game = None
        for (command, answers, slot), from_card in iter(self.commands.get, None):
            try:
                with self.lock:
                    if self.phase == "restarting":
                        self._reset()
                        continue
                if from_card:
                    self.output.card_scanned()
                if command == "start":
                    game = Game(make_signals(self.count), presentation=self.presentation)
                    events = game.start()
                else:
                    events = game.handle(command, answers=answers, slot=slot)
                for event in events:
                    with self.lock:
                        if self.phase == "restarting":
                            break
                        if isinstance(event, Speak):
                            self.lines.append({"speaker": "Reachy", "text": event.text})
                    if isinstance(event, Speak):
                        self.output.speak(event.spoken_text or event.text, event.emotion)
                    elif isinstance(event, Pulse):
                        self.output.signal(event.interval, event.count)
                    elif isinstance(event, Reaction):
                        self.output.feedback(event.correct)
                with self.lock:
                    if self.phase == "restarting":
                        self._reset()
                        continue
                    self.slot = game.current + 1
                    self.answer_slot = game.answer_slot
                    self.ready_to_answer = game.ready_to_answer
                    self.phase = "complete" if game.stage == Stage.MISSION_2 else "playing"
            except Exception as error:
                print(f"Player session failed: {error}", flush=True)
                with self.lock:
                    if self.phase == "restarting":
                        self._reset()
                        continue
                    self.lines.append({"speaker": "Game", "text": "Reachy could not finish that action. Try restarting the game."})
                    self.phase = "error"

    def close(self):
        self.commands.put(None)
        self.worker.join()


class PlayerHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            self.respond(200, self.server.page, "text/html; charset=utf-8")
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765, help="the browser console port")
    parser.add_argument("--sim-port", type=int, default=8010, help="the MuJoCo simulator port")
    parser.add_argument("--full", action="store_true", help="play all six signals")
    speech = parser.add_mutually_exclusive_group()
    speech.add_argument("--terminal-speech", action="store_true", help="display dialogue without reading it aloud")
    speech.add_argument("--elevenlabs", action="store_true", help="use the configured ElevenLabs voice for dialogue")
    args = parser.parse_args()
    count = 6 if args.full else 3
    try:
        from astro_cards import CardScanner

        card_scanner = CardScanner(answer_count=count)
    except (ImportError, RuntimeError) as error:
        print(f"Camera card scanning is unavailable. {error}", flush=True)
        card_scanner = None
    with open_reachy(port=args.sim_port, sim=True, speech=not args.terminal_speech,
                     elevenlabs=args.elevenlabs, opening=opening_dialogue()) as output:
        with ThreadingHTTPServer(("127.0.0.1", args.port), PlayerHandler) as server:
            server.page = Path(__file__).with_name("player.html").read_bytes()
            server.session = PlayerSession(output, count, card_scanner,
                                           presentation="step" if args.full else "broadcast")
            print(f"Player console ready at http://127.0.0.1:{args.port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            finally:
                server.session.close()


if __name__ == "__main__":
    main()
