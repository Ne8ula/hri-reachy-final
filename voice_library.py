"""Recorded game dialogue shared by the robot and computer launchers."""

from pathlib import Path
import json
import wave


VOICE_DIR = Path(__file__).resolve().parent / "assets" / "voice"


class VoiceLibraryError(RuntimeError):
    pass


class VoiceLibrary:
    def __init__(self, directory=VOICE_DIR):
        self.directory = directory
        try:
            manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
            self.clips = {(line["emotion"], line["text"]): line["file"] for line in manifest["lines"]}
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise VoiceLibraryError("The recorded voice library is missing or damaged. "
                                    "Restore assets/voice or run python generate_voice.py.") from error

    def clip(self, text, emotion):
        filename = self.clips.get((emotion.value, text.strip()))
        if not filename:
            raise VoiceLibraryError(f"The voice library has no recording for {text!r}. Run python generate_voice.py.")
        path = self.directory / filename
        try:
            with wave.open(str(path), "rb") as audio:
                duration = audio.getnframes() / audio.getframerate()
        except (OSError, wave.Error, EOFError) as error:
            raise VoiceLibraryError(f"Restore the missing or damaged voice recording {filename}.") from error
        return path, duration
