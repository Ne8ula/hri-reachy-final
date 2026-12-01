"""Read ASTROBOT cards from Reachy Mini camera frames."""

from __future__ import annotations

from dataclasses import dataclass


QR_PREFIX = "ASTROBOT:"
QR_COMMANDS = {"HELP": "help", "REPLAY": "replay"}


@dataclass(frozen=True)
class CardAction:
    command: str
    answers: tuple[str, ...] = ()


class CardScanner:
    """Read a single card from the five-card planet deck after a stable sighting."""

    def __init__(self, *, stable_frames: int = 3):
        if stable_frames < 1:
            raise ValueError("Stable frame count must be positive.")
        try:
            import cv2
        except ImportError as exc:
            raise RuntimeError("Camera cards require OpenCV with QR support.") from exc
        self._qr_detector = getattr(cv2, "QRCodeDetectorAruco", cv2.QRCodeDetector)()
        self._qr_fallback = cv2.QRCodeDetector()
        self._stable_frames = stable_frames
        self._candidate = None
        self._candidate_frames = 0
        self._latched_card = None

    def scan(self, frame, *, accept_answer: bool = True, accept_actions: bool = True) -> list[CardAction]:
        """Read a frame. Release a lowered card even when actions are suspended."""
        if frame is None:
            # A missing camera frame is not evidence that a card was removed.
            self._candidate_frames = 0
            return []

        action, card = self._read_qr(frame)
        if card is not None and (action is None or (action.command == "answer" and not accept_answer)):
            self._candidate_frames = 0
            return []
        return self._debounce(action, card, accept_actions=accept_actions)

    def _debounce(self, action: CardAction | None, card: str | None, *, accept_actions: bool) -> list[CardAction]:
        candidate = (action, card)
        if candidate != self._candidate:
            self._candidate = candidate
            self._candidate_frames = 0
        self._candidate_frames += 1
        if self._candidate_frames < self._stable_frames:
            return []
        if action is None:
            self._latched_card = None
            return []
        if not accept_actions or card == self._latched_card:
            return []
        self._latched_card = card
        return [action]

    def _read_qr(self, frame) -> tuple[CardAction | None, str | None]:
        """Return an empty card ID for a visible but ambiguous QR reading."""
        try:
            _, payloads, corners, _ = self._qr_detector.detectAndDecodeMulti(frame)
            if corners is not None and len(corners) > 1:
                return None, ""

            payload = payloads[0] if payloads else ""
            if not payload:
                # The single-code decoder can recover smaller cards missed by multi-decode.
                payload, single_corners, _ = self._qr_detector.detectAndDecode(frame)
                if not payload and (corners is not None or single_corners is not None):
                    payload, _, _ = self._qr_fallback.detectAndDecode(frame)
                if not payload:
                    return None, "" if corners is not None or single_corners is not None else None
        except UnicodeDecodeError:
            return None, ""

        if not payload.startswith(QR_PREFIX):
            return None, None
        card = payload[len(QR_PREFIX):]
        if card in QR_COMMANDS:
            return CardAction(QR_COMMANDS[card]), payload
        if card in ("A", "B", "C"):
            return CardAction("answer", (card,)), payload
        if len(card) == 2 and card[0] in "ABC" and card[1] in "123456":
            return CardAction("answer", (card[0],)), payload
        return None, ""
