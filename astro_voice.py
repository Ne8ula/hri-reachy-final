"""Recognize the Mission 1 readiness phrase from Reachy's microphone."""

import numpy as np


class ReadyPhraseDetector:
    def __init__(self, sample_rate: int):
        from pocketsphinx import Decoder, Endpointer

        if sample_rate != 16_000:
            raise ValueError("The offline voice recognizer needs 16 kHz input.")
        self._decoder = Decoder(samprate=sample_rate, loglevel="ERROR")
        self._new_endpointer = Endpointer
        self._sample_rate = sample_rate
        self.reset()

    def reset(self) -> None:
        self._endpointer = self._new_endpointer(sample_rate=self._sample_rate, frame_length=0.02)
        self._pcm = bytearray()
        self._speech = bytearray()

    def feed(self, samples) -> bool:
        mono = samples.mean(axis=1) if samples.ndim == 2 else samples
        pcm = (np.clip(mono, -1, 1) * 32767).astype("<i2").tobytes()
        self._pcm.extend(pcm)
        frame_size = self._endpointer.frame_bytes
        while len(self._pcm) >= frame_size:
            frame = bytes(self._pcm[:frame_size])
            del self._pcm[:frame_size]
            speech = self._endpointer.process(frame)
            if speech is not None:
                self._speech.extend(speech)
                if len(self._speech) > 5 * self._sample_rate * 2:
                    self.reset()
                    return False
            if self._speech and not self._endpointer.in_speech:
                self._decoder.start_utt()
                self._decoder.process_raw(bytes(self._speech), False, True)
                self._decoder.end_utt()
                self._speech.clear()
                result = self._decoder.hyp()
                if result and result.hypstr in ("i'm ready to answer", "i am ready to answer"):
                    return True
        return False
