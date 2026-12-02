"""Send speech, card chimes, and feedback to a Reachy Mini."""

from __future__ import annotations

from contextlib import contextmanager, suppress
from http.client import HTTPConnection, HTTPException
import json
from math import pi, radians, sin
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import monotonic, sleep
from typing import TYPE_CHECKING, Iterator
import wave

from game import Emotion
from sound_effects import GameSoundOutput
from voice_library import VoiceLibrary

if TYPE_CHECKING:
    from reachy_mini import ReachyMini
    from reachy_mini.motion.recorded_move import RecordedMove


SAMPLE_RATE = 16_000
EXPRESSION_FRAME_SECONDS = 1 / 40
EXPRESSION_BLEND_SECONDS = 0.4
FACE_TRACKING_WEIGHT = 0.75

EMOTIONS_DATASET = "pollen-robotics/reachy-mini-emotions-library"
INSTRUCTION_MOVES = {
    Emotion.WELCOMING: "cheerful1",
    Emotion.ATTENTIVE: "helpful1",
    Emotion.ENCOURAGING: "grateful1",
    Emotion.CELEBRATING: "cheerful1",
}

# Head pitch, head roll, body turn in degrees, and antenna spread in radians.
SENTENCE_GESTURES = {
    Emotion.NEUTRAL: (3, 1, 4, 0.08),
    Emotion.WELCOMING: (2, 4, -9, 0.14),
    Emotion.ATTENTIVE: (5, 1, 7, 0.10),
    Emotion.ENCOURAGING: (3, -3, -8, 0.12),
    Emotion.CELEBRATING: (-4, 5, 15, 0.20),
}

SENTENCE_BREAK = re.compile(r'(?<=[.!?])\s+|(?<=[.!?]["”])\s+')


def _load_instruction_moves() -> dict[Emotion, RecordedMove]:
    from huggingface_hub import snapshot_download
    from huggingface_hub.errors import HfHubHTTPError, LocalEntryNotFoundError
    from reachy_mini.motion.recorded_move import RecordedMoves

    try:
        # RecordedMoves tries the Internet on a cache miss. Use built-in gestures in that case.
        snapshot_download(EMOTIONS_DATASET, repo_type="dataset", local_files_only=True)
        library = RecordedMoves(EMOTIONS_DATASET)
    except (HfHubHTTPError, LocalEntryNotFoundError, OSError, ValueError):
        print("Could not load the Reachy Mini emotion recordings. Using the built-in body gestures.",
              file=sys.stderr)
        return {}
    available = set(library.list_moves())
    return {emotion: library.get(name) for emotion, name in INSTRUCTION_MOVES.items() if name in available}


def _write_mono_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(SAMPLE_RATE)
        audio.writeframes(pcm)


@contextmanager
def play_host_sound(path: Path) -> Iterator[None]:
    if sys.platform == "win32":
        player = shutil.which("ffplay")
        if player is None:
            import winsound

            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            try:
                yield
            finally:
                winsound.PlaySound(None, 0)
            return
        command = [player, "-nodisp", "-autoexit", "-loglevel", "error", str(path)]
    else:
        player = next(
            (executable for name in ("afplay", "aplay", "paplay") if (executable := shutil.which(name))),
            None,
        )
        if player is None:
            raise RuntimeError("Install afplay, aplay, or paplay to play ASTROBOT on this computer.")
        command = [player, str(path)]

    with subprocess.Popen(command, stderr=subprocess.PIPE, text=True,
                          creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0) as playback:
        try:
            yield
            _, error = playback.communicate(timeout=2)
            if playback.returncode:
                raise RuntimeError(f"Audio playback failed: {error.strip()}")
        finally:
            if playback.poll() is None:
                playback.kill()
                playback.communicate()


def _expression_times(duration: float) -> Iterator[float]:
    started_at = monotonic()
    while (elapsed := monotonic() - started_at) < duration:
        yield elapsed
        # Keep the original playback clock when one update arrives late.
        now = monotonic()
        next_frame = int((now - started_at) / EXPRESSION_FRAME_SECONDS) + 1
        deadline = started_at + min(duration, next_frame * EXPRESSION_FRAME_SECONDS)
        sleep(max(0.0, deadline - now))


class ReachyOutput(GameSoundOutput):
    """An output adapter for a connected Reachy Mini SDK instance."""

    def __init__(
        self, mini: ReachyMini, *, sim: bool = False, speech: bool = True,
        voice: VoiceLibrary | None = None,
        instruction_moves: dict[Emotion, RecordedMove] | None = None,
    ):
        self.mini = mini
        self.sim = sim
        self.speech = speech
        self.voice = voice if voice is not None or not speech else VoiceLibrary()
        self.instruction_moves = instruction_moves or {}
        self.motion_interruptions = 0
        self.voice_status = "Recorded ElevenLabs voice" if speech else "Dialogue shown as text"

    def speak(self, text: str, emotion: Emotion = Emotion.NEUTRAL) -> None:
        text = text.strip()
        if not text:
            return
        reading_time = len(text.split()) / 3
        if not self.speech:
            self._animate_speech(text, emotion, reading_time)
            return
        path, duration = self.voice.clip(text, emotion)
        self._speak_clip(text, emotion, path, duration)

    def _speak_clip(self, text: str, emotion: Emotion, path: Path, duration: float) -> None:
        with self.duck_music(), self._play_sound(path):
            self._animate_speech(text, emotion, duration)
            if not self.sim:
                # Allow the robot's asynchronous player to finish before the next sound.
                sleep(0.08)

    def _animate_speech(self, text: str, emotion: Emotion, duration: float) -> None:
        with self._gesture(duration):
            # Keep speech in one clip. Estimate sentence boundaries for gestures only.
            weights = [len(sentence.split()) + 1 for sentence in SENTENCE_BREAK.split(text)]
            seconds_per_weight = duration / sum(weights)
            deadline = monotonic()
            if emotion == Emotion.CELEBRATING:
                self._express(emotion, duration)

            for weight in weights:
                deadline += weight * seconds_per_weight
                remaining = deadline - monotonic()
                if remaining >= EXPRESSION_FRAME_SECONDS:
                    self._express(emotion, remaining)
                sleep(max(0.0, deadline - monotonic()))

    @contextmanager
    def _gesture(self, duration: float) -> Iterator[None]:
        from websockets.exceptions import ConnectionClosed

        deadline = monotonic() + duration
        try:
            yield
        except (ConnectionError, ConnectionClosed, TimeoutError) as error:
            if self.sim:
                raise
            self.motion_interruptions += 1
            print(f"Reachy's gesture was interrupted. Continuing the cue. {error}", file=sys.stderr)
            sleep(max(0.0, deadline - monotonic()))

    def _rest_pose(self):
        from reachy_mini.reachy_mini import INIT_ANTENNAS_JOINT_POSITIONS, INIT_HEAD_POSE

        # The daemon blends the camera aim with this pose. Using the measured
        # head pose here would feed the previous tracking offset into the next move.
        return INIT_HEAD_POSE, INIT_ANTENNAS_JOINT_POSITIONS, 0.0

    def _express(self, emotion: Emotion, seconds: float) -> None:
        recording = self.instruction_moves.get(emotion)
        if recording is not None and recording.duration <= seconds:
            self._play_instruction_move(recording)
            return

        from reachy_mini.utils import create_head_pose

        rest_head, rest_antennas, rest_yaw = self._rest_pose()
        pitch, roll, yaw, spread = SENTENCE_GESTURES[emotion]
        duration = min(1.6, seconds)
        try:
            for elapsed in _expression_times(duration):
                phase = elapsed / duration
                strength = sin(pi * phase) ** 2
                turn = strength * sin(2 * pi * phase) if emotion == Emotion.CELEBRATING else strength
                self.mini.set_target(
                    head=rest_head @ create_head_pose(pitch=pitch * strength, roll=roll * turn),
                    antennas=self._offset_antennas(rest_antennas, spread * strength),
                    body_yaw=rest_yaw + radians(yaw) * turn,
                )
        finally:
            self.mini.set_target(head=rest_head, antennas=rest_antennas, body_yaw=rest_yaw)

    def _play_instruction_move(self, recording: RecordedMove) -> None:
        from reachy_mini.utils.interpolation import linear_pose_interpolation

        rest_head, rest_antennas, rest_yaw = self._rest_pose()
        duration = recording.duration
        blend_seconds = min(EXPRESSION_BLEND_SECONDS, duration / 2)
        try:
            for elapsed in _expression_times(duration):
                head, antennas, yaw = recording.evaluate(elapsed)
                blend = min(1.0, elapsed / blend_seconds, (duration - elapsed) / blend_seconds)
                weight = blend * blend * (3 - 2 * blend)
                self.mini.set_target(
                    head=linear_pose_interpolation(rest_head, head, weight),
                    antennas=[rest + weight * (target - rest) for rest, target in zip(rest_antennas, antennas)],
                    body_yaw=rest_yaw + weight * (yaw - rest_yaw),
                )

        finally:
            self.mini.set_target(head=rest_head, antennas=rest_antennas, body_yaw=rest_yaw)

    def card_scanned(self) -> None:
        self.play_effect("scan")

    def _effect_playback(self, name: str, path: Path):
        if name == "scan":
            return self._play_sound(path)
        return play_host_sound(path)

    def feedback(self, correct: bool) -> None:
        with self.effect_audio("correct" if correct else "retry"), self._gesture(0.5):
            rest = list(self.mini.get_present_antenna_joint_positions())
            accent = self._offset_antennas(rest, 0.25 if correct else -0.18)
            self.mini.goto_target(antennas=accent, duration=0.25, body_yaw=None)
            self.mini.goto_target(antennas=rest, duration=0.25, body_yaw=None)

    @contextmanager
    def _play_sound(self, path: Path) -> Iterator[None]:
        if not self.sim:
            self.mini.media.play_sound(str(path))
            try:
                yield
            except BaseException:
                with suppress(Exception):
                    self.mini.media.stop_playing()
                raise
            return

        with play_host_sound(path):
            yield

    @staticmethod
    def _offset_antennas(rest: list[float], offset: float) -> list[float]:
        positions = []
        for angle, delta in zip(rest, (offset, -offset)):
            limit = max(1.0, abs(angle))
            positions.append(max(-limit, min(limit, angle + delta)))
        return positions


@contextmanager
def open_reachy(
    host: str | None = None,
    local: bool = False,
    *,
    port: int = 8000,
    sim: bool = False,
    speech: bool = True,
) -> Iterator[ReachyOutput]:
    """Connect to an existing daemon and yield a ReachyOutput adapter."""
    if (local or sim) and host:
        raise ValueError("Choose a remote robot host or local mode.")
    if not (sim or local or host):
        raise ValueError("Provide the intended robot's address or select a local USB daemon.")
    voice = VoiceLibrary() if speech else None
    daemon_host = host or "127.0.0.1"
    if sim:
        _check_simulator(port)
    else:
        _check_physical_robot(daemon_host, port)
    try:
        from reachy_mini import ReachyMini
    except ImportError as error:
        raise RuntimeError(
            "Could not import the Reachy Mini SDK. Install reachy-mini and its media dependencies "
            "in a Python 3.12 environment."
        ) from error

    with ReachyMini(
        host=daemon_host,
        port=port,
        connection_mode="localhost_only" if local or sim else "network",
        spawn_daemon=False,
        media_backend="no_media" if sim else "default",
    ) as mini:
        if local and not sim and sys.platform == "darwin":
            from reachy_mini.media.device_detection import get_audio_device

            # Without the USB sink, the SDK falls back to the Mac's default speaker.
            if get_audio_device("Sink") is None:
                raise RuntimeError("Reachy's USB speaker was not detected. Reconnect the robot and "
                                   "check its speaker in Reachy Mini Control before starting the flight.")
        if not sim and mini.media.get_output_audio_samplerate() <= 0:
            raise RuntimeError("Reachy Mini audio is unavailable. Check the SDK media setup and robot daemon.")
        output = ReachyOutput(mini, sim=sim, speech=speech, voice=voice,
                              instruction_moves=_load_instruction_moves())
        head, antennas, body_yaw = output._rest_pose()
        mini.goto_target(head=head, antennas=antennas, body_yaw=body_yaw, duration=1.6 if sim else 2.5)
        if not sim:
            mini.start_head_tracking(weight=FACE_TRACKING_WEIGHT)
        try:
            yield output
        finally:
            if not sim:
                try:
                    mini.stop_head_tracking()
                except ConnectionError as error:
                    print(f"Could not stop Reachy's head tracking. {error}", file=sys.stderr)


def _daemon_status(host: str, port: int) -> dict:
    endpoint = f"{host}:{port}"
    connection = HTTPConnection(host, port, timeout=2)
    try:
        connection.request("GET", "/api/daemon/status")
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Reachy Mini daemon at {endpoint} returned HTTP {response.status}.")
        status = json.load(response)
    except (OSError, ValueError, HTTPException) as error:
        raise RuntimeError(f"Could not read the Reachy Mini daemon status at {endpoint}. {error}") from error
    finally:
        connection.close()
    if not isinstance(status, dict):
        raise RuntimeError(f"Reachy Mini daemon at {endpoint} returned an invalid status.")
    return status


def _check_simulator(port: int) -> None:
    """Verify the loopback daemon is ready and will drive only a simulator."""
    status = _daemon_status("127.0.0.1", port)
    if status.get("simulation_enabled") is not True or status.get("mockup_sim_enabled"):
        raise RuntimeError(f"The daemon on port {port} is not a MuJoCo simulator.")
    if status.get("state") != "running":
        raise RuntimeError(f"The MuJoCo simulator on port {port} is not ready.")


def _check_physical_robot(host: str, port: int) -> None:
    """Verify the target is a running physical daemon before connecting the SDK."""
    status = _daemon_status(host, port)
    if status.get("state") != "running":
        detail = status.get("error") or "Start it in Reachy Mini Control."
        raise RuntimeError(f"The Reachy Mini daemon at {host}:{port} is not running. {detail}")
    if status.get("simulation_enabled") is not False or status.get("mockup_sim_enabled"):
        raise RuntimeError(f"The daemon at {host}:{port} is not running a physical Reachy Mini.")
    if status.get("no_media"):
        raise RuntimeError(f"Media is disabled on the Reachy Mini daemon at {host}:{port}. Enable media for mission audio.")
    backend = status.get("backend_status") or {}
    if backend.get("motor_control_mode") == "disabled":
        raise RuntimeError(f"The motors at {host}:{port} are disabled. Wake Reachy in Reachy Mini Control first.")
