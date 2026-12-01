"""Generate ASTROBOT's one-shot UI sounds with the local ElevenLabs credentials."""

from array import array
from http.client import HTTPException
import json
import os
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from generate_voice import load_elevenlabs_voice
from reachy_output import SAMPLE_RATE, _write_mono_wav
from sound_effects import SFX_DIR


# Requested duration in seconds, mix peak in dBFS, and the individual gesture.
CUES = {
    "correct": (0.5, -10, "A satisfying bright bubble pop, immediately answered by one higher glass plink. "
                "A tiny rising major third, springy and friendly. Snap into silence."),
    "retry": (0.5, -15, "Two soft hollow wooden synth taps stepping gently downward. Curious, forgiving, "
              "like a console asking you to look again. Dry and rounded, never a buzzer."),
    "scan": (0.5, -17, "One very short neutral tactile scanner tick, a little plastic switch with a "
             "pinpoint electronic chirp. One pulse, no rising or falling melody."),
    "hint": (0.6, -14, "A single inquisitive sonar droplet blooms into a faint glass overtone, as if "
             "a clue has appeared on a small radar screen. Soft attack and quick decay."),
    "round": (0.8, -13, "A miniature radio locks onto a planet's signal: a soft airy synth sweep "
              "resolves into one clear warm beacon tone. Compact and expectant."),
    "complete": (1.2, -11, "A tiny homecoming flourish: three warm glass-synth notes forming an "
                 "ascending major arpeggio, the last one landing in a short soft shimmer."),
}


def soften_hint(samples):
    # Tame high-frequency shimmer on the small mono speaker.
    return array("h", ((before + 2 * center + after) // 4
                       for before, center, after in zip(samples, samples[1:], samples[2:])))


def generate(name, key):
    duration, peak_db, gesture = CUES[name]
    prompt = ("One isolated UI sound for a friendly space robot game. " + gesture
              + " Immediate onset. Clean close sound, silence behind it. No speech, music bed, or ambience.")
    request = Request(
        f"https://api.elevenlabs.io/v1/sound-generation?output_format=pcm_{SAMPLE_RATE}",
        data=json.dumps({"text": prompt, "duration_seconds": duration, "prompt_influence": 0.6,
                         "model_id": "eleven_text_to_sound_v3", "loop": False}).encode(),
        headers={"Content-Type": "application/json", "xi-api-key": key},
    )
    try:
        with urlopen(request, timeout=90) as response:
            if response.headers.get_content_type() not in ("audio/pcm", "audio/x-pcm", "application/octet-stream",
                                                           "audio/basic", "audio/l16"):
                raise RuntimeError(f"Unexpected audio format: {response.headers.get_content_type()}")
            raw = response.read()
    except HTTPError as error:
        try:
            detail = json.loads(error.read()).get("detail", {})
            status = detail.get("status", "") if isinstance(detail, dict) else ""
        except (ValueError, AttributeError):
            status = ""
        raise RuntimeError(f"ElevenLabs returned HTTP {error.code} {status}") from None
    # The SFX endpoint returns interleaved stereo PCM. Reachy's speaker is mono.
    if len(raw) < 12 or len(raw) % 4:
        raise RuntimeError("ElevenLabs returned an incomplete stereo frame.")
    samples = array("h", raw)
    if sys.byteorder != "little":
        samples.byteswap()
    samples = array("h", ((left + right) // 2 for left, right in zip(samples[::2], samples[1::2])))
    if name == "hint":
        samples = soften_hint(samples)
    peak = max(map(abs, samples))
    if not peak:
        raise RuntimeError("ElevenLabs returned silence.")
    threshold = max(1, round(peak * 0.008))
    first = next(i for i, value in enumerate(samples) if abs(value) >= threshold)
    last = next(i for i, value in enumerate(reversed(samples)) if abs(value) >= threshold)
    samples = samples[max(0, first - SAMPLE_RATE // 200):len(samples) - max(0, last - SAMPLE_RATE // 50)]
    gain = 32767 * 10 ** (peak_db / 20) / peak
    for i, value in enumerate(samples):
        fade = min(1, i / 24, (len(samples) - 1 - i) / 100)
        samples[i] = round(value * gain * fade)
    if sys.byteorder != "little":
        samples.byteswap()
    with NamedTemporaryFile(dir=SFX_DIR, suffix=".wav", delete=False) as file:
        temp = Path(file.name)
    try:
        _write_mono_wav(temp, samples.tobytes())
        os.replace(temp, SFX_DIR / f"{name}.wav")
    finally:
        temp.unlink(missing_ok=True)
    print(f"{name}: {len(samples) / SAMPLE_RATE:.2f}s", flush=True)


def main():
    pending = [name for name in CUES if not (SFX_DIR / f"{name}.wav").is_file()]
    if pending:
        key, _ = load_elevenlabs_voice()
        SFX_DIR.mkdir(parents=True, exist_ok=True)
        for name in pending:
            generate(name, key)
    print("All six game effects are available offline.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, HTTPException, RuntimeError) as error:
        sys.exit(str(error))
