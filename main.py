#!/usr/bin/env python3
"""Santa's reindeer caught napping: curled up asleep inside the sleigh
itself, head on the gift sack, legs dangling limp over the side, harness
strap still round his neck trailing out with its bells, while Santa stands
beside the sleigh arms crossed, one boot tapping. Wordless, one gag.

Pure standard library: the scene is rasterised by hand at 2x and box
downsampled to 1024x1024, then written as a PNG with zlib.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor for anti-aliasing


def C(hexstr):
    return (int(hexstr[0:2], 16), int(hexstr[2:4], 16), int(hexstr[4:6], 16))


# palette
SKY_TOP = C("16224e")
SKY_BOT = C("5b4a8a")
MOON = C("f7e8b8")
PINE = C("1d3b4a")
PINE2 = C("26505c")
SNOW = C("eef3fb")
SNOW_SH = C("c9d6ee")
RED = C("c1272d")
RED_DK = C("8f1d26")
RED_LT = C("e04a41")
GOLD = C("f2b63c")
GOLD_DK = C("c98a1e")
BROWN = C("a06a3b")
BROWN_DK = C("7c4f27")
BROWN_LT = C("c08a52")
CREAM = C("f3e2c2")
DARK = C("33241a")
WHITE = C("ffffff")
SKIN = C("f6c79b")
PINK = C("f09a8a")
GREEN = C("2e7d5b")
TEAL = C("2a7f8f")
STRAP = C("6e1420")


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.buf = bytearray(self.w * self.h * 3)

    def _span(self, y, x0, x1, col, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, x0)
        x1 = min(self.w - 1, x1)
        if x1 < x0:
            return
        i = (y * self.w + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 1.0:
            self.buf[i:i + n * 3] = bytes(col) * n
        else:
            b = self.buf
            r, g, bl = col
            ia = 1.0 - alpha
            for _ in range(n):
                b[i] = int(b[i] * ia + r * alpha)
                b[i + 1] = int(b[i + 1] * ia + g * alpha)
                b[i + 2] = int(b[i + 2] * ia + bl * alpha)
                i += 3

    def rect(self, x, y, w, h, col, alpha=1.0):
        s = self.ss
        for yy in range(int(y * s), int((y + h) * s)):
            self._span(yy, int(x * s), int((x + w) * s) - 1, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0, rot=0.0):
        s = self.ss
        cx, cy, rx, ry = cx * s, cy * s, rx * s, ry * s
        ca, sa = math.cos(rot), math.sin(rot)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2) + 1
        exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2) + 1
        for yy in range(int(cy - exty), int(cy + exty) + 1):
            dy = yy - cy
            # solve ((dx*ca+dy*sa)/rx)^2 + ((-dx*sa+dy*ca)/ry)^2 = 1 for dx
            a = (ca / rx) ** 2 + (sa / ry) ** 2
            b = 2 * dy * sa * ca * (1 / rx ** 2 - 1 / ry ** 2)
            c = (dy * sa / rx) ** 2 + (dy * ca / ry) ** 2 - 1
            disc = b * b - 4 * a * c
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            x0 = cx + (-b - sq) / (2 * a)
            x1 = cx + (-b + sq) / (2 * a)
            self._span(yy, int(math.ceil(x0)), int(math.floor(x1)), col, alpha)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ring(self, cx, cy, r, width, col, alpha=1.0):
        s = self.ss
        cx, cy, r, width = cx * s, cy * s, r * s, width * s
        for yy in range(int(cy - r - width), int(cy + r + width) + 1):
            dy = yy - cy
            outer = (r + width / 2) ** 2 - dy * dy
            if outer < 0:
                continue
            xo = math.sqrt(outer)
            inner = (r - width / 2) ** 2 - dy * dy
            if inner <= 0:
                self._span(yy, int(cx - xo), int(cx + xo), col, alpha)
            else:
                xi = math.sqrt(inner)
                self._span(yy, int(cx - xo), int(cx - xi), col, alpha)
                self._span(yy, int(cx + xi), int(cx + xo), col, alpha)

    def poly(self, pts, col, alpha=1.0):
        s = self.ss
        pts = [(x * s, y * s) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(yy, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])),
                           col, alpha)

    def line(self, p0, p1, width, col, alpha=1.0):
        dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(1, int(dist / max(1.0, width * 0.3)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p0[0] + (p1[0] - p0[0]) * t,
                        p0[1] + (p1[1] - p0[1]) * t, width / 2, col, alpha)

    def path(self, pts, width, col, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], width, col, alpha)

    def arc(self, cx, cy, r, a0, a1, width, col, alpha=1.0):
        pts = []
        steps = max(8, int(abs(a1 - a0) * r / 4))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
        self.path(pts, width, col, alpha)

    def downsample(self):
        s, w, h = self.ss, self.w // self.ss, self.h // self.ss
        out = bytearray(w * h * 3)
        src = self.buf
        sw = self.w
        for y in range(h):
            for x in range(w):
                r = g = b = 0
                for dy in range(s):
                    i = ((y * s + dy) * sw + x * s) * 3
                    for dx in range(s):
                        j = i + dx * 3
                        r += src[j]
                        g += src[j + 1]
                        b += src[j + 2]
                o = (y * w + x) * 3
                n = s * s
                out[o], out[o + 1], out[o + 2] = r // n, g // n, b // n
        return bytes(out)


def lcg(seed):
    state = seed
    while True:
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        yield state / 0x7FFFFFFF


def pine(cv, x, base, h, col):
    cv.rect(x - 7, base - h * 0.12, 14, h * 0.14, C("4a3421"))
    for i, (wf, yf) in enumerate([(0.42, 0.0), (0.34, 0.3), (0.24, 0.58)]):
        w = h * wf
        top = base - h * (0.25 + yf + 0.45)
        bot = base - h * yf - h * 0.05
        cv.poly([(x - w, bot), (x + w, bot), (x, top)], col)
    # snow dusting on the tiers
    for wf, yf in [(0.30, 0.32), (0.20, 0.60)]:
        w = h * wf
        y = base - h * yf - h * 0.05
        cv.poly([(x - w, y), (x + w, y), (x, y - h * 0.10)], SNOW, 0.55)


def draw():
    cv = Canvas(W, H, SS)
    rnd = lcg(20261224)

    # sky gradient
    for y in range(H):
        t = y / H
        col = tuple(int(SKY_TOP[i] + (SKY_BOT[i] - SKY_TOP[i]) * t)
                    for i in range(3))
        cv.rect(0, y, W, 1, col)

    # stars
    for _ in range(150):
        x, y = next(rnd) * W, next(rnd) * 560
        r = 1.2 + next(rnd) * 2.2
        cv.circle(x, y, r, WHITE, 0.45 + next(rnd) * 0.55)

    # moon + glow, top right
    for r, a in [(150, 0.10), (118, 0.14), (96, 0.18)]:
        cv.circle(845, 148, r, MOON, a)
    cv.circle(845, 148, 76, MOON)
    cv.circle(818, 128, 13, C("ecd9a0"))
    cv.circle(862, 172, 9, C("ecd9a0"))
    cv.circle(852, 118, 7, C("ecd9a0"))

    # distant pines
    for x, h in [(60, 300), (150, 220), (255, 265), (955, 320), (880, 215)]:
        pine(cv, x, 720, h, PINE)
    pine(cv, 990, 740, 250, PINE2)
    pine(cv, 25, 745, 240, PINE2)

    # snow ground: layered hills
    cv.ellipse(200, 1010, 620, 330, SNOW_SH)
    cv.ellipse(830, 1030, 640, 340, SNOW_SH)
    cv.ellipse(512, 1085, 780, 360, SNOW)
    # soft shadows under sleigh and Santa
    cv.ellipse(640, 868, 330, 42, SNOW_SH, 0.8)
    cv.ellipse(168, 872, 120, 30, SNOW_SH, 0.8)

    # ---- sleigh runners (behind hull) ----
    runner = [(372, 838), (560, 852), (760, 852), (880, 838),
              (930, 800), (938, 752), (912, 724), (880, 736), (884, 766)]
    cv.path(runner, 15, GOLD_DK)
    cv.path(runner, 8, GOLD)
    for x in (470, 640, 800):
        cv.line((x, 760), (x - 8, 846), 13, GOLD_DK)

    # ---- sleigh backrest + rear hull ----
    cv.ellipse(392, 540, 78, 150, RED_DK, rot=0.25)          # tall back
    cv.ellipse(398, 532, 58, 128, RED, rot=0.25)
    cv.arc(392, 468, 52, math.pi * 0.9, math.pi * 1.9, 12, GOLD)
    hull_back = [(352, 560), (905, 545), (918, 640), (862, 745),
                 (720, 778), (500, 778), (398, 735), (352, 640)]
    cv.poly(hull_back, RED_DK)

    # ---- gift sack + gifts peeking behind the reindeer ----
    cv.ellipse(452, 468, 92, 104, GREEN)
    cv.ellipse(452, 392, 40, 30, GREEN)
    cv.path([(420, 420), (452, 438), (486, 420)], 10, GOLD_DK)  # sack tie
    cv.rect(800, 428, 86, 80, TEAL)                              # gift box
    cv.rect(834, 428, 18, 80, GOLD)
    cv.rect(800, 458, 86, 16, GOLD)
    cv.rect(736, 462, 64, 58, C("7a4fa3"))
    cv.rect(760, 462, 15, 58, CREAM)
    cv.rect(736, 484, 64, 13, CREAM)

    # ---- reindeer curled up inside the sleigh ----
    # tail
    cv.ellipse(858, 540, 34, 22, CREAM, rot=-0.6)
    # body: one big curled mass
    cv.ellipse(655, 540, 248, 128, BROWN)
    cv.ellipse(772, 552, 118, 108, BROWN_LT)        # haunch
    cv.arc(772, 552, 82, math.pi * 0.15, math.pi * 1.05, 9, BROWN_DK, 0.55)
    cv.ellipse(600, 600, 190, 78, CREAM, 0.9)       # pale belly, low
    cv.ellipse(655, 540, 248, 128, BROWN, 0.0)     # (no-op keep order clear)
    # teal blanket over the back, white star dots
    cv.ellipse(700, 478, 165, 66, TEAL, rot=-0.08)
    cv.ellipse(700, 512, 165, 60, BROWN)            # carve blanket to a band
    cv.ellipse(700, 478, 165, 66, TEAL, rot=-0.08)
    cv.rect(520, 505, 370, 90, BROWN)               # blanket = top band only
    cv.ellipse(772, 552, 118, 108, BROWN_LT)
    cv.arc(772, 552, 82, math.pi * 0.15, math.pi * 1.05, 9, BROWN_DK, 0.55)
    for x, y in [(600, 462), (665, 448), (735, 458), (795, 478), (640, 486)]:
        cv.circle(x, y, 6, WHITE, 0.9)

    # antlers (behind head): two branching racks
    for ox, oy, lean in [(478, 452, 0.0), (532, 438, 0.35)]:
        base = (ox, oy)
        tip = (ox + 30 + lean * 60, oy - 128)
        cv.path([base, (ox + 12 + lean * 30, oy - 66), tip], 15, C("d9b380"))
        cv.path([(ox + 8 + lean * 18, oy - 48),
                 (ox - 34 + lean * 18, oy - 84)], 11, C("d9b380"))
        cv.path([(ox + 18 + lean * 40, oy - 88),
                 (ox + 66 + lean * 40, oy - 118)], 11, C("d9b380"))
        cv.path([(ox + 4 + lean * 10, oy - 26),
                 (ox - 26 + lean * 10, oy - 44)], 10, C("d9b380"))

    # ear flopped over
    cv.ellipse(540, 492, 52, 24, BROWN_DK, rot=0.55)
    cv.ellipse(540, 492, 34, 13, PINK, rot=0.55)

    # head resting toward the sack, muzzle over the sleigh's edge
    cv.ellipse(478, 532, 112, 84, BROWN, rot=0.32)
    cv.ellipse(402, 578, 66, 46, CREAM, rot=0.32)   # muzzle
    cv.circle(348, 566, 27, RED_LT)                 # red nose
    cv.circle(340, 556, 9, WHITE, 0.85)             # nose shine
    # closed eye: a happy downward arc + lashes
    cv.arc(468, 520, 26, math.pi * 0.15, math.pi * 0.85, 8, DARK)
    cv.line((446, 536), (438, 548), 6, DARK)
    cv.line((490, 536), (498, 548), 6, DARK)
    cv.circle(520, 566, 17, PINK, 0.75)             # rosy cheek
    # sleepy smile under the muzzle
    cv.arc(408, 588, 24, math.pi * 0.2, math.pi * 0.75, 6, BROWN_DK)

    # ---- sleigh front panel (covers the body's lower half) ----
    front = [(348, 618), (520, 596), (740, 592), (905, 600),
             (918, 648), (858, 748), (712, 780), (498, 780),
             (396, 738), (350, 662)]
    cv.poly(front, RED)
    cv.ellipse(640, 700, 215, 62, RED_LT, 0.55)     # side panel sheen
    cv.ring(640, 698, 40, 9, GOLD, 0.9)             # gold swirl medallion
    cv.ring(640, 698, 20, 7, GOLD, 0.9)
    # gold top trim + string lights along it
    trim = [(348, 618), (520, 596), (740, 592), (905, 600)]
    cv.path(trim, 13, GOLD)
    bulb_cols = [GOLD, RED_LT, TEAL, C("ffd76e"), C("7a4fa3")]
    for i in range(13):
        t = i / 12
        x = 368 + t * 516
        y = 614 - math.sin(t * math.pi) * 16 + 14
        cv.circle(x, y, 15, bulb_cols[i % len(bulb_cols)], 0.28)
        cv.circle(x, y, 8, bulb_cols[i % len(bulb_cols)])

    # ---- legs dangling limp over the side ----
    for x0, bend in [(560, -14), (700, 16)]:
        cv.path([(x0, 606), (x0 + bend, 688), (x0 + bend * 1.6, 748)],
                40, BROWN)
        cv.ellipse(x0 + bend * 1.6, 762, 27, 19, DARK, rot=0.2)   # hoof
        cv.rect(x0 + bend * 1.6 - 4, 744, 8, 30, CREAM)           # hoof split

    # ---- harness: strap round the neck, loose end trailing out ----
    cv.path([(520, 470), (556, 540), (548, 616)], 24, STRAP)
    for x, y in [(532, 512), (550, 562), (548, 606)]:
        cv.circle(x, y, 14, GOLD)
        cv.circle(x - 4, y - 4, 4, WHITE, 0.9)
    # the unbuckled end dangles down the sleigh side into the snow
    cv.path([(548, 616), (512, 700), (528, 792), (492, 846)], 17, STRAP)
    cv.ring(486, 852, 17, 8, GOLD)                  # empty buckle in snow
    cv.circle(528, 792, 13, GOLD)                   # last bell
    cv.circle(524, 788, 4, WHITE, 0.9)

    # snore bubbles drifting up from the nose
    for x, y, r in [(322, 512, 11), (306, 452, 17), (300, 378, 25)]:
        cv.circle(x, y, r, C("bcd6f5"), 0.35)
        cv.ring(x, y, r, 4, C("dcebfb"), 0.9)
        cv.circle(x - r * 0.35, y - r * 0.35, r * 0.22, WHITE, 0.9)

    # ---- Santa, arms crossed, boot tapping ----
    sx = 168
    # legs + boots (right boot raised mid-tap)
    cv.rect(sx - 62, 700, 46, 118, RED_DK)
    cv.rect(sx + 16, 700, 46, 96, RED_DK)
    cv.ellipse(sx - 44, 838, 52, 24, DARK)                       # planted boot
    cv.ellipse(sx + 66, 806, 52, 24, DARK, rot=-0.35)            # tapping boot
    for r in (30, 48):                                           # tap motion
        cv.arc(sx + 108, 846, r, math.pi * 1.05, math.pi * 1.45, 6,
               C("8fa8cc"), 0.9)
    # belly
    cv.ellipse(sx, 592, 104, 132, RED)
    cv.rect(sx - 104, 612, 208, 40, DARK)                        # belt
    cv.rect(sx - 26, 616, 52, 32, GOLD)
    cv.rect(sx - 14, 624, 28, 16, DARK)
    cv.rect(sx - 13, 492, 26, 120, WHITE)                        # coat trim
    # coat hem: a white crescent hugging the belly's curve, not a disc
    cv.ellipse(sx, 592, 104, 132, WHITE)
    cv.ellipse(sx, 578, 104, 132, RED)
    cv.rect(sx - 104, 612, 208, 40, DARK)
    cv.rect(sx - 26, 616, 52, 32, GOLD)
    cv.rect(sx - 14, 624, 28, 16, DARK)
    # arms crossed over the belly
    cv.path([(sx - 96, 540), (sx + 58, 622)], 44, RED_DK)
    cv.path([(sx + 96, 540), (sx - 58, 622)], 44, RED)
    cv.circle(sx + 62, 624, 24, WHITE)                           # cuffs
    cv.circle(sx - 62, 624, 24, WHITE)
    cv.circle(sx + 84, 632, 19, SKIN)                            # hands
    cv.circle(sx - 84, 632, 19, SKIN)
    # beard + face
    cv.ellipse(sx, 452, 86, 108, WHITE)
    cv.circle(sx, 392, 64, SKIN)
    cv.ellipse(sx - 30, 446, 34, 17, WHITE, rot=0.35)            # moustache
    cv.ellipse(sx + 30, 446, 34, 17, WHITE, rot=-0.35)
    cv.circle(sx, 430, 15, PINK)                                 # nose
    cv.circle(sx - 40, 424, 14, PINK, 0.8)                       # cheeks
    cv.circle(sx + 40, 424, 14, PINK, 0.8)
    # eyes glancing sideways at the reindeer, brows down: caught you
    cv.circle(sx - 24, 398, 10, WHITE)
    cv.circle(sx + 26, 398, 10, WHITE)
    cv.circle(sx - 18, 400, 5, DARK)
    cv.circle(sx + 32, 400, 5, DARK)
    cv.line((sx - 40, 376), (sx - 10, 388), 9, WHITE)            # angry brows
    cv.line((sx + 42, 376), (sx + 12, 388), 9, WHITE)
    # hat, flopped to one side
    cv.poly([(sx - 66, 356), (sx + 66, 356), (sx + 96, 268),
             (sx + 40, 238), (sx - 30, 282)], RED)
    cv.ellipse(sx, 356, 72, 24, WHITE)                           # brim
    cv.circle(sx + 92, 272, 26, WHITE)                           # pompom

    # falling snow, foreground
    for _ in range(90):
        x, y = next(rnd) * W, next(rnd) * H
        cv.circle(x, y, 2 + next(rnd) * 3.5, WHITE, 0.5 + next(rnd) * 0.5)

    return cv.downsample()


def write_png(path, pixels):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def output_path():
    env = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env:
        os.makedirs(env, exist_ok=True)
        return os.path.join(env, "entry.png")
    if os.path.isdir("/output"):
        return "/output/entry.png"
    return os.path.join(os.getcwd(), "entry.png")


def main():
    write_png(output_path(), draw())


if __name__ == "__main__":
    main()
