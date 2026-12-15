"""Live controls shared by the three local effects. UI stays off the OBS output."""

from __future__ import annotations

from collections import deque
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

if __package__:
    from . import matrix_effect, task_effect
    from .revert_effect import RevertEffect
else:
    import matrix_effect
    import task_effect
    from revert_effect import RevertEffect


MODES = ("revert", "matrix", "task")
KEY_MODES = dict(zip(b"678", MODES))
LABELS = {"revert": "Git Revert", "matrix": "Matrix", "task": "Görev Yöneticisi"}
HINTS = {
    "revert": "V   Son 5 saniyeyi geri sar     R   Sıfırla",
    "matrix": "V veya zafer işareti   Kaybol     R   Geri dön",
    "task": "Sağ tık   Görevi Sonlandır     R   Geri dön",
}
CALIBRATION_SECONDS = 4.0


@lru_cache(maxsize=32)
def _banner(label: str, hint: str, virtual: bool) -> np.ndarray:
    """Cache small text strips instead of redrawing an entire camera frame."""
    try:
        font = ImageFont.truetype("segoeui.ttf", 16)
        strong = ImageFont.truetype("segoeuib.ttf", 16)
    except OSError:
        try:
            font = ImageFont.truetype("DejaVuSans.ttf", 15)
            strong = ImageFont.truetype("DejaVuSans-Bold.ttf", 15)
        except OSError:
            font = strong = ImageFont.load_default(size=16)
    target = "Sanal kamera" if virtual else "Önizleme"
    parts = [(target, strong, "#75e9c6"), (label, strong, "#f6f8fc"),
             (hint, font, "#e6ecf5"), ("H   Gizle", font, "#b0bfd1")]
    widths = [round(f.getlength(text)) for text, f, _ in parts]
    width = sum(widths) + 104
    strip = Image.new("RGB", (width, 40), "#121923")
    draw = ImageDraw.Draw(strip)
    x = 16
    for i, ((text, f, color), length) in enumerate(zip(parts, widths)):
        if i:
            draw.line((x - 12, 11, x - 12, 29), fill="#364454")
        draw.text((x, 19), text, fill=color, font=f, anchor="lm")
        x += length + 24
    return cv2.cvtColor(np.asarray(strip), cv2.COLOR_RGB2BGR)


class LiveEffects:
    """Use the same camera, empty room and virtual device when changing effects."""

    def __init__(self, mode: str):
        self.replay = RevertEffect()
        self.background = None
        self.samples = deque(maxlen=12)
        self.show_hints = True
        self.size = None
        self.menu = None
        self.select(mode)

    def select(self, mode: str) -> None:
        if mode not in MODES:
            raise ValueError(mode)
        self.mode = mode
        self.replay.reset()
        self.samples.clear()
        self.start_calibration = None
        self.phase = "ready" if mode == "revert" or self.background is not None else "calibrating"
        self.action = None
        self.transition = None
        self.victory_armed = True
        self.next_gesture = 0.0
        self.notice_until = None
        self.notice = ""
        if self.menu is not None:
            self.menu.dismiss()

    def on_mouse(self, event, x, y, flags, userdata):
        if self.mode == "task" and self.phase == "ready" and self.menu is not None:
            self.menu.on_mouse(event, x, y, flags, userdata)

    def key(self, key: int) -> None:
        if key in KEY_MODES:
            if self.mode != KEY_MODES[key]:
                self.select(KEY_MODES[key])
        elif key == ord("h"):
            self.show_hints = not self.show_hints
        elif key == ord(" ") and self.mode != "revert":
            self.background = None
            self.select(self.mode)
        elif key == ord("r"):
            if self.mode == "matrix" and self.phase == "vanished":
                self.action = "appear"
            elif self.phase != "calibrating":
                self.select(self.mode)
        elif (key == ord("v") or (self.mode == "revert" and key == ord(" "))) and self.phase == "ready":
            self.action = "start"

    def _calibrate(self, frame, now):
        if self.start_calibration is None:
            self.start_calibration = now
        remaining = CALIBRATION_SECONDS - (now - self.start_calibration)
        self.notice = f"Kadrajdan çık   •   Boş arka plan için {max(1, int(np.ceil(remaining)))} sn"
        if remaining <= 0.55:
            self.samples.append(frame.copy())
        if remaining <= 0:
            self.background = np.median(np.stack(self.samples), axis=0).astype(np.uint8)
            self.samples.clear()
            self.phase = "ready"
            self.notice = ""

    def _begin(self, frame, mask, now):
        self.menu.dismiss()
        self.victory_armed = False
        if not np.any(mask > .45):
            self.notice = "Kişi algılanmadı. Kadraja girip tekrar dene."
            self.notice_until = now + 2.5
            return
        if self.mode == "matrix":
            self.transition = matrix_effect.MatrixEffect(frame, mask)
        else:
            self.transition = (frame.copy(), mask.copy())
        self.phase = "entering" if self.phase == "vanished" else "exiting"
        self.transition_start = now
        self.notice = ""

    def render(self, frame, now, get_mask, is_victory):
        """Return only the broadcast image. Inference callbacks run on demand."""
        height, width = frame.shape[:2]
        if self.size != (width, height):
            self.size = (width, height)
            self.menu = task_effect.TaskEffect(width, height)
            self.background = None
            self.select(self.mode)

        if self.notice_until is not None and now >= self.notice_until:
            self.notice = ""
            self.notice_until = None
        action, self.action = self.action, None
        if self.mode == "revert":
            if not self.replay.playing:
                self.replay.push(frame, now)
            if action and not self.replay.playing:
                self.replay.trigger(now)
            return self.replay.render(frame, now)

        if self.phase == "calibrating":
            self._calibrate(frame, now)
            return frame

        if self.mode == "task" and self.menu.consume_request():
            action = "start"
        if (self.mode == "matrix" and not action and self.phase == "ready"
                and now >= self.next_gesture):
            self.next_gesture = now + .14
            victory = is_victory()
            if victory and self.victory_armed:
                action = "start"
            if not victory:
                self.victory_armed = True
        if action:
            self._begin(frame, get_mask(), now)

        if self.phase == "ready":
            return frame
        if self.phase == "vanished":
            return self.background

        elapsed = now - self.transition_start
        entering = self.phase == "entering"
        if self.mode == "matrix":
            image = self.transition.render(self.background, elapsed, entering)
            duration = matrix_effect.EFFECT_SECONDS
        else:
            snapshot, mask = self.transition
            image = task_effect.render_exit(snapshot, self.background, mask, elapsed)
            duration = task_effect.EFFECT_SECONDS
        if elapsed >= duration:
            self.phase = "ready" if entering else "vanished"
            self.transition = None
            return frame if entering else self.background
        return image

    def preview(self, image, virtual: bool):
        """Only the operator sees the shortcuts, room countdown and context menu."""
        result = image
        if self.show_hints or self.phase == "calibrating":
            hint = HINTS[self.mode]
            if self.phase == "vanished":
                hint = "R   Geri dön"
            elif self.replay.playing:
                hint = "R   Canlı görüntüye dön"
            elif self.phase in ("exiting", "entering"):
                hint = "R   Geçişi iptal et"
            banner = _banner(LABELS[self.mode], self.notice or hint, virtual)
            h, w = image.shape[:2]
            scale = min(1.0, w * .96 / banner.shape[1], h * .25 / banner.shape[0])
            bw, bh = max(1, int(banner.shape[1] * scale)), max(1, int(banner.shape[0] * scale))
            x, y = (w - bw) // 2, min(h - bh, h // 40)
            result = image.copy()
            result[y:y+bh, x:x+bw] = cv2.resize(banner, (bw, bh), interpolation=cv2.INTER_AREA)
        if self.mode == "task" and self.menu is not None:
            result = self.menu.preview(result)
        return result
