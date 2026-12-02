"""Local one-shot sounds shared by the game outputs."""

from contextlib import contextmanager
from pathlib import Path
import sys
import time
import wave


SFX_DIR = Path(__file__).resolve().parent / "assets" / "sfx"


def effect_clip(name):
    path = SFX_DIR / f"{name}.wav"
    with wave.open(str(path), "rb") as audio:
        return path, audio.getnframes() / audio.getframerate()


class GameSoundOutput:
    effects_enabled = True
    music = None

    @contextmanager
    def duck_music(self):
        if self.music is None:
            yield
            return
        self.music.set_speaking(True)
        try:
            yield
        finally:
            self.music.set_speaking(False)

    @contextmanager
    def effect_audio(self, name):
        """Keep the cue alive through its decay while a feedback gesture can run."""
        if not self.effects_enabled:
            yield
            return
        try:
            path, duration = effect_clip(name)
            playback = self._effect_playback(name, path)
            playback.__enter__()
        except (OSError, RuntimeError, EOFError, wave.Error) as error:
            print(f"Could not play {name} effect: {error}", file=sys.stderr)
            yield
            return
        deadline = time.monotonic() + duration
        try:
            yield
            remaining = deadline - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
        finally:
            try:
                playback.__exit__(*sys.exc_info())
            except (OSError, RuntimeError) as error:
                print(f"Could not finish {name} effect: {error}", file=sys.stderr)

    def play_effect(self, name):
        with self.effect_audio(name):
            pass
