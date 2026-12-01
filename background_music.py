"""Loop the classroom soundtrack on the game computer's default audio output."""

from pathlib import Path
import sys
from threading import Condition, Thread
from time import monotonic


TRACK = Path(__file__).resolve().parent / "assets" / "music" / "arcade-adventure.ogg"
SPEECH_GAIN = 0.22


class BackgroundMusic:
    def __init__(self, enabled=True):
        self.enabled = enabled
        self.available = True
        self._active = False
        self._speaking = False
        self._hold_until = 0.0
        self._closing = False
        self._changed = Condition()
        self._thread = Thread(target=self._play, name="flight-music", daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        with self._changed:
            self._closing = True
            self._changed.notify()
        self._thread.join()

    def set_enabled(self, enabled):
        with self._changed:
            self.enabled = enabled
            self._changed.notify()

    def set_active(self, active):
        with self._changed:
            if self._active != active:
                self._active = active
                self._changed.notify()

    def set_speaking(self, speaking):
        with self._changed:
            self._speaking = speaking
            if not speaking:
                self._hold_until = monotonic() + 0.35
            self._changed.notify()

    def _play(self):
        with self._changed:
            self._changed.wait_for(lambda: self._closing or (self.enabled and self._active))
            if self._closing:
                return
        try:
            from pygame import mixer

            mixer.init(frequency=48000, size=-16, channels=2, buffer=512)
            try:
                loop = mixer.Sound(str(TRACK))
                channel = mixer.Channel(0)
                channel.set_volume(0)
                channel.play(loop, loops=-1)
                self._mix(channel)
            finally:
                mixer.quit()
        except Exception as error:
            self.available = False
            print(f"Background music unavailable: {error}", file=sys.stderr, flush=True)

    def _mix(self, channel):
        gain = start_gain = target = 0.0
        started = monotonic()
        duration = 1.0
        while True:
            with self._changed:
                now = monotonic()
                hold = max(0.0, self._hold_until - now)
                audible = self._active and self.enabled and not self._closing
                requested = 0.0
                if audible:
                    requested = SPEECH_GAIN if self._speaking or hold else 1.0
                if requested != target:
                    start_gain, target, started = gain, requested, now
                    if target == 0:
                        duration = 0.65
                    elif target < gain:
                        duration = 0.12
                    else:
                        duration = 1.2
                fraction = min(1.0, (now - started) / duration)
                gain = start_gain + (target - start_gain) * fraction if fraction < 1 else target
                channel.set_volume(gain)
                if gain or target:
                    channel.unpause()
                else:
                    channel.pause()
                    if self._closing:
                        return
                # Wake immediately for a game event, otherwise only for a fade or the speech hold.
                self._changed.wait(0.02 if gain != target else hold or None)
