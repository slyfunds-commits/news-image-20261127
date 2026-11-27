"""draw.py — pure-stdlib raster front-page renderer (news-image-20261127).

Fresh authoring for the 27 November edition: a 1024x1024 RGB canvas, a
hand-built 5x7 bitmap font, flat vector icons, a dotted world map from
continent polygons, and a zlib+struct PNG writer. No third-party imports,
no network, no timestamps, no dict-order dependence — two runs write
identical bytes.
"""

import struct
import zlib

W = 1024
H = 1024

# Palette (paper broadsheet, ink, one red accent, one blue accent).
PAPER = (247, 243, 234)
INK = (26, 26, 26)
RED = (176, 42, 30)
BLUE = (31, 78, 121)
GOLD = (176, 141, 44)
GREEN = (46, 110, 60)
TEAL = (15, 118, 110)
PANEL = (232, 226, 214)
PANEL2 = (238, 233, 221)
RULE = (180, 172, 156)
SKY = (214, 230, 238)
SKY2 = (226, 236, 228)
GREY = (96, 90, 80)


class Canvas:
    """A plain RGB bytearray canvas with filled-shape primitives."""

    def __init__(self, w=W, h=H, bg=PAPER):
        self.w = w
        self.h = h
        self.clip = None  # (x0, y0, x1, y1) or None: icons must not bleed
        self.px = bytearray(w * h * 3)
        self.fill_rect(0, 0, w, h, bg)

    def set_clip(self, x, y, w, h):
        self.clip = (x, y, x + w, y + h)

    def clear_clip(self):
        self.clip = None

    def _in_clip(self, x, y):
        if self.clip is None:
            return True
        cx0, cy0, cx1, cy1 = self.clip
        return cx0 <= x < cx1 and cy0 <= y < cy1

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h and self._in_clip(x, y):
            i = (y * self.w + x) * 3
            self.px[i] = c[0]
            self.px[i + 1] = c[1]
            self.px[i + 2] = c[2]

    def fill_rect(self, x, y, w, h, c):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if self.clip is not None:
            cx0, cy0, cx1, cy1 = self.clip
            x0 = max(x0, cx0)
            y0 = max(y0, cy0)
            x1 = min(x1, cx1)
            y1 = min(y1, cy1)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def hline(self, x, y, w, c, t=1):
        self.fill_rect(x, y, w, t, c)

    def vline(self, x, y, h, c, t=1):
        self.fill_rect(x, y, t, h, c)

    def line(self, x0, y0, x1, y1, c, t=1):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.fill_rect(x0 - t // 2, y0 - t // 2, t, t, c)
            if x0 == x1 and y0 == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def circle(self, cx, cy, r, c):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) * (xx - cx) + (yy - cy) * (yy - cy) <= r * r:
                    self.set(xx, yy, c)

    def ring(self, cx, cy, r, c, t=2):
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                d2 = (xx - cx) * (xx - cx) + (yy - cy) * (yy - cy)
                if (r - t) * (r - t) <= d2 <= r * r:
                    self.set(xx, yy, c)

    def poly(self, pts, c):
        """Fill a polygon by scanline edge intersection."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        for y in range(max(0, min(ys)), min(self.h, max(ys) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if y0 == y1:
                    continue
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = int(round(xs[k]))
                xb = int(round(xs[k + 1]))
                self.fill_rect(xa, y, xb - xa + 1, 1, c)

    def tri(self, a, b, d, c):
        self.poly([a, b, d], c)

    def rounded_panel(self, x, y, w, h, fill, border=None):
        r = 6
        self.fill_rect(x + r, y, w - 2 * r, h, fill)
        self.fill_rect(x, y + r, w, h - 2 * r, fill)
        for cx, cy in ((x + r, y + r), (x + w - r - 1, y + r),
                       (x + r, y + h - r - 1), (x + w - r - 1, y + h - r - 1)):
            self.circle(cx, cy, r, fill)
        if border is not None:
            self.hline(x + r, y, w - 2 * r, border)
            self.hline(x + r, y + h - 1, w - 2 * r, border)
            self.vline(x, y + r, h - 2 * r, border)
            self.vline(x + w - 1, y + r, h - 2 * r, border)


def png_bytes(cv):
    """Encode the canvas as a whole PNG (filter 0 on every scanline)."""
    raw = bytearray()
    for y in range(cv.h):
        raw.append(0)
        raw += cv.px[y * cv.w * 3:(y + 1) * cv.w * 3]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# ---------------------------------------------------------------- font ----
# Hand-built 5x7 bitmap font. Each glyph is 7 rows of 5 cells; '#' is ink.
FONT = {
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    "J": ("00111", "00010", "00010", "00010", "00010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "11011", "10001"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00110", "01000", "10000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "11110", "00001", "00001", "10001", "01110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "01100"),
}

FONT.update({
    "a": (".....", ".....", "01110", "00001", "01111", "10001", "01111"),
    "b": ("10000", "10000", "11110", "10001", "10001", "10001", "11110"),
    "c": (".....", ".....", "01110", "10001", "10000", "10001", "01110"),
    "d": ("00001", "00001", "01111", "10001", "10001", "10001", "01111"),
    "e": (".....", ".....", "01110", "10001", "11111", "10000", "01110"),
    "f": ("00110", "01001", "01000", "11110", "01000", "01000", "01000"),
    "g": (".....", "01111", "10001", "10001", "01111", "00001", "01110"),
    "h": ("10000", "10000", "11110", "10001", "10001", "10001", "10001"),
    "i": ("00100", ".....", "01100", "00100", "00100", "00100", "01110"),
    "j": ("00010", ".....", "00110", "00010", "00010", "10010", "01100"),
    "k": ("10000", "10000", "10010", "10100", "11000", "10100", "10010"),
    "l": ("01100", "00100", "00100", "00100", "00100", "00100", "01110"),
    "m": (".....", ".....", "11010", "10101", "10101", "10101", "10101"),
    "n": (".....", ".....", "11110", "10001", "10001", "10001", "10001"),
    "o": (".....", ".....", "01110", "10001", "10001", "10001", "01110"),
    "p": (".....", ".....", "11110", "10001", "10001", "11110", "10000"),
    "q": (".....", ".....", "01111", "10001", "10001", "01111", "00001"),
    "r": (".....", ".....", "10110", "11001", "10000", "10000", "10000"),
    "s": (".....", ".....", "01111", "10000", "01110", "00001", "11110"),
    "t": ("01000", "01000", "11110", "01000", "01000", "01001", "00110"),
    "u": (".....", ".....", "10001", "10001", "10001", "10011", "01101"),
    "v": (".....", ".....", "10001", "10001", "10001", "01010", "00100"),
    "w": (".....", ".....", "10001", "10101", "10101", "10101", "01010"),
    "x": (".....", ".....", "10001", "01010", "00100", "01010", "10001"),
    "y": (".....", ".....", "10001", "10001", "01111", "00001", "01110"),
    "z": (".....", ".....", "11111", "00010", "00100", "01000", "11111"),
    ".": (".....", ".....", ".....", ".....", ".....", "01100", "01100"),
    ",": (".....", ".....", ".....", ".....", "01100", "00100", "01000"),
    "'": ("00100", "00100", "01000", ".....", ".....", ".....", "....."),
    ":": (".....", "01100", "01100", ".....", "01100", "01100", "....."),
    ";": (".....", "01100", "01100", ".....", "01100", "00100", "01000"),
    "!": ("00100", "00100", "00100", "00100", "00100", ".....", "00100"),
    "?": ("01110", "10001", "00001", "00110", "00100", ".....", "00100"),
    "-": (".....", ".....", ".....", "01110", ".....", ".....", "....."),
    "–": (".....", ".....", ".....", "01110", ".....", ".....", "....."),
    "—": (".....", ".....", ".....", "11111", ".....", ".....", "....."),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "/": ("00001", "00010", "00010", "00100", "01000", "01000", "10000"),
    "%": ("11001", "11010", "00010", "00100", "01000", "01011", "10011"),
    "£": ("00110", "01001", "01000", "01110", "01000", "01000", "11111"),
    "$": ("00100", "01111", "10100", "01110", "00101", "11110", "00100"),
    "&": ("01100", "10010", "10100", "01000", "10101", "10010", "01101"),
    '"': ("01010", "01010", ".....", ".....", ".....", ".....", "....."),
    "+": (".....", "00100", "00100", "11111", "00100", "00100", "....."),
    "=": (".....", ".....", "11111", ".....", "11111", ".....", "....."),
    "*": (".....", "00100", "10101", "01110", "10101", "00100", "....."),
    "#": ("01010", "01010", "11111", "01010", "11111", "01010", "01010"),
    "@": ("01110", "10001", "10111", "10101", "10110", "10000", "01110"),
    "<": ("00010", "00100", "01000", "10000", "01000", "00100", "00010"),
    ">": ("01000", "00100", "00010", "00001", "00010", "00100", "01000"),
    "_": (".....", ".....", ".....", ".....", ".....", ".....", "11111"),
    "[": ("01110", "01000", "01000", "01000", "01000", "01000", "01110"),
    "]": ("01110", "00010", "00010", "00010", "00010", "00010", "01110"),
    "{": ("00110", "01000", "01000", "11110", "01000", "01000", "00110"),
    "}": ("01100", "00010", "00010", "01111", "00010", "00010", "01100"),
    "|": ("00100", "00100", "00100", "00100", "00100", "00100", "00100"),
    "\\": ("10000", "01000", "01000", "00100", "00010", "00010", "00001"),
    "^": ("00100", "01010", "10001", ".....", ".....", ".....", "....."),
    "`": ("01000", "00100", "00010", ".....", ".....", ".....", "....."),
    "~": (".....", ".....", "01001", "10110", ".....", ".....", "....."),
    "·": (".....", ".....", ".....", "01100", "01100", ".....", "....."),
})


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(cv, x, y, s, scale, color, bold=False):
    """Draw text left-aligned at (x, y); returns the x just past the end."""
    cx = x
    for ch in s:
        glyph = FONT.get(ch, FONT["?"])
        for r in range(7):
            row = glyph[r]
            for c in range(5):
                if row[c] == "1":
                    cv.fill_rect(cx + c * scale, y + r * scale,
                                 scale, scale, color)
                    if bold:
                        cv.fill_rect(cx + c * scale + scale, y + r * scale,
                                     scale, scale, color)
        cx += 6 * scale
    return cx


def wrap_text(s, max_chars):
    """Greedy word wrap to lines of at most max_chars characters."""
    lines = []
    for para in s.split("\n"):
        words = para.split(" ")
        cur = ""
        for wd in words:
            if cur == "":
                cur = wd
            elif len(cur) + 1 + len(wd) <= max_chars:
                cur = cur + " " + wd
            else:
                lines.append(cur)
                cur = wd
        if cur != "" or para == "":
            lines.append(cur)
    return lines


def draw_wrapped(cv, x, y, s, scale, color, max_chars, leading=3, bold=False):
    """Draw wrapped text; returns the y just below the last line."""
    for line in wrap_text(s, max_chars):
        draw_text(cv, x, y, line, scale, color, bold=bold)
        y += 7 * scale + leading
    return y


def center_text(cv, cx, y, s, scale, color, bold=False):
    draw_text(cv, cx - text_width(s, scale) // 2, y, s, scale, color,
              bold=bold)


def right_text(cv, x, y, s, scale, color, bold=False):
    draw_text(cv, x - text_width(s, scale), y, s, scale, color, bold=bold)


# ---------------------------------------------------------------- icons ---
# Flat vector scenes, one per story kind. Each draws inside (x, y, w, h)
# over a sky panel; the caller adds the label text underneath.

def _scene(cv, x, y, w, h, sky=SKY):
    cv.fill_rect(x, y, w, h, sky)


def _sun(cv, x, y, r=9):
    cv.circle(x, y, r, GOLD)


def draw_icon(cv, kind, x, y, w, h):
    _scene(cv, x, y, w, h)
    cv.set_clip(x, y, w, h)
    _draw_icon_inner(cv, kind, x, y, w, h)
    cv.clear_clip()


def _draw_icon_inner(cv, kind, x, y, w, h):
    gy = y + h - 12  # ground line
    if kind == "ship":
        cv.fill_rect(x, y + h - 22, w, 10, BLUE)          # sea
        cv.poly([(x + 14, gy - 26), (x + w - 14, gy - 26),
                 (x + w - 26, gy - 8), (x + 26, gy - 8)], (150, 40, 30))
        for i, c in enumerate((RED, GOLD, TEAL)):
            cv.fill_rect(x + 24 + i * 26, gy - 48, 22, 20, c)
        cv.fill_rect(x + w - 52, gy - 62, 8, 16, INK)      # funnel
        cv.line(x + 8, gy + 2, x + w - 8, gy + 2, (255, 255, 255), 2)
    elif kind == "plane":
        _sun(cv, x + w - 22, y + 20)
        cv.poly([(x + 12, gy - 30), (x + w - 30, gy - 44),
                 (x + w - 12, gy - 40), (x + 20, gy - 18)], (240, 240, 240))
        cv.poly([(x + w // 2 - 6, gy - 44), (x + w // 2 + 26, gy - 62),
                 (x + w // 2 + 34, gy - 58), (x + w // 2 + 8, gy - 40)],
                (200, 60, 50))
        cv.fill_rect(x + 20, gy - 26, 4, 26, INK)          # tail
        cv.fill_rect(x + w - 46, gy - 42, 26, 4, BLUE)     # windows
    elif kind == "chart":
        cv.fill_rect(x, y + h - 14, w, 2, INK)
        cv.fill_rect(x + 10, y + 10, 2, h - 24, INK)
        pts = [(x + 16, gy - 30), (x + 40, gy - 52), (x + 64, gy - 38),
               (x + 88, gy - 66), (x + 112, gy - 48)]
        for a, b in zip(pts, pts[1:]):
            cv.line(a[0], a[1], b[0], b[1], RED, 3)
        for px, py in pts:
            cv.circle(px, py, 4, RED)
    elif kind == "court":
        cv.tri((x + 8, y + 26), (x + w - 8, y + 26), (x + w // 2, y + 8),
               (150, 40, 30))
        for i in range(4):
            cx = x + 22 + i * ((w - 44) // 3)
            cv.fill_rect(cx, y + 30, 8, h - 44, (240, 236, 226))
        cv.fill_rect(x + 8, y + h - 18, w - 16, 6, INK)
        cv.fill_rect(x + 8, y + 24, w - 16, 4, INK)
    elif kind == "ballot":
        cv.fill_rect(x + w // 2 - 26, gy - 34, 52, 34, BLUE)
        cv.fill_rect(x + w // 2 - 14, gy - 40, 28, 4, INK)
        cv.poly([(x + w // 2 - 8, gy - 58), (x + w // 2 + 14, gy - 58),
                 (x + w // 2 + 10, gy - 40), (x + w // 2 - 4, gy - 40)],
                (255, 255, 255))
        cv.line(x + w // 2 - 4, gy - 52, x + w // 2 + 2, gy - 46, RED, 2)
        cv.line(x + w // 2 + 2, gy - 46, x + w // 2 + 10, gy - 56, RED, 2)
    elif kind == "fire":
        cv.tri((x + w // 2 - 26, gy), (x + w // 2 + 26, gy),
               (x + w // 2, gy - 52), (230, 90, 20))
        cv.tri((x + w // 2 - 14, gy), (x + w // 2 + 14, gy),
               (x + w // 2, gy - 30), GOLD)
        cv.fill_rect(x + 10, gy, w - 20, 4, INK)
        cv.circle(x + 18, gy - 58, 5, GREY)
        cv.circle(x + 30, gy - 66, 7, GREY)
    elif kind == "satellite":
        cv.fill_rect(x + 12, y + h // 2 - 14, 34, 28, GOLD)
        cv.fill_rect(x + 52, y + h // 2 - 10, 46, 20, BLUE)
        cv.fill_rect(x + w - 52, y + h // 2 - 10, 46, 20, BLUE)
        cv.line(x + 46, y + h // 2, x + 52, y + h // 2, INK, 2)
        cv.line(x + w - 46, y + h // 2, x + w - 52, y + h // 2, INK, 2)
        cv.circle(x + w // 2, y + 16, 5, RED)
        for dx, dy in ((-8, -8), (8, -8), (-8, 8), (8, 8)):
            cv.circle(x + w // 2 + dx, y + 16 + dy, 2, GOLD)
    elif kind == "parade":
        cv.circle(x + w // 2, y + 30, 22, RED)
        cv.circle(x + w // 2 - 8, y + 24, 8, (255, 255, 255))
        cv.line(x + w // 2, y + 52, x + w // 2, gy - 8, INK, 2)
        cv.fill_rect(x + w // 2 - 14, gy - 8, 28, 8, GOLD)
        for i in range(5):
            cv.circle(x + 16 + i * ((w - 32) // 4), gy - 2, 4, BLUE)
    elif kind == "stadium":
        cv.circle(x + w // 2, y + h // 2 + 6, 34, GREEN)
        cv.circle(x + w // 2, y + h // 2 + 6, 34, GREEN)
        cv.fill_rect(x + 10, y + 12, 6, h - 24, INK)
        cv.fill_rect(x + w - 16, y + 12, 6, h - 24, INK)
        cv.circle(x + 13, y + 12, 6, GOLD)
        cv.circle(x + w - 13, y + 12, 6, GOLD)
        cv.fill_rect(x + w // 2 - 20, y + h // 2 - 2, 40, 3, (255, 255, 255))
    elif kind == "factory":
        cv.fill_rect(x + 12, gy - 44, w - 24, 44, (120, 110, 100))
        cv.fill_rect(x + 18, gy - 66, 10, 22, (90, 80, 70))
        cv.fill_rect(x + 36, gy - 58, 10, 14, (90, 80, 70))
        cv.circle(x + 23, gy - 74, 7, GREY)
        cv.circle(x + 41, gy - 66, 6, GREY)
        for i in range(3):
            cv.fill_rect(x + 60 + i * 22, gy - 34, 12, 12, GOLD)
        cv.tri((x + 12, gy - 44), (x + w - 12, gy - 44),
               (x + w // 2, gy - 58), (150, 40, 30))
    elif kind == "hospital":
        cv.fill_rect(x + w // 2 - 26, gy - 52, 52, 52, (240, 240, 240))
        cv.fill_rect(x + w // 2 - 6, gy - 46, 12, 30, RED)
        cv.fill_rect(x + w // 2 - 15, gy - 37, 30, 12, RED)
        cv.fill_rect(x + w // 2 - 26, gy - 52, 52, 6, BLUE)
        for i in range(3):
            cv.fill_rect(x + w // 2 - 18 + i * 14, gy - 14, 8, 8, SKY)
    elif kind == "globe":
        cv.circle(x + w // 2, y + h // 2, 30, BLUE)
        cv.line(x + w // 2, y + h // 2 - 30, x + w // 2, y + h // 2 + 30,
                (255, 255, 255), 2)
        cv.line(x + w // 2 - 30, y + h // 2, x + w // 2 + 30, y + h // 2,
                (255, 255, 255), 2)
        cv.circle(x + w // 2 - 12, y + h // 2 - 10, 8, GREEN)
        cv.circle(x + w // 2 + 12, y + h // 2 + 12, 7, GREEN)
        cv.ring(x + w // 2, y + h // 2, 30, INK, 2)
    elif kind == "drone":
        cv.fill_rect(x + w // 2 - 12, y + h // 2 - 8, 24, 16, INK)
        for dx, dy in ((-26, -18), (26, -18), (-26, 18), (26, 18)):
            cx, cy = x + w // 2 + dx, y + h // 2 + dy
            cv.circle(cx, cy, 5, RED)
            cv.line(cx - 12, cy, cx + 12, cy, INK, 2)
            cv.line(x + w // 2, y + h // 2, cx, cy, INK, 2)
    elif kind == "cyclone":
        for r in (30, 22, 14, 7):
            cv.ring(x + w // 2, y + h // 2, r, TEAL, 3)
        cv.circle(x + w // 2, y + h // 2, 4, RED)
    elif kind == "flag":
        cv.fill_rect(x + 20, y + 10, 4, h - 20, INK)
        cv.poly([(x + 24, y + 12), (x + w - 16, y + 22),
                 (x + w - 30, y + 32), (x + 24, y + 40)], RED)
        cv.circle(x + 22, y + 10, 4, GOLD)
    elif kind == "train":
        cv.fill_rect(x + 12, gy - 40, w - 24, 40, RED)
        cv.fill_rect(x + 12, gy - 40, w - 24, 8, (240, 240, 240))
        for i in range(3):
            cv.fill_rect(x + 22 + i * 26, gy - 30, 16, 12, SKY)
        cv.circle(x + 30, gy, 7, INK)
        cv.circle(x + w - 30, gy, 7, INK)
        cv.line(x + 6, gy + 8, x + w - 6, gy + 8, INK, 2)
    elif kind == "chip":
        cv.fill_rect(x + w // 2 - 22, y + h // 2 - 22, 44, 44, INK)
        cv.fill_rect(x + w // 2 - 14, y + h // 2 - 14, 28, 28, GOLD)
        for i in range(3):
            cv.fill_rect(x + w // 2 - 30, y + h // 2 - 16 + i * 14, 8, 4,
                         INK)
            cv.fill_rect(x + w // 2 + 22, y + h // 2 - 16 + i * 14, 8, 4,
                         INK)
            cv.fill_rect(x + w // 2 - 16 + i * 14, y + h // 2 - 30, 4, 8,
                         INK)
            cv.fill_rect(x + w // 2 - 16 + i * 14, y + h // 2 + 22, 4, 8,
                         INK)
    elif kind == "parliament":
        cv.circle(x + w // 2, y + 34, 16, GOLD)
        cv.fill_rect(x + w // 2 - 16, y + 34, 32, 4, GOLD)
        for i in range(4):
            cx = x + 20 + i * ((w - 40) // 3)
            cv.fill_rect(cx, y + 40, 7, h - 52, (240, 236, 226))
        cv.fill_rect(x + 10, y + h - 16, w - 20, 5, INK)
    elif kind == "oil":
        cv.poly([(x + w // 2 - 18, gy), (x + w // 2 + 18, gy),
                 (x + w // 2 + 6, gy - 56), (x + w // 2 - 6, gy - 56)],
                INK)
        cv.line(x + w // 2, gy - 56, x + w - 20, gy - 30, INK, 3)
        cv.circle(x + w - 24, gy - 26, 5, RED)
        cv.circle(x + 20, gy - 10, 6, GOLD)
    elif kind == "grain":
        for i in range(3):
            cx = x + 26 + i * 26
            cv.line(cx, gy, cx, gy - 48, GREEN, 2)
            cv.circle(cx, gy - 54, 6, GOLD)
            cv.circle(cx - 6, gy - 46, 4, GOLD)
            cv.circle(cx + 6, gy - 46, 4, GOLD)
    elif kind == "market":
        cv.fill_rect(x + 12, gy - 40, w - 24, 40, (240, 236, 226))
        for i in range(5):
            cv.fill_rect(x + 12 + i * ((w - 24) // 5), gy - 56,
                         (w - 24) // 10, 16, RED if i % 2 == 0 else
                         (255, 255, 255))
        cv.fill_rect(x + w // 2 - 10, gy - 26, 20, 26, BLUE)
    elif kind == "storm":
        cv.circle(x + w // 2 - 14, y + 34, 16, GREY)
        cv.circle(x + w // 2 + 12, y + 34, 18, GREY)
        cv.circle(x + w // 2, y + 26, 18, (180, 180, 180))
        cv.poly([(x + w // 2 + 4, y + 52), (x + w // 2 - 8, y + 74),
                 (x + w // 2 + 2, y + 74), (x + w // 2 - 6, y + 92),
                 (x + w // 2 + 14, y + 66), (x + w // 2 + 4, y + 66)],
                GOLD)
    elif kind == "treaty":
        cv.poly([(x + w // 2 - 22, y + 14), (x + w // 2 + 22, y + 14),
                 (x + w // 2 + 22, gy - 8), (x + w // 2 - 22, gy - 8)],
                (255, 255, 255))
        for i in range(3):
            cv.fill_rect(x + w // 2 - 16, y + 24 + i * 12, 32, 3, INK)
        cv.circle(x + w // 2 + 12, gy - 18, 8, RED)
        cv.line(x + w // 2 - 22, gy - 4, x + w // 2 + 22, gy - 4, BLUE, 2)
    elif kind == "space":
        cv.fill_rect(x, y, w, h, (20, 24, 48))
        for sx, sy in ((14, 14), (40, 30), (w - 20, 16), (w - 40, 44),
                       (24, 56), (w - 14, 60)):
            cv.circle(x + sx, y + sy, 2, (255, 255, 255))
        cv.circle(x + w // 2, y + h // 2, 20, (200, 200, 210))
        cv.circle(x + w // 2 - 6, y + h // 2 - 6, 4, GREY)
        cv.circle(x + w // 2 + 8, y + h // 2 + 6, 3, GREY)
        cv.ring(x + w // 2, y + h // 2, 30, GOLD, 2)
    else:  # globe is the fallback scene
        draw_icon(cv, "globe", x, y, w, h)


# ------------------------------------------------------------------- map --
# Rough continent outlines in (lon, lat). Coarse on purpose: the map is
# drawn as dots, so the shape only needs to read as the world at a glance.

CONTINENTS = [
    # North America
    [(-168, 66), (-158, 58), (-152, 60), (-140, 60), (-135, 58),
     (-130, 54), (-125, 49), (-124, 42), (-120, 34), (-114, 29),
     (-110, 24), (-105, 20), (-97, 16), (-92, 14), (-86, 12), (-83, 9),
     (-79, 9), (-81, 13), (-88, 15), (-90, 21), (-91, 19), (-97, 26),
     (-93, 30), (-84, 30), (-81, 25), (-80, 32), (-76, 35), (-74, 40),
     (-70, 42), (-66, 45), (-60, 47), (-65, 50), (-55, 52), (-60, 55),
     (-65, 60), (-68, 58), (-77, 62), (-80, 66), (-85, 66), (-92, 66),
     (-95, 69), (-110, 68), (-125, 70), (-140, 70), (-155, 71),
     (-162, 70), (-168, 66)],
    # Greenland
    [(-58, 64), (-52, 60), (-44, 60), (-40, 64), (-32, 68), (-22, 70),
     (-20, 74), (-30, 76), (-45, 80), (-58, 76), (-62, 72), (-58, 64)],
    # South America
    [(-79, 9), (-77, 4), (-80, -3), (-81, -6), (-77, -12), (-70, -18),
     (-70, -23), (-70, -30), (-72, -37), (-73, -44), (-70, -52),
     (-66, -55), (-68, -50), (-65, -45), (-62, -41), (-58, -35),
     (-52, -32), (-48, -28), (-41, -23), (-37, -13), (-35, -8),
     (-35, -6), (-40, -3), (-44, -2), (-50, 0), (-53, 4), (-58, 6),
     (-62, 9), (-68, 11), (-72, 12), (-77, 8)],
    # Africa
    [(-17, 15), (-17, 21), (-10, 31), (-6, 35), (0, 36), (10, 37),
     (11, 34), (20, 32), (30, 31), (32, 31), (35, 28), (37, 22),
     (39, 21), (43, 12), (48, 11), (51, 12), (46, 5), (41, -2),
     (40, -10), (36, -18), (33, -26), (28, -33), (20, -35), (17, -32),
     (15, -27), (12, -18), (13, -12), (9, -1), (9, 4), (-8, 4),
     (-13, 8), (-17, 12)],
    # Eurasia (Europe + Asia in one outline)
    [(-10, 36), (-9, 43), (-2, 48), (-4, 50), (1, 51), (4, 53), (8, 55),
     (8, 58), (10, 59), (6, 62), (12, 65), (18, 69), (25, 71), (32, 70),
     (40, 68), (48, 69), (58, 69), (66, 72), (72, 72), (80, 73),
     (90, 75), (100, 77), (110, 74), (120, 73), (130, 72), (140, 72),
     (150, 71), (158, 69), (162, 66), (170, 66), (178, 65), (178, 62),
     (170, 60), (162, 60), (158, 52), (156, 51), (150, 59), (142, 59),
     (140, 53), (135, 44), (130, 42), (127, 40), (126, 38), (122, 38),
     (120, 32), (118, 25), (112, 22), (108, 18), (105, 10), (103, 8),
     (100, 7), (98, 10), (97, 16), (94, 17), (92, 21), (89, 22),
     (86, 20), (82, 17), (80, 15), (77, 8), (75, 12), (72, 20),
     (68, 22), (66, 25), (62, 25), (58, 26), (56, 27), (52, 28),
     (50, 29), (48, 30), (44, 29), (40, 31), (39, 31), (36, 36),
     (33, 36), (30, 36), (27, 37), (26, 40), (23, 40), (22, 37),
     (19, 42), (16, 44), (14, 45), (12, 44), (8, 44), (7, 44),
     (3, 43), (0, 40), (-2, 37), (-6, 36), (-9, 37), (-10, 36)],
    # Britain
    [(-5, 50), (-3, 53), (-5, 56), (-3, 58), (-1, 57), (1, 52), (1, 51),
     (-3, 50)],
    # Japan
    [(130, 31), (132, 33), (135, 34), (137, 35), (139, 37), (140, 39),
     (141, 41), (142, 43), (144, 44), (141, 45), (139, 41), (137, 37),
     (134, 35), (131, 33)],
    # Borneo
    [(109, 1), (111, 3), (114, 4), (117, 6), (119, 1), (117, -3),
     (114, -4), (110, -3), (109, 1)],
    # Sumatra
    [(95, 5), (98, 3), (101, 0), (104, -3), (106, -6), (103, -5),
     (100, -1), (97, 3)],
    # Java
    [(105, -6), (110, -7), (114, -8), (114, -9), (108, -8), (105, -7)],
    # New Guinea
    [(131, -1), (135, -2), (138, -4), (141, -6), (145, -7), (147, -9),
     (146, -8), (142, -8), (138, -8), (134, -4), (131, -1)],
    # Australia
    [(113, -22), (114, -30), (115, -35), (120, -34), (124, -33),
     (129, -32), (132, -32), (135, -35), (138, -35), (140, -38),
     (145, -38), (150, -37), (153, -32), (153, -27), (150, -22),
     (146, -19), (142, -15), (142, -11), (136, -12), (135, -15),
     (132, -12), (130, -13), (126, -14), (122, -17), (118, -20),
     (113, -22)],
    # New Zealand
    [(167, -45), (170, -43), (173, -41), (175, -38), (178, -38),
     (175, -41), (172, -43), (168, -46), (167, -45)],
    # Madagascar
    [(44, -16), (47, -15), (50, -16), (49, -20), (47, -24), (45, -25),
     (43, -22), (44, -16)],
]


def _inside(lon, lat, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > lat) != (yj > lat):
            xin = (xj - xi) * (lat - yi) / (yj - yi) + xi
            if lon < xin:
                inside = not inside
        j = i
    return inside


def on_land(lon, lat):
    for poly in CONTINENTS:
        if _inside(lon, lat, poly):
            return True
    return False


def draw_world_map(cv, x, y, w, h, dot=BLUE):
    """Dotted world map inside (x, y, w, h). Returns lon/lat -> pixel fn."""
    lon0, lon1 = -180.0, 180.0
    lat0, lat1 = 84.0, -58.0

    def project(lon, lat):
        px = x + (lon - lon0) / (lon1 - lon0) * w
        py = y + (lat0 - lat) / (lat0 - lat1) * h
        return int(px), int(py)

    step_lon = 360.0 / (w / 6.0)
    step_lat = (lat0 - lat1) / (h / 6.0)
    lon = lon0
    while lon <= lon1:
        lat = lat0
        while lat >= lat1:
            if on_land(lon, lat):
                px, py = project(lon, lat)
                cv.circle(px, py, 2, dot)
            lat -= step_lat
        lon += step_lon
    return project


def draw_pin(cv, project, lon, lat, num):
    px, py = project(lon, lat)
    cv.circle(px, py, 9, RED)
    cv.ring(px, py, 9, (255, 255, 255), 2)
    s = str(num)
    draw_text(cv, px - text_width(s, 1) // 2, py - 3, s, 1,
              (255, 255, 255), bold=True)
