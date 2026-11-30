"""Read ASTROBOT cards from Reachy Mini camera frames."""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median
from typing import Mapping

DICTIONARY = "DICT_4X4_50"
COMMAND_IDS = {0: "help", 1: "replay", 2: "submit", 3: "scan"}
ANSWER_IDS = {4: "A", 5: "B", 6: "C"}
QR_PREFIX = "ASTROBOT:"
QR_COMMANDS = {"NEXT": "scan", "REPLAY": "replay", "HELP": "help", "SUBMIT": "submit"}
PLANET_TOPICS = {"ATMOSPHERE", "TEMPERATURE", "DENSITY", "ORBIT"}


@dataclass(frozen=True)
class CardAction:
    command: str
    answers: tuple[str, ...] = ()


class CardScanner:
    """Read one QR card at a time, or a legacy ArUco command and answer row.

    Present cards facing the camera with white space around the codes. Remove
    a held card briefly before using the same card again. With ArUco cards,
    place answers left to right in the camera image and show Submit beside the row.
    """

    def __init__(
        self,
        answer_count: int = 6,
        *,
        stable_frames: int = 3,
        dictionary: str = DICTIONARY,
        command_ids: Mapping[int, str] = COMMAND_IDS,
        answer_ids: Mapping[int, str] = ANSWER_IDS,
        reverse_order: bool = False,
        hint_only: bool = False,
    ):
        if answer_count < 1 or stable_frames < 1:
            raise ValueError("Answer count and stable frame count must be positive.")
        if command_ids.keys() & answer_ids.keys():
            raise ValueError("Command and answer marker IDs must be distinct.")
        try:
            import cv2
        except ImportError as exc:
            raise RuntimeError(
                "Camera cards require OpenCV with QR and ArUco support. Install opencv-python>=4.7."
            ) from exc
        aruco = getattr(cv2, "aruco", None)
        if not hasattr(aruco, "ArucoDetector"):
            raise RuntimeError("Camera cards require OpenCV 4.7 or newer.")
        try:
            dictionary_id = getattr(aruco, dictionary)
        except AttributeError as exc:
            raise ValueError(f"Unknown OpenCV ArUco dictionary {dictionary!r}.") from exc
        self._qr_detector = getattr(cv2, "QRCodeDetectorAruco", cv2.QRCodeDetector)()
        self._qr_fallback = cv2.QRCodeDetector()
        self._aruco_detector = aruco.ArucoDetector(aruco.getPredefinedDictionary(dictionary_id))
        self._command_ids = dict(command_ids)
        self._answer_ids = dict(answer_ids)
        self._answer_count = answer_count
        self._reverse_order = reverse_order
        self._hint_only = hint_only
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
        if card is not None:
            if (action is None or (self._hint_only and action.command != "help")
                    or (action.command == "answer" and not accept_answer)):
                self._candidate_frames = 0
                return []
            return self._debounce(action, card, accept_actions=accept_actions)

        if self._hint_only:
            return self._debounce(None, None, accept_actions=accept_actions)

        commands, answer_cards = self._read_aruco(frame)
        if len(commands) > 1:
            self._candidate_frames = 0
            return []

        if not commands:
            return self._debounce(None, None, accept_actions=accept_actions)
        command = commands[0]
        answers = self._ordered_answers(answer_cards) if command == "submit" else ()
        return self._debounce(CardAction(command, answers), command, accept_actions=accept_actions)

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
        if card in PLANET_TOPICS:
            return CardAction("inspect", (card.lower(),)), payload
        if card in QR_COMMANDS:
            return CardAction(QR_COMMANDS[card]), payload
        if len(card) == 2 and card[0] in "ABC" and card[1] in "123456":
            return CardAction("answer", (card[0],)), payload
        return None, ""

    def _read_aruco(self, frame):
        corners, ids, _ = self._aruco_detector.detectMarkers(frame)
        markers = [] if ids is None else list(zip(ids.flatten(), corners))
        commands = [self._command_ids[marker_id] for marker_id, _ in markers
                    if marker_id in self._command_ids]
        answers = [(self._answer_ids[marker_id], square) for marker_id, square in markers
                   if marker_id in self._answer_ids]
        return commands, answers

    def _ordered_answers(self, cards) -> tuple[str, ...]:
        positions = []
        for letter, corners in cards:
            square = corners.reshape(4, 2)
            x, y = square.mean(axis=0)
            width, height = square.max(axis=0) - square.min(axis=0)
            positions.append((x, y, width, height, letter))

        if len(positions) != self._answer_count:
            return ()
        positions.sort(key=lambda position: position[0])
        xs, ys, widths, heights, letters = zip(*positions)
        if max(ys) - min(ys) > 1.25 * median(heights):
            return ()
        if any(right - left < 0.5 * median(widths) for left, right in zip(xs, xs[1:])):
            return ()
        return letters[::-1] if self._reverse_order else letters
