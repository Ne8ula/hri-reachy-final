"""Send speech, pulsar signals, and feedback to a Reachy Mini."""

from __future__ import annotations

from array import array
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, suppress
from http.client import HTTPConnection, HTTPException
import json
from math import isfinite, pi, radians, sin
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from typing import TYPE_CHECKING, Iterator
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
import wave

from game import Emotion, Speak

if TYPE_CHECKING:
    from reachy_mini import ReachyMini
    from reachy_mini.motion.recorded_move import RecordedMove


SAMPLE_RATE = 16_000
SIGNAL_LEAD_IN = 0.2
ANTENNA_OFFSET = 0.22
BEAT_MOTION_SECONDS = 0.22
BEAT_MOTION_STEPS = 10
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
SPEECH_SILENCE_LEVEL = 32  # About -60 dB relative to full-scale 16-bit audio.
SPEECH_PAUSE_LIMIT = 0.25
SPEECH_PAUSE_RETAINED = 0.20
SPEECH_EDGE_PAUSE = 0.08


def _load_instruction_moves() -> dict[Emotion, RecordedMove]:
    from huggingface_hub.errors import HfHubHTTPError, LocalEntryNotFoundError
    from reachy_mini.motion.recorded_move import RecordedMoves

    try:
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


def _shorten_speech_pauses(path: Path) -> float:
    with wave.open(str(path), "rb") as audio:
        params = audio.getparams()
        duration = params.nframes / params.framerate
        if params.nchannels != 1 or params.sampwidth != 2:
            return duration
        samples = array("h", audio.readframes(params.nframes))

    window = max(1, round(params.framerate * 0.01))
    pause_limit = round(params.framerate * SPEECH_PAUSE_LIMIT)
    keep_each_side = round(params.framerate * SPEECH_PAUSE_RETAINED / 2)
    edge_pause = round(params.framerate * SPEECH_EDGE_PAUSE)
    shortened = array("h")
    quiet_start = copy_from = 0
    # Process the trailing gap at the end as well as gaps between words.
    for offset in range(0, len(samples) + window, window):
        block = samples[offset:offset + window]
        if block and all(abs(sample) <= SPEECH_SILENCE_LEVEL for sample in block):
            continue
        quiet_end = min(offset, len(samples))
        at_start = quiet_start == 0
        at_end = quiet_end == len(samples)
        if quiet_end - quiet_start > (edge_pause if at_start or at_end else pause_limit):
            if at_start:
                keep_before, keep_after = 0, edge_pause
            elif at_end:
                keep_before, keep_after = edge_pause, 0
            else:
                keep_before = keep_after = keep_each_side
            shortened.extend(samples[copy_from:quiet_start + keep_before])
            copy_from = quiet_end - keep_after
        quiet_start = min(offset + window, len(samples))

    if copy_from == 0:
        return duration
    shortened.extend(samples[copy_from:])
    with wave.open(str(path), "wb") as audio:
        audio.setparams(params)
        audio.writeframes(shortened.tobytes())
    return len(shortened) / params.framerate


def _synthesize_speech(text: str, path: Path) -> float:
    say_args = ["-o", str(path), "--file-format=WAVE", "--data-format=LEI16@16000", "-f", "-"]
    espeak_args = ["--stdin", "-w", str(path)]
    candidates = (("say", say_args), ("espeak-ng", espeak_args), ("espeak", espeak_args))
    failures = []
    for name, arguments in candidates:
        executable = shutil.which(name)
        if executable is None:
            continue
        try:
            path.unlink(missing_ok=True)
            result = subprocess.run(
                [executable, *arguments], input=text, encoding="utf-8",
                capture_output=True, timeout=30,
            )
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or f"exit status {result.returncode}")
            with wave.open(str(path), "rb") as audio:
                if audio.getnframes() == 0:
                    raise RuntimeError("returned an empty audio file")
                return audio.getnframes() / audio.getframerate()
        except (OSError, EOFError, wave.Error, subprocess.SubprocessError, RuntimeError) as error:
            failures.append(f"{name}: {error}")

    detail = "; ".join(failures) or "no speech synthesizer found"
    raise RuntimeError(
        f"Could not synthesize Reachy's speech ({detail}). "
        "Test macOS say in a normal terminal or install eSpeak NG."
    )


@contextmanager
def _prepare_opening(lines: tuple[Speak, ...]) -> Iterator[dict[str, tuple[Path, float]]]:
    clips = {}
    if not lines:
        yield clips
        return
    with TemporaryDirectory(prefix="reachy-opening-") as directory:
        folder = Path(directory)

        def render(entry):
            index, line = entry
            text = line.spoken_text or line.text
            path = folder / f"{folder.name}-{index}.wav"
            try:
                _synthesize_speech(text, path)
            except RuntimeError:
                # Let the normal speech path retry and handle unavailable voices.
                return text, None
            return text, (path, _shorten_speech_pauses(path))

        with ThreadPoolExecutor(max_workers=3) as workers:
            for text, clip in workers.map(render, enumerate(lines)):
                if clip is not None:
                    clips[text] = clip
        yield clips


def _synthesize_elevenlabs(
    text: str, path: Path, emotion: Emotion, api_key: str, voice_id: str,
) -> float:
    body = {"text": text, "model_id": "eleven_multilingual_v2"}
    if emotion == Emotion.ENCOURAGING:
        body["voice_settings"] = {"speed": 0.9}
    voice = quote(voice_id, safe="")
    request = Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_{SAMPLE_RATE}",
        data=json.dumps(body).encode("utf-8"),
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=8) as response:
            content_type = response.headers.get_content_type()
            pcm = response.read()
    except HTTPError as error:
        guidance = {
            401: "Check the API key and its Text to Speech permission.",
            403: "Check that your account and key can use the selected voice.",
            404: "Copy the voice ID again from My Voices.",
            429: "Try again after the ElevenLabs request limit clears.",
        }.get(error.code, "")
        raise RuntimeError(f"ElevenLabs returned HTTP {error.code}. {guidance}".rstrip()) from None
    except (OSError, HTTPException, ValueError):
        raise RuntimeError("Could not reach the ElevenLabs speech service.") from None

    if content_type == "application/json" or content_type.startswith("text/") or not pcm or len(pcm) % 2:
        raise RuntimeError("ElevenLabs returned an invalid PCM response.")
    _write_mono_wav(path, pcm)
    return len(pcm) / (2 * SAMPLE_RATE)


def _tone(frequency: float, width: float) -> bytes:
    sample_count = round(width * SAMPLE_RATE)
    ramp = round(0.008 * SAMPLE_RATE)
    samples = []
    for index in range(sample_count):
        envelope = min(1, index / ramp, (sample_count - 1 - index) / ramp)
        samples.append(round(8_000 * envelope * sin(2 * pi * frequency * index / SAMPLE_RATE)))
    return struct.pack(f"<{sample_count}h", *samples)


def _write_signal(path: Path, interval: float, pulses: int, width: float) -> None:
    """Put the whole signal in one WAV so its beat spacing is fixed."""
    beep = _tone(780, width)
    period = round(interval * SAMPLE_RATE)
    gap = b"\0\0" * (period - len(beep) // 2)
    lead_in = b"\0\0" * round(SIGNAL_LEAD_IN * SAMPLE_RATE)
    _write_mono_wav(path, lead_in + gap.join([beep] * pulses))


def _expression_times(duration: float) -> Iterator[float]:
    started_at = monotonic()
    while (elapsed := monotonic() - started_at) < duration:
        yield elapsed
        # Keep the original playback clock when one update arrives late.
        now = monotonic()
        next_frame = int((now - started_at) / EXPRESSION_FRAME_SECONDS) + 1
        deadline = started_at + min(duration, next_frame * EXPRESSION_FRAME_SECONDS)
        sleep(max(0.0, deadline - now))


class ReachyOutput:
    """An output adapter for a connected Reachy Mini SDK instance."""

    def __init__(
        self, mini: ReachyMini, *, sim: bool = False, speech: bool = True,
        elevenlabs_voice: tuple[str, str] | None = None,
        instruction_moves: dict[Emotion, RecordedMove] | None = None,
        opening_clips: dict[str, tuple[Path, float]] | None = None,
    ):
        self.mini = mini
        self.sim = sim
        self.speech = speech
        self.elevenlabs_voice = elevenlabs_voice
        self.elevenlabs_error: str | None = None
        self.instruction_moves = instruction_moves or {}
        self.opening_clips = opening_clips or {}
        self.motion_interruptions = 0
        self.voice_status = "Local voice" if speech else "Dialogue shown as text"
        if speech and elevenlabs_voice is not None:
            self.voice_status = "ElevenLabs selected · waiting for the first line"

    def _render_speech(self, text: str, path: Path, emotion: Emotion) -> float:
        if self.elevenlabs_voice is not None:
            try:
                duration = _synthesize_elevenlabs(text, path, emotion, *self.elevenlabs_voice)
                self.voice_status = "ElevenLabs voice"
                return duration
            except RuntimeError as error:
                self.elevenlabs_voice = None
                self.elevenlabs_error = str(error)
                self.voice_status = f"Local voice fallback · {self.elevenlabs_error}"
                print(f"{error} Using local speech for the rest of this session.", file=sys.stderr)
        return _synthesize_speech(text, path)

    def speak(self, text: str, emotion: Emotion = Emotion.NEUTRAL) -> None:
        text = text.strip()
        if not text:
            return
        reading_time = len(text.split()) / 3
        if not self.speech:
            self._animate_speech(text, emotion, reading_time)
            return
        if text in self.opening_clips:
            self._speak_clip(text, emotion, *self.opening_clips[text])
            return
        with TemporaryDirectory(prefix="reachy-speech-") as directory:
            folder = Path(directory)
            path = folder / f"{folder.name}.wav"
            try:
                self._render_speech(text, path, emotion)
            except RuntimeError as error:
                if not self.sim:
                    raise
                self.speech = False
                self.voice_status = f"Dialogue shown as text · {self.elevenlabs_error or 'Local speech unavailable.'}"
                print(f"{error} Continuing with terminal dialogue.", file=sys.stderr)
                self._animate_speech(text, emotion, reading_time)
                return
            self._speak_clip(text, emotion, path, _shorten_speech_pauses(path))

    def _speak_clip(self, text: str, emotion: Emotion, path: Path, duration: float) -> None:
        with self._play_sound(path):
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
        """Play a short two-note confirmation before responding to the card."""
        pcm = _tone(1040, 0.055) + b"\0\0" * round(0.015 * SAMPLE_RATE) + _tone(1470, 0.085)
        with self._play_tone_clip(pcm):
            sleep(len(pcm) / (2 * SAMPLE_RATE) + 0.06)

    def signal(self, interval: float, pulses: int) -> None:
        if not isfinite(interval) or interval < 0.1 or pulses < 1:
            raise ValueError("A pulsar signal needs at least one pulse and an interval of 0.1 seconds or more.")

        width = min(0.12, interval * 0.45)
        head, antennas, body_yaw = self._rest_pose()
        rest = {"head": head, "antennas": antennas, "body_yaw": body_yaw}
        accents = self._beat_poses(head, antennas, body_yaw)
        step_seconds = min(BEAT_MOTION_SECONDS, interval * 0.9) / BEAT_MOTION_STEPS
        duration = SIGNAL_LEAD_IN + (pulses - 1) * interval + step_seconds * BEAT_MOTION_STEPS
        with TemporaryDirectory(prefix="reachy-pulsar-") as directory:
            folder = Path(directory)
            path = folder / f"{folder.name}.wav"
            _write_signal(path, interval, pulses, width)
            with self._play_sound(path), self._gesture(duration):
                # Playback starts asynchronously. The file's lead-in leaves time
                # to schedule antenna accents while the same clip is playing.
                first_pulse = monotonic() + SIGNAL_LEAD_IN
                try:
                    for index in range(pulses):
                        onset = first_pulse + index * interval
                        sleep(max(0.0, onset - monotonic()))
                        if self.sim:
                            print("*", end=" ", flush=True)
                        for step, pose in enumerate(accents[index % 2], start=1):
                            sleep(max(0.0, onset + step * step_seconds - monotonic()))
                            self.mini.set_target(**pose)
                        sleep(max(0.0, onset + BEAT_MOTION_STEPS * step_seconds - monotonic()))
                        self.mini.set_target(**rest)
                except BaseException:
                    with suppress(Exception):
                        self.mini.set_target(**rest)
                    raise
                finally:
                    if self.sim:
                        print()

    def _beat_poses(self, head, antennas, body_yaw):
        from reachy_mini.utils import create_head_pose

        # Lift and tilt the head up with each beep, then ease back to rest.
        strengths = [sin(pi * step / BEAT_MOTION_STEPS) ** 2 for step in range(1, BEAT_MOTION_STEPS)]
        return [
            [
                {
                    "head": head @ create_head_pose(
                        z=4 * strength, pitch=-8 * strength, roll=direction * 2 * strength, mm=True,
                    ),
                    "antennas": self._offset_antennas(antennas, ANTENNA_OFFSET * strength),
                    "body_yaw": body_yaw + direction * (3.5 * pi / 180) * strength,
                }
                for strength in strengths
            ]
            for direction in (1, -1)
        ]

    def feedback(self, correct: bool) -> None:
        if correct:
            pcm = _tone(660, 0.10) + _tone(830, 0.10) + _tone(1046, 0.20)
        else:
            pcm = _tone(480, 0.14) + _tone(400, 0.20)
        with self._play_tone_clip(pcm), self._gesture(0.5):
            rest = list(self.mini.get_present_antenna_joint_positions())
            accent = self._offset_antennas(rest, 0.25 if correct else -0.18)
            self.mini.goto_target(antennas=accent, duration=0.25, body_yaw=None)
            self.mini.goto_target(antennas=rest, duration=0.25, body_yaw=None)

    @contextmanager
    def _play_tone_clip(self, pcm: bytes) -> Iterator[None]:
        with TemporaryDirectory(prefix="reachy-tone-") as directory:
            folder = Path(directory)
            path = folder / f"{folder.name}.wav"
            _write_mono_wav(path, pcm)
            with self._play_sound(path):
                yield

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

        if sys.platform == "win32":
            import winsound

            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC)
            try:
                yield
            finally:
                winsound.PlaySound(None, 0)
            return

        player = next(
            (executable for name in ("afplay", "aplay", "paplay") if (executable := shutil.which(name))),
            None,
        )
        if player is None:
            print("No host audio player found. Install afplay, aplay, or paplay for simulator audio.", file=sys.stderr)
            yield
            return

        with subprocess.Popen([player, str(path)], stderr=subprocess.PIPE, text=True) as playback:
            try:
                yield
                _, error = playback.communicate(timeout=2)
                if playback.returncode:
                    print(f"Simulator audio playback failed: {error.strip()}", file=sys.stderr)
            finally:
                if playback.poll() is None:
                    playback.kill()
                    playback.communicate()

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
    elevenlabs: bool = False,
    opening: tuple[Speak, ...] = (),
) -> Iterator[ReachyOutput]:
    """Connect to an existing daemon and yield a ReachyOutput adapter."""
    if (local or sim) and host:
        raise ValueError("Choose a remote robot host or local mode.")
    if not (sim or local or host):
        raise ValueError("Provide the intended robot's address or select a local USB daemon.")
    elevenlabs_voice = None
    if elevenlabs and speech:
        api_key = os.getenv("ELEVENLABS_API_KEY", "").strip()
        voice_id = os.getenv("ELEVENLABS_VOICE_ID", "").strip()
        if not api_key or not voice_id:
            raise RuntimeError("--elevenlabs requires ELEVENLABS_API_KEY and ELEVENLABS_VOICE_ID.")
        elevenlabs_voice = (api_key, voice_id)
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
        if not sim and mini.media.get_output_audio_samplerate() <= 0:
            raise RuntimeError("Reachy Mini audio is unavailable. Check the SDK media setup and robot daemon.")
        output = ReachyOutput(mini, sim=sim, speech=speech, elevenlabs_voice=elevenlabs_voice,
                              instruction_moves=_load_instruction_moves())
        head, antennas, body_yaw = output._rest_pose()
        mini.goto_target(head=head, antennas=antennas, body_yaw=body_yaw, duration=1.6 if sim else 2.5)
        local_opening = opening if speech and elevenlabs_voice is None else ()
        with _prepare_opening(local_opening) as opening_clips:
            output.opening_clips = opening_clips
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
