"""POWER LINES (17/12/2026, the owner: "let's make power lines"): the steel pylons of the high-voltage lines.

The game has a wooden pole with a cross-arm (PMTelPole, which no object of its uses: power.ini's EARTH_PowerPole) but no
pylon. This makes three, drawn here and nobody's: a lattice tower of the 'Danube' kind, two cross-arms, the earth wire's
peak, the insulators hanging from the arms.
    game/Art/W3D/ZHEPylon25.w3d     up to 110 kV, 25 m
    game/Art/W3D/ZHEPylon35.w3d     220 kV, 35 m
    game/Art/W3D/ZHEPylon45.w3d     400 kV and more, 45 m
    game/Art/Textures/zhepower.tga  the lattice: steel bars, the rest cut out (alpha)
    game/Art/W3D/ZHEPoleConcrete.w3d    (the owner: "on our street there are those concrete poles") the low-voltage
                                    pole of a Slovak street: concrete, a cross-arm, its lamp over the road (-Y)
    game/Art/Textures/zhepole.tga   its concrete
The line runs along a model's X, its arms reach along Y (chunkgen turns a pylon along its line, as it does the pole).
ATTACH: where the conductors hang (the insulators' lower ends), for the wires of a later step.

    python powerart.py              write them (again)
    python powerart.py --view DIR   pictures of them, no game needed

Plain Python, numpy and Pillow: the same on every platform the server runs on.
"""
import io
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

import landmarks

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 2             # what this makes: files of an older one are written again (the stamp beside the texture)
TEXTURE = 'zhepower.tga'
POLE_TEXTURE = 'zhepole.tga'
CONCRETE = ('concrete', '#a7a39b')
POLE = 'ZHEPoleConcrete'
STEEL = ('lattice', '#9a9fa2')          # 'lattice': alpha-tested, both sides drawn (landmarks.SEEN_THROUGH)
BAR = 0.04                              # of a panel: the frame's bars (u, v below this or past 1 - this are steel)

# height: (base width, top width of the body, [(arm's underside, its reach from the axis, its depth at the root)], peak)
KINDS = {
    25: (5.0, 1.4, [(15.0, 5.5, 1.6), (19.5, 4.2, 1.4)], 3.0),
    35: (7.0, 1.8, [(21.0, 8.0, 2.0), (27.0, 6.0, 1.8)], 4.0),
    45: (9.0, 2.2, [(26.0, 11.5, 2.6), (34.0, 8.5, 2.3)], 5.0),
}
ARM_WIDE = 0.8          # an arm's width along the line, of the body's top width
INSULATOR = {25: 1.6, 35: 2.4, 45: 3.4}     # m, an insulator string


def model_name(height):
    return f'ZHEPylon{height}'


def lattice_texture():
    """The panel every face of the tower is cut into: its frame and an X of bars, the rest transparent."""
    T = landmarks.TEX
    im = Image.new('RGBA', (T, T), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    steel = (154, 159, 162, 255)
    b = int(T * BAR) + 1
    for box in ((0, 0, T - 1, b), (0, T - 1 - b, T - 1, T - 1), (0, 0, b, T - 1), (T - 1 - b, 0, T - 1, T - 1)):
        d.rectangle(box, fill=steel)
    w = max(3, T // 28)
    d.line((0, 0, T - 1, T - 1), fill=steel, width=w)
    d.line((0, T - 1, T - 1, 0), fill=steel, width=w)
    # a little darker where the bars cross and along the frame: the angle steel's other leg
    px = np.asarray(im).copy()
    rng = np.random.default_rng(7)
    shade = rng.normal(0, 4, (T, T, 1))
    px[..., :3] = np.clip(px[..., :3] + shade, 0, 255).astype(np.uint8)
    return Image.fromarray(px, 'RGBA')


def _panel(m, a, b, c, d):
    """One panel of lattice: corners counter-clockwise from the lower left, its X from corner to corner."""
    m.face(STEEL, [a, b, c, d], [(0, 0), (1, 0), (1, 1), (0, 1)])


def _band(m, z0, h0, z1, h1, count=1):
    """The body between z0 (half-width h0) and z1 (h1): four sides, each `count` panels high."""
    for k in range(count):
        za, zb = z0 + (z1 - z0) * k / count, z0 + (z1 - z0) * (k + 1) / count
        ha, hb = h0 + (h1 - h0) * k / count, h0 + (h1 - h0) * (k + 1) / count
        ring_a = [(ha, -ha), (ha, ha), (-ha, ha), (-ha, -ha)]
        ring_b = [(hb, -hb), (hb, hb), (-hb, hb), (-hb, -hb)]
        for i in range(4):
            j = (i + 1) % 4
            _panel(m, (*ring_a[i], za), (*ring_a[j], za), (*ring_b[j], zb), (*ring_b[i], zb))


def _arm(m, z, reach, depth, root, side):
    """A cross-arm on one side (side +1: +Y): from the body (root: its half-width there) out to reach, its underside
    level at z, its top falling to the tip. Panels about as long as the arm is deep."""
    wide = root * ARM_WIDE
    n = max(2, round((reach - root) / depth))
    ys = [side * (root + (reach - root) * k / n) for k in range(n + 1)]
    tops = [z + depth * (1.0 - 0.6 * k / n) for k in range(n + 1)]
    ws = [wide * (1.0 - 0.5 * k / n) for k in range(n + 1)]
    for k in range(n):
        y0, y1, t0, t1, w0, w1 = ys[k], ys[k + 1], tops[k], tops[k + 1], ws[k], ws[k + 1]
        flip = side < 0
        for x0, x1 in ((w0, w1), (-w0, -w1)):                # the two sides along the line
            pts = [(x0, y0, z), (x1, y1, z), (x1, y1, t1), (x0, y0, t0)]
            _panel(m, *(pts[::-1] if (x0 > 0) == flip else pts))
        bottom = [(-w0, y0, z), (-w1, y1, z), (w1, y1, z), (w0, y0, z)]
        top = [(w0, y0, t0), (w1, y1, t1), (-w1, y1, t1), (-w0, y0, t0)]
        _panel(m, *(bottom[::-1] if not flip else bottom))
        _panel(m, *(top[::-1] if flip else top))
    # the tip closed
    y, t, w = ys[-1], tops[-1], ws[-1]
    tip = [(-w, y, z), (w, y, z), (w, y, t), (-w, y, t)]
    _panel(m, *(tip[::-1] if side < 0 else tip))


def _insulator(m, x, y, z, length):
    """A string hanging from (x, y, z): a thin bar, coloured as the frame's steel (u inside the bar)."""
    p, q = np.array((x, y, z)), np.array((x, y, z - length))
    r, n = 0.14, 4
    e, f = np.array((1.0, 0, 0)), np.array((0, 1.0, 0))
    around = [e * math.cos(k * math.tau / n) + f * math.sin(k * math.tau / n) for k in range(n)]
    for k in range(n):
        a, b = around[k] * r, around[(k + 1) % n] * r
        m.face(STEEL, [p + a, p + b, q + b, q + a], [(BAR * .25, .5), (BAR * .75, .5), (BAR * .75, .6), (BAR * .25, .6)])


def build(height):
    """The pylon `height` m high -> (landmarks.Model, [(x, y, z) where a conductor hangs])."""
    base, top, arms, peak = KINDS[height]
    m = landmarks.Model()
    body = height - peak
    knee = 0.45 * body                       # below it the legs spread out fast, above it the body is almost straight
    mid = top * 1.35
    _band(m, 0.0, base / 2, knee, mid / 2, count=max(2, round(knee / base * 1.4)))
    _band(m, knee, mid / 2, body, top / 2, count=max(3, round((body - knee) / (top * 1.6))))
    # the peak for the earth wire: a pyramid to a small top
    _band(m, body, top / 2, height, 0.18, count=2)
    hang = []
    lo = INSULATOR[height]

    def half(z):
        return mid / 2 + (top / 2 - mid / 2) * (z - knee) / (body - knee) if z > knee else base / 2
    for z, reach, depth in arms:
        for side in (1, -1):
            _arm(m, z, reach, depth, half(z), side)
            for at in ((reach - 0.4,) if reach < 7 else (reach - 0.4, half(z) + (reach - half(z)) * 0.45)):
                _insulator(m, 0.0, side * at, z, lo)
                hang.append((0.0, side * at, z - lo))
    return m, hang


def build_pole():
    """The concrete pole, 10 m: tapering, a cross-arm with four insulators on top, the street lamp's arm reaching over
    the road (-Y), its head."""
    m = landmarks.Model()
    m.taper(landmarks.box_ring(0, 0, 0.32, 0.32), -0.5, landmarks.box_ring(0, 0, 0.17, 0.17), 10.0, CONCRETE)
    m.beam((0, -0.85, 9.35), (0, 0.85, 9.35), 0.06, CONCRETE, 4)
    for y in (-0.75, -0.28, 0.28, 0.75):
        m.beam((0, y, 9.4), (0, y, 9.7), 0.05, CONCRETE, 4)
    m.beam((0, -0.1, 7.0), (0, -1.5, 7.45), 0.045, CONCRETE, 4)
    m.beam((0, -1.35, 7.42), (0, -1.95, 7.42), 0.12, CONCRETE, 6)
    return m


ATTACH = {h: build(h)[1] for h in KINDS}


def _write(path, data):
    part = path + '.part'
    with open(part, 'wb') as f:
        f.write(data)
    os.replace(part, path)


def ensure(root, log=print, force=False):
    """The three pylons and their texture are in the staged game/ and of this VERSION: written when not. Without them the
    pylons stand there unseen (their objects work the same) - so what goes wrong is said, not refused."""
    art = os.path.join(root, 'game', 'Art')
    if not os.path.isdir(os.path.join(root, 'game')):
        return False
    tex_path = os.path.join(art, 'Textures', TEXTURE)
    stamp = tex_path + '.version'
    names = [os.path.join(art, 'W3D', model_name(h) + '.w3d') for h in KINDS]
    pole = os.path.join(art, 'W3D', POLE + '.w3d')
    pole_tex = os.path.join(art, 'Textures', POLE_TEXTURE)
    try:
        with open(stamp, encoding='ascii') as f:
            if not force and f.read().strip() == str(VERSION) and all(os.path.isfile(p) for p in names + [tex_path, pole, pole_tex]):
                return True
    except OSError:
        pass
    try:
        os.makedirs(os.path.join(art, 'W3D'), exist_ok=True)
        os.makedirs(os.path.join(art, 'Textures'), exist_ok=True)
        b = io.BytesIO()
        lattice_texture().save(b, 'TGA')
        _write(tex_path, b.getvalue())
        tris = 0
        for h, path in zip(KINDS, names):
            m, _ = build(h)
            tris += sum(len(t) for _, t in m.parts.values())
            _write(path, landmarks.w3d(model_name(h), m, tex_name=lambda mat, dead: TEXTURE))
        b = io.BytesIO()
        landmarks.texture(*CONCRETE).convert('RGB').save(b, 'TGA')
        _write(pole_tex, b.getvalue())
        _write(pole, landmarks.w3d(POLE, build_pole(), tex_name=lambda mat, dead: POLE_TEXTURE))
        with open(stamp, 'w', encoding='ascii') as f:
            f.write(str(VERSION))
        log(f'power lines: the pylons written ({tris} triangles in all three)')
        return True
    except (OSError, ValueError) as ex:
        log(f'power lines: the pylons could not be written ({ex!r})')
        return False


if __name__ == '__main__':
    if len(sys.argv) >= 3 and sys.argv[1] == '--view':
        tex = lattice_texture()
        for h in KINDS:
            m, _ = build(h)
            print(h, 'm:', sum(len(t) for _, t in m.parts.values()), 'triangles')
            for k, (turn, tilt) in enumerate(((0.6, 0.25), (1.57, 0.1))):
                landmarks.view(None, os.path.join(sys.argv[2], f'pylon{h}_{k}.png'), turn, tilt, (700, 900), model=m,
                               tex_image=lambda mat: tex)
        m = build_pole()
        print('pole:', sum(len(t) for _, t in m.parts.values()), 'triangles')
        landmarks.view(None, os.path.join(sys.argv[2], 'pole.png'), 0.9, 0.15, (500, 900), model=m)
    else:
        ensure(os.path.normpath(os.path.join(HERE, '..')), force=True)
