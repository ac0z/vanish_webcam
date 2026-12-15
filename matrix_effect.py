"""A captured silhouette breaks up into independently timed columns of code."""

from functools import lru_cache

import cv2
import numpy as np


EFFECT_SECONDS = 2.7
_ALPHABET = "0123456789ABCDEFHKMNPRXYZ<>/[]{}+=*"
_LEVELS = 24


@lru_cache(maxsize=2)
def _glyphs(height: int, width: int) -> np.ndarray:
    """Rasterize once, with a soft green halo and a mint highlight at peak intensity."""
    ink = np.zeros((len(_ALPHABET), height, width), np.uint8)
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = height / 34
    thickness = max(1, round(height / 19))
    for tile, char in zip(ink, _ALPHABET):
        (w, h), _ = cv2.getTextSize(char, font, scale, thickness)
        cv2.putText(tile, char, ((width - w) // 2, (height + h) // 2),
                    font, scale, 255, thickness, cv2.LINE_AA)

    halo = np.stack([cv2.GaussianBlur(tile, (0, 0), height * .10) for tile in ink])
    level = np.linspace(0, 1, _LEVELS, dtype=np.float32)[:, None, None, None]
    light = (ink.astype(np.float32) * 1.18 + halo.astype(np.float32) * .62) * level
    white = np.clip((level - .72) / .28, 0, 1)
    colors = (light * (.31 + white * .52), light, light * (.04 + white * .59))
    atlas = np.stack(colors, axis=-1)
    atlas += (10, 19, 3)
    # Treat a whole row of pixels as one strip when assembling the grid.
    return np.clip(atlas, 0, 255).astype(np.uint8).reshape(_LEVELS, len(ink), height, width * 3)


def _smooth(values: np.ndarray) -> np.ndarray:
    t = np.clip(values, 0, 1)
    return t * t * (3 - 2 * t)


class MatrixEffect:
    """Render by timestamp so missed frames never alter the animation or its reverse."""

    def __init__(self, person_frame: np.ndarray, mask: np.ndarray):
        if person_frame.ndim != 3 or person_frame.shape[2] != 3 or mask.shape != person_frame.shape[:2]:
            raise ValueError("Expected a BGR frame and a matching 2D mask")
        if not np.any(mask > .45):
            raise ValueError("No person detected")
        self.frame = person_frame.copy()
        x, y, w, h = cv2.boundingRect((mask > .02).astype(np.uint8))
        self.area = np.s_[y:y+h, x:x+w]
        self.mask = np.clip(mask[self.area], 0, 1).astype(np.float32)
        self.size = (w, h)

        cell_h = max(11, round(person_frame.shape[0] / 34))
        cell_w = round(cell_h * .71)
        self.atlas = _glyphs(cell_h, cell_w)
        rows = (h + cell_h - 1) // cell_h
        cols = (w + cell_w - 1) // cell_w
        self.grid_size = (rows * cell_h, cols * cell_w)
        rng = np.random.default_rng(1977)
        # Different column speeds and release times keep the trailing edge uneven.
        depth = np.linspace(0, 1, rows, dtype=np.float32)[:, None]
        self.start = (.04 + .32 * rng.random(cols) + depth * rng.uniform(.78, 1.07, cols))
        self.lifetime = rng.uniform(.81, 1.24, cols)
        self.period = rng.uniform(.42, .73, cols)
        self.offset = rng.integers(len(_ALPHABET), size=(rows, cols))
        self.rate = rng.uniform(3, 10, size=(rows, cols))
        # Preserve a hint of the original face and clothing in the letter brightness.
        gray = cv2.cvtColor(self.frame[self.area], cv2.COLOR_BGR2GRAY)
        tone = cv2.resize(gray, (cols, rows), interpolation=cv2.INTER_AREA)
        self.brightness = rng.uniform(.17, .47, size=(rows, cols)) + tone / 810

    def render(self, background: np.ndarray, elapsed: float, appearing: bool = False) -> np.ndarray:
        if background.shape != self.frame.shape:
            raise ValueError("Background size must match the captured frame")
        t = EFFECT_SECONDS - elapsed if appearing else elapsed
        if t <= 0:
            return self.frame.copy()
        if t >= EFFECT_SECONDS:
            return background.copy()

        # Fade differences outside the segmentation mask gently into the empty room.
        room = min(1., t / .32)
        result = (cv2.addWeighted(self.frame, 1 - room, background, room, 0)
                  if room < 1 else background.copy())
        age = t - self.start
        dissolve = _smooth((age + .04) / .08).astype(np.float32)
        trail = _smooth((self.lifetime - age) / .30).astype(np.float32)
        pulse = np.exp(-(np.maximum(age, 0) % self.period) / .085)
        level = np.clip(self.brightness + .80 * pulse, 0, 1)
        level = np.rint(level * (_LEVELS - 1)).astype(np.int32)
        symbol = (self.offset + np.floor(t * self.rate).astype(np.int32)) % len(_ALPHABET)
        tiles = self.atlas[level, symbol]
        code = tiles.transpose(0, 2, 1, 3).reshape(*self.grid_size, 3)
        w, h = self.size
        # Expand to the padded grid before cropping so partial edge cells stay aligned.
        def alpha(cells):
            full = cv2.resize(cells, self.grid_size[::-1], interpolation=cv2.INTER_NEAREST)
            return self.mask * full[:h, :w]

        area = result[self.area]
        if np.any(dissolve < 1):
            body = alpha(1 - dissolve)
            cv2.blendLinear(self.frame[self.area], area, body, 1 - body, dst=area)
        rain = alpha(dissolve * trail)
        cv2.blendLinear(code[:h, :w], area, rain, 1 - rain, dst=area)
        return result
