"""Preview-only mock task menu and a short, purely visual camera shutdown."""

from __future__ import annotations

from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


EFFECT_SECONDS = 1.1
_WIDTH, _HEIGHT = 248, 144
_ROW_TOP, _ROW_HEIGHT = 54, 38


def _font(size: int, bold: bool = False):
    for name in (("segoeuib.ttf", "DejaVuSans-Bold.ttf") if bold
                 else ("segoeui.ttf", "DejaVuSans.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


@lru_cache(maxsize=6)
def _menu(width: int, height: int, hover: int) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize at 2x, then reuse the BGR and opacity planes across frames."""
    image = Image.new("RGBA", (2 * _WIDTH, 2 * _HEIGHT))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((6, 10, 490, 284), radius=30, fill=(0, 0, 0, 80))
    draw.rounded_rectangle((10, 8, 486, 274), radius=24, fill="#161c25",
                           outline="#495462", width=2)
    draw.rounded_rectangle((36, 32, 84, 80), radius=12, fill="#183c47")
    draw.line([(42, 58), (49, 58), (56, 44), (64, 68), (70, 55), (78, 55)],
              fill="#6fe7dd", width=4)
    draw.text((104, 54), "Kamera.exe", font=_font(30, True), anchor="lm", fill="#f3f5f9")
    draw.ellipse((428, 50, 440, 62), fill="#55ddb3")
    draw.line((36, 99, 460, 99), fill="#333d4c", width=2)

    font = _font(30)
    for row, label in enumerate(("Görevi Sonlandır", "İptal")):
        top = 2 * (_ROW_TOP + _ROW_HEIGHT * row)
        center = top + _ROW_HEIGHT
        color = "#ff9b9c" if row == 0 else "#e0e5ee"
        if row == hover:
            draw.rounded_rectangle((24, top, 472, top + 2 * _ROW_HEIGHT - 1),
                                   radius=12, fill="#502c37" if row == 0 else "#303c4b")
        if row == 0:
            draw.rounded_rectangle((46, center - 14, 74, center + 14), radius=5, fill=color)
        else:
            draw.line([(68, center - 13), (54, center), (68, center + 13)], fill=color, width=4)
            draw.line((54, center, 78, center), fill=color, width=4)
        draw.text((104, center - 2), label, font=font, anchor="lm", fill=color)
    rgba = np.asarray(image.resize((width, height), Image.Resampling.LANCZOS))
    return cv2.cvtColor(rgba, cv2.COLOR_RGBA2BGR), rgba[:, :, 3].astype(np.float32) / 255


class TaskEffect:
    """A click produces a one-shot animation request, never an OS action."""

    def __init__(self, width: int, height: int):
        self.width, self.height = width, height
        scale = min(max(1.0, width / 1080), 1.75, width / _WIDTH, height / _HEIGHT)
        self.menu_width = max(1, round(_WIDTH * scale))
        self.menu_height = max(1, round(_HEIGHT * scale))
        self.dismiss()

    def dismiss(self) -> None:
        self._origin = None
        self._hover = -1
        self._requested = False

    def consume_request(self) -> bool:
        requested, self._requested = self._requested, False
        return requested

    def on_mouse(self, event, x, y, flags, userdata) -> None:
        if event in (cv2.EVENT_RBUTTONDOWN, cv2.EVENT_RBUTTONUP):
            self.dismiss()
            self._origin = (min(max(0, x), self.width - self.menu_width),
                            min(max(0, y), self.height - self.menu_height))
            return
        if self._origin is None:
            return
        left, top = self._origin
        mx = (x - left) * _WIDTH // self.menu_width
        my = (y - top) * _HEIGHT // self.menu_height
        row = (my - _ROW_TOP) // _ROW_HEIGHT
        self._hover = row if 12 <= mx < _WIDTH - 12 and row in (0, 1) else -1
        if event == cv2.EVENT_LBUTTONUP:
            pressed = self._hover == 0
            self.dismiss()
            self._requested = pressed

    def preview(self, frame: np.ndarray) -> np.ndarray:
        if self._origin is None:
            return frame
        x, y = self._origin
        menu, alpha = _menu(self.menu_width, self.menu_height, self._hover)
        output = frame.copy()
        roi = output[y:y + self.menu_height, x:x + self.menu_width]
        roi[:] = cv2.blendLinear(menu, roi, alpha, 1 - alpha)
        return output


def _ease(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def render_exit(frame: np.ndarray, background: np.ndarray, mask: np.ndarray,
                elapsed: float) -> np.ndarray:
    """Pixelate a captured silhouette, compress it to a scan line, then blink out."""
    if frame.shape != background.shape or mask.shape != frame.shape[:2]:
        raise ValueError("Frame, background and mask dimensions must match")
    if elapsed <= 0:
        return frame.copy()
    output = background.copy()
    if elapsed >= EFFECT_SECONDS:
        return output
    x, y, w, h = cv2.boundingRect((mask > .08).astype(np.uint8))
    if not w or not h:
        return output

    t = elapsed / EFFECT_SECONDS
    collapse = _ease((t - .2) / .5)
    pinch = _ease((t - .68) / .25)
    width = max(1, round(w * (1 - .14 * collapse) * (1 - pinch)))
    height = max(1, round(h * (1 - collapse)))
    left, top = x + (w - width) // 2, y + (h - height) // 2
    if collapse < 1:
        # Quantize both the camera image and mask so the edges break into blocks too.
        block = 1 + round(min(w, h) * .036 * _ease(t / .48))
        grid = (max(1, w // block), max(1, h // block))
        roi = np.s_[y:y + h, x:x + w]
        pixels = cv2.resize(frame[roi], grid, interpolation=cv2.INTER_AREA)
        alpha = cv2.resize(np.asarray(mask[roi], np.float32), grid, interpolation=cv2.INTER_AREA)
        # Stagger horizontal strips in opposite directions. No random state per frame.
        shift = max(1, round(grid[0] * .035))
        phase = int(t * 22) % 11
        for plane in (pixels, alpha):
            for start, delta in ((phase, shift), ((phase + 5) % 11, -shift)):
                plane[start::11] = np.roll(plane[start::11], delta, axis=1)
        pixels = cv2.resize(pixels, (width, height), interpolation=cv2.INTER_NEAREST)
        alpha = cv2.resize(alpha, (width, height), interpolation=cv2.INTER_NEAREST)
        dst = output[top:top + height, left:left + width]
        dst[:] = cv2.blendLinear(pixels, dst, alpha, 1 - alpha)

    # A narrow white core and warm afterglow appear as the image flattens.
    strength = _ease((t - .52) / .19) * (1 - _ease((t - .89) / .11))
    if strength > 0:
        center = y + h // 2
        radius = max(2, round(h * .043))
        y0, y1 = max(0, center - radius), min(output.shape[0], center + radius + 1)
        distance = np.abs(np.arange(y0, y1) - center) / radius
        glow = np.exp(-distance * 4)[:, None] * np.array([86, 106, 255])
        glow[distance == 0] = 255
        line = output[y0:y1, left:left + width]
        line[:] = np.minimum(line + (glow * strength).astype(np.uint16)[:, None], 255)
    return output
