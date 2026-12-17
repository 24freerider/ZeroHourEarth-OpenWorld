"""One bridge, one height (13/12/2026, the owner: "you know where it starts and where it ends").

A region of chunks sees only 180 m round itself, so each made a long viaduct's deck anew: other ends, other heights,
another id. Here the whole bridge - every way of it, across the map's tiles - is put together once, from the tiles and
the elevation model alone, never from a region: every region gets the same deck.

The deck: from the road's level at one end to its level at the other, as straight as it goes, lifted only over what it
must clear (roads, railways, water, a ridge too high to cut through). The idea of solving a whole chain once and pinning
its abutments is BeamNG.Earth's (MIT); the code is our own.

XY in world units (grid.upm a metre), heights in metres."""
import hashlib
import math
import struct
import threading
from collections import OrderedDict
from types import SimpleNamespace

import numpy as np

import bridges
import geo
import landmarks
import overpasses
import worlddata
from worldgrid import CELL_UNITS

STEP = 5.0                  # units between a deck's samples
JOIN = 6.0                  # units: two ways' ends this near are one point (tiles round them apart)
LONGEST_M = 12000.0         # a chain is cut here
PIECE_M = 480.0             # a deck's bodies: at most about this long, cut at piers
CUT_M = 5.0                 # ground up to this much over the deck's line is cut away, not climbed
GRADE, GRADE_LINK = 0.05, 0.08
SMOOTH_M = 90.0             # the length a change of grade is spread over
SOFT_RISE_M = 2.5           # a river's shipping clearance may raise the deck's ends by this much only
CLEAR_ROAD, CLEAR_RAIL, CLEAR_RIVER, CLEAR_BROOK, CLEAR_PATH = 7.0, 8.0, 8.0, 2.0, 3.5
PATHS = ('path', 'footway', 'path_paved', 'cycleway', 'pedestrian', 'track', 'track_gravel', 'track_paved')
KEEP = 400


def _class(r):
    return 0 if r.kind in overpasses.RAIL else 1 if r.kind in worlddata.DRIVABLE else 2


def _road_key(r):
    a, b = (tuple(np.rint(p).astype(np.int64).tolist()) for p in (r.pts[0], r.pts[-1]))
    return (min(a, b), max(a, b), r.kind, len(r.pts))


def _off_line(p, q):
    """The distance of a point from a polyline."""
    a, d = p[:-1], np.diff(p, axis=0)
    t = np.clip(np.sum((q - a) * d, axis=1) / np.maximum(np.sum(d * d, axis=1), 1e-9), 0.0, 1.0)
    return float(np.sqrt(np.min(np.sum((a + t[:, None] * d - q) ** 2, axis=1))))


def _inside(x, y, rings):
    """Even-odd over all rings of a polygon, for arrays of points."""
    odd = np.zeros(x.shape, bool)
    for r in rings:
        r = np.asarray(r, float)
        a, b = r, np.roll(r, -1, axis=0)
        for (ax, ay), (bx, by) in zip(a, b):
            if ay == by:
                continue
            hit = (ay > y) != (by > y)
            if hit.any():
                odd ^= hit & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return odd


def _upper_hull(s, z):
    """The lowest line over every (s, z) that never dips: a string pulled over them."""
    keep = []
    for i in range(len(s)):
        while len(keep) > 1:
            a, b = keep[-2], keep[-1]
            if (z[b] - z[a]) * (s[i] - s[a]) <= (z[i] - z[a]) * (s[b] - s[a]):
                keep.pop()
            else:
                break
        keep.append(i)
    return np.interp(s, s[keep], z[keep])


class Chain:
    def __init__(self, pts, members):
        self.pts, self.members = pts, members
        self.key = tuple(sorted(_road_key(r) for r in members))
        seg = [float(np.hypot(*np.diff(r.pts, axis=0).T).sum()) for r in members]
        self.length = sum(seg)
        kinds = {}
        for r, w in zip(members, seg):
            kinds[(r.kind, r.link)] = kinds.get((r.kind, r.link), 0.0) + w
        top = max(sorted(kinds), key=lambda k: kinds[k])
        self.main = next(r for r in members if (r.kind, r.link) == top)
        self.layer = sum((1 if r.layer is None else r.layer) * w for r, w in zip(members, seg)) / max(self.length, 1e-6)
        self.cls = _class(self.main)
        self.width = max(r.width for r in members)
        self.bbox = (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())


class Corridors:
    """Of one session's generator. Thread safe: one solve at a time (a deck may need the one it crosses)."""

    def __init__(self, gen):
        self.gen, self.grid, self.data = gen, gen.grid, gen.data
        self.lock = threading.RLock()
        self.chains = OrderedDict()             # road key -> Chain
        self.decks = OrderedDict()              # deck key -> spec
        self.levels = {}
        self.alone = {}                         # chain key -> the levels of its ends
        self.solving = set()
        self.ok = True                          # False: a tile was not there, what was made must not be kept

    # ---- the map
    def _tiles(self, x0, y0, x1, y1):
        out = []
        for t in self.data._tile_range(x0, y0, x1, y1):
            td = self.data.tile(*t)
            if not td.ok:
                self.ok = False
            out.append(td)
        return out

    def _tiles_along(self, line, pad):
        """Every tile within pad of a line, each once (not of its whole box: a long diagonal would read dozens)."""
        keys = []
        step = max(1, len(line) // 400)
        for x, y in np.vstack((line[::step], line[-1:])):
            for t in self.data._tile_range(x - pad, y - pad, x + pad, y + pad):
                if t not in keys:
                    keys.append(t)
        out = []
        for t in sorted(keys):
            td = self.data.tile(*t)
            if not td.ok:
                self.ok = False
            out.append(td)
        return out

    def level(self, x, y):
        """The level a road on the ground has there: the same smoothing of the elevation as _Region.Eroad."""
        i, j = int(math.floor(x / CELL_UNITS)), int(math.floor(y / CELL_UNITS))
        k = (round(x), round(y))
        if k not in self.levels:
            if len(self.levels) > 20000:
                self.levels.clear()
            r = 18
            gx, gy = np.meshgrid((i + np.arange(-r, r + 1)) * CELL_UNITS, (j + np.arange(-r, r + 1)) * CELL_UNITS)
            E = self.gen.dem.sample(*self.grid.from_units(gx, gy), self.gen.demz).astype(np.float64)
            E = geo.blur(np.maximum(E, -430.0), 7)
            u, v = x / CELL_UNITS - i, y / CELL_UNITS - j
            q = E[r:r + 2, r:r + 2]
            self.levels[k] = float((q[0, 0] * (1 - u) + q[0, 1] * u) * (1 - v) + (q[1, 0] * (1 - u) + q[1, 1] * u) * v)
        return self.levels[k]

    # ---- chains
    def _near_ends(self, p, cls):
        out = []
        for td in self._tiles(p[0] - JOIN, p[1] - JOIN, p[0] + JOIN, p[1] + JOIN):
            for r in td.roads:
                if not r.bridge or _class(r) != cls or len(r.pts) < 2:
                    continue
                for e in (0, -1):
                    if math.hypot(r.pts[e][0] - p[0], r.pts[e][1] - p[1]) <= JOIN:
                        out.append((r, e))
        return out

    def _next(self, r, e):
        """The way that goes on from end e of r, or None: the straightest, a ramp only where nothing else goes on."""
        tip, inner = r.pts[e], r.pts[1 if e == 0 else -2]
        d = (tip - inner) / max(math.hypot(*(tip - inner)), 1e-9)
        me, best = _road_key(r), None
        for q, f in self._near_ends(tip, _class(r)):
            k = _road_key(q)
            if k == me:
                continue
            v = q.pts[1 if f == 0 else -2] - q.pts[f]
            cs = float(d @ v) / max(math.hypot(*v), 1e-9)
            if cs <= 0.3:
                continue
            score = (round(cs + (0.5 if q.link == r.link else 0.0), 6), k)
            if best is None or score > best[0]:
                best = (score, q, f)
        return best

    def chain(self, r):
        """The whole bridge r is a way of. Two ways are joined only when each is the other's best continuation, so it is
        the same chain whichever of them is asked for."""
        with self.lock:
            k0 = _road_key(r)
            got = self.chains.get(k0)
            if got is not None:
                self.chains.move_to_end(k0)
                return got
            parts, seen = [(r, False)], {k0}                   # (way, turned round)
            total = float(np.hypot(*np.diff(r.pts, axis=0).T).sum())
            for front in (False, True):
                while total < LONGEST_M * self.grid.upm:
                    way, turned = parts[0] if front else parts[-1]
                    e = (-1 if turned else 0) if front else (0 if turned else -1)     # its open end
                    nxt = self._next(way, e)
                    if nxt is None or nxt[0][1] in seen:
                        break
                    _, q, f = nxt
                    back = self._next(q, f)
                    if back is None or back[0][1] != _road_key(way):
                        break
                    seen.add(nxt[0][1])
                    total += float(np.hypot(*np.diff(q.pts, axis=0).T).sum())
                    if front:
                        parts.insert(0, (q, f == 0))
                    else:
                        parts.append((q, f != 0))
            pts = []
            for way, turned in parts:
                p = way.pts[::-1] if turned else way.pts
                pts.append(p if not pts else p[1:])
            pts = np.vstack(pts)
            if tuple(np.rint(pts[-1])) < tuple(np.rint(pts[0])):
                pts, parts = pts[::-1], parts[::-1]
            out = Chain(pts, [w for w, _ in parts])
            if self.ok:
                for w in out.members:
                    self.chains[_road_key(w)] = out
                while len(self.chains) > 4 * KEEP:
                    self.chains.popitem(last=False)
            return out

    def attached(self, c):
        """{0 or -1: (chain, point)}: the ends of c that lie on another bridge - a fork up in the air. Where two bridges
        only end at one point, the lesser of them takes the level of the other."""
        def rank(q):
            return q.main.link, -q.length, q.key
        out = {}
        for e in (0, -1):
            tip = c.pts[e]
            for td in self._tiles(tip[0] - 2 * JOIN, tip[1] - 2 * JOIN, tip[0] + 2 * JOIN, tip[1] + 2 * JOIN):
                for r in td.roads:
                    if not r.bridge or _class(r) != c.cls or _road_key(r) in [_road_key(m) for m in c.members]:
                        continue
                    # (the point they share may be gone from the longer one: the tiles' lines are thinned)
                    if _off_line(r.pts, tip) > 2 * JOIN:
                        continue
                    o = self.chain(r)
                    if o.key != c.key and (min(math.hypot(*(o.pts[k] - tip)) for k in (0, -1)) > JOIN or rank(o) < rank(c)):
                        if e not in out or rank(o) < rank(out[e][0]):
                            out[e] = (o, tip)
        return out

    def _end_level(self, c, e):
        """The road's level at an end; the two ways of one motorway have the same there (the elevation between them is
        noise, or the hillside both were cut into)."""
        z = self.level(*c.pts[e])
        if c.cls != 1 or c.main.link or c.main.kind not in overpasses.FAST:
            return z
        got = self._twin(c, e)
        if got is None:
            return z
        o, f = got
        back = self._twin(o, f)
        if back is None or back[0].key != c.key or back[1] != e:
            return z
        return (z + self.level(*o.pts[f])) / 2

    def _twin(self, c, e):
        reach = 45.0 * self.grid.upm
        tip = c.pts[e]
        axis = c.pts[-1] - c.pts[0]
        axis = axis / max(math.hypot(*axis), 1e-9)
        best = None
        for td in self._tiles(tip[0] - reach, tip[1] - reach, tip[0] + reach, tip[1] + reach):
            for r in td.roads:
                if not r.bridge or r.link or r.kind != c.main.kind:
                    continue
                if min(math.hypot(*(r.pts[k] - tip)) for k in (0, -1)) > reach:
                    continue
                o = self.chain(r)
                if o.key == c.key:
                    continue
                f = min((0, -1), key=lambda k: math.hypot(*(o.pts[k] - tip)))
                d = math.hypot(*(o.pts[f] - tip))
                v = o.pts[-1] - o.pts[0]
                if d > reach or abs(float(v @ axis)) < .9 * math.hypot(*v) or not .6 < o.length / c.length < 1.7:
                    continue
                if best is None or (d, o.key) < best[0]:
                    best = ((d, o.key), o, f)
        return None if best is None else best[1:]

    def with_forks(self, chains):
        """The chains and those that meet them in the air: a deck's railings are open where a ramp leaves it."""
        out = OrderedDict((c.key, c) for c in chains)
        # tracks and footways side by side become one deck: all of them, not those this region sees
        todo = [c for c in chains if c.cls != 1]
        while todo:
            c = todo.pop()
            pad = 15.0 * self.grid.upm
            line = _dense(c.pts, 40.0)
            for td in self._tiles_along(c.pts, pad):
                for r in td.roads:
                    if (not r.bridge or _class(r) != c.cls or r.bbox[2] < c.bbox[0] - pad or r.bbox[0] > c.bbox[2] + pad or
                            r.bbox[3] < c.bbox[1] - pad or r.bbox[1] > c.bbox[3] + pad):
                        continue
                    if _beside(r.pts, line, pad + 20.0):
                        o = self.chain(r)
                        if o.key not in out:
                            out[o.key] = o
                            todo.append(o)
        for c in list(out.values()):
            for o, _ in self.attached(c).values():
                out.setdefault(o.key, o)
            for td in self._tiles_along(c.pts, JOIN):
                for r in td.roads:
                    if not r.bridge or _class(r) != c.cls:
                        continue
                    for tip in (r.pts[0], r.pts[-1]):
                        if np.min(np.sum((c.pts - tip) ** 2, axis=1)) <= JOIN ** 2:
                            o = self.chain(r)
                            if o.key not in out and any(a.key == c.key for a, _ in self.attached(o).values()):
                                out[o.key] = o
                            break
        return [out[k] for k in sorted(out)]

    def _order(self, c):
        """Lower decks first: the map's layer, then the level of the ends."""
        ends = sorted(tuple(np.rint(p).astype(int).tolist()) for p in (c.pts[0], c.pts[-1]))
        return (round(c.layer, 3), round((self.level(*c.pts[0]) + self.level(*c.pts[-1])) / 2, 2), int(c.main.link), c.width, ends)

    # ---- a deck
    def plain(self, c):
        """The deck of a chain on its own line."""
        return self.deck(c, _dense(c.pts, 20.0), c.members, c.width)

    def deck(self, c, line, members, width):
        """The finished deck along `line` (c's own, or beside it): pts, z, support, id ... Never changed by its users."""
        with self.lock:
            key = (c.key, round(float(width), 1), tuple(np.rint(line[0]).tolist()), len(line))
            got = self.decks.get(key)
            if got is not None:
                self.decks.move_to_end(key)
                return got
            if c.key in self.solving:
                return None                                    # two decks, each over the other: the ground decides
            self.solving.add(c.key)
            clean = self.ok
            try:
                spec = self._solve(c, line, members, width)
            finally:
                self.solving.discard(c.key)
            if clean and self.ok and spec is not None:
                self.decks[key] = spec
                while len(self.decks) > KEEP:
                    self.decks.popitem(last=False)
            return spec

    def _ends_alone(self, c):
        """The levels of a chain's two ends as it alone needs them."""
        if c.key not in self.alone:
            got = self._solve(c, _dense(c.pts, 20.0), c.members, c.width, True)
            if not self.ok or got is None:
                return got
            if len(self.alone) > 4 * KEEP:
                self.alone.clear()
            self.alone[c.key] = got
        return self.alone[c.key]

    def _solve(self, c, pts, members, width, alone=False):
        grid, upm = self.grid, self.grid.upm
        seg = np.hypot(*np.diff(pts, axis=0).T)
        L = float(seg.sum())
        if L < 8.0:
            return None
        s_cum = np.r_[0.0, np.cumsum(seg)]
        ss = np.linspace(0.0, L, max(2, int(L / STEP) + 1))
        xs, ys = np.interp(ss, s_cum, pts[:, 0]), np.interp(ss, s_cum, pts[:, 1])
        axis = np.stack([xs, ys], 1)
        main = min(members, key=lambda m: m.rank)
        link = c.main.link
        rail = c.cls == 0
        # the ends: the road's own level, or the deck they fork from
        held = {}
        for e, (other, tip) in self.attached(c).items():
            o = self.plain(other)
            if o is not None:
                held[e] = float(o['z'][np.argmin(np.sum((o['pts'] - tip) ** 2, axis=1))])
        za = held[0] if 0 in held else self._end_level(c, 0)
        zb = held[-1] if -1 in held else self._end_level(c, -1)
        chord = za + (zb - za) * ss / L
        raw = self.gen.dem.sample(*grid.from_units(xs, ys), self.gen.demz).astype(np.float64)
        ground = _mean(np.maximum(raw, -430.0), int(30 * upm / STEP))
        edge = np.minimum(ss, L - ss) / upm                    # m from the nearer end
        hard = np.full(len(ss), -1e9)
        soft = np.full(len(ss), -1e9)
        # a ridge: cut up to CUT_M deep, past that the deck climbs it
        inner = edge > 12.0
        hard[inner] = (ground - CUT_M)[inner]
        tiles = self._tiles_along(pts, 60.0)
        box = (xs.min(), ys.min(), xs.max(), ys.max())
        # water
        wet = np.zeros(len(ss), bool)
        for td in tiles:
            for a in td.water:
                if a.bbox[2] < box[0] or a.bbox[0] > box[2] or a.bbox[3] < box[1] or a.bbox[1] > box[3]:
                    continue
                near = (xs >= a.bbox[0]) & (xs <= a.bbox[2]) & (ys >= a.bbox[1]) & (ys <= a.bbox[3]) & ~wet
                if near.any():
                    wet[near] = _inside(xs[near], ys[near], a.rings)
        big = False
        for a, b in _runs(wet):
            level = float(raw[a:b].min())
            wide = (b - a) * STEP / upm > 30.0
            big |= wide
            soft[a:b] = np.maximum(soft[a:b], level + (CLEAR_RIVER if wide else CLEAR_BROOK))
            hard[a:b] = np.maximum(hard[a:b], level + 1.5)
        for td in tiles:
            for w in td.waterlines:
                if w.bbox[2] < box[0] or w.bbox[0] > box[2] or w.bbox[3] < box[1] or w.bbox[1] > box[3]:
                    continue
                for X in overpasses.crossings(pts, w.pts):
                    k = int(np.argmin((xs - X[0]) ** 2 + (ys - X[1]) ** 2))
                    near = abs(ss - ss[k]) <= 3 * upm
                    soft[near] = np.maximum(soft[near], raw[k] + CLEAR_BROOK)
        # the roads and the decks under it
        crossings, low, lower = [], [], []
        mine = {_road_key(m) for m in members}
        pad = width + 40.0
        order = self._order(c)
        done = set()
        for td in tiles:
            for r in td.roads:
                if r.bbox[2] < box[0] - pad or r.bbox[0] > box[2] + pad or r.bbox[3] < box[1] - pad or r.bbox[1] > box[3] + pad:
                    continue
                if not r.bridge:
                    low.append(r)
                    for X in overpasses.crossings(pts, r.pts):
                        k = int(np.argmin((xs - X[0]) ** 2 + (ys - X[1]) ** 2))
                        if edge[k] < 2.5:
                            continue                           # the road the bridge starts from
                        clear = CLEAR_RAIL if r.kind in overpasses.RAIL else CLEAR_PATH if r.kind in PATHS else CLEAR_ROAD
                        near = abs(ss - ss[k]) <= .5 * r.width + upm
                        hard[near] = np.maximum(hard[near], self.level(*X) + clear)
                        crossings.append((X, r))
                    continue
                if _road_key(r) in mine:
                    continue
                o = self.chain(r)
                if o.key == c.key or o.key in done:
                    continue
                done.add(o.key)
                if not self._order(o) < order:
                    continue
                hits = overpasses.crossings(pts, o.pts)
                tips = [t for q, t in list(self.attached(o).values()) + list(self.attached(c).values()) if q.key in (c.key, o.key)]
                if tips:
                    hits = [X for X in hits if min(np.linalg.norm(X - t) for t in tips) > 12 * upm]
                if not hits:
                    continue
                spec = self.plain(o)
                if spec is None or spec.get('culvert'):
                    continue
                road = SimpleNamespace(pts=o.pts, width=spec['width'], spec=spec, kind=o.main.kind, bbox=o.bbox)
                lower.append(road)
                for X in hits:
                    k = int(np.argmin((xs - X[0]) ** 2 + (ys - X[1]) ** 2))
                    overpasses.raise_above(hard, xs, ys, ss, k, road, width,
                                           (CLEAR_RAIL if o.cls == 0 else CLEAR_ROAD) + .25, upm)
        culvert = not crossings and not lower and not held and not big and L < 100.0 and not rail
        # its ends raised for what lies near them, at the grade a road climbs
        g = (GRADE_LINK if link else GRADE) / upm
        for e, at in ((0, ss), (-1, L - ss)):
            if e in held:
                continue
            z0 = za if e == 0 else zb
            up = max(z0, float((hard - g * at).max()))
            up = max(up, min(z0 + SOFT_RISE_M, float((soft - g * at).max())))
            if e == 0:
                za = up
            else:
                zb = up
        if alone:
            return za, zb
        if c.cls == 1 and not link and c.main.kind in overpasses.FAST:
            # the other way of the motorway beside it: both as high as the one that needs more
            for e in (0, -1):
                got = None if e in held else self._twin(c, e)
                back = self._twin(*got) if got else None
                if back and back[0].key == c.key and back[1] == e and got[0].key not in self.solving:
                    other = self._ends_alone(got[0])
                    if other is not None:
                        if e == 0:
                            za = max(za, other[got[1]])
                        else:
                            zb = max(zb, other[got[1]])
        # (what the ends did not rise for, the river's clearance gives up)
        need = np.maximum(hard, np.minimum(soft, np.maximum(chord, np.minimum(za + g * ss, zb + g * (L - ss)))))
        z = self._string(ss, need, za, zb, upm)
        n = int(8 * upm / STEP)                                # (the piers' feet: under the lowest ground near them)
        floor = np.min([np.roll(np.pad(raw, n, mode='edge'), i)[n:-n] for i in range(-n, n + 1, 2)], axis=0)
        floor = np.minimum(floor, z - 2.0) - 4.0
        spec = dict(pts=axis, z=z, floor=floor, shared=True, width=float(width), rtype=main.rtype, rank=main.rank, line=pts, kind=c.main.kind, link=link,
                    bounds=box, crossings=crossings, culvert=culvert, held=held, ends=(za, zb), tmpl=None, length=L / upm,
                    surface={'TwoLane': 2, 'TwoLaneDarkDotted': 4}.get(main.rtype, 0))
        over = bool(crossings or lower) and not big
        if over and not rail and main.rtype not in ('SidewalkGray', 'DirtPath'):
            spec['tmpl'] = 'EuropeanBridgeTwoLane'
        # a cobbled bridge is an old town's (Heidelberg, Regensburg, Wuerzburg, Prague): the game's own stone bridge, which
        # it builds where a deck has no body - not over rails, its arches would stand on them
        spec['stone'] = main.kind == 'street_cobble' and not any(r.kind in overpasses.RAIL for r in lower)
        if spec['stone']:
            spec['tmpl'] = 'EuropeanBridge'
        style = (bridges.RAMP if link else bridges.MOTORWAY if c.main.kind in overpasses.FAST
                 else bridges.OVERPASS if over or held else bridges.ROAD)
        bridges.describe(grid, spec, c.main.kind, low + lower, landmarks.RECIPES['UFO']['axis'], style)
        # (decks of other widths between the same ends are not the same deck)
        key = struct.pack('<QfI', spec['bid'], float(width), len(ss))
        spec['bid'] = int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), 'little') or 1
        return spec

    def _string(self, ss, need, za, zb, upm):
        """From za to zb over every need, its changes of grade rounded."""
        L = ss[-1]
        chord = za + (zb - za) * ss / L
        want = need.copy()
        want[0], want[-1] = za, zb
        k = int(min(SMOOTH_M * upm, L / 4) / STEP) | 1
        for _ in range(4):
            z = _upper_hull(ss, np.maximum(want, np.where(np.arange(len(ss)) % (len(ss) - 1) == 0, want, -1e9)))
            if k >= 3:
                d = z - chord
                n = k // 2
                w = np.hanning(2 * n + 3)[1:-1]
                q = np.r_[-d[n:0:-1], d, -d[-2:-n - 2:-1]]     # (odd about the ends: they stay where they are)
                z = chord + np.convolve(q, w / w.sum(), mode='valid')
            short = need - z
            short[[0, -1]] = 0.0
            if short.max() < .05:
                break
            want = np.where(short > 0, want + short * 1.2, want)
            want[0], want[-1] = za, zb
        z[0], z[-1] = za, zb
        return z


def _dense(p, step):
    out = [p[:1]]
    for a, b in zip(p[:-1], p[1:]):
        k = max(1, int(math.ceil(math.hypot(*(b - a)) / step)))
        out.append(a + (b - a) * (np.arange(1, k + 1) / k)[:, None])
    return np.vstack(out)


def _beside(p, line, reach):
    """Does a way lie along a line: its middle and one end within reach of it."""
    q = np.vstack((p[:1], p[-1:], (p[len(p) // 2] + p[(len(p) - 1) // 2])[None] / 2))
    d = np.sqrt(np.min(np.sum((q[:, None] - line[None]) ** 2, axis=2), axis=1))
    return int((d <= reach).sum()) >= 2


def _mean(a, k):
    k = min(max(1, k) | 1, (len(a) - 1) | 1)
    if k < 3:
        return a
    return np.convolve(np.pad(a, k // 2, mode='edge'), np.ones(k) / k, mode='valid')


def _runs(mask):
    d = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def pieces(spec, upm):
    """A deck's bodies: cut at the piers nearest every PIECE_M, each with an id of its own. Both sides of a cut have the
    very same point, so nothing shows."""
    n = max(1, int(round(spec['length'] / PIECE_M)))
    last = len(spec['pts']) - 1
    if n == 1 or last < 4 * n or spec.get('stone'):
        return [spec]
    piers = np.flatnonzero((spec['support'] & 3) == bridges.PIER)
    cuts = [0]
    for i in range(1, n):
        at = int(round(i * last / n))
        if len(piers):
            p = int(piers[np.argmin(abs(piers - at))])
            at = p if abs(p - at) < last / n / 3 else at
        if at > cuts[-1] + 2:
            cuts.append(at)
    cuts.append(last)
    out = []
    for i, (a, b) in enumerate(zip(cuts[:-1], cuts[1:])):
        q = dict(spec)
        for k in ('pts', 'z', 'floor'):
            q[k] = spec[k][a:b + 1]
        q['support'] = spec['support'][a:b + 1].copy()
        if i:
            q['support'][0] &= ~np.uint32(3)                   # the pier is the piece's before
        key = struct.pack('<QI', spec['bid'], i)
        q['bid'] = int.from_bytes(hashlib.blake2b(key, digest_size=8).digest(), 'little') or 1
        out.append(q)
    return out
