"""World Exploration: the first person's weapons (GXUnitView) - drawn here, no image library needed.

Each rifle is drawn in side profile (muzzle at x = 0, butt at x = 1000, the bore on y = 0, y down), then put into a
first person's view: foreshortened towards the muzzle and tilted so it points up-left at the middle of the screen,
the butt off the bottom-right corner, gloved hands on it. Anti-aliased (4x4 samples a pixel), written as 32-bit TGA
with alpha. Also a muzzle flash, and weapons.txt: each weapon's muzzle in its picture's pixels (the flash goes there).

    python tools/gen_weapons.py            -> gamedata/Data/ZeroHourEarth/Weapons/*.tga, weapons.txt

GLA: AK-47 (wood and blued steel), USA: M4 carbine (black, flat-top rail), China: QBZ-95 (bullpup, olive polymer).
"""
import math
import os
import struct
import sys

W, H = 1024, 512          # the picture
SS = 4                    # samples a pixel, each way
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'gamedata', 'Data', 'ZeroHourEarth', 'Weapons')


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        # coverage counts per pixel per shape are resolved into straight RGBA, painted over one another
        self.rgba = [[0.0, 0.0, 0.0, 0.0] for _ in range(w * h)]

    def fill(self, pts, top, bottom=None, alpha=1.0):
        """A polygon (pixel coordinates, floats), its colour going from top to bottom of its own box."""
        bottom = bottom or top
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(math.floor(min(ys)))), min(self.h - 1, int(math.ceil(max(ys))))
        span_h = max(1e-3, max(ys) - min(ys))
        n = len(pts)
        cover = {}
        for py in range(y0, y1 + 1):
            for sy in range(SS):
                y = py + (sy + 0.5) / SS
                xs = []
                for i in range(n):
                    ax, ay = pts[i]
                    bx, by = pts[(i + 1) % n]
                    if (ay <= y < by) or (by <= y < ay):
                        xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
                xs.sort()
                for k in range(0, len(xs) - 1, 2):
                    # samples x = px + (sx + 0.5) / SS inside [xa, xb)
                    xa, xb = xs[k] * SS - 0.5, xs[k + 1] * SS - 0.5
                    s0, s1 = int(math.ceil(xa)), int(math.ceil(xb)) - 1
                    s0 = max(s0, 0)
                    s1 = min(s1, self.w * SS - 1)
                    for s in range(s0, s1 + 1):
                        key = py * self.w + s // SS
                        cover[key] = cover.get(key, 0) + 1
        full = SS * SS
        miny = min(ys)
        for key, c in cover.items():
            py = key // self.w
            t = min(1.0, max(0.0, (py - miny) / span_h))
            col = [top[i] + (bottom[i] - top[i]) * t for i in range(3)]
            a = alpha * min(1.0, c / full)
            d = self.rgba[key]
            out_a = a + d[3] * (1 - a)
            if out_a <= 0:
                continue
            for i in range(3):
                d[i] = (col[i] * a + d[i] * d[3] * (1 - a)) / out_a
            d[3] = out_a

    def write_tga(self, path):
        with open(path, 'wb') as f:
            # uncompressed true colour, 32 bits, origin top-left (descriptor: 8 alpha bits | top-left)
            f.write(struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, self.w, self.h, 32, 0x28))
            row = bytearray()
            for p in self.rgba:
                row += bytes((clamp8(p[2]), clamp8(p[1]), clamp8(p[0]), clamp8(p[3] * 255)))
            f.write(row)


def clamp8(v):
    return max(0, min(255, int(round(v))))


def rgb(h):
    return ((h >> 16) & 255, (h >> 8) & 255, h & 255)


def shade(c, k):
    return tuple(max(0, min(255, v * k)) for v in c)


class View:
    """Side profile -> the first person's picture."""

    def __init__(self, muzzle_at=(250.0, 190.0), tilt_deg=14.0, near=1.0, far=0.64, scale=0.8):
        self.mx, self.my = muzzle_at
        self.c, self.s = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        self.near, self.far, self.k = near, far, scale

    def __call__(self, x, y):
        t = min(1.2, max(0.0, x / 1000.0))
        depth = self.far + (self.near - self.far) * t            # nearer the butt: bigger
        xf = 1000.0 * (t ** 1.06) * 0.95                           # foreshortened towards the muzzle
        yf = y * depth
        X = (xf * self.c - yf * self.s) * self.k + self.mx
        Y = (xf * self.s + yf * self.c) * self.k + self.my
        return (X, Y)

    def poly(self, pts):
        return [self(x, y) for x, y in pts]


def part(cv, v, pts, col, k_top=1.25, k_bot=0.62, alpha=1.0, outline=True):
    """A part: a dark rim a pixel and a half round it (its edges read at a glance), then the part, lit from above."""
    sp = v.poly(pts)
    if outline and alpha >= 0.95:
        cx = sum(p[0] for p in sp) / len(sp)
        cy = sum(p[1] for p in sp) / len(sp)
        rim = []
        for x, y in sp:
            dx, dy = x - cx, y - cy
            d = math.hypot(dx, dy) or 1.0
            rim.append((x + dx / d * 1.6, y + dy / d * 1.6))
        cv.fill(rim, (12, 12, 12), (8, 8, 8), 0.85)
    cv.fill(sp, shade(col, k_top), shade(col, k_bot), alpha)


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def blob(cx, cy, rx, ry, rot=0.0, n=20):
    """An ellipse (profile units), turned by rot degrees."""
    c, s = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    out = []
    for i in range(n):
        a = 2 * math.pi * i / n
        x, y = rx * math.cos(a), ry * math.sin(a)
        out.append((cx + x * c - y * s, cy + x * s + y * c))
    return out


def limb(x0, y0, w0, x1, y1, w1):
    """A forearm: a tapered band from (x0, y0) to (x1, y1), w0 / w1 wide."""
    dx, dy = x1 - x0, y1 - y0
    d = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / d, dx / d
    return [(x0 + nx * w0 / 2, y0 + ny * w0 / 2), (x1 + nx * w1 / 2, y1 + ny * w1 / 2),
            (x1 - nx * w1 / 2, y1 - ny * w1 / 2), (x0 - nx * w0 / 2, y0 - ny * w0 / 2)]


def hands(cv, v, grip, fore, glove, sleeve):
    """The right hand round the pistol grip, the left under the fore end, the forearms running off the picture."""
    gx, gy = grip
    fx, fy = fore
    # the left forearm, down and back out of the picture; its hand under the fore end, fingers over its top
    part(cv, v, limb(fx + 10, fy + 70, 120, fx + 60, fy + 700, 260), sleeve, 1.15, 0.5)
    part(cv, v, limb(fx + 10, fy + 70, 128, fx + 18, fy + 110, 132), shade(sleeve, 0.8), 1.1, 0.7)     # the cuff
    part(cv, v, blob(fx, fy + 30, 95, 48, -4), glove, 1.3, 0.55)
    for i in range(4):
        part(cv, v, blob(fx - 55 + i * 34, fy - 16, 19, 13, -10), glove, 1.45, 0.8)
    part(cv, v, blob(fx + 70, fy + 4, 34, 18, 20), glove, 1.35, 0.7)                                 # the thumb
    # the right forearm, off to the bottom right; the hand round the grip
    part(cv, v, limb(gx + 50, gy + 95, 130, gx + 560, gy + 520, 300), sleeve, 1.15, 0.5)
    part(cv, v, limb(gx + 50, gy + 95, 136, gx + 90, gy + 130, 142), shade(sleeve, 0.8), 1.1, 0.7)
    part(cv, v, blob(gx + 25, gy + 55, 62, 82, 18), glove, 1.3, 0.55)
    for i in range(3):                                                                               # fingers round the front of the grip
        part(cv, v, blob(gx - 30 + i * 6, gy + 40 + i * 30, 26, 14, 10), glove, 1.4, 0.7)
    part(cv, v, blob(gx - 60, gy - 2, 34, 10, -6), glove, 1.45, 0.8)                                  # the trigger finger
    part(cv, v, blob(gx + 30, gy - 18, 48, 16, -12), glove, 1.4, 0.75)                               # the thumb over the side

def ak47(cv, v):
    steel, wood, wood_dark = rgb(0x2b2c2f), rgb(0x8a4b23), rgb(0x5e3016)
    part(cv, v, rect(0, -8, 280, 8), steel)                                          # barrel
    part(cv, v, [(14, -8), (22, -44), (40, -44), (48, -8)], steel)                   # front sight post
    part(cv, v, rect(0, -12, 26, 12), shade(steel, 0.8))                             # muzzle nut
    part(cv, v, rect(130, -32, 300, -12), steel)                                     # gas tube
    part(cv, v, [(290, -34), (440, -34), (440, -10), (290, -12)], wood)              # upper handguard
    part(cv, v, [(270, 8), (445, 8), (445, 48), (300, 50), (275, 38)], wood, 1.3, 0.7)  # lower handguard
    for i in range(4):                                                               # its grain
        y = 18 + i * 8
        part(cv, v, rect(300, y, 430, y + 2), wood_dark, 1, 1, 0.55)
    part(cv, v, [(440, -38), (700, -26), (705, 42), (440, 44)], steel, 1.35, 0.55)    # receiver
    part(cv, v, rect(445, -46, 490, -36), steel)                                     # rear sight block
    part(cv, v, rect(560, -2, 640, 6), shade(steel, 1.5))                            # charging handle slot
    part(cv, v, [(520, 42), (598, 42), (600, 110), (580, 175), (540, 228), (480, 262), (452, 240), (494, 186), (512, 120), (512, 42)],
         shade(steel, 0.85), 1.3, 0.5)                                               # curved magazine
    part(cv, v, [(590, 42), (690, 42), (690, 78), (600, 70)], steel, 1, 1, 0.9)        # trigger guard
    part(cv, v, [(650, 40), (705, 40), (745, 165), (700, 175)], wood, 1.2, 0.55)      # pistol grip
    part(cv, v, [(700, -24), (1000, 18), (1000, 112), (930, 100), (705, 42)], wood, 1.35, 0.6)  # stock
    part(cv, v, rect(985, 16, 1000, 112), steel)                                     # butt plate
    hands(cv, v, (690, 70), (360, 30), rgb(0x3b3326), rgb(0x55513f))


def m4(cv, v):
    black, gray, dark = rgb(0x262829), rgb(0x3b3e41), rgb(0x18191a)
    part(cv, v, rect(0, -7, 220, 7), dark)                                           # barrel
    part(cv, v, rect(0, -11, 38, 11), black)                                         # flash hider
    part(cv, v, [(185, -8), (205, -78), (230, -78), (250, -8)], black)               # front sight A-frame
    part(cv, v, [(230, -30), (470, -30), (470, 34), (240, 34)], gray, 1.3, 0.6)       # handguard
    for i in range(7):                                                               # its ribs
        x = 250 + i * 30
        part(cv, v, rect(x, -26, x + 10, 30), dark, 1, 1, 0.6)
    part(cv, v, [(230, -44), (700, -44), (700, -30), (230, -30)], black)             # the flat-top rail
    for i in range(16):
        x = 240 + i * 28
        part(cv, v, rect(x, -50, x + 12, -44), black)
    part(cv, v, [(470, -30), (700, -30), (700, 12), (470, 12)], gray, 1.35, 0.6)      # upper receiver
    part(cv, v, [(480, 12), (705, 12), (700, 48), (480, 48)], black, 1.3, 0.6)        # lower receiver
    part(cv, v, [(615, -44), (628, -82), (675, -82), (680, -44)], black)             # rear sight
    part(cv, v, [(505, 46), (568, 46), (574, 120), (585, 200), (522, 210), (510, 120)], dark, 1.4, 0.5)  # magazine
    part(cv, v, [(590, 46), (680, 46), (680, 78), (600, 72)], black, 1, 1, 0.9)        # trigger guard
    part(cv, v, [(640, 46), (690, 46), (728, 160), (686, 170)], black, 1.3, 0.55)     # pistol grip
    part(cv, v, rect(700, -22, 860, 10), dark)                                       # buffer tube
    part(cv, v, [(800, -32), (1000, -22), (1000, 96), (860, 70), (800, 28)], black, 1.4, 0.55)  # collapsible stock
    hands(cv, v, (675, 75), (370, 34), rgb(0x6b5a40), rgb(0x6f6a52))


def qbz95(cv, v):
    olive, dark, steel = rgb(0x434a39), rgb(0x2b3025), rgb(0x232425)
    part(cv, v, rect(0, -7, 150, 7), steel)                                          # barrel
    part(cv, v, rect(0, -11, 40, 11), steel)                                         # flash hider
    part(cv, v, [(130, -10), (160, -30), (430, -32), (430, 40), (170, 40), (130, 14)], olive, 1.35, 0.6)  # front body
    part(cv, v, [(220, -30), (245, -86), (640, -86), (655, -30), (620, -30), (610, -66), (265, -66), (255, -30)],
         olive, 1.4, 0.75)                                                           # carry handle (its frame)
    part(cv, v, rect(250, -96, 290, -86), dark)                                      # front sight on it
    part(cv, v, rect(590, -96, 630, -86), dark)                                      # rear sight on it
    part(cv, v, [(320, 40), (380, 40), (412, 160), (366, 170)], olive, 1.3, 0.55)     # pistol grip (forward)
    part(cv, v, [(260, 40), (380, 40), (380, 66), (270, 60)], dark, 1, 1, 0.9)        # trigger guard
    part(cv, v, [(430, -32), (1000, -24), (1000, 82), (700, 70), (430, 40)], olive, 1.35, 0.55)  # rear body to the butt
    part(cv, v, [(520, 40), (594, 40), (606, 190), (536, 200)], dark, 1.4, 0.5)       # magazine (behind the grip)
    part(cv, v, rect(985, -24, 1000, 82), steel)                                     # butt pad
    part(cv, v, rect(690, -10, 760, 0), dark, 1, 1, 0.8)                             # ejection port
    hands(cv, v, (370, 70), (190, 34), rgb(0x2f3328), rgb(0x4b5240))


def flash(path):
    cv = Canvas(256, 256)
    cx = cy = 128.0
    for k, (r, col, a) in enumerate(((118, (255, 170, 60), 0.55), (80, (255, 210, 110), 0.8), (40, (255, 250, 220), 1.0))):
        pts = []
        spikes = 9
        for i in range(spikes * 2):
            ang = math.pi * i / spikes + k * 0.35
            rr = r if i % 2 == 0 else r * 0.38
            pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
        cv.fill(pts, col, col, a)
    cv.write_tga(path)


def main():
    """Only the muzzle flash now: the weapons themselves are rendered by tools/render_viewmodels.py (Blender), which
    owns weapons.txt. The drawn rifles above stay as a fallback (python tools/gen_weapons.py --drawn)."""
    os.makedirs(OUT, exist_ok=True)
    flash(os.path.join(OUT, 'flash.tga'))
    if '--drawn' in sys.argv:
        for name, draw in (('ak47', ak47), ('m4', m4), ('qbz95', qbz95)):
            cv = Canvas(W, H)
            draw(cv, View())
            cv.write_tga(os.path.join(OUT, name + '_drawn.tga'))
    print('wrote', OUT)
    return 0

if __name__ == '__main__':
    sys.exit(main())
