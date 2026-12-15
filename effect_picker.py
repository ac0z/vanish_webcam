"""Turkish effect picker. The camera stays closed until a mode is selected."""
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


_MODES = {
    "normal": ("Kaybol", "V işaretiyle yavaşça kaybol", "#85c8ff"),
    "naruto": ("Naruto", "Duman için avuçlarını birleştir", "#ffb978"),
    "particles": ("Parçacıklar", "V işaretiyle parçacıklara ayrıl", "#c2a5ff"),
    "goku": ("Goku", "İki parmağını alnına götür", "#ffdc75"),
    "itachi": ("Itachi", "Ellerini göğsünde birleştir", "#ff8799"),
    "revert": ("Git Revert", "V tuşuyla son 5 saniyeyi geri sar", "#74e6ce"),
    "matrix": ("Matrix", "V tuşu veya V işaretiyle koda dönüş", "#94eb98"),
    "task": ("Görev Yöneticisi", "Menü için görüntüye sağ tıkla", "#85aaff"),
}
_WIDTH, _MARGIN, _GAP = 896, 32, 12
_TOP, _ROW = 134, 88
_CARD = (_WIDTH - 2 * _MARGIN - _GAP) // 2
_MINT = "#6ee4c9"


@lru_cache(maxsize=8)
def _font(size, bold=False):
    fonts = ("seguisb.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "DejaVuSans.ttf")
    for name in fonts:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def _bounds(index):
    left = _MARGIN + (index % 2) * (_CARD + _GAP)
    top = _TOP + (index // 2) * (_ROW + _GAP)
    return left, top, left + _CARD - 1, top + _ROW - 1


@lru_cache(maxsize=9)
def _card(accent):
    panel = Image.new("RGB", (_CARD * 3, _ROW * 3), "#101318")
    ImageDraw.Draw(panel).rounded_rectangle(
        (0, 0, panel.width - 1, panel.height - 1), 39,
        "#242c35" if accent else "#191e26", outline=accent or "#2b323d",
        width=6 if accent else 3,
    )
    return panel.resize((_CARD, _ROW), Image.Resampling.LANCZOS)


@lru_cache(maxsize=8)
def _icon(mode):
    """Draw original marks at 3x to antialias the fine strokes."""
    color = _MODES[mode][2]
    tile = Image.new("RGBA", (144, 144))
    d = ImageDraw.Draw(tile)
    d.rounded_rectangle((0, 0, 143, 143), 34, fill=color + "18")
    if mode == "normal":
        d.arc((31, 31, 113, 113), 44, 246, color, 7)
        d.arc((31, 31, 113, 113), 270, 297, color, 7)
        d.arc((31, 31, 113, 113), 321, 345, color, 7)
        d.arc((31, 31, 113, 113), 8, 22, color, 7)
        d.ellipse((59, 59, 85, 85), fill=color)
    elif mode == "naruto":
        for i in range(3):
            x = 28 + i * 30
            y = 40 if i != 1 else 27
            d.arc((x, y, x + 28, y + 39), 100, 265, color, 7)
            d.arc((x - 7, y + 33, x + 20, y + 68), -80, 90, color, 7)
    elif mode == "particles":
        for x, y, side in ((32, 84, 25), (32, 54, 19), (64, 84, 19), (61, 56, 15),
                           (42, 32, 12), (78, 30, 10), (96, 62, 14), (103, 38, 6), (99, 95, 8)):
            d.rounded_rectangle((x, y, x + side, y + side), 3, color)
    elif mode == "goku":
        d.polygon([(81, 23), (32, 80), (65, 80), (57, 120), (111, 58), (78, 58)], fill=color)
    elif mode == "itachi":
        d.polygon([(26, 40), (58, 49), (78, 67), (94, 57), (117, 60), (97, 69),
                   (85, 83), (44, 109), (60, 81), (40, 68), (50, 67)], fill=color)
        d.polygon([(75, 56), (89, 36), (106, 30), (92, 49)], fill=color)
    elif mode == "revert":
        for x in (28, 70):
            d.polygon([(x, 72), (x + 37, 41), (x + 37, 103)], fill=color)
    elif mode == "matrix":
        for x, y, count in ((33, 38, 4), (51, 29, 6), (69, 47, 4), (87, 33, 4), (105, 48, 5)):
            for j in range(count):
                top = y + j * 13
                d.rectangle((x, top, x + 6, top + 8), fill=color + f"{255 - (count-1-j)*40:02x}")
    elif mode == "task":
        d.rounded_rectangle((28, 34, 116, 110), 11, outline=color, width=6)
        d.line([(29, 77), (49, 77), (62, 55), (76, 92), (88, 71), (113, 71)],
               color, 6, joint="curve")
    return tile.resize((48, 48), Image.Resampling.LANCZOS)


def render_menu(available, hover=None) -> np.ndarray:
    """Return a BGR image. Hover is the mode identifier or its zero-based index."""
    height = _bounds(len(available) - 1)[3] + 66
    image = Image.new("RGB", (_WIDTH, height), "#101318")
    draw = ImageDraw.Draw(image)
    white, muted = "#f4f6fa", "#a7b1c0"
    draw.rounded_rectangle((32, 21, 60, 49), 8, _MINT)
    draw.polygon([(37, 28), (42, 28), (47, 38), (51, 28), (56, 28),
                  (49, 43), (44, 43)], "#10241e")
    draw.text((71, 34), "VanishCam", white, _font(20, True), anchor="lm")
    draw.text((_WIDTH - _MARGIN, 35), "Kamera kapalı", muted, _font(15), anchor="rm")
    draw.line((32, 68, _WIDTH - 32, 68), "#282d36")
    draw.text((32, 100), "Efekt seç", white, _font(29, True), anchor="lm")
    draw.text((_WIDTH - 32, 104), "Bir efekte tıkla veya numarasına bas.",
              muted, _font(15), anchor="rm")

    for i, mode in enumerate(available):
        label, hint, accent = _MODES[mode]
        x, y, right, _ = _bounds(i)
        active = hover in (i, mode)
        image.paste(_card(accent if active else None), (x, y))
        icon = _icon(mode)
        image.paste(icon, (x + 17, y + 20), icon)
        draw.text((x + 81, y + 30), label, white, _font(19, True), anchor="lm")
        draw.text((x + 81, y + 56), hint, muted, _font(15), anchor="lm")
        draw.rounded_rectangle((right - 44, y + 29, right - 16, y + 58), 7,
                               accent if active else "#232a34", outline=accent if active else "#394351")
        draw.text((right - 30, y + 43), str(i + 1), "#101318" if active else "#d1dae7",
                  _font(15, True), anchor="mm")

    draw.text((32, height - 33), "Sonraki adım · Kamera seçimi", muted, _font(14), anchor="lm")
    draw.text((_WIDTH - 32, height - 33), "Q / Esc   Çıkış", muted, _font(14), anchor="rm")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


@lru_cache(maxsize=3)
def camera_panel(index: int, ready: bool, connected: bool) -> np.ndarray:
    """Reusable chrome behind the 640 x 360 camera image."""
    bg, white, muted = "#101318", "#f4f6fa", "#a7b1c0"
    image = Image.new("RGB", (780, 560), bg)
    draw = ImageDraw.Draw(image)
    draw.text((70, 36), "Kamera seç", white, _font(26, True), anchor="lm")
    draw.text((710, 36), "VanishCam", _MINT, _font(17, True), anchor="rm")
    draw.text((70, 71), "0–9 veya A/D   Kamera değiştir        R   Tekrar dene        Esc   Çıkış",
              muted, _font(15), anchor="lm")
    draw.rectangle((69, 94, 710, 455), "#191e26", outline="#364454")
    if not ready:
        message = "Kamera bekleniyor…" if connected else "Görüntü yok. A/D ile farklı bir kamera seç."
        draw.text((390, 275), message, muted, _font(18), anchor="mm")
    for x, symbol in ((70, "−"), (180, "+")):
        draw.rounded_rectangle((x, 472, x+95, 535), 12, "#191e26", outline="#364454")
        draw.text((x+48, 501), symbol, white, _font(28), anchor="mm")
    draw.text((360, 501), f"Kamera {index}", white, _font(18, True), anchor="mm")
    draw.rounded_rectangle((445, 472, 710, 535), 12, _MINT if ready else "#242c35")
    draw.text((578, 501), "Kamerayı kullan    ↵", "#10241e" if ready else muted,
              _font(18, True), anchor="mm")
    return cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2BGR)


def choose_mode(available, check_license=None) -> str | None:
    """Only expose the modes made available by the caller."""
    if not available:
        return None
    title = "VanishCam"
    selected = hover = None

    def on_mouse(event, x, y, flags, userdata):
        nonlocal hover, selected
        hover = None
        for i, mode in enumerate(available):
            left, top, right, bottom = _bounds(i)
            if left <= x <= right and top <= y <= bottom:
                hover = mode
                if event == cv2.EVENT_LBUTTONUP:
                    selected = mode
                break

    cv2.namedWindow(title, cv2.WINDOW_AUTOSIZE)
    try:
        cv2.setMouseCallback(title, on_mouse)
        last_hover = None
        menu = render_menu(available)
        while selected is None:
            if check_license:
                check_license()
            if hover != last_hover:
                last_hover = hover
                menu = render_menu(available, hover)
            cv2.imshow(title, menu)
            key = cv2.waitKey(30) & 0xFF
            if key in (ord("q"), ord("Q"), 27) or cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                return None
            if ord("1") <= key < ord("1") + len(available):
                selected = available[key - ord("1")]
        return selected
    finally:
        try:
            cv2.destroyWindow(title)
        except cv2.error:
            # Some HighGUI backends already destroyed the window on a close click.
            pass
