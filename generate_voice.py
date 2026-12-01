"""Build or verify the complete ASTROBOT voice library."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import re
import shutil
from time import sleep
import sys
from tempfile import NamedTemporaryFile
import wave

from game import GREETING, RADIO_INTRO, ROUND_GUIDES, Emotion, Speak
from planets import TOPICS, _round_pairs, planet_puzzle
from reachy_output import SAMPLE_RATE, _write_mono_wav
from study import MATCHING_GUESS, StudySession
from voice_library import VOICE_DIR, VoiceLibrary


MODEL_ID = "eleven_v4"
DIRECTION = "[Warm, calm, conversational]"
VOICE_SETTINGS = {"stability": 1.0, "similarity_boost": 0.95}
SEED = 418
# Targeted diction fixes from the transcript review. The displayed game text stays canonical.
PRONUNCIATION = {
    "I brushed reddish dust off a patch of frost. The stuff in my scoop would be a gas back on Earth.":
        [("brushed", '"/brʌʃt/"')],
    "I scooped up a white patch on a cold crater floor. My scanner says it’s salt!":
        [("scooped", '"/skuːpt/"'), ("scanner", '"/ˈskænɚ/"')],
    "At home, the frost shines even under that tiny Sun. A whole family tree could grow during one trip around it.":
        [("family", '"/ˈfæməli/"')],
    "Mercury takes less time to circle the Sun. Makemake on card A has a longer year.":
        [("longer", "LONGER")],
    "Jupiter takes less time to circle the Sun. Makemake on card C has a longer year.":
        [("longer", '"/ˈlɔŋɡɚ/"')],
}


def speech_request(text, emotion):
    # Keep successes conversational and give the disclosed card letter room to land.
    spoken = text if text in (GREETING, RADIO_INTRO) else text.replace("!", ".")
    spoken = re.sub(r"(\w+) on card ([ABC]) has", r"\1, on card \2, has", spoken)
    spoken = spoken.replace("ribbon of cloud slid", "ribbon of cloud… slid")
    for word, pronunciation in PRONUNCIATION.get(text, ()):
        spoken = spoken.replace(word, pronunciation)
    return {"model_id": MODEL_ID, "text": f"{DIRECTION} {spoken}", "voice_settings": VOICE_SETTINGS,
            "language_code": "en", "seed": SEED}


def load_elevenlabs_voice(config_path: Path = Path(__file__).with_name("astrobot-voice.toml")) -> tuple[str, str]:
    import tomllib

    settings = {}
    if config_path.is_file():
        try:
            settings = tomllib.loads(config_path.read_text(encoding="utf-8-sig"))
        except (tomllib.TOMLDecodeError, UnicodeError):
            raise RuntimeError("Check the TOML syntax in astrobot-voice.toml.") from None

    def setting(name, default=""):
        value = os.environ.get(name, settings.get(name, default))
        if not isinstance(value, str):
            raise RuntimeError(f"{name} must be a quoted string in astrobot-voice.toml.")
        return value.strip()

    api_key = setting("ELEVENLABS_API_KEY")
    voice_id = setting("ELEVENLABS_VOICE_ID", "JBFqnCBsd6RMkjVDRZzb")
    if not api_key or not voice_id:
        raise RuntimeError(
            "ElevenLabs speech requires a key and voice. Set ELEVENLABS_API_KEY in "
            "astrobot-voice.toml or the environment. Set ELEVENLABS_VOICE_ID to select a voice."
        )
    return api_key, voice_id


def _synthesize_elevenlabs(
    text: str, path: Path, emotion: Emotion, api_key: str, voice_id: str,
) -> float:
    body = speech_request(text, emotion)
    voice = quote(voice_id, safe="")
    request = Request(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=pcm_{SAMPLE_RATE}",
        data=json.dumps(body).encode("utf-8"),
        headers={"xi-api-key": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(4):
        try:
            with urlopen(request, timeout=90) as response:
                pcm = response.read()
                content_type = response.headers.get_content_type()
            break
        except HTTPError as error:
            if error.code in (429, 502, 503, 504) and attempt < 3:
                sleep(2 ** (attempt + 1))
                continue
            try:
                detail = json.load(error).get("detail", {})
                message = detail.get("message", "") if isinstance(detail, dict) else str(detail)
            except (ValueError, OSError):
                message = ""
            raise RuntimeError(f"ElevenLabs returned HTTP {error.code}. {message[:300]}".replace(api_key, "[redacted]")) from None
        except (OSError, HTTPException, ValueError) as error:
            raise RuntimeError(f"Could not reach ElevenLabs ({type(error).__name__}).") from None
    if (content_type.startswith(("application/json", "text/")) or len(pcm) < SAMPLE_RATE // 2
            or len(pcm) % 2 or pcm.startswith((b"RIFF", b"ID3", b"OggS"))):
        raise RuntimeError("ElevenLabs returned an invalid PCM response.")
    _write_mono_wav(path, pcm)
    return len(pcm) / (2 * SAMPLE_RATE)


def inventory():
    lines = {}

    def add(category, events):
        for cue in events:
            if isinstance(cue, Speak):
                lines[(cue.emotion.value, (cue.spoken_text or cue.text).strip())] = category

    add("radio", [Speak(RADIO_INTRO)])
    add("greeting", [Speak(GREETING)])
    add("prompt", [Speak(MATCHING_GUESS)])
    for slides in ROUND_GUIDES.values():
        add("guide", [Speak(caption) for _, caption in slides])
    for trio in _round_pairs():
        for order in permutations(trio):
            names = dict(zip("ABC", order))
            for answer in names:
                for mission in (1, 2):
                    puzzle = planet_puzzle(names, answer, visiting=(mission == 1))
                    for condition in ("guided", "direct"):
                        session = StudySession(condition=condition)
                        session.rounds = (puzzle, puzzle)
                        add("story", session.start(mission=mission))
                        add("story", session.handle("replay"))
                        add("prompt", session.handle("answer"))
                        for _ in TOPICS:
                            add("hint", session.handle("help"))
                        add("prompt", session.handle("help"))
                        for letter in names:
                            if letter != answer:
                                add("wrong-" + condition, session.handle("answer", (letter,)))
                        # Round one's correct response also opens the next round.
                        add("correct", session.handle("answer", (answer,))[:2])
    return lines


def fingerprint(*values):
    return sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()[:24]


def read_pcm(path):
    with wave.open(str(path), "rb") as audio:
        if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, SAMPLE_RATE):
            raise ValueError(f"Unexpected audio format in {path.name}")
        frames = audio.getnframes()
        pcm = audio.readframes(frames)
        if not frames or len(pcm) != frames * 2 or not any(pcm):
            raise ValueError(f"Empty or incomplete recording in {path.name}")
        return pcm


def cache_directory(voice):
    return VOICE_DIR.parents[1] / ".cache" / "voice" / fingerprint(voice, MODEL_ID, SAMPLE_RATE)


def cache_name(text, emotion):
    return fingerprint(speech_request(text, emotion)) + ".wav"


def build(lines, directory=VOICE_DIR):
    key, voice = load_elevenlabs_voice()
    cache = cache_directory(voice)
    cache.mkdir(parents=True, exist_ok=True)
    directory.mkdir(parents=True, exist_ok=True)
    old_index = directory / "manifest.json"
    if old_index.exists():
        old = json.loads(old_index.read_text(encoding="utf-8"))
        if old.get("voice_id") == voice:
            for entry in old["lines"]:
                emotion, text = entry["emotion"], entry["text"]
                request_id = fingerprint(speech_request(text, emotion))
                if entry.get("request_hash") != request_id:
                    continue
                target = cache / (request_id + ".wav")
                source = directory / entry["file"]
                if not target.exists() and source.exists() and sha256(read_pcm(source)).hexdigest() == entry["pcm_sha256"]:
                    shutil.copyfile(source, target)

    pending = [(emotion, text) for emotion, text in lines if not (cache / cache_name(text, emotion)).exists()]
    print(f"{len(lines)} whole lines, {len(pending)} new v4 requests "
          f"({sum(len(speech_request(t, e)['text']) for e, t in pending):,} input characters).", flush=True)

    def record(cue):
        emotion, text = cue
        with NamedTemporaryFile(dir=cache, suffix=".tmp", delete=False) as file:
            temp = Path(file.name)
        try:
            _synthesize_elevenlabs(text, temp, emotion, key, voice)
            read_pcm(temp)
            os.replace(temp, cache / cache_name(text, emotion))
        finally:
            temp.unlink(missing_ok=True)

    with ThreadPoolExecutor(max_workers=2) as workers:
        # Submitting in pairs bounds in-flight requests if the account reaches a limit.
        for start in range(0, len(pending), 2):
            list(workers.map(record, pending[start:start + 2]))
            done = min(start + 2, len(pending))
            if done % 20 == 0 or done == len(pending):
                print(f"Recorded {done}/{len(pending)}.", flush=True)

    manifest = {"voice_id": voice, "model_id": MODEL_ID, "sample_rate": SAMPLE_RATE,
                "voice_settings": VOICE_SETTINGS, "direction": DIRECTION, "seed": SEED, "lines": []}
    for (emotion, text), category in lines.items():
        source = cache / cache_name(text, emotion)
        pcm = read_pcm(source)
        digest = sha256(pcm).hexdigest()
        filename = f"{category}-{digest[:24]}.wav"
        target = directory / filename
        if not target.exists() or read_pcm(target) != pcm:
            with NamedTemporaryFile(dir=directory, suffix=".tmp", delete=False) as file:
                temp = Path(file.name)
            try:
                shutil.copyfile(source, temp)
                os.replace(temp, target)
            finally:
                temp.unlink(missing_ok=True)
        manifest["lines"].append(dict(emotion=emotion, text=text, category=category, file=filename,
                                      pcm_sha256=digest, request_hash=source.stem))
    with NamedTemporaryFile(dir=directory, mode="w", encoding="utf-8", delete=False) as file:
        json.dump(manifest, file, ensure_ascii=False, indent=2)
        file.write("\n")
    os.replace(file.name, directory / "manifest.json")


def verify(lines, directory=VOICE_DIR):
    library = VoiceLibrary(directory)
    if set(library.clips) != set(lines):
        raise ValueError("Voice manifest differs from the current game dialogue.")
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    profile = (manifest.get("model_id"), manifest.get("voice_settings"), manifest.get("direction"), manifest.get("seed"))
    if not manifest.get("voice_id") or profile != (MODEL_ID, VOICE_SETTINGS, DIRECTION, SEED):
        raise ValueError("The library does not use the configured Eleven v4 delivery profile.")
    if len(manifest["lines"]) != len(lines):
        raise ValueError("Duplicate entries in the voice manifest.")
    for line in manifest["lines"]:
        request_hash = fingerprint(speech_request(line["text"], line["emotion"]))
        if line.get("request_hash") != request_hash or line.get("model_id", MODEL_ID) != MODEL_ID:
            raise ValueError(f"Voice generation settings differ for {line['file']}.")
        path, _ = library.clip(line["text"], Emotion(line["emotion"]))
        if sha256(read_pcm(path)).hexdigest() != line["pcm_sha256"]:
            raise ValueError(f"Recording checksum mismatch in {path.name}")
    print(f"Verified {len(lines)} complete offline lines: {dict(Counter(lines.values()))}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify coverage and all WAVs without an API key")
    parser.add_argument("--plan", action="store_true", help="count game lines and characters without generating audio")
    parser.add_argument("--output", type=Path, default=VOICE_DIR, help="directory for building or checking a staged library")
    args = parser.parse_args()
    lines = inventory()
    if args.plan:
        characters = sum(len(speech_request(text, emotion)["text"]) for emotion, text in lines)
        print(f"{len(lines)} complete v4 lines, {characters:,} input characters before cache reuse.")
        print(dict(Counter(lines.values())))
        return
    if not args.check:
        build(lines, args.output)
    verify(lines, args.output)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError, wave.Error, EOFError) as error:
        sys.exit(str(error))
