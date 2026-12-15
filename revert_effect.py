"""Play the latest camera frames backwards. Nothing touches disk or Git."""
from collections import deque

import cv2
import numpy as np


REVERT_SECONDS = 5.0
MAX_BYTES = 96 * 1024 * 1024
MAX_FPS = 30
MAX_PIXELS = 1280 * 720


def _indicator(frame: np.ndarray, remaining: float, progress: float) -> None:
    """Draw a compact playback badge on a decoded frame, never the camera input."""
    height, width = frame.shape[:2]
    if width < 320 or height < 180:
        return
    scale = min(1.6, max(0.7, min(width / 1280, height / 720)))
    w, h, margin = round(222 * scale), round(58 * scale), round(24 * scale)
    roi = frame[height - margin - h:height - margin, margin:margin + w]
    badge = cv2.resize(roi, (222, 58))
    ink, mint = (28, 24, 19), (174, 243, 108)
    aa = cv2.LINE_AA
    cv2.rectangle(badge, (10, 1), (211, 56), ink, -1)
    cv2.rectangle(badge, (1, 10), (220, 47), ink, -1)
    for center in ((10, 10), (211, 10), (10, 47), (211, 47)):
        cv2.circle(badge, center, 9, ink, -1, aa)
    for x in (15, 26):
        cv2.fillConvexPoly(badge, np.array([(x, 23), (x + 9, 16), (x + 9, 30)]), mint, aa)
    cv2.putText(badge, "GIT REVERT", (46, 29), cv2.FONT_HERSHEY_DUPLEX,
                0.51, (252, 252, 252), 1, aa)
    cv2.putText(badge, f"{remaining:.1f}s", (166, 29), cv2.FONT_HERSHEY_DUPLEX,
                0.53, mint, 1, aa)
    cv2.line(badge, (16, 43), (205, 43), (80, 71, 64), 2, aa)
    x = 16 + round(189 * progress)
    cv2.line(badge, (16, 43), (x, 43), mint, 2, aa)
    cv2.circle(badge, (x, 43), 3, mint, -1, aa)
    cv2.addWeighted(cv2.resize(badge, (w, h)), 0.90, roi, 0.10, 0, dst=roi)


class RevertEffect:
    """Bounded, in-memory replay of timestamped BGR frames."""

    def __init__(self):
        self._frames: deque[tuple[float, np.ndarray]] = deque()
        self.reset()

    def reset(self) -> None:
        self._frames.clear()
        self._size = 0
        self._shape = None
        self._start: float | None = None
        self._duration = 0.0

    @property
    def playing(self) -> bool:
        return self._start is not None

    def _expire(self, now: float) -> None:
        while self._frames and now - self._frames[0][0] > REVERT_SECONDS:
            self._size -= self._frames.popleft()[1].nbytes

    def push(self, frame: np.ndarray, now: float) -> None:
        if self.playing:
            return
        if frame.shape != self._shape or (self._frames and now < self._frames[-1][0]):
            self.reset()
            self._shape = frame.shape
        self._expire(now)
        # Keep at most one image per time slot, even with high-FPS cameras.
        if self._frames and round(self._frames[-1][0] * MAX_FPS) == round(now * MAX_FPS):
            return
        height, width = frame.shape[:2]
        if height * width > MAX_PIXELS:
            scale = (MAX_PIXELS / (height * width)) ** 0.5
            frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if not ok:
            return
        self._frames.append((now, encoded))
        self._size += encoded.nbytes
        while self._size > MAX_BYTES:
            self._size -= self._frames.popleft()[1].nbytes

    def trigger(self, now: float) -> bool:
        if self.playing:
            return False
        self._expire(now)
        if len(self._frames) < 2:
            return False
        self._start = now
        self._duration = self._frames[-1][0] - self._frames[0][0]
        return True

    def render(self, live_frame: np.ndarray, now: float) -> np.ndarray:
        if self._start is None:
            return live_frame
        remaining = self._duration - max(0.0, now - self._start)
        if remaining <= 0 or live_frame.shape != self._shape:
            self.reset()
            return live_frame
        # Nearest timestamp keeps playback at 1x even if capture and output FPS differ.
        target = self._frames[0][0] + remaining
        while len(self._frames) > 1 and target < (self._frames[-1][0] + self._frames[-2][0]) / 2:
            self._size -= self._frames.pop()[1].nbytes
        replay = cv2.imdecode(self._frames[-1][1], cv2.IMREAD_COLOR)
        if replay is None:
            self.reset()
            return live_frame
        if replay.shape != live_frame.shape:
            replay = cv2.resize(replay, (live_frame.shape[1], live_frame.shape[0]))
        _indicator(replay, remaining, remaining / self._duration)
        fade = min(0.22, self._duration / 5)
        if remaining < fade:
            t = remaining / fade
            weight = t * t * (3 - 2 * t)
            return cv2.addWeighted(replay, weight, live_frame, 1 - weight, 0)
        return replay
