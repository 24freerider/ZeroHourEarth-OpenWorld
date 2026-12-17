"""LANDMARKS (12/12/2026, the owner: "make models of the important buildings and put them into the game"): real buildings where
they really stand, as models of the game. HANDOFF/LANDMARKS.md.

Which buildings: landmarks.json holds the hand-made ones (Bratislava: the parts people mapped in OpenStreetMap and what the map
does not say, RECIPES); realbuildings.py finds the others of any place on Earth by itself. From both this makes, on the player's
own computer, for the place that is being opened:
    game/Art/W3D/ZL<code>.w3d         the model; E the same burnt out, R the heap its collapse leaves
    game/Art/Textures/zl*.tga         its walls, windows and roofs: drawn here, nobody's pictures
    the game objects EARTH_LM_<code>  objects_ini(), in the map.ini of the place (worldmap.put_buildings)
    their names                       strings(), map.str: what the cursor says over them
<code> is a number made of the building itself and of VERSION: what is there is never written again, what changed gets a new name.
chunkgen.py puts them down. Map data (c) OpenStreetMap contributors, ODbL.

    python landmarks.py --fetch             the hand-made ones' parts from OpenStreetMap again -> landmarks.json
    python landmarks.py --view DIR          pictures of the hand-made ones from three sides (no game needed)
    python landmarks.py --view DIR LAT LON [N]   the same of the N (20) best known buildings round a place

Plain Python, numpy and Pillow: the same on every platform the server runs on.
"""
import argparse
import json
import math
import os
import re
import struct
import sys
import time
import unicodedata
import zlib

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, 'landmarks.json')
VERSION = 3             # what this makes of the data: files of an older one are written again
UPM = 4.0               # game units a metre (worldgrid: a 2.5 m cell is 10 units)
FLOOR = 3.6             # m, a storey whose height nobody mapped
SKIRT = 4.0             # m the walls go on under the ground: it is not level to the centimetre
DEEP = 8.0              # ... and of a found one: it stands on the slope as it is (chunkgen._landmark_pads), its walls go on down the hill
TEX = 256

# which parts of which place (ids of OpenStreetMap ways), and what the map does not say: RECIPES[key]['set'][way] overrides tags
RECIPES = {
    'CASTLE': dict(
        name='Bratislavský hrad', health=8000,
        parts=[244267968, 244267969, 244267970, 244267971, 244267972, 244267973, 244267974, 244267976, 244267977, 244267978,
               244267979, 244267980, 244267981, 369605106], outline=[], wall='palace', roof='tiles'),
    'SLAVIN': dict(
        name='Slavín', health=5000,
        parts=[633927021, 633927024, 633927026, 633927029, 633927032, 633927033, 633927034, 633927035, 633927036, 633927037,
               633927038, 633927039, 633927040, 633927041, 633927042, 633927043, 633927044, 633927045, 633927046, 633927047],
        outline=[43375091], wall='stone', roof='slab', colour='#d9d3c4', extra='slavin', tall=40.8),
    'RADIO': dict(
        name='Slovenský rozhlas', health=8000,
        parts=[277448084, 372316287, 372316288, 372316289, 372316290, 372316291, 372316292, 1155078920, 1155078923, 1155078924,
               1155078937, 1155078938, 1155078939, 1155078940, 1155078941, 1155078942, 1155335794, 1453465344, 1453465348],
        outline=[5215475], wall='office', roof='gravel', extra='radio',
        set={1453465348: {'building:colour': '#b8c4c8'}}),
    'BLUE': dict(
        name='Modrý kostolík', health=3000, parts=[1321456477, 1389907165, 1389907166], outline=[39962221],
        wall='church', roof='tiles', colour='#a9c9e6', roof_colour='#3f5f9e',
        set={1389907165: {'height': '15', 'roof:height': '6'}, 1389907166: {'height': '10.5', 'roof:height': '3.5',
                                                                           'roof:shape': 'hipped'},
             1321456477: {'roof:height': '9'}}),
    # the pylon of the bridge (Most SNP) is nobody's building in the map: ufo() makes it, on the axis of the deck the game draws
    'UFO': dict(name='Most SNP - UFO', health=6000, parts=[], outline=[378574918], extra='ufo',
                axis=((48.13705, 17.104665), (48.141446, 17.104449)),
                feet=-12.0, deck_up=1.2),           # m along the axis (the deck starts at 0, at the water), and the deck over the feet
}


# ------------------------------------------------------------------------------------------------- geometry
def area2(p):
    return sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))


def ccw(ring):
    r = [tuple(p) for p in ring]
    if len(r) > 1 and math.dist(r[0], r[-1]) < 1e-3:
        r = r[:-1]
    out = []
    for p in r:
        if not out or math.dist(out[-1], p) > 0.02:
            out.append(p)
    return out if area2(out) > 0 else out[::-1]


def triangles(ring):
    """A simple polygon (counter-clockwise) cut into triangles by its ears."""
    idx, out = list(range(len(ring))), []

    def cross(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    # (only a corner that points inwards can lie in an ear; one that does not never will)
    inward = {k for k in idx if cross(ring[k - 1], ring[k], ring[(k + 1) % len(ring)]) <= 1e-9}
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        best = None
        for k in range(len(idx)):
            a, b, c = (ring[idx[(k + d) % len(idx)]] for d in (-1, 0, 1))
            x = cross(a, b, c)
            if x <= 1e-9:
                if abs(x) <= 1e-9:
                    best = (k, False)                       # a straight corner goes without a triangle
                    break
                continue
            if any(cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0
                   for j, p in ((j, ring[j]) for j in idx if j in inward) if p not in (a, b, c)):
                continue
            best = (k, True)
            break
        if best is None:
            best = (0, True)
        k, real = best
        if real:
            out.append([ring[idx[(k + d) % len(idx)]] for d in (-1, 0, 1)])
        idx.pop(k)
    if len(idx) == 3:
        out.append([ring[i] for i in idx])
    return [t for t in out if abs(area2(t)) > 1e-4]


def opened(ring, holes):
    """A ring with its holes joined to it by cuts: one ring that goes round them all (for triangles)."""
    def crosses(a, b, c, d):
        def side(p, q, r):
            return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0
    ring, holes = list(ring), [ccw(h)[::-1] for h in holes]
    for h in sorted(holes, key=lambda h: -max(p[0] for p in h)):
        edges = [(r[k - 1], r[k]) for r in [ring] + holes for k in range(len(r))]
        for _, i, j in sorted((math.dist(p, q), i, j) for i, p in enumerate(ring) for j, q in enumerate(h)):
            if not any(crosses(ring[i], h[j], a, b) for a, b in edges):
                ring = ring[:i + 1] + h[j:] + h[:j + 1] + ring[i:]
                break
    return ring


def thin(ring, by):
    """Without the corners that are none (nearer than `by` m to the line between their neighbours)."""
    r = [p for k, p in enumerate(ring) if math.dist(p, ring[k - 1]) > 0.05]
    k = 0
    while len(r) > 3 and k < len(r):
        a, b, c = r[k - 1], r[k], r[(k + 1) % len(r)]
        d = math.dist(a, c)
        if (abs((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / d if d > 1e-6 else 0.0) < by:
            r.pop(k)
        else:
            k += 1
    return r


def point_in(p, ring):
    hit = False
    for a, b in zip(ring, ring[1:] + ring[:1]):
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]:
            hit = not hit
    return hit


def middle(ring):
    """The centre of a ring's area."""
    a = area2(ring)
    if abs(a) < 1e-6:
        return ring[0]
    k = [(p, q, p[0] * q[1] - q[0] * p[1]) for p, q in zip(ring, ring[1:] + ring[:1])]
    return sum((p[0] + q[0]) * w for p, q, w in k) / (3 * a), sum((p[1] + q[1]) * w for p, q, w in k) / (3 * a)


def split(poly, line):
    """A convex polygon cut by a x + b y = c -> its one or two parts."""
    a, b, c = line
    d = [a * p[0] + b * p[1] - c for p in poly]
    if all(v >= -1e-6 for v in d) or all(v <= 1e-6 for v in d):
        return [poly]
    sides = ([], [])
    for k, p in enumerate(poly):
        q, dq, dp = poly[(k + 1) % len(poly)], d[(k + 1) % len(poly)], d[k]
        if dp >= 0:
            sides[0].append(p)
        if dp <= 0:
            sides[1].append(p)
        if dp * dq < 0:
            t = dp / (dp - dq)
            m = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            sides[0].append(m)
            sides[1].append(m)
    return [s for s in sides if len(s) >= 3 and abs(area2(s)) > 1e-4]


def grown(ring, by):
    """The ring moved out by so many metres (mitred corners, at most twice as far)."""
    out, n = [], len(ring)
    for k in range(n):
        a, b, c = ring[k - 1], ring[k], ring[(k + 1) % n]
        n1, n2 = (np.array([q[1] - p[1], p[0] - q[0]]) / max(math.dist(p, q), 1e-9) for p, q in ((a, b), (b, c)))
        m = n1 + n2
        k2 = by * 2.0 / max(float(m @ m), 1.0)
        out.append((b[0] + m[0] * k2, b[1] + m[1] * k2))
    return out


def min_rect(points):
    sys.path.insert(0, os.path.join(HERE, '..', 'generator'))
    import geo
    return geo.min_rect([tuple(p) for p in points])


def box_ring(cx, cy, lx, ly, th=0.0):
    c, s = math.cos(th), math.sin(th)
    return [(cx + u * c - v * s, cy + u * s + v * c)
            for u, v in ((-lx / 2, -ly / 2), (lx / 2, -ly / 2), (lx / 2, ly / 2), (-lx / 2, ly / 2))]


def circle(cx, cy, r, n=16):
    return [(cx + r * math.cos(k * math.tau / n), cy + r * math.sin(k * math.tau / n)) for k in range(n)]


def roof_shape(shape, ring, rh, across=False):
    """-> (height over the eaves at a point, the lines its planes meet along)."""
    cx, cy, L, W, th = min_rect(ring) or (0, 0, 1, 1, 0)
    if across:
        L, W, th = W, L, th + math.pi / 2
    c, s, hl, hw = math.cos(th), math.sin(th), L / 2, W / 2

    def uv(x, y):
        return (x - cx) * c + (y - cy) * s, -(x - cx) * s + (y - cy) * c

    def line(a, b, k):                                      # a u + b v = k in x and y
        A, B = a * c - b * s, a * s + b * c
        return A, B, k + A * cx + B * cy
    if shape == 'gabled':
        return (lambda x, y: rh * max(0.0, 1 - abs(uv(x, y)[1]) / hw)), [line(0, 1, 0)]
    if shape == 'hipped':
        def z(x, y):
            u, v = uv(x, y)
            return rh * max(0.0, min(1 - abs(v) / hw, (hl - abs(u)) / hw))
        k = max(hl - hw, 0.0)
        return z, [line(0, 1, 0), line(1, -1, k), line(1, 1, k), line(-1, -1, k), line(-1, 1, k)]
    if shape == 'pyramidal':
        def z(x, y):
            u, v = uv(x, y)
            return rh * max(0.0, 1 - max(abs(u) / hl, abs(v) / hw))
        return z, [line(1 / hl, 1 / hw, 0), line(1 / hl, -1 / hw, 0)]
    if shape == 'crosspitched':
        def z(x, y):
            u, v = uv(x, y)
            return rh * max(0.0, 1 - min(abs(u) / hl, abs(v) / hw))
        return z, [line(0, 1, 0), line(1, 0, 0), line(1 / hl, 1 / hw, 0), line(1 / hl, -1 / hw, 0)]
    if shape == 'skillion':
        return (lambda x, y: rh * min(1.0, max(0.0, (uv(x, y)[1] + hw) / W))), []
    if shape == 'round':
        return (lambda x, y: rh * math.sqrt(max(0.0, 1 - (uv(x, y)[1] / hw) ** 2))), \
            [line(0, 1, hw * math.sin(k * math.pi / 8)) for k in range(-3, 4)]
    return (lambda x, y: 0.0), []


class Model:
    """Faces by material: each corner x, y, z (m), its normal, u, v."""

    def __init__(self):
        self.parts = {}

    def face(self, mat, pts, uv):
        """A flat convex face, counter-clockwise seen from outside."""
        P = [np.array(p, float) for p in pts]
        n = np.zeros(3)
        for a, b in zip(P, P[1:] + P[:1]):                  # (Newell: right for any flat polygon)
            n += np.cross(a, b)
        ln = float(np.linalg.norm(n))
        if ln < 1e-7:
            return
        n /= ln
        v, t = self.parts.setdefault(mat, ([], []))
        k = len(v)
        v.extend((*map(float, p), *map(float, n), float(u), float(w)) for p, (u, w) in zip(P, uv))
        t.extend((k, k + i, k + i + 1) for i in range(1, len(P) - 1))

    def wall(self, ring, z0, z1, mat, floors=None, top=None, cuts=(), skirt=0.0):
        """The walls round a ring from z0 to z1, whole windows along every side and whole storeys up; top(x, y): the gable
        over z1, in the material's plain wall."""
        bay, storey = MATERIALS[mat[0]][0]
        plain = ('plaster' if mat[0] in WINDOWED else mat[0], mat[1])
        n = len(ring)
        for k in range(n):
            a, b = ring[k], ring[(k + 1) % n]
            ln = math.dist(a, b)
            if ln < 0.05:
                continue
            bays = max(1, round(ln / bay)) if ln > 0.55 * bay else 0
            use = mat if bays or mat[0] not in WINDOWED else plain
            u1 = bays if mat[0] in WINDOWED and bays else ln / bay
            v1 = (floors or max(1, round((z1 - z0) / storey))) if mat[0] in WINDOWED else (z1 - z0) / storey
            self.face(use, [(*a, z0), (*b, z0), (*b, z1), (*a, z1)], [(0, 0), (u1, 0), (u1, v1), (0, v1)])
            if skirt > 0:
                self.face(plain, [(*a, z0 - skirt), (*b, z0 - skirt), (*b, z0), (*a, z0)],
                          [(0, 0), (ln / 4, 0), (ln / 4, skirt / 4), (0, skirt / 4)])
            if top is not None:
                ts = {0.0, 1.0}
                for A, B, C in cuts:
                    da, db = A * a[0] + B * a[1] - C, A * b[0] + B * b[1] - C
                    if da * db < 0:
                        ts.add(da / (da - db))
                ts = sorted(ts)
                at = [(a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])) for t in ts]
                for (t0, p), (t1, q) in zip(zip(ts, at), zip(ts[1:], at[1:])):
                    hp, hq = top(*p), top(*q)
                    if max(hp, hq) < 0.05:
                        continue
                    pts = [(*p, z1), (*q, z1)] + ([(*q, z1 + hq)] if hq > 0.01 else []) + ([(*p, z1 + hp)] if hp > 0.01 else [])
                    uvs = [(t0 * ln / 4, 0), (t1 * ln / 4, 0)] + ([(t1 * ln / 4, hq / 4)] if hq > 0.01 else []) + \
                        ([(t0 * ln / 4, hp / 4)] if hp > 0.01 else [])
                    self.face(plain, pts, uvs)

    def flat(self, ring, z, mat, down=False):
        size = MATERIALS[mat[0]][0]
        for t in triangles(ring):
            t = t[::-1] if down else t
            self.face(mat, [(*p, z) for p in t], [(p[0] / size[0], p[1] / size[1]) for p in t])

    def roof(self, ring, z, mat, height, cuts):
        size = MATERIALS[mat[0]][0]
        for t in triangles(ring):
            polys = [t]
            for c in cuts:
                polys = [p for q in polys for p in split(q, c)]
            for q in polys:
                P = [(x, y, z + height(x, y)) for x, y in q]
                # the texture lies along the plane: v up the slope, u along the eaves
                n = np.cross(np.subtract(P[1], P[0]), np.subtract(P[2], P[0]))
                g = np.array([-n[0], -n[1]]) if n[2] > 0 else np.array([n[0], n[1]])
                ln = float(np.linalg.norm(g))
                up = -g / ln if ln > 1e-6 * abs(n[2]) + 1e-9 else np.array([0.0, 1.0])
                steep = math.hypot(1.0, ln / max(abs(n[2]), 1e-6))
                self.face(mat, P, [((x * up[1] - y * up[0]) / size[0], (x * up[0] + y * up[1]) * steep / size[1]) for x, y in q])

    def prism(self, ring, z0, z1, wall, roof=None, shape='flat', rh=0.0, across=False, floors=None, ground=None, trim=None):
        """A part of a building: its walls, its roof (rh of z1 - z0 is the roof's), its underside when it hangs."""
        ring = ccw(ring)
        eaves = z1 - rh
        height, cuts = roof_shape(shape, ring, rh, across) if rh > 0 else ((lambda x, y: 0.0), [])
        ground = z0 <= 0.01 if ground is None else ground
        self.wall(ring, z0, eaves, wall, floors, height if rh > 0 else None, cuts, SKIRT if ground else 0.0)
        if roof:
            self.roof(ring, eaves, roof, height, cuts)
        if not ground:
            self.flat(ring, z0, ('soffit', ''), down=True)
        if trim:                                            # a cornice under the eaves
            g = grown(ring, 0.35)
            self.wall(g, eaves - 0.7, eaves + 0.05, trim)
            self.flat(g, eaves - 0.7, trim, down=True)
            self.flat(g, eaves + 0.05, trim)

    def taper(self, r0, z0, r1, z1, mat, caps=True):
        """Between two rings of as many corners: a pylon's leg, an obelisk, a cable."""
        size, n, run = MATERIALS[mat[0]][0], len(r0), 0.0
        for k in range(n):
            a, b, c, d = r0[k], r0[(k + 1) % n], r1[(k + 1) % n], r1[k]
            ln = math.dist(a, b)
            h = math.dist((*a, z0), (*d, z1))
            self.face(mat, [(*a, z0), (*b, z0), (*c, z1), (*d, z1)],
                      [(run / size[0], 0), ((run + ln) / size[0], 0), ((run + ln) / size[0], h / size[1]), (run / size[0], h / size[1])])
            run += ln
        if caps:
            self.flat(r1, z1, mat)

    def swell(self, ring, z, h, profile, mat):
        """A roof that draws in over any ring: profile (how wide, how high) of 1 from the eaves to the top - a spire, a dome,
        an onion."""
        size, c, n = MATERIALS[mat[0]][0], middle(ring), len(ring)
        run = [0.0]
        for k in range(n):
            run.append(run[-1] + math.dist(ring[k], ring[(k + 1) % n]))
        up = 0.0
        for (k0, h0), (k1, h1) in zip(profile, profile[1:]):
            def at(p, k, t):
                return c[0] + (p[0] - c[0]) * k, c[1] + (p[1] - c[1]) * k, z + h * t
            rise = math.hypot((k1 - k0) * run[-1] / math.tau, (h1 - h0) * h)
            for k in range(n):
                a, b = ring[k], ring[(k + 1) % n]
                u0, u1, v0, v1 = run[k] / size[0], run[k + 1] / size[0], up / size[1], (up + rise) / size[1]
                pts = [at(a, k0, h0), at(b, k0, h0), at(b, k1, h1), at(a, k1, h1)]
                uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
                if k1 < 1e-3:
                    pts, uvs = pts[:3], uvs[:2] + [((u0 + u1) / 2, v1)]
                self.face(mat, pts, uvs)
            up += rise

    def skirt(self, ring, holes, z, rise, steep, mat, top):
        """The roof of an outline no simple roof fits: slopes up from every wall, flat in the middle. -> its height (0: there is
        no room for one, nothing was made)."""
        around = sum(math.dist(a, b) for r in [ring] + holes for a, b in zip(r, r[1:] + r[:1]))
        ground = abs(area2(ring)) / 2 - sum(abs(area2(h)) / 2 for h in holes)
        d = min(rise / steep, .75 * ground / max(around, 1.0) * 2)
        for _ in range(4):
            if d < .5:
                return 0.0
            inner = [grown(r, -d) for r in [ring] + [ccw(h)[::-1] for h in holes]]
            if all((b[0] - a[0]) * (q[0] - p[0]) + (b[1] - a[1]) * (q[1] - p[1]) > 0
                   for r, i in zip([ring] + [ccw(h)[::-1] for h in holes], inner)
                   for a, b, p, q in zip(r, r[1:] + r[:1], i, i[1:] + i[:1])) and .1 * area2(ring) < area2(inner[0]) < area2(ring) and \
                    all(point_in(q, inner[0]) for i in inner[1:] for q in i):
                break
            d *= .55
        else:
            return 0.0
        h, size = d * steep, MATERIALS[mat[0]][0]
        for r, i in zip([ring] + [ccw(h_)[::-1] for h_ in holes], inner):
            for a, b, p, q in zip(r, r[1:] + r[:1], i, i[1:] + i[:1]):
                ln = math.dist(a, b)
                self.face(mat, [(*a, z), (*b, z), (*q, z + h), (*p, z + h)],
                          [(0, 0), (ln / size[0], 0), ((ln - d) / size[0], math.hypot(d, h) / size[1]), (d / size[0], math.hypot(d, h) / size[1])])
        self.flat(opened(inner[0], [ccw(i)[::-1] for i in inner[1:]]) if holes else inner[0], z + h, top)
        return h

    def beam(self, p, q, r, mat, n=5):
        """A round bar from p to q."""
        p, q = np.array(p, float), np.array(q, float)
        d = (q - p) / np.linalg.norm(q - p)
        e = np.cross(d, (0, 0, 1) if abs(d[2]) < 0.95 else (1, 0, 0))
        e /= np.linalg.norm(e)
        f = np.cross(d, e)
        ln = float(np.linalg.norm(q - p))
        around = [e * math.cos(k * math.tau / n) + f * math.sin(k * math.tau / n) for k in range(n)]
        for k in range(n):
            a, b = around[k] * r, around[(k + 1) % n] * r
            self.face(mat, [p + a, p + b, q + b, q + a], [(k / n, 0), ((k + 1) / n, 0), ((k + 1) / n, ln / 4), (k / n, ln / 4)])

    def lathe(self, cx, cy, profile, n=24):
        """Turned round an upright axis: profile (radius, z, material of the ring up to the next), from below to above."""
        for (r0, z0, mat), (r1, z1, _) in zip(profile, profile[1:]):
            if mat is None:
                continue
            size = MATERIALS[mat[0]][0]
            around = max(1, round(math.tau * max(r0, r1) / size[0]))
            rise = max(1, round(math.hypot(r1 - r0, z1 - z0) / size[1])) if mat[0] in WINDOWED else math.hypot(r1 - r0, z1 - z0) / size[1]
            for k in range(n):
                a0, a1 = k * math.tau / n, (k + 1) * math.tau / n
                pts = [(cx + r0 * math.cos(a0), cy + r0 * math.sin(a0), z0), (cx + r0 * math.cos(a1), cy + r0 * math.sin(a1), z0),
                       (cx + r1 * math.cos(a1), cy + r1 * math.sin(a1), z1), (cx + r1 * math.cos(a0), cy + r1 * math.sin(a0), z1)]
                uvs = [(around * k / n, 0), (around * (k + 1) / n, 0), (around * (k + 1) / n, rise), (around * k / n, rise)]
                if r0 < 1e-3:
                    pts, uvs = pts[1:], uvs[1:]
                elif r1 < 1e-3:
                    pts, uvs = pts[:3], uvs[:3]
                self.face(mat, pts, uvs)


# ------------------------------------------------------------------------------------------------- textures
# material: (metres one picture covers across and up)
MATERIALS = {'palace': ((4.6, 4.5),), 'church': ((4.0, 8.5),), 'office': ((3.6, 3.6),), 'cladding': ((4.2, 4.2),), 'ring': ((3.5, 2.6),),
             'plaster': ((4.0, 4.0),), 'stone': ((4.0, 4.0),), 'slab': ((4.0, 4.0),), 'concrete': ((6.0, 6.0),), 'metal': ((4.0, 4.0),),
             'tiles': ((4.0, 4.0),), 'gravel': ((6.0, 6.0),), 'soffit': ((4.0, 4.0),), 'bronze': ((4.0, 4.0),), 'rubble': ((8.0, 8.0),),
             'gothic': ((4.2, 9.0),), 'glass': ((4.5, 3.5),), 'flats': ((3.8, 3.0),), 'fort': ((7.0, 6.0),), 'brick': ((3.0, 3.0),),
             'arches': ((6.0, 8.0),), 'lattice': ((14.0, 14.0),), 'piers': ((3.4, 3.7),)}
WINDOWED = {'palace', 'church', 'office', 'cladding', 'ring', 'gothic', 'glass', 'flats', 'fort', 'arches', 'piers'}
SEEN_THROUGH = {'lattice'}                              # alpha-tested, both its sides drawn
COLOURS = {'silver': '#c4c6c8', 'sienna': '#93573d', 'lightskyblue': '#a9c9e6', 'royalblue': '#3f5f9e', 'white': '#ffffff',
           'grey': '#8c8c8c', 'gray': '#8c8c8c', 'brown': '#7a4a35', 'red': '#a34a3c', 'yellow': '#d9bf73', 'black': '#333333'}


def rgb(colour, fallback='#b5ada0'):
    c = COLOURS.get((colour or '').lower(), colour or fallback)
    try:
        v = [int(c[i:i + 2], 16) for i in (1, 3, 5)] if len(c) == 7 else [int(c[i] * 2, 16) for i in (1, 2, 3)]
    except (ValueError, IndexError):
        return rgb(fallback)
    return [min(x, 234 - k * 6) for k, x in enumerate(v)]       # (pure white glares in the game's sun)


def texture(kind, colour):
    """The picture of a material, TEX x TEX; its edges meet (it repeats)."""
    rng = np.random.default_rng(zlib.crc32(f'{kind}{colour}'.encode()))
    base = np.array(rgb(colour), float)

    def noise(cell, amount):
        k = TEX // cell
        a = rng.normal(0, 1, (k, k))
        im = Image.fromarray(np.tile(a, (3, 3)).astype(np.float32)).resize((TEX * 3, TEX * 3), Image.BICUBIC)
        return np.asarray(im)[TEX:2 * TEX, TEX:2 * TEX][..., None] * amount
    img = np.ones((TEX, TEX, 3)) * base + noise(64, 3.5) + noise(8, 3.0) + noise(2, 2.5)
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)

    def tone(k):
        return tuple(int(min(255, max(0, v * k))) for v in base)
    T = TEX

    def window(x0, y0, x1, y1, across=2, up=3, frame=(226, 222, 210), bar=3):
        """Glass with the sky in it, its frame and bars."""
        g = np.linspace(0, 1, max(1, y1 - y0))[:, None]
        sky = np.repeat((np.array([[92, 112, 130]]) * (1 - g) + np.array([[34, 42, 52]]) * g)[:, None, :], max(1, x1 - x0), 1)
        im.paste(Image.fromarray(sky.astype(np.uint8)), (x0, y0))
        d.polygon([(x0, y1), (x0 + (x1 - x0) * 0.55, y0), (x0 + (x1 - x0) * 0.8, y0), (x0 + (x1 - x0) * 0.25, y1)], fill=(74, 92, 108))
        for k in range(across + 1):
            x = x0 + (x1 - x0) * k / across
            d.rectangle((x - bar / 2, y0, x + bar / 2, y1), fill=frame)
        for k in range(up + 1):
            y = y0 + (y1 - y0) * k / up
            d.rectangle((x0, y - bar / 2, x1, y + bar / 2), fill=frame)
    if kind == 'palace':
        x0, x1, y0, y1 = int(T * .34), int(T * .66), int(T * .24), int(T * .80)
        d.rectangle((x0 - 14, y0 - 12, x1 + 14, y1 + 10), fill=tone(0.90), outline=tone(0.74))          # the stone surround
        window(x0, y0, x1, y1)
        d.rectangle((x0 - 22, y0 - 24, x1 + 22, y0 - 13), fill=tone(1.02), outline=tone(0.66))          # lintel and sill
        d.rectangle((x0 - 18, y1 + 8, x1 + 18, y1 + 16), fill=tone(1.0), outline=tone(0.62))
        d.rectangle((0, T - 9, T, T - 1), fill=tone(0.93))                                              # a string course
        d.line((0, T - 10, T, T - 10), fill=tone(0.78), width=2)
    elif kind == 'church':
        x0, x1, y0, y1 = int(T * .37), int(T * .63), int(T * .20), int(T * .74)
        r = (x1 - x0) // 2
        white = (238, 240, 240)
        d.rectangle((x0 - 12, y0 + r, x1 + 12, y1 + 12), fill=white)
        d.ellipse((x0 - 12, y0 - 12, x1 + 12, y0 + 2 * r + 12), fill=white)
        window(x0, y0 + r, x1, y1, 2, 4, white)
        d.pieslice((x0, y0, x1, y0 + 2 * r), 180, 360, fill=(70, 88, 112), outline=white, width=3)
        d.rectangle((0, T - 14, T, T), fill=tone(0.82))                                                 # the plinth
        d.rectangle((0, int(T * .06), T, int(T * .10)), fill=white)                                     # a mosaic frieze
        for k in range(8):
            d.ellipse((k * 32 + 10, int(T * .065), k * 32 + 20, int(T * .065) + 8), fill=(70, 110, 180))
    elif kind == 'office':
        d.rectangle((0, 0, T, int(T * .30)), fill=tone(1.0))
        window(0, int(T * .34), T, int(T * .86), 3, 1, tone(0.62), 8)
        d.rectangle((0, int(T * .30), T, int(T * .34)), fill=tone(0.66))
        d.rectangle((0, int(T * .86), T, int(T * .90)), fill=tone(1.18))
        for k in range(4):                                                                              # the steel's seams
            d.line((k * T / 3, 0, k * T / 3, T), fill=tone(0.70), width=3)
    elif kind == 'cladding':
        for k in range(8):
            d.line((0, k * 32, T, k * 32), fill=tone(0.84), width=1)
            d.line((k * 32, 0, k * 32, T), fill=tone(0.88), width=1)
        window(int(T * .14), int(T * .30), int(T * .86), int(T * .74), 3, 1, (70, 62, 56), 5)
    elif kind == 'gothic':                                  # a tall pointed window between two buttresses
        x0, x1, y0, y1 = int(T * .36), int(T * .64), int(T * .16), int(T * .80)
        for x in (0, T - 18):
            d.rectangle((x, 0, x + 18, T), fill=tone(1.07))
            d.line((x if x else 18, 0, x if x else 18, T), fill=tone(0.66), width=2)
        m, top = (x0 + x1) / 2, y0 + (x1 - x0) * 1.0
        for by, fill in ((11, tone(0.80)), (6, tone(1.10)), (0, (46, 54, 66))):
            d.polygon([(x0 - by, y1 + by), (x0 - by, top), (x0 + (m - x0) * .30 - by * .7, y0 + (top - y0) * .42), (m, y0 - by * 1.6),
                       (x1 - (x1 - m) * .30 + by * .7, y0 + (top - y0) * .42), (x1 + by, top), (x1 + by, y1 + by)], fill=fill)
        for k in range(5):                                                                              # its lead and panes
            d.rectangle((x0 + 6 + k * 13, int(top) + 4, x0 + 13 + k * 13, y1 - 4), fill=((70, 84, 110), (92, 78, 88), (62, 92, 96))[k % 3])
        d.line((m, y0, m, y1), fill=tone(1.0), width=4)
        d.line((x0, top, x1, top), fill=tone(1.0), width=3)
        d.line((x0, (top + y1) / 2, x1, (top + y1) / 2), fill=tone(0.95), width=3)
        d.rectangle((0, T - 12, T, T), fill=tone(0.84))
        d.rectangle((0, 0, T, 9), fill=tone(1.06))
        d.line((0, 10, T, 10), fill=tone(0.70), width=2)
    elif kind == 'glass':                                   # a curtain wall: panes with the sky in them, thin bars
        g = np.linspace(1.16, 0.74, T)[:, None, None] * base
        pane = np.asarray(im, float) * .25 + np.broadcast_to(g, (T, T, 3)) * .75
        im = Image.fromarray(np.clip(pane, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for k in range(3):
            x = k * T / 3
            d.polygon([(x + 8, T * .80), (x + 34, 6), (x + 56, 6), (x + 22, T * .80)], fill=tone(1.22 - .06 * k))
        d.rectangle((0, int(T * .80), T, T), fill=tone(0.62))                                           # the floor behind it
        for k in range(4):
            x = min(T - 4, k * T / 3)
            d.rectangle((x - 2, 0, x + 3, T), fill=tone(0.50))
        d.rectangle((0, int(T * .79), T, int(T * .82)), fill=tone(1.25))
    elif kind == 'piers':                                   # a stone tower of the 1930s: piers all the way up, windows between
        d.rectangle((0, 0, T, T), fill=tone(0.80))
        for x0, x1 in ((int(T * .12), int(T * .44)), (int(T * .56), int(T * .88))):
            d.rectangle((x0 - 4, int(T * .16), x1 + 4, int(T * .80)), fill=tone(0.62))
            window(x0, int(T * .18), x1, int(T * .78), 1, 2, tone(0.92), 5)
        for x, w in ((0, int(T * .08)), (int(T * .47), int(T * .06)), (int(T * .92), int(T * .08))):
            d.rectangle((x, 0, x + w, T), fill=tone(1.10))
            d.line((x + w, 0, x + w, T), fill=tone(0.66), width=2)
    elif kind == 'flats':                                   # a storey of flats: a window, a balcony door
        window(int(T * .10), int(T * .24), int(T * .48), int(T * .70), 2, 1, (232, 230, 224), 5)
        window(int(T * .62), int(T * .24), int(T * .88), int(T * .92), 1, 1, (232, 230, 224), 5)
        d.rectangle((int(T * .08), int(T * .70), int(T * .50), int(T * .735)), fill=tone(0.74))
        d.rectangle((int(T * .54), int(T * .62), int(T * .98), int(T * .95)), fill=tone(0.88), outline=tone(0.62))
        d.rectangle((int(T * .54), int(T * .60), int(T * .98), int(T * .63)), fill=tone(0.58))
        d.line((0, T - 3, T, T - 3), fill=tone(0.76), width=3)
    elif kind == 'fort':                                    # rough stone, a slit in it
        for r in range(8):
            y = r * 32
            for k in range(5):
                x = k * 64 - (r % 2) * 32
                w = 0.90 + 0.18 * float(rng.random()) if 0 < k < 4 else 0.98
                d.rectangle((x, y, x + 62, y + 30), fill=tone(w), outline=tone(0.76))
        d.rectangle((int(T * .44), int(T * .30), int(T * .56), int(T * .62)), fill=tone(0.72))
        d.rectangle((int(T * .465), int(T * .33), int(T * .535), int(T * .60)), fill=(38, 36, 34))
    elif kind == 'arches':                                  # an arcade: deep round arches (the Colosseum, an aqueduct)
        x0, x1, y0, y1 = int(T * .22), int(T * .78), int(T * .20), int(T * .86)
        for by, fill in ((9, tone(0.84)), (0, (44, 38, 34))):
            d.rectangle((x0 - by, y0 + (x1 - x0) // 2, x1 + by, y1), fill=fill)
            d.ellipse((x0 - by, y0 - by, x1 + by, y0 + (x1 - x0) + by), fill=fill)
        d.rectangle((x0, int(T * .80), x1, y1), fill=tone(0.62))
        d.rectangle((0, 0, T, int(T * .07)), fill=tone(1.08))
        d.line((0, int(T * .075), T, int(T * .075)), fill=tone(0.68), width=3)
        for x in (0, T - 16):
            d.rectangle((x, int(T * .08), x + 16, T), fill=tone(1.05))
    elif kind == 'brick':
        for r in range(24):
            y = r * T / 24
            for k in range(9):
                x = k * 32 - (r % 2) * 16
                d.rectangle((x, y, x + 30, y + T / 24 - 2), fill=tone(0.90 + 0.18 * float(rng.random()) if 0 < k < 8 else 0.98))
    elif kind == 'lattice':                                 # steel bars, nothing between them (the alpha is the bars)
        a = Image.new('L', (T, T), 0)
        for di, f in ((d, 1), (ImageDraw.Draw(a), 0)):
            for k, w in ((0, 22), (T / 2, 12), (T, 22)):
                di.line((k, 0, k, T), fill=tone(1.08) if f else 255, width=w)
                di.line((0, k, T, k), fill=tone(1.02) if f else 255, width=w)
            for x in (0, T / 2):
                for y in (0, T / 2):
                    di.line((x, y, x + T / 2, y + T / 2), fill=tone(0.88) if f else 255, width=9)
                    di.line((x + T / 2, y, x, y + T / 2), fill=tone(0.96) if f else 255, width=9)
        im = im.convert('RGB')
        im.putalpha(a)
    elif kind == 'ring':
        window(0, int(T * .08), T, int(T * .92), 2, 1, (214, 218, 220), 9)
    elif kind in ('stone', 'slab'):
        for r in range(4):
            y = r * 64
            d.line((0, y, T, y), fill=tone(0.78), width=2)
            for k in range(2):
                x = (k * 128 + (r % 2) * 64) % T
                d.line((x, y, x, y + 64), fill=tone(0.80), width=2)
    elif kind == 'concrete':
        for k in range(2):
            d.line((0, k * 128, T, k * 128), fill=tone(0.84), width=2)
            d.line((k * 128, 0, k * 128, T), fill=tone(0.88), width=2)
    elif kind == 'metal':
        for k in range(4):
            d.line((k * 64, 0, k * 64, T), fill=tone(0.80), width=2)
            d.line((k * 64 + 3, 0, k * 64 + 3, T), fill=tone(1.10), width=1)
    elif kind == 'tiles':
        for r in range(16):
            y = r * 16
            for k in range(17):
                x = k * 16 - (r % 2) * 8
                w = 0.86 + 0.24 * float(rng.random()) if 0 < k < 16 else 0.97       # (the first and the last are one tile)
                d.rectangle((x, y, x + 15, y + 15), fill=tone(w))
                d.rectangle((x, y + 12, x + 15, y + 15), fill=tone(w * 0.72))
                d.line((x, y, x, y + 15), fill=tone(w * 0.80))
    elif kind == 'gravel':
        im = Image.fromarray(np.clip(np.ones((T, T, 3)) * (126, 122, 115) + noise(1, 9) + noise(16, 5), 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        d.line((0, 0, T, 0), fill=(92, 90, 86), width=3)
        d.line((0, 0, 0, T), fill=(92, 90, 86), width=3)
    elif kind == 'soffit':
        im = Image.fromarray(np.clip(np.ones((T, T, 3)) * (66, 60, 56) + noise(4, 4), 0, 255).astype(np.uint8))
    elif kind == 'bronze':
        im = Image.fromarray(np.clip(np.ones((T, T, 3)) * (74, 84, 72) + noise(16, 9) + noise(4, 6), 0, 255).astype(np.uint8))
    elif kind == 'rubble':
        im = Image.fromarray(np.clip(np.ones((T, T, 3)) * (104, 94, 84) + noise(16, 12) + noise(2, 10), 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for _ in range(260):
            x, y, s = rng.integers(4, T - 24), rng.integers(4, T - 24), rng.integers(5, 18)
            t = int(rng.integers(62, 168))
            a = float(rng.random()) * 3
            d.polygon([(x + s * math.cos(a + k * 1.57) * (1 if k % 2 else .6), y + s * math.sin(a + k * 1.57) * (1 if k % 2 else .6))
                       for k in range(4)], fill=(t, int(t * .92), int(t * .82)), outline=(48, 44, 40))
    return im


def burnt(im, seed):
    """The same wall after the fire: soot over it, its windows black holes."""
    rng = np.random.default_rng(seed)
    holes = im.getchannel('A') if im.mode == 'RGBA' else None
    a = np.asarray(im.convert('RGB'), float)
    k = Image.fromarray(np.tile(rng.random((6, 6)), (3, 3)).astype(np.float32)).resize((TEX * 3, TEX * 3), Image.BICUBIC)
    soot = np.clip(np.asarray(k)[TEX:2 * TEX, TEX:2 * TEX], 0, 1)[..., None]
    grey = a.mean(2, keepdims=True)
    out = (0.55 * a + 0.45 * grey) * (0.38 + 0.42 * soot)
    blue = (a[..., 2:3] - a[..., 0:1] > 6) & (grey < 130)                    # glass
    out = Image.fromarray(np.clip(np.where(blue, (16, 14, 13), out), 0, 255).astype(np.uint8)).filter(ImageFilter.SMOOTH)
    if holes is not None:
        out.putalpha(holes)
    return out


def texture_name(mat, dead=False):
    kind, colour = mat
    tag = ''.join(f'{v:02x}' for v in rgb(colour)) if colour else 'x'
    return f'zl{VERSION}_{kind}_{tag}{"_e" if dead else ""}.tga'


# ------------------------------------------------------------------------------------------------- the models
def number(text, fallback=None):
    try:
        return float(str(text).replace('m', '').replace(',', '.').split()[0])
    except (ValueError, IndexError):
        return fallback


SACRED = {'cathedral', 'basilica', 'church', 'chapel', 'mosque', 'temple', 'synagogue', 'monastery', 'shrine', 'religious', 'wayside_shrine'}
HOMES = {'apartments', 'residential', 'dormitory', 'hotel', 'house', 'terrace', 'detached', 'bungalow', 'semidetached_house'}
WORK = {'office', 'commercial', 'retail', 'industrial', 'supermarket', 'warehouse', 'manufacture', 'parking'}
DOMES = {'dome': [(1.0, 0.0), (.95, .30), (.82, .57), (.60, .80), (.32, .95), (0.0, 1.0)],
         'onion': [(.92, 0.0), (1.10, .14), (1.14, .27), (1.0, .42), (.66, .58), (.30, .74), (.11, .88), (0.0, 1.0)],
         'pyramidal': [(1.0, 0.0), (0.0, 1.0)], 'mansard': [(1.0, 0.0), (.84, .72), (0.0, 1.0)]}
DOMES['spherical'] = DOMES['dome']
PITCHED = {'gabled': 'gabled', 'hipped': 'hipped', 'half_hipped': 'hipped', 'gambrel': 'gabled', 'saltbox': 'gabled', 'round': 'round',
           'crosspitched': 'crosspitched', 'skillion': 'skillion'}
TRIANGLES = 6000        # of one found building: past it its smallest parts are left out


def style(lm):
    """What a found building is made of when nobody said -> (wall, its colour, the colour of a pitched roof)."""
    kind, H, solid = lm.get('kind', ''), lm['box'][2], lm['solid']
    named = [p.get('m') for p in solid if p.get('m')] + [lm.get('m')] * len(solid)
    stuff = max(set(named), key=lambda v: (named.count(v), str(v))) if any(named) else ''
    storeys = max([p.get('fl') or 0 for p in solid])
    legs = any(p.get('roof') == 'skillion' and p.get('rh', 0) > .6 * (p['z1'] - p['z0']) > 25 for p in solid)
    name = lm.get('name', '').lower()
    if H >= 60 and legs and stuff in ('metal', 'steel', None, ''):
        return 'lattice', '#8a5a3c', '#706550'
    if any(w in name for w in ('colosse', 'amphitheat', 'aqueduct', 'bullring')):
        return 'arches', '#cdb992', '#a08a66'
    if len(solid) == 1 and solid[0].get('roof') == 'pyramidal' and H > 25 and stuff != 'glass' and not storeys > 60:
        return ('stone', '#d8d2c0', '#d8d2c0') if H > 3 * lm['box'][1] else ('stone', '#cbb68c', '#cbb68c')     # an obelisk, a pyramid
    if any(w in name.split() for w in ('arc', 'arch', 'gate', 'brama', 'brána', 'tor', 'porta', 'puerta')) and H < 70:
        return 'stone', '#cfc5ad', '#8a8478'
    tower = H > 60 and H > 1.1 * min(lm['box'][:2])
    if len(solid) <= 2 and H > 40 and lm['box'][1] < 16 and H > 5 * lm['box'][1] and not storeys and stuff != 'glass':
        return 'stone', '#b3afa6', '#8a8478'                # (a chimney, a mast)
    if kind in SACRED:
        wall, colour, roof = 'gothic', '#d8d0bc' if kind == 'mosque' else '#cbbfa6', '#6a6662' if H > 45 else '#95533f'
    elif kind == 'fort':
        wall, colour, roof = 'fort', '#b9a88a', '#85503e'
    elif kind in ('castle', 'palace'):
        wall, colour, roof = 'palace', '#d9cfb8', '#8c4f3c'
    elif kind in ('monument', 'memorial', 'tower', 'pyramid', 'bridge_structure'):
        wall, colour, roof = 'stone', '#c8bda2', '#6a6662'
    elif stuff == 'glass' or tower and (kind in WORK or not kind or storeys > 12):
        # (a tower of many steps that nobody called glass is one of the stone ones of the 1930s)
        wall, colour, roof = ('glass', '#6f8ca0', '#7a8288') if stuff == 'glass' or len(solid) < 6 else ('piers', '#c9bda4', '#7a7468')
    elif kind in HOMES:
        wall, colour, roof = 'flats', '#cdc3b2', '#8c5a46'
    elif kind in WORK:
        wall, colour, roof = ('palace', '#d2c8b4', '#8a5644') if sum(p.get('roof', 'flat') != 'flat' for p in solid) >= 4 else \
            ('office', '#b7b2a6', '#7a6a5e')
    elif kind == 'entertainment' and not storeys:
        wall, colour, roof = 'gothic' if len(solid) >= 8 and H >= 25 else 'stone', '#cdbf9f', '#6a6662'
    else:
        wall, colour, roof = 'flats' if not kind and H > 24 else 'palace', '#d2c8b4', '#8a5644'
    said = {'brick': '#9c5c48', 'concrete': '#b3afa6', 'stone': '#cabfa8', 'sandstone': '#cdb68c', 'marble': '#e2ded2', 'wood': '#8a6644',
            'plaster': '#d8d0bf', 'metal': '#9aa1a6', 'granite': '#a9a29a', 'limestone': '#d3c8ad'}.get(stuff)
    return wall, said or colour, roof


def build_found(lm):
    """A building realbuildings.py found: every part its walls by what the building is, its roof by its shape."""
    m = Model()
    wall, colour, roofing = style(lm)
    colour, roofing = lm.get('c') or colour, lm.get('rc') or roofing
    stony = wall not in ('glass', 'flats', 'office', 'lattice')
    if 'eiffel' in lm['name'].lower() and lm['box'][2] > 280:
        return eiffel(lm)
    onions = sum(p.get('roof') == 'onion' for p in lm['solid'])
    made, tops, deep = 0, [], DEEP if lm.get('pad', True) else SKIRT
    for p in lm['solid']:
        ring = ccw(p['ring'])
        if len(ring) < 3 or abs(area2(ring)) < .4:
            continue
        ground = abs(area2(ring)) / 2
        if made > TRIANGLES and (ground < 25 or made > 1.6 * TRIANGLES):
            continue
        mr = min_rect(ring) or (0, 0, 1, 1, 0)
        width = min(mr[2], mr[3])
        low, top, shape = p['z0'], p['z1'], p.get('roof', 'flat')
        holes = [h for h in p.get('holes', ()) if len(h) >= 3]
        tall = top - low
        if shape in PITCHED and (holes or shape != 'skillion' and ground < .62 * mr[2] * mr[3]):
            shape = 'skirt' if shape in ('gabled', 'hipped', 'half_hipped', 'gambrel', 'saltbox') else 'flat'
        elif shape == 'mansard' and (holes or ground < .8 * mr[2] * mr[3]):
            shape = 'skirt'
        elif shape not in PITCHED and shape not in DOMES:
            shape = 'flat'
        if shape == 'flat':                                 # two flat tops at one height would flicker: the smaller lies on the other
            at = middle(ring)
            top += .22 * sum(abs(z - top) < .15 and point_in(at, r) for z, r in tops)
            tops.append((p['z1'], ring))
        rh = 0.0 if shape == 'flat' else p.get('rh') or {
            'pyramidal': .64 * width, 'dome': width / 2, 'spherical': width / 2, 'onion': .9 * width, 'mansard': 3.6, 'skirt': 4.0, 'round': width / 3,
            'skillion': min(.22 * width, tall / 2)}.get(shape, min(.36 * width, 9.0, .6 * tall))
        rh = min(rh, tall)
        if shape == 'skirt':                                # (as high as there is room for it: the walls go up to it)
            rh = min(rh, 1.2 * ground / max(sum(math.dist(a, b) for a, b in zip(ring, ring[1:] + ring[:1])), 1.0))
        eaves = top - rh
        c, stuff = p.get('c') or colour, p.get('m')
        kind = 'glass' if stuff == 'glass' else wall
        if kind == 'glass' and stuff in ('brick', 'concrete', 'stone', 'plaster'):
            kind = 'flats' if stuff in ('brick', 'plaster') else 'office'
        if kind != 'lattice' and (ground < 14 or width < 3.2 or eaves - low < 2.4):
            kind = 'stone' if stony else 'plaster'
        side = (kind, c)
        # the roof
        rc, rm = p.get('rc') or lm.get('rc'), p.get('rm') or lm.get('rm')
        if kind == 'lattice':
            cover = side
        elif shape == 'pyramidal' and (len(lm['solid']) == 1 and tall > 25 or rh > .9 * tall and stony and width > 30):
            cover = ('glass', rc or '#50585e') if wall == 'glass' or stuff == 'glass' else ('stone', c)        # (a pyramid)
        elif shape == 'flat':
            cover = ('gravel', '') if not stony and ground > 60 and not p.get('rc') else ('slab', rc or c)
        elif rm in ('copper', 'metal', 'gold', 'glass', 'zinc', 'lead', 'tin', 'steel'):
            cover = ('metal', rc or {'copper': '#6f9a86', 'gold': '#c9a23a', 'glass': '#8fb0c0'}.get(rm, '#8d9498'))
        elif rm in ('stone', 'concrete'):
            cover = ('slab', rc or c)
        elif rm == 'slate':
            cover = ('tiles', rc or '#50545c')
        elif shape == 'onion' and not rc and lm.get('kind') in SACRED:
            n = zlib.crc32(repr(ring[0]).encode())          # (Saint Basil's: no two alike)
            cover = ('metal', ('#3c8c64', '#3c64a0', '#c8a03c', '#a0443c')[n % 4] if onions > 5 else '#c8a03c')
        elif shape in ('dome', 'onion', 'spherical', 'round'):
            cover = ('metal', rc or p.get('c') or ('#8b9490' if lm.get('kind') == 'mosque' else '#7f9a8c'))
        else:
            cover = ('tiles', rc or roofing)
        if eaves - low > .05:
            if shape in PITCHED:
                way = None
                if shape == 'skillion' and p.get('dir') is not None:    # it falls towards that point of the compass
                    d = math.radians(90.0 - float(p['dir'])) - lm['angle']
                    way = (math.cos(d), math.sin(d))
                height, cuts = roof_shape(PITCHED[shape], ring, rh, bool(p.get('across')))
                if way:
                    along = [q[0] * way[0] + q[1] * way[1] for q in ring]
                    lo, hi = min(along), max(along)

                    def height(x, y, lo=lo, hi=hi, way=way):
                        return rh * min(1.0, max(0.0, (hi - x * way[0] - y * way[1]) / max(hi - lo, .1)))
                    cuts = []
                m.wall(ring, low, eaves, side, None, height, cuts, deep if low <= .01 else 0.0)
            else:
                height = None
                m.wall(ring, low, eaves, side, None, None, (), deep if low <= .01 else 0.0)
                for h in holes:
                    m.wall(ccw(h)[::-1], low, eaves, side, None, None, (), deep if low <= .01 else 0.0)
        elif shape in PITCHED:
            height, cuts = roof_shape(PITCHED[shape], ring, rh, bool(p.get('across')))
        if shape == 'skirt' and not any(m.skirt(thin(ring, by) if by else ring, [thin(h, by) if by else h for h in holes], eaves, rh, .84, cover,
                                                ('gravel', '')) for by in (0.0, 0.9)):
            m.flat(opened(ring, holes) if holes else ring, eaves, ('gravel', ''))
        elif shape == 'skirt':
            pass
        elif shape == 'flat':
            m.flat(opened(ring, holes) if holes else ring, top, cover)
        elif shape in DOMES:
            m.swell(ring, eaves, rh, DOMES[shape], cover)
            if lm.get('kind') in SACRED and rh > 3 and made < TRIANGLES:
                x, y = middle(ring)
                m.beam((x, y, top - .1 * rh), (x, y, top + 1.2 + .06 * rh), .12, ('bronze', ''), 4)
        else:
            m.roof(ring, eaves, cover, height, cuts)
        if low > .5 and kind != 'lattice':
            m.flat(ring, low, ('soffit', ''), down=True)
        if kind == 'palace' and shape != 'mansard' and ground > 90 and len(ring) <= 14 and eaves - low > 6:
            g = grown(ring, .35)                            # a cornice under the eaves
            m.wall(g, eaves - .7, eaves + .05, ('plaster', c))
            m.flat(g, eaves - .7, ('plaster', c), down=True)
        made = sum(len(t) for _, t in m.parts.values())
    return m


def eiffel(lm):
    """The Eiffel Tower: its parts in the map are boxes, its legs are not. The same corners and heights, its real curve."""
    m, steel, H = Model(), ('lattice', '#78644c'), lm['box'][2]
    solid, half = ('metal', '#78644c'), min(lm['box'][:2]) / 2
    out = [(0.0, half, 25.0), (28.0, .76 * half, 20.0), (57.6, .56 * half, 15.5), (86.0, .41 * half, 12.5), (115.7, .30 * half, 10.5)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.prism(box_ring(sx * (half - 12.5), sy * (half - 12.5), 26.5, 26.5), 0.0, 3.5, ('stone', '#b9ad94'), ('slab', '#b9ad94'))
            for (z0, o0, w0), (z1, o1, w1) in zip(out, out[1:]):
                m.taper(box_ring(sx * (o0 - w0 / 2), sy * (o0 - w0 / 2), w0, w0), z0, box_ring(sx * (o1 - w1 / 2), sy * (o1 - w1 / 2), w1, w1), z1,
                        steel, caps=False)
    for k, (c, s) in enumerate(((1, 0), (0, 1), (-1, 0), (0, -1))):              # the arches under the first floor
        pts = []
        for n in range(13):
            a = math.pi * n / 12
            x, z = -.60 * half * math.cos(a), 8.0 + 43.0 * math.sin(a)
            y = half - (half * .44) * z / 57.6 - 1.0
            pts.append((x * c - y * s, x * s + y * c, z))
        for a, b in zip(pts, pts[1:]):
            m.beam(a, b, 1.3, solid, 4)
    for z, w, h in ((56.0, 1.22 * half, 6.5), (114.0, .68 * half, 5.5), (274.0, 17.0, 6.0)):
        m.prism(box_ring(0, 0, w, w), z, z + h, solid, solid, ground=False)
    up = [(119.0, .27 * half), (150.0, .19 * half), (190.0, .135 * half), (235.0, .10 * half), (274.0, .08 * half)]
    for (z0, o0), (z1, o1) in zip(up, up[1:]):
        m.taper(box_ring(0, 0, 2 * o0, 2 * o0), z0, box_ring(0, 0, 2 * o1, 2 * o1), z1, steel, caps=False)
    m.prism(box_ring(0, 0, 10, 10), 280.0, 290.0, solid, None, ground=True)
    m.swell(box_ring(0, 0, 10, 10), 290.0, 10.0, DOMES['dome'], solid)
    m.beam((0, 0, 298.0), (0, 0, H), .9, solid, 5)
    return m


def fire_points(lm, most=40):
    """Where the soldiers inside shoot from: round the building at the windows of its first storeys (the game takes the one
    nearest to the target: GarrisonContain, the bones FIREPOINT01 ..)."""
    L, W, H = lm['box']
    rings = [ccw(r) for r in lm.get('outline') or () if len(r) >= 3] or [box_ring(0, 0, L, W)]
    sides = [(r[k], r[(k + 1) % len(r)]) for r in rings for k in range(len(r))]
    total = sum(math.dist(a, b) for a, b in sides)
    n = max(8, min(most, int(total / 4.0)))
    out, at, want = [], 0.0, total / n / 2
    for a, b in sides:
        ln = math.dist(a, b)
        while len(out) < n and want <= at + ln and ln > 1e-6:
            t = (want - at) / ln
            out.append((a[0] + t * (b[0] - a[0]) + .5 * (b[1] - a[1]) / ln, a[1] + t * (b[1] - a[1]) - .5 * (b[0] - a[0]) / ln,
                        min((2.6, 6.2, 9.8)[len(out) % 3], .7 * H)))
            want += total / n
        at += ln
    return out


def enterable(lm):
    """May soldiers go in? Not into an obelisk, a pyramid, a steel tower or the pylon of a bridge."""
    if 'solid' not in lm:
        return lm['key'] != 'UFO'
    ground = sum(abs(area2(p['ring'])) / 2 for p in lm['solid'] if p['z0'] < 2.5)
    return ground >= 60 and lm.get('kind') not in ('monument', 'memorial', 'bridge_structure', 'pyramid') and style(lm)[0] != 'lattice' and \
        not (len(lm['solid']) == 1 and lm['solid'][0].get('roof') == 'pyramidal' and lm['box'][2] > 25)


def build(lm):
    """The whole building out of its parts (local metres: x along the long side of its box)."""
    if 'solid' in lm:
        return build_found(lm)
    m = Model()
    for p in lm['parts']:
        t = p['tags']
        floors = number(t.get('building:levels'))
        low = number(t.get('min_height'), (number(t.get('building:min_level'), 0.0)) * FLOOR)
        shape = t.get('roof:shape', 'flat')
        rh = number(t.get('roof:height'), 0.0 if shape == 'flat' else number(t.get('roof:levels'), 1.0) * 3.0)
        top = number(t.get('height'), (floors or 1) * FLOOR + (rh if shape != 'flat' else 0.0))
        colour = t.get('building:colour') or lm.get('colour') or '#cfc8ba'
        roof_colour = t.get('roof:colour') or lm.get('roof_colour') or '#8c6a55'
        kind = lm['wall']
        if kind == 'office' and low < 0.1:
            kind = 'cladding'                               # the radio's low buildings round the pyramid
        wall, flat = (kind, colour), ((lm['roof'] if lm['roof'] != 'tiles' else 'gravel'), colour if lm['roof'] == 'slab' else '')
        roof = flat if shape == 'flat' else (('metal', '#b8c4c8') if shape == 'round' else ('tiles', roof_colour))
        ring = [tuple(q) for q in p['ring']]
        if shape in ('dome', 'onion'):
            ring = ccw(ring)
            cx, cy = (sum(q[i] for q in ring) / len(ring) for i in (0, 1))
            r = sum(math.dist(q, (cx, cy)) for q in ring) / len(ring)
            eaves = top - rh
            m.prism(circle(cx, cy, r, 16), low, eaves, wall, None, trim=('plaster', '#ffffff'))
            for z in (low + (eaves - low) * .55, low + (eaves - low) * .8):           # its white bands
                m.wall(circle(cx, cy, r + .18, 16), z, z + .8, ('plaster', '#ffffff'))
            dome = ('tiles', roof_colour)
            m.lathe(cx, cy, [(r + .2, eaves, dome), (r * 1.02, eaves + rh * .16, dome), (r * .86, eaves + rh * .34, dome),
                             (r * .5, eaves + rh * .52, dome), (r * .22, eaves + rh * .72, dome), (0.0, eaves + rh * .9, None)], 16)
            m.beam((cx, cy, eaves + rh * .85), (cx, cy, top + 1.6), .14, ('bronze', ''))
            m.beam((cx - .8, cy, top + .8), (cx + .8, cy, top + .8), .12, ('bronze', ''))
            continue
        trim = ('plaster', colour if kind == 'palace' else '#ffffff') if kind in ('palace', 'church') and top - low > 7 else None
        rows = None
        if kind == 'office':
            rows = max(1, round((top - rh - low) / FLOOR))
        m.prism(ring, low, top, wall, roof, shape if rh > 0 else 'flat', rh if shape != 'flat' else 0.0,
                t.get('roof:orientation') == 'across', rows, trim=trim)
    if lm.get('extra'):
        EXTRA[lm['extra']](m, lm)
    return m


def slavin(m, lm):
    """The columns are mapped; the hall, the slab on them, the obelisk and the soldier are not."""
    stone, dark = ('stone', '#d9d3c4'), ('stone', '#bdb5a4')
    pts = [q for p in lm['parts'] for q in p['ring']]
    cx, cy = ((min(q[i] for q in pts) + max(q[i] for q in pts)) / 2 for i in (0, 1))
    side = max(max(q[i] for q in pts) - min(q[i] for q in pts) for i in (0, 1))
    for grow, h in ((6.0, 0.5), (4.4, 1.0), (2.8, 1.5)):
        m.prism(box_ring(cx, cy, side + grow, side + grow), 0.0, h, dark, ('slab', '#cfc8b8'))
    m.prism(box_ring(cx, cy, side - 6.5, side - 6.5), 1.5, 10.0, stone, None, ground=True)
    m.prism(box_ring(cx, cy, side + 1.2, side + 1.2), 10.0, 12.0, stone, ('slab', '#d9d3c4'))
    m.prism(box_ring(cx, cy, side - 5.0, side - 5.0), 12.0, 14.6, stone, ('slab', '#d9d3c4'), ground=True)
    m.prism(box_ring(cx, cy, 5.2, 5.2), 14.6, 16.2, dark, ('slab', '#d9d3c4'), ground=True)
    m.taper(box_ring(cx, cy, 3.4, 3.4), 16.2, box_ring(cx, cy, 2.2, 2.2), 30.5, stone)
    m.prism(box_ring(cx, cy, 2.8, 2.8), 30.5, 31.2, dark, ('slab', '#d9d3c4'))
    # the soldier with the flag
    b = ('bronze', '')
    z = 31.2
    for s in (-.42, .42):
        m.taper(box_ring(cx + s * 1.1, cy, .62, .8), z, box_ring(cx + s, cy, .7, .8), z + 2.9, b)
    m.taper(box_ring(cx, cy, 1.7, 1.2), z + 2.5, box_ring(cx, cy, 1.9, 1.1), z + 5.3, b)
    m.lathe(cx, cy, [(.3, z + 5.2, b), (.55, z + 5.8, b), (.5, z + 6.3, b), (0.0, z + 6.6, None)], 8)
    m.beam((cx - .9, cy, z + 5.0), (cx - 1.5, cy + .9, z + 3.2), .24, b)
    m.beam((cx + .9, cy, z + 5.0), (cx + 1.7, cy, z + 6.6), .24, b)
    m.beam((cx + 1.7, cy, z + 3.0), (cx + 1.7, cy, z + 9.6), .1, b)
    for s in (1, -1):                                       # (a flag is seen from both sides)
        q = [(cx + 1.7, cy, z + 7.4), (cx + 4.3, cy + .5, z + 7.1), (cx + 4.2, cy + .4, z + 9.2), (cx + 1.7, cy, z + 9.5)]
        m.face(b, q[::s], [(0, 0), (1, 0), (1, 1), (0, 1)][::s])


def radio(m, lm):
    """The mast on the pyramid's top."""
    top = max(lm['parts'], key=lambda p: number(p['tags'].get('height'), 0.0))
    cx, cy = (sum(q[i] for q in ccw(top['ring'])) / len(ccw(top['ring'])) for i in (0, 1))
    z = number(top['tags']['height'])
    steel = ('metal', '#b9b4ae')
    m.prism(box_ring(cx, cy, 7, 7), z, z + 3, steel, ('gravel', ''), ground=True)
    m.beam((cx, cy, z + 3), (cx, cy, z + 10), .45, steel, 6)
    m.beam((cx, cy, z + 10), (cx, cy, z + 16), .2, ('metal', '#a34a3c'), 5)


def ufo(m, lm):
    """The pylon of Most SNP: two legs astride the road, leaning back from the river, the saucer on them and the cables in the
    middle of the deck. x along the bridge towards the old town, the origin at the foot of one leg (lm['foot'] off the axis)."""
    f, deck = lm['foot'], lm['deck_up']
    conc, steel, white = ('concrete', '#a9a69f'), ('metal', '#c4c6c8'), ('metal', '#dfe1e2')
    back = -14.0                                            # the saucer's middle, behind the feet
    for s in (1, -1):
        y0, y1 = f + s * lm['half'], f + s * 5.2
        m.taper(box_ring(0, y0, 5.0, 3.2), -SKIRT, box_ring(back + 1.0, y1, 3.6, 2.4), 85.5, conc)
        m.prism(box_ring(0, y0, 7.5, 5.2), 0.0, 2.2, conc, conc)
    for z, thick in ((74.0, 3.0), (42.0, 2.6)):             # the crossbeams, from leg to leg
        k = z / 85.5
        m.prism(box_ring((back + 1.0) * k, f, 2.8, 2 * (lm['half'] + (5.2 - lm['half']) * k) + 1.5), z, z + thick, conc, conc)
    R = 15.0
    glass = ('ring', '#c4c6c8')
    m.lathe(back, f, [(3.0, 82.5, steel), (6.0, 84.6, steel), (R - 1.2, 87.0, white), (R, 87.9, glass), (R + .25, 90.5, white),
                      (R + .5, 91.2, white), (R - 1.0, 91.9, steel), (7.5, 93.0, white), (6.6, 95.0, steel), (2.0, 95.6, steel), (0.0, 95.7, None)], 32)
    m.beam((back, f, 95.0), (back, f, 103.0), .22, ('metal', '#a34a3c'))
    cable = ('metal', '#8f9499')
    for s in (-1.1, 1.1):
        for x, r in ((76.0, .34), (146.0, .38), (216.0, .42)):
            m.beam((back + 1.5, f + s, 84.0), (x, f + s, deck + .6), r, cable)
        m.beam((back - 1.5, f + s, 84.0), (-62.0, f + s, 2.6), .45, cable)


EXTRA = {'slavin': slavin, 'radio': radio, 'ufo': ufo}


def rubble(lm, whole):
    """The ruin a collapse leaves: a heap over the building's ground, and round it what still stands of its own walls, broken off
    at any height (one side of it or two fell away)."""
    rng = np.random.default_rng(zlib.crc32(lm['key'].encode()))
    m, heap = Model(), ('rubble', '')
    L, W, H = lm['box']
    rings = [ccw(r) for r in lm.get('outline') or () if len(r) >= 3]
    nx, ny = min(26, max(5, int(L / 5))), min(26, max(5, int(W / 5)))
    X, Y = np.meshgrid(np.linspace(-L / 2 - 2, L / 2 + 2, nx + 1), np.linspace(-W / 2 - 2, W / 2 + 2, ny + 1))
    rim = np.minimum(np.minimum(X + L / 2 + 2, L / 2 + 2 - X), np.minimum(Y + W / 2 + 2, W / 2 + 2 - Y)) / 6.0
    high = min(H * .12, 6.0)
    deep = DEEP if 'solid' in lm and lm.get('pad', True) else 1.0
    Z = np.clip(rim, 0, 1) * (high * (0.35 + rng.random(X.shape))) - .3 * deep * (rim < .01)
    if rings:                                               # (no heap in a court or beside an L: only where the house was)
        near = np.array([[any(point_in((x, y), r) for r in rings) for x, y in zip(xs, ys)] for xs, ys in zip(X, Y)])
        Z = np.where(near, np.maximum(Z, .3 * high), -.8 * deep)
    X, Y = X + (rng.random(X.shape) - .5) * 2.6 * (rim > .01), Y + (rng.random(X.shape) - .5) * 2.6 * (rim > .01)
    for j in range(ny):
        for i in range(nx):
            q = [(X[b, a], Y[b, a], Z[b, a]) for a, b in ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))]
            if max(c[2] for c in q) < 0:
                continue
            for t in ((0, 1, 2), (0, 2, 3)):
                m.face(heap, [q[k] for k in t], [(q[k][0] / 8, q[k][1] / 8) for k in t])
    # the walls: the material most of the building is of
    faces = {mat: len(t) for mat, (_, t) in whole.parts.items() if mat[0] in WINDOWED or mat[0] in ('concrete', 'stone', 'brick', 'metal', 'lattice')}
    wall = max(sorted(faces), key=lambda k: faces[k]) if faces else ('plaster', '#b5ada0')
    inner = ('plaster', wall[1] or '#b5ada0')
    size, stands = MATERIALS[wall[0]][0], min(.45 * H, 16.0)
    fell = rng.random() * math.tau                          # it fell this way: there the walls are lowest
    for r in rings or [box_ring(0, 0, L, W)]:
        around, run = sum(math.dist(a, b) for a, b in zip(r, r[1:] + r[:1])), 0.0
        step = max(size[0] if size[0] < 5 else size[0] / 2, around / 90)
        level = stands * rng.random()
        for a, b in zip(r, r[1:] + r[:1]):
            ln = math.dist(a, b)
            n = max(1, round(ln / step))
            for k in range(n):
                p, q = ((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in (k / n, (k + 1) / n))
                way = math.cos(math.atan2(p[1] / max(W, 1), p[0] / max(L, 1)) - fell)
                z0 = level
                level = float(np.clip(level + (rng.random() - .5) * stands * .9 - .12 * level * (way > .3), 0, stands * (1.0 - .6 * max(way, 0))))
                z1 = level
                if rng.random() < .14:                      # a gap
                    level = z1 = 0.0
                if max(z0, z1) < .8:
                    run += ln / n
                    continue
                u0, u1 = run / size[0], (run + ln / n) / size[0]
                run += ln / n
                d = (.45 * (b[1] - a[1]) / max(ln, 1e-6), -.45 * (b[0] - a[0]) / max(ln, 1e-6))
                pi, qi = (p[0] - d[0], p[1] - d[1]), (q[0] - d[0], q[1] - d[1])
                m.face(wall, [(*p, -deep), (*q, -deep), (*q, z1), (*p, z0)], [(u0, -deep / size[1]), (u1, -deep / size[1]), (u1, z1 / size[1]), (u0, z0 / size[1])])
                m.face(inner, [(*qi, -deep), (*pi, -deep), (*pi, z0), (*qi, z1)], [(u1, 0), (u0, 0), (u0, z0 / 4), (u1, z1 / 4)])
                m.face(heap, [(*p, z0), (*q, z1), (*qi, z1), (*pi, z0)], [(u0, 0), (u1, 0), (u1, .06), (u0, .06)])
    for _ in range(min(22, 5 + int(L * W / 260))):          # pieces of the floors, fallen askew
        x, y = (rng.random() - .5) * L * .85, (rng.random() - .5) * W * .85
        if rings and not any(point_in((x, y), r) for r in rings):
            continue
        s, h = 2 + rng.random() * 5, min(H * .18, 7.0) * (0.4 + rng.random() * .8)
        m.taper(box_ring(x, y, s, .9 + rng.random(), rng.random() * 3.1), -1.0,
                box_ring(x + rng.random() * 3 - 1.5, y + rng.random() * 3 - 1.5, s * .6, .7, rng.random() * 3.1), h, inner)
    return m


# ------------------------------------------------------------------------------------------------- the game's format
def chunk(kind, data, holds=False):
    return struct.pack('<II', kind, len(data) | (0x80000000 if holds else 0)) + data


def name16(text):
    b = text.encode('ascii')
    if len(b) > 15:
        raise ValueError(f'{text}: a W3D name has 15 letters at most')
    return b.ljust(16, b'\0')


# opaque, a texture times the light (the civilian buildings' own shader), and their plain vertex material
SHADER = bytes.fromhex('03010000020100010100000200000002')
SHADER_HOLES = SHADER[:12] + b'\1' + SHADER[13:]         # the same with the texture's alpha cut out (SEEN_THROUGH)
VERTEX_MATERIAL = struct.pack('<I4B4B4B4Bfff', 0, 248, 248, 248, 0, 248, 248, 248, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.0, 1.0, 0.0)


def w3d(name, model, dead=False, points=(), tex_name=None):
    """The model as one .w3d: a skeleton (the root, and a bone for each of fire_points()), a mesh a material, and what holds
    them together."""
    name = name.upper()
    meshes, subs = [], []
    for k, (mat, (verts, tris)) in enumerate(sorted(model.parts.items())):
        if not tris:
            continue
        v = np.array(verts, np.float64)
        pos, nor, uv, t = v[:, :3] * UPM, v[:, 3:6], v[:, 6:8], np.array(tris, np.int64)
        if len(pos) > 65000:
            raise ValueError(f'{name}: {len(pos)} corners in one mesh')
        mesh = f'M{k:02d}'
        lo, hi = pos.min(0), pos.max(0)
        mid = (lo + hi) / 2
        far = float(np.sqrt(((pos - mid) ** 2).sum(1).max()))
        through = mat[0] in SEEN_THROUGH
        head = struct.pack('<II16s16sIIIIiIIII3f3f3ff', 0x00040002, 0x8000 | (0x2000 if through else 0), name16(mesh), name16(name), len(t), len(pos), 1, 0, 0, 0, 0,
                           3, 1, *lo, *hi, *mid, far)
        fn = nor[t[:, 0]]
        tri = np.zeros(len(t), np.dtype([('v', '<u4', 3), ('a', '<u4'), ('n', '<f4', 3), ('d', '<f4')]))
        tri['v'], tri['a'], tri['n'], tri['d'] = t, 13, fn, (fn * pos[t[:, 0]]).sum(1)
        tex = (tex_name or texture_name)(mat, dead).encode('ascii') + b'\0'
        body = chunk(0x1F, head) + chunk(0x02, pos.astype('<f4').tobytes()) + chunk(0x03, nor.astype('<f4').tobytes()) + \
            chunk(0x20, tri.tobytes()) + chunk(0x22, np.arange(len(pos), dtype='<u4').tobytes()) + \
            chunk(0x28, struct.pack('<IIII', 1, 1, 1, 1)) + \
            chunk(0x2A, chunk(0x2B, chunk(0x2C, b'landmark\0') + chunk(0x2D, VERTEX_MATERIAL), True), True) + \
            chunk(0x29, SHADER_HOLES if through else SHADER) + chunk(0x30, chunk(0x31, chunk(0x32, tex), True), True) + \
            chunk(0x38, chunk(0x39, struct.pack('<I', 0)) + chunk(0x3A, struct.pack('<I', 0)) +
                  chunk(0x48, chunk(0x49, struct.pack('<I', 0)) + chunk(0x4A, uv.astype('<f4').tobytes()), True), True)
        meshes.append(chunk(0x00, body, True))
        subs.append(chunk(0x704, struct.pack('<I32s', 0, f'{name}.{mesh}'.encode('ascii'))))
    root = struct.pack('<16sI3f3f4f', b'ROOTTRANSFORM', 0xFFFFFFFF, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1)
    for k, q in enumerate(points):
        root += struct.pack('<16sI3f3f4f', name16(f'FIREPOINT{k + 1:02d}'), 0, *(v * UPM for v in q), 0, 0, 0, 0, 0, 0, 1)
    bones = chunk(0x100, chunk(0x101, struct.pack('<I16sI3f', 0x00040001, name16(name), 1 + len(points), 0, 0, 0)) + chunk(0x102, root), True)
    lod = chunk(0x702, chunk(0x703, struct.pack('<If', len(subs), 3.4e38)) + b''.join(subs), True)
    return bones + b''.join(meshes) + chunk(0x700, chunk(0x701, struct.pack('<II16s16s', 0x00010000, 1, name16(name), name16(name))) + lod, True)


# ------------------------------------------------------------------------------------------------- the data
def key(lm):
    """The building's own number: of what it is made of and of VERSION, the same on every computer."""
    body = {k: v for k, v in lm.items() if k not in ('code', 'value')}
    return f'{zlib.crc32(f"{VERSION}{json.dumps(body, sort_keys=True)}".encode()):08X}'


def load():
    """The hand-made ones."""
    try:
        with open(DATA, encoding='utf-8') as f:
            out = json.load(f)['landmarks']
    except (OSError, ValueError, KeyError):
        return []
    for lm in out:
        lm['code'] = key(lm)
    return out


def to_data(elements):
    """OpenStreetMap's ways -> landmarks.json's entries: the box round the whole, everything in its own metres."""
    import worldgrid
    ways = {e['id']: e for e in elements if e.get('geometry')}
    out = []
    for key, r in RECIPES.items():
        ids = r['parts'] + r['outline']
        missing = [i for i in ids if i not in ways]
        if missing:
            raise SystemExit(f'{key}: OpenStreetMap has no way {missing}')
        all_pts = [(p['lat'], p['lon']) for i in ids for p in ways[i]['geometry']]
        g = worldgrid.WorldGrid(sum(p[0] for p in all_pts) / len(all_pts), sum(p[1] for p in all_pts) / len(all_pts))

        def metres(lat, lon):
            x, y = g.to_units(lat, lon)
            return float(x) / g.upm, float(y) / g.upm
        e = {k: r[k] for k in ('name', 'health', 'wall', 'roof', 'colour', 'roof_colour', 'extra') if k in r}
        e['key'] = key
        if key == 'UFO':
            a, b = (metres(*p) for p in r['axis'])
            th = math.atan2(b[1] - a[1], b[0] - a[0])
            e['half'], e['foot'] = 18.0, 18.0               # the legs, each side of the deck's middle (the deck is 28 m wide)
            c, s = math.cos(th), math.sin(th)
            cx, cy = a[0] + r['feet'] * c + e['foot'] * s, a[1] + r['feet'] * s - e['foot'] * c      # the eastern foot
            e['deck_up'] = r['deck_up']
            e['box'] = [7.5, 5.2, 95.0]                     # the foot alone: what drives goes between the legs
        else:
            ring_pts = [metres(p['lat'], p['lon']) for i in ids for p in ways[i]['geometry']]
            cx, cy, L, W, th = min_rect(ring_pts)
            e['box'] = [round(L, 2), round(W, 2), 0.0]
        lat, lon = g.from_units(cx * g.upm, cy * g.upm)
        e['lat'], e['lon'], e['angle'] = round(float(lat), 7), round(float(lon), 7), round(th, 5)
        c, s = math.cos(th), math.sin(th)

        def local(way):
            ps = [metres(p['lat'], p['lon']) for p in ways[way]['geometry']]
            return [[round((x - cx) * c + (y - cy) * s, 2), round(-(x - cx) * s + (y - cy) * c, 2)] for x, y in ps]
        keep = ('height', 'min_height', 'building:levels', 'building:min_level', 'building:colour', 'roof:shape', 'roof:height',
                'roof:levels', 'roof:colour', 'roof:orientation')
        e['parts'] = [dict(way=i, ring=local(i), tags={k: v for k, v in {**ways[i]['tags'], **r.get('set', {}).get(i, {})}.items() if k in keep})
                      for i in r['parts']]
        e['outline'] = [local(i) for i in r['outline']]
        if key != 'UFO':
            e['box'][2] = r.get('tall') or round(max(number(p['tags'].get('height'), FLOOR * number(p['tags'].get('building:levels'), 1)) for p in e['parts']), 1)
        out.append(e)
    return out


def fetch(source=''):
    ids = sorted({i for r in RECIPES.values() for i in r['parts'] + r['outline']})
    if source:
        elements = []
        for path in source.split(','):
            with open(path, encoding='utf-8') as f:
                elements += json.load(f)['elements']
    else:
        import sources
        net = sources.Net()
        q = f'[out:json][timeout:60];way(id:{",".join(map(str, ids))});out tags geom;'
        elements = None
        for url in sources.OVERPASS:
            try:
                raw = net.get(url, timeout=90, params={'data': q})
                elements = json.loads(raw)['elements']
                break
            except Exception as ex:
                print(f'{url}: {ex!r}')
        if elements is None:
            raise SystemExit('no Overpass server answered')
    data = dict(source='Parts of buildings: (c) OpenStreetMap contributors, Open Database License (ODbL), openstreetmap.org/copyright',
                landmarks=to_data(elements))
    with open(DATA, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=None, separators=(',', ':'))
    print(f'{DATA}: {len(data["landmarks"])} landmarks, {os.path.getsize(DATA) / 1024:.0f} KB')


def template(lm):
    return f'EARTH_LM_{lm["code"]}'


INI_HEAD = """
; ZeroHourEarth 12/12/2026 - THE REAL BUILDINGS of this place (HANDOFF/LANDMARKS.md), written by worldserver/landmarks.py when the
; place was opened. Each is the game's EuroHighrise with another look, box and health (a map.ini takes modules only as
; ReplaceModule); soldiers go in as into the original. Map data (c) OpenStreetMap contributors, ODbL.
"""

INI_ONE = """
ObjectReskin {name} EuroHighrise
End

Object {name}
  {label}KindOf = STRUCTURE SELECTABLE IMMOBILE AIRCRAFT_PATH_AROUND
  {garrison}ReplaceModule ModuleTag_01
    Draw = W3DModelDraw ModuleTag_EARTH_Look
      OkToChangeModelColor = No
      ConditionState = NONE
        Model = {model}
      End
      ConditionState = REALLYDAMAGED
        Model = {model}E
      End
      ConditionState = RUBBLE
        Model = {model}E
      End
      ConditionState = POST_COLLAPSE
        Model = {model}R
      End
    End
  End
  ReplaceModule ModuleTag_02
    Body = StructureBody ModuleTag_EARTH_Body
      MaxHealth = {health}.0
      InitialHealth = {health}.0
    End
  End
  Geometry = BOX
  GeometryMajorRadius = {major:.1f}
  GeometryMinorRadius = {minor:.1f}
  GeometryHeight = {height:.1f}
  GeometryIsSmall = No
  Shadow = SHADOW_VOLUME
End
"""


def plain(text):
    """A name in the letters the game's string files hold."""
    text = text.translate(str.maketrans({'ł': 'l', 'Ł': 'L', 'ß': 'ss', 'ø': 'o', 'Ø': 'O', 'đ': 'd', 'Đ': 'D', 'æ': 'ae', 'ı': 'i', '’': "'",
                                         '“': "'", '”': "'", '"': "'", '–': '-', '—': '-', '\\': '/', '%': ''}))
    return ' '.join(unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().split()).strip(" -,.;'()/")


def objects_ini(entries):
    """The game objects of these buildings, for the place's map.ini."""
    text = INI_HEAD if entries else ''
    for lm in entries:
        L, W, H = lm['box']
        text += INI_ONE.format(name=template(lm), model=f'ZL{lm["code"]}', health=lm['health'], major=L * UPM / 2, minor=W * UPM / 2,
                               height=H * UPM, garrison='' if enterable(lm) else 'RemoveModule ModuleTag_03\n  ',
                               label=f'DisplayName = EARTH:LM_{lm["code"]}\n  ' if len(plain(lm['name'])) > 2 else '')
    return text


def strings(entries):
    """Their names, for the place's map.str."""
    return ''.join(f'EARTH:LM_{lm["code"]}\n"{plain(lm["name"])}"\nEND\n\n' for lm in entries if len(plain(lm['name'])) > 2)


def write(path, data):
    """Whole or not at all; another process may be writing the very same."""
    part = f'{path}.{os.getpid()}.part'
    with open(part, 'wb') as f:
        f.write(data)
    try:
        os.replace(part, path)
    except OSError:
        os.unlink(part)
        if not os.path.isfile(path):
            raise


def files(lm):
    return [f'ZL{lm["code"]}{suffix}.w3d' for suffix in ('', 'E', 'R')] + [f'ZL{lm["code"]}F.far']


def make(art, lm):
    """One building's models and the textures they need that are not there yet -> its triangles. (Runs in the worker processes.)"""
    import io
    import farmodels
    whole, (*names, far) = build(lm), files(lm)
    heap, points = rubble(lm, whole), fire_points(lm) if enterable(lm) else ()
    for (model, dead, bones), name in zip(((whole, False, points), (whole, True, points), (heap, True, ())), names):
        for mat in model.parts:
            path = os.path.join(art, 'Textures', texture_name(mat, dead))
            if not os.path.isfile(path):
                im = texture(*mat)
                im = burnt(im, zlib.crc32(mat[0].encode())) if dead and mat[0] != 'rubble' else im
                b = io.BytesIO()
                (im if im.mode == 'RGBA' else im.convert('RGB')).save(b, 'TGA')
                write(path, b.getvalue())
        if not os.path.isfile(os.path.join(art, 'W3D', name)):         # (its name is of what is in it: key())
            write(os.path.join(art, 'W3D', name), w3d(name[:-4], model, dead, bones))
    write(os.path.join(art, 'W3D', far), farmodels.pack(art, whole, heap))          # its light body, for where it is no object
    return sum(len(t) for _, t in whole.parts.values())


KEEP_MB = 900           # of models and their textures on disk: past it those of the places not opened for the longest time go


def prune(art, mine):
    """Past KEEP_MB: the oldest models but `mine`, to two thirds of it, and the textures no model left names."""
    def there(folder, start):
        return {e.path: (e.stat().st_mtime, e.stat().st_size) for e in os.scandir(os.path.join(art, folder)) if e.name.startswith(start)}
    models, textures = there('W3D', 'ZL'), there('Textures', 'zl')
    total = sum(size for _, size in (*models.values(), *textures.values()))
    if total < KEEP_MB * 2 ** 20:
        return
    share = sum(size for _, size in models.values()) / total
    left = total
    for path in sorted(models, key=lambda k: models[k][0]):
        if left < KEEP_MB * 2 ** 20 * 2 / 3:
            break
        if os.path.basename(path) not in mine:
            try:
                os.unlink(path)
                left -= models.pop(path)[1] / share         # (its textures go with it, about as many as it has of the models)
            except OSError:
                pass
    named = set()
    for path in models:
        try:
            with open(path, 'rb') as f:
                named.update(re.findall(rb'zl\d+_[a-z]+_[0-9a-z_]*\.tga', f.read()))
        except OSError:
            return
    for path in textures:
        if os.path.basename(path).encode('ascii') not in named:
            try:
                os.unlink(path)
            except OSError:
                pass


def ensure(root, entries, log=print, share=None, doing=None):
    """These buildings' models and textures are in the staged game/. share(fn, jobs, done): LivePool's, the work on several
    cores. A building that can not be made stands there unseen - so what goes wrong is said, not refused."""
    art = os.path.join(root, 'game', 'Art')
    if not os.path.isdir(os.path.join(root, 'game')):
        return False
    models = os.path.join(art, 'W3D')
    try:
        os.makedirs(models, exist_ok=True)
        os.makedirs(os.path.join(art, 'Textures'), exist_ok=True)
        there = {e.name: (e.stat().st_mtime, e.stat().st_size) for e in os.scandir(models) if e.name.startswith('ZL')}
    except OSError as ex:
        log(f'landmarks: the models could not be written ({ex!r})')
        return False
    missing = [lm for lm in entries if any(name not in there for name in files(lm))]
    t = time.perf_counter()
    if missing:
        def done(n):
            if doing is not None:
                doing(f'modelling the real buildings: {n} of {len(missing)}')
        done(0)
        tris = share(make, [(art, lm) for lm in missing], done) if share is not None and len(missing) > 3 else None
        if tris is None:
            tris = []
            for n, lm in enumerate(missing):
                try:
                    tris.append(make(art, lm))
                except Exception as ex:                     # (one odd outline must not cost the place its other buildings)
                    log(f'landmarks: {lm["name"] or lm["code"]}: no model ({ex!r})')
                done(n + 1)
        log(f'landmarks: {len(missing)} models made ({sum(tris)} triangles) in {time.perf_counter() - t:.1f} s')
    now, mine = time.time(), {name for lm in entries for name in files(lm)}
    for name in mine & there.keys():
        if now - there[name][0] > 86400:
            try:
                os.utime(os.path.join(models, name))
            except OSError:
                pass
    prune(art, mine)
    return True


# ------------------------------------------------------------------------------------------------- a look at them
def view(lm, path, turn=0.6, tilt=0.42, size=(1100, 800), model=None, dead=False, tex_image=None):
    """A picture of a model as the game's camera would see it (a plain z-buffer, the textures and one sun)."""
    m = model or build(lm)
    W, H = size
    out, depth = np.ones((H, W, 3)) * (150, 170, 190), np.full((H, W), 1e9)
    allp = np.array([v[:3] for verts, _ in m.parts.values() for v in verts])
    allp = allp[allp[:, 2] > -0.5] if len(allp) else allp
    ct, st, ci, si = math.cos(turn), math.sin(turn), math.cos(tilt), math.sin(tilt)

    def eye(p):
        x, y = p[..., 0] * ct - p[..., 1] * st, p[..., 0] * st + p[..., 1] * ct
        return np.stack([x, p[..., 2] * ci + y * si, y * ci - p[..., 2] * si], -1)
    e = eye(allp)
    lo, hi = e.min(0), e.max(0)
    k = 0.92 * min(W / (hi[0] - lo[0]), H / (hi[1] - lo[1]))
    ox, oy = W / 2 - k * (lo[0] + hi[0]) / 2, H / 2 + k * (lo[1] + hi[1]) / 2
    sun = np.array([-0.45, -0.55, 0.70])
    for mat, (verts, tris) in m.parts.items():
        im = tex_image(mat) if tex_image is not None else texture(*mat)
        im = burnt(im, 1) if dead else im
        holes = np.asarray(im.getchannel('A')) > 96 if im.mode == 'RGBA' else None
        tex = np.asarray(im.convert('RGB'), float)
        v = np.array(verts)
        s = eye(v[:, :3])
        sx, sy = s[:, 0] * k + ox, oy - s[:, 1] * k
        for a, b, c in tris:
            det = (sx[b] - sx[a]) * (sy[c] - sy[a]) - (sx[c] - sx[a]) * (sy[b] - sy[a])
            if det >= -1e-9 and not (holes is not None and det > 1e-9):                                # (the back of a face: the game does not draw it either)
                continue
            x0, x1 = int(max(0, min(sx[a], sx[b], sx[c]))), int(min(W - 1, max(sx[a], sx[b], sx[c]) + 1))
            y0, y1 = int(max(0, min(sy[a], sy[b], sy[c]))), int(min(H - 1, max(sy[a], sy[b], sy[c]) + 1))
            if x1 < x0 or y1 < y0:
                continue
            X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5)
            wb = ((X - sx[a]) * (sy[c] - sy[a]) - (sx[c] - sx[a]) * (Y - sy[a])) / det
            wc = ((sx[b] - sx[a]) * (Y - sy[a]) - (X - sx[a]) * (sy[b] - sy[a])) / det
            wa = 1 - wb - wc
            z = wa * s[a, 2] + wb * s[b, 2] + wc * s[c, 2]
            inside = (wa >= -1e-6) & (wb >= -1e-6) & (wc >= -1e-6) & (z < depth[y0:y1 + 1, x0:x1 + 1])
            if not inside.any():
                continue
            u = (wa * v[a, 6] + wb * v[b, 6] + wc * v[c, 6])[inside]
            w = (wa * v[a, 7] + wb * v[b, 7] + wc * v[c, 7])[inside]
            light = 0.45 + 0.65 * max(0.0, float(v[a, 3:6] @ sun))
            ty, tx = ((1 - w % 1) * (TEX - 1)).astype(int), ((u % 1) * (TEX - 1)).astype(int)
            if holes is not None:
                solid = holes[ty, tx]
                inside[inside] = solid
                ty, tx = ty[solid], tx[solid]
            out[y0:y1 + 1, x0:x1 + 1][inside] = np.clip(tex[ty, tx] * light, 0, 255)
            depth[y0:y1 + 1, x0:x1 + 1][inside] = z[inside]
    Image.fromarray(out.astype(np.uint8)).save(path)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--fetch', action='store_true')
    ap.add_argument('--source', default='', help='with --fetch: files of Overpass answers instead of the network')
    ap.add_argument('--view', default='')
    ap.add_argument('place', nargs='*', type=float, help='with --view: LAT LON [how many]')
    a = ap.parse_args()
    if a.fetch:
        fetch(a.source)
    if a.view:
        os.makedirs(a.view, exist_ok=True)
        shown = load()
        if len(a.place) >= 2:
            import realbuildings
            import world as world_mod
            import worldgrid
            w = world_mod.World(os.path.normpath(os.path.join(HERE, '..')))
            shown = [e for e in realbuildings.around(w, worldgrid.WorldGrid(*worldgrid.snap_anchor(*a.place[:2]))) if 'solid' in e]
            shown = shown[:int(a.place[2]) if len(a.place) > 2 else 20]
        for one in shown:
            built = build(one)
            print(one['code'], plain(one['name']), one.get('kind', ''), 'box', one['box'], 'triangles', sum(len(t) for _, t in built.parts.values()),
                  'materials', len(built.parts))
            view(one, os.path.join(a.view, f'{one["code"]}.png'), model=built)
            view(one, os.path.join(a.view, f'{one["code"]}_2.png'), turn=0.6 + math.pi, tilt=0.25, model=built)
            view(one, os.path.join(a.view, f'{one["code"]}_R.png'), model=rubble(one, built), dead=True)
