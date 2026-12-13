"""A SKIRMISH match on a real place (12/12/2026, HANDOFF/SKIRMISH.md): where its 2 to 12 bases stand, their supply docks,
and the roads its attacks take.

The arena is fixed for the match; MARGIN chunks of the real world lie round it. arena() reads its chunks (the very ones the game will get) and
says where a base fits: level, dry, no house on it, units can drive there (Arena.mask). The menu draws that and the player
clicks the starts; suggest() picks them for him, and moves the arena when too few fit round the place (a city). compose()
makes the match of the starts: each base's level square and supply dock, and the attack paths from every other base.

The world's chunk cache stays as it is: Match.patch() levels the two sites in a chunk's payload on its way to the game (as
chunkgen.mark_destroyed marks the ruins). The match's base map (worldmap.build_match) carries the same heights, because the
game puts the command centres down before the world's own ground is laid.

    python skirmish.py LAT LON [--window 11] [--players 2] [--png FILE]      find the bases, draw them (no game needed)
"""
import argparse
import heapq
import json
import math
import os
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import chunkgen
from worldgrid import CELL_UNITS

VERSION = 5                 # of the sites' choice: stored ones of an older version are chosen again
PAD = 1040.0                # units: a base's level square (the generator's: the stock plans of all 12 armies fit in it)
# window (chunks) -> how far apart two bases should be, m (the owner, 12/12/2026: 1.1 / 1.8 / 2.1 km arenas; then bigger
# ones, 3.4 / 4.0 / 5.0 km, for 12 players). GXEarthSkirmish.cpp's kWindows are among these
TARGET_M = {7: 600.0, 9: 750.0, 11: 900.0, 13: 1300.0, 17: 1700.0, 21: 2100.0, 25: 2400.0, 31: 2800.0}
# chunks of the real world round the arena on each side (the owner, 12/12/2026: its edge lay on the bases' doorstep): drawn, not
# played on; the first 160 m stay clean, over the rest the ground runs into the satellite's picture (GXHorizon's edge band)
MARGIN = 3
MIN_APART_M = 450.0         # two starts at least (their squares and docks do not meet)
MOST = 12                   # starts of a match
SEARCH = (4, 12)            # chunks more than the window, a try each: near the place, then farther out
SEARCH_BIG = (4, 8)         # ... of the 2.7 km arena
SEARCH_HUGE = (4,)          # ... of the bigger ones (25 chunks: 33 x 33 to read)
HOUSE_GAP = 8               # cells a site keeps from every house
MAX_RELIEF_M = 13.0         # a site's ground may rise or fall this much from its middle to its edge
CLIFF = 9.8                 # units between a cell's corners: the pathfinder's cliff (PATHFIND_CLIFF_SLOPE_LIMIT_F)
K = 4                       # cells a side of a square of the route search (10 m)
DOCK, PILE = (100.0, 122.0), (32.0, 32.0)
KEEP_INCOMPLETE = 6 * 3600  # s
# the menu's picture of the arena: the ground's colours (None: every other class)
PREVIEW_GROUND = {None: (108, 122, 76), (chunkgen.G_FOREST,): (88, 110, 64), (chunkgen.G_FARM, chunkgen.G_FIELD): (136, 132, 82),
                  (chunkgen.G_DIRT, chunkgen.G_SAND): (140, 124, 92), (chunkgen.G_ROCK, chunkgen.G_CLIFF): (132, 124, 110),
                  (chunkgen.G_MROCK, chunkgen.G_MCLIFF): (138, 138, 136),
                  (chunkgen.G_ASPHALT, chunkgen.G_CONCRETE, chunkgen.G_COBBLE, chunkgen.G_COBBLE2): (146, 146, 142),
                  (chunkgen.G_SNOW, chunkgen.G_SNOWROCK, chunkgen.G_SNOWCLIFF): (226, 230, 236)}
ROAD_MINOR = ('dirt', 'gravel', 'track', 'path', 'foot')


def _box_sum(a, r):
    """Sum of a over the square (2 r + 1) a side round every cell (cells past the edge count as nothing)."""
    c = np.zeros((a.shape[0] + 1, a.shape[1] + 1), np.float64)
    c[1:, 1:] = np.cumsum(np.cumsum(a, 0, dtype=np.float64), 1)
    h, w = a.shape
    y0, y1 = np.clip(np.arange(h) - r, 0, h), np.clip(np.arange(h) + r + 1, 0, h)
    x0, x1 = np.clip(np.arange(w) - r, 0, w), np.clip(np.arange(w) + r + 1, 0, w)
    return c[y1][:, x1] - c[y0][:, x1] - c[y1][:, x0] + c[y0][:, x0]


def _largest(free):
    """The biggest piece of a mask that hangs together (by the sides): a mask."""
    h, w = free.shape
    cells = bytearray(np.pad(free, 1).astype(np.uint8).tobytes())
    row = w + 2
    best = []
    for start in range(row, row * (h + 1)):
        if not cells[start]:
            continue
        cells[start] = 0
        piece = [start]
        for c in piece:                                    # (it grows while it is walked)
            for d in (1, -1, row, -row):
                if cells[c + d]:
                    cells[c + d] = 0
                    piece.append(c + d)
        if len(piece) > len(best):
            best = piece
    out = np.zeros((h + 2) * row, bool)
    out[best] = True
    return out.reshape(h + 2, row)[1:-1, 1:-1]


def _dilate(mask, r):
    if r <= 0 or not mask.any():
        return mask.copy()
    im = Image.fromarray(mask.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * r + 1))
    return np.asarray(im) > 0


class Roads:
    """The route search's squares, K x K cells each, of a ground w cells a side from x0, y0 (world units). Apart from Ground:
    a worker process searches with this alone."""

    def __init__(self, x0, y0, w):
        self.x0, self.y0, self.w = x0, y0, w

    # ---- world units <-> cells
    def cell(self, x, y):
        return (x - self.x0) / CELL_UNITS, (y - self.y0) / CELL_UNITS

    def world(self, i, j):
        return self.x0 + i * CELL_UNITS, self.y0 + j * CELL_UNITS

    def square(self, x, y):
        """The square of the route search a point is in: (row, column)."""
        m = self.w // K
        i, j = self.cell(x, y)
        return min(max(int(j) // K, 0), m - 1), min(max(int(i) // K, 0), m - 1)

    def ways(self, target, squares, extra=None):
        """The cheapest way to the target from everywhere: the next square of each, -1 none (squares in a grid one wider
        on every side)."""
        passable, cost = squares
        if extra is not None:
            cost = cost * extra
        m = passable.shape[0]
        row = m + 2
        free = np.pad(passable, 1).astype(np.uint8).tobytes()
        c = np.pad(cost, 1).ravel().tolist()
        best = [math.inf] * (row * row)
        after = [-1] * (row * row)
        j, i = self.square(*target)
        s = (j + 1) * row + i + 1
        if not free[s]:
            return None
        best[s] = 0.0
        heap = [(0.0, s)]
        push, pop = heapq.heappush, heapq.heappop
        straight = (1, -1, row, -row)
        across = ((row + 1, row, 1), (row - 1, row, -1), (1 - row, -row, 1), (-row - 1, -row, -1))
        while heap:
            d, k = pop(heap)
            if d > best[k]:
                continue
            half = c[k] * 0.5
            for o in straight:
                q = k + o
                if free[q]:
                    e = d + half + c[q] * 0.5
                    if e < best[q]:
                        best[q], after[q] = e, k
                        push(heap, (e, q))
            for o, p1, p2 in across:                       # (never past the corner of a house)
                q = k + o
                if free[q] and free[k + p1] and free[k + p2]:
                    e = d + 1.4142 * (half + c[q] * 0.5)
                    if e < best[q]:
                        best[q], after[q] = e, k
                        push(heap, (e, q))
        return after

    def way(self, start, target, after):
        """The points from start to the target by ways(), or None."""
        row = self.w // K + 2
        j, i = self.square(*start)
        k = (j + 1) * row + i + 1
        j, i = self.square(*target)
        end = (j + 1) * row + i + 1
        pts = []
        while k != end:
            k = after[k]
            if k < 0:
                return None
            pts.append(self.world((k % row - 0.5) * K, (k // row - 0.5) * K))
        return [start] + pts[:-1] + [target]


class Ground(Roads):
    """The chunks of a square, put together: heights (world z), houses, water, roads, bridges, trees - a cell each."""

    def __init__(self, session, cx0, cy0, side, generate=None, progress=None):
        self.grid, self.models = session.grid, session.world.models
        n = self.n = self.grid.n
        self.cx0, self.cy0, self.side = cx0, cy0, side
        self.x0, self.y0 = cx0 * self.grid.chunk_units, cy0 * self.grid.chunk_units       # world units of cell 0, 0
        w = self.w = side * n
        self.H = np.zeros((w, w), np.float32)
        self.cls = np.zeros((w, w), np.uint8)
        self.house = Image.new('1', (w, w))
        self.road = Image.new('L', (w, w))                # 1 a track, 2 a road
        self.bridge = Image.new('1', (w, w))
        self.water = np.zeros((w, w), bool)
        self.tree = np.zeros((w, w), np.float32)
        self.payloads = {}
        blocks = [(cx, cy, min(4, cx0 + side - cx)) for cy in range(cy0, cy0 + side) for cx in range(cx0, cx0 + side, 4)]
        mid = (cx0 + side / 2, cy0 + side / 2)
        blocks.sort(key=lambda b: (b[0] + 2 - mid[0]) ** 2 + (b[1] - mid[1]) ** 2)
        done = 0
        with ThreadPoolExecutor(8 if generate is not None else 1) as pool:
            for part in pool.map(lambda b: session.chunks(b[0], b[1], b[2], 1, generate=generate), blocks):
                self.payloads.update(part)
                done += len(part)
                if progress is not None:
                    progress(done, side * side)
        self.incomplete = sum(1 for p in self.payloads.values() if p[6] & 1)
        for (cx, cy), payload in self.payloads.items():
            self._add((cx - cx0) * n, (cy - cy0) * n, chunkgen.parse(payload))
        self.house = np.array(self.house, bool)
        self.road = np.array(self.road, np.uint8)
        self.bridge = np.array(self.bridge, bool)

    def _add(self, i0, j0, c):
        n = self.n
        s = np.s_[j0:j0 + n, i0:i0 + n]
        self.H[s], self.cls[s] = c['heights'], c['ground']
        road, bridge, house = ImageDraw.Draw(self.road), ImageDraw.Draw(self.bridge), ImageDraw.Draw(self.house)
        for minor in (True, False):                        # the roads over the tracks
            for r in c['roads']:
                if r['rank'] == chunkgen.MARK_RANK or minor != any(k in r['type'].lower() for k in ROAD_MINOR):
                    continue
                q = r['pts'][:, [0, 1, 3, 4]] / CELL_UNITS + (i0, j0, i0, j0)
                for a, b in zip(q[:-1], q[1:]):
                    poly = [(a[0], a[1]), (b[0], b[1]), (b[2], b[3]), (a[2], a[3])]
                    road.polygon(poly, fill=1 if minor else 2)
                    if r['flags'] & chunkgen.ROAD_FLAG_BRIDGE:
                        bridge.polygon(poly, fill=1)
        for o in c['objects']:
            x, y = o['x'] / CELL_UNITS + i0, o['y'] / CELL_UNITS + j0
            if o['kind'] == chunkgen.KIND_BUILDING:
                hl, hw = (v / 2 / CELL_UNITS for v in self.models.sizes.get(o['template'], (40.0, 40.0)))
                cs, sn = math.cos(o['angle']), math.sin(o['angle'])
                house.polygon([(x + a * hl * cs - b * hw * sn, y + a * hl * sn + b * hw * cs)
                               for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))], fill=1)
            elif o['kind'] == chunkgen.KIND_TREE:
                self.tree[min(max(int(y), 0), self.w - 1), min(max(int(x), 0), self.w - 1)] += 1
        for q in c['water']:
            if q['flags'] & chunkgen.WATER_FLAG_FORD or len(q['pts']) < 3:
                continue
            p = q['pts'] / CELL_UNITS
            a0, b0 = np.maximum(np.floor(p.min(0)).astype(int), 0)
            a1, b1 = np.minimum(np.ceil(p.max(0)).astype(int) + 1, n)
            if a1 > a0 and b1 > b0:
                t = np.s_[j0 + b0:j0 + b1, i0 + a0:i0 + a1]
                self.water[t] |= self.H[t] < q['z']

    def crop(self, cx0, cy0, side):
        """A square of it alone (the arena of a wider look round)."""
        n = self.n
        a, b = cx0 - self.cx0, cy0 - self.cy0
        if not (0 <= a and a + side <= self.side and 0 <= b and b + side <= self.side):
            raise ValueError('the arena is not in the ground that was read')
        if side == self.side:
            return self
        g = object.__new__(Ground)
        g.grid, g.models, g.n, g.cx0, g.cy0, g.side, g.w = self.grid, self.models, n, cx0, cy0, side, side * n
        g.x0, g.y0 = cx0 * self.grid.chunk_units, cy0 * self.grid.chunk_units
        s = np.s_[b * n:(b + side) * n, a * n:(a + side) * n]
        for k in ('H', 'cls', 'house', 'road', 'bridge', 'water', 'tree'):
            setattr(g, k, getattr(self, k)[s].copy())
        g.payloads = {k: p for k, p in self.payloads.items() if cx0 <= k[0] < cx0 + side and cy0 <= k[1] < cy0 + side}
        g.incomplete = sum(1 for p in g.payloads.values() if p[6] & 1)
        return g

    # ---- the routes
    def squares(self, H=None):
        """What units can cross, a K x K square each -> (passable, cost of 10 m)."""
        H = self.H if H is None else H
        P = np.pad(H, ((0, 1), (0, 1)), 'edge')             # a cell's four corners
        corners = (P[:-1, :-1], P[:-1, 1:], P[1:, :-1], P[1:, 1:])
        rise = np.maximum.reduce(corners) - np.minimum.reduce(corners)
        free = (rise <= CLIFF) & ~self.house & (~self.water | self.bridge)
        m = self.w // K

        def mean(a):
            return a[:m * K, :m * K].reshape(m, K, m, K).mean((1, 3))
        ok = mean(free)
        road = mean(self.road == 2)
        track = mean(self.road == 1)
        slope = mean(np.minimum(rise, 30.0)) / CELL_UNITS
        passable = (ok >= 0.7) | (mean(self.bridge & free) >= 0.25)
        cost = (1.0 + 3.0 * slope + 2.0 * (1.0 - ok)) * np.where(road >= 0.25, 0.5, np.where(track >= 0.2, 0.75, 1.0))
        return passable, cost


def _length(pts):
    return sum(math.dist(a, b) for a, b in zip(pts[:-1], pts[1:]))


def _thin(pts, tol=80.0, gap=700.0):
    """The route's bends only (Douglas-Peucker), no two points farther apart than gap."""
    def dp(a, b):
        if b - a < 2:
            return []
        p, q = np.array(pts[a]), np.array(pts[b])
        d = q - p
        ln = max(float(np.hypot(*d)), 1e-6)
        m = np.array(pts[a + 1:b]) - p
        off = np.abs(m[:, 0] * d[1] - m[:, 1] * d[0]) / ln
        k = int(np.argmax(off))
        if off[k] <= tol:
            return []
        k += a + 1
        return dp(a, k) + [k] + dp(k, b)
    keep = [pts[k] for k in [0] + dp(0, len(pts) - 1) + [len(pts) - 1]]
    out = [keep[0]]
    for p in keep[1:]:
        a, parts = out[-1], max(1, math.ceil(math.dist(out[-1], p) / gap))
        out += [(a[0] + (p[0] - a[0]) * k / parts, a[1] + (p[1] - a[1]) * k / parts) for k in range(1, parts + 1)]
    return out


# ------------------------------------------------------------------------------------------------- the sites
def fields(g):
    """A base with its middle in each cell: (does it fit: level, dry, no house; what is against it; mean height; relief
    in m)."""
    if getattr(g, 'sited', None) is not None:
        return g.sited
    upm = g.grid.upm
    r = int(PAD / 2 / CELL_UNITS)
    area = (2 * r + 1) ** 2
    count = np.maximum(_box_sum(np.ones_like(g.H), r), 1)
    mean = _box_sum(g.H, r) / count
    var = np.maximum(_box_sum((g.H - g.H.mean()) ** 2, r) / count - (mean - g.H.mean()) ** 2, 0)
    relief = np.sqrt(var) * math.sqrt(12) / 2 / upm       # m from the middle to the edge, of an even slope
    ok = (_box_sum(g.house, r + HOUSE_GAP) == 0) & (_box_sum(g.water, r + 4) == 0) & (relief <= MAX_RELIEF_M)
    core = int(330.0 / CELL_UNITS)
    paved = np.isin(g.cls, (chunkgen.G_ASPHALT, chunkgen.G_CONCRETE)) & (g.road == 0)
    cost = (relief / 10.0
            + 0.5 * np.minimum(_box_sum(g.road == 2, core) / (2 * core * 2), 1)            # a road through its middle
            + 0.3 * np.minimum(_box_sum(g.road == 2, r) / (2 * r * 2), 1)
            + 0.1 * np.minimum(_box_sum(g.road == 1, r) / (2 * r * 2), 1)
            + 0.6 * np.minimum(_box_sum(g.tree, r) / (area / 60.0), 1)                     # a wood to fell
            + 2.0 * _box_sum(paved, r) / area)                                             # an airfield, a car park
    g.sited = (ok, cost, mean, relief)
    return g.sited


def find_sites(g, mask, most=48):
    """The best places for a base where the mask (a K x K square each) lets its middle be: [(cost, x, y)], the best
    first, none within half a site of a better one."""
    m = g.w // K
    cost = np.where(mask, fields(g)[1][K // 2:m * K:K, K // 2:m * K:K], np.inf)
    out = []
    reach = int(PAD / 2 / CELL_UNITS) // K
    while len(out) < most:
        k = int(np.argmin(cost))
        j, i = divmod(k, m)
        c = float(cost[j, i])
        if not np.isfinite(c):
            break
        cost[max(0, j - reach):j + reach + 1, max(0, i - reach):i + reach + 1] = np.inf
        out.append((c, *g.world((i + 0.5) * K, (j + 0.5) * K)))
    return out


def base_mask(g, margin):
    """Where the middle of a base may be, a K x K square each: it fits, margin units inside the ground's edge, and the
    ground there hangs together with the most of it for units."""
    m = g.w // K
    ok = fields(g)[0][K // 2:m * K:K, K // 2:m * K:K].copy()
    e = math.ceil(margin / CELL_UNITS / K)
    ok[:e], ok[-e:], ok[:, :e], ok[:, -e:] = False, False, False, False
    return ok & _dilate(_largest(g.squares()[0]), 6)


def _turned(g, zone):
    """Distance in units of every cell from a zone (cx, cy, half length, half width, angle); 0 and less inside."""
    x, y, hl, hw, ang = zone
    i, j = np.arange(g.w), np.arange(g.w)
    dx, dy = (g.x0 + i * CELL_UNITS - x)[None, :], (g.y0 + j * CELL_UNITS - y)[:, None]
    c, s = math.cos(ang), math.sin(ang)
    return np.maximum(np.abs(dx * c + dy * s) - hl, np.abs(dy * c - dx * s) - hw)


def find_dock(g, site, z, enemy, arena, others=(), docks=()):
    """The base's supply dock: just outside its square, on the side away from the fighting if it can be, clear of the
    other bases' squares and docks. -> (dock x, y, angle, pile x, y, the zones to level) or None."""
    x, y = site
    to_enemy = math.atan2(enemy[1] - y, enemy[0] - x)
    if getattr(g, 'solid', None) is None:
        g.solid = _dilate(g.house, 2) | _dilate(g.water, 4)
    solid = g.solid
    best = None
    for k in range(24):
        turn = k * math.tau / 24
        ang = to_enemy + turn
        ux, uy = math.cos(ang), math.sin(ang)
        # its square is straight, so a corner is farther out than a side
        out = PAD / 2 / max(abs(ux), abs(uy))
        for more in (40.0, 110.0, 180.0):
            d = out + more
            px, py = x + d * ux, y + d * uy
            if not (arena[0] + 400 < px < arena[2] - 400 and arena[1] + 400 < py < arena[3] - 400):
                continue
            if any(max(abs(px - q[0]), abs(py - q[1])) < PAD / 2 + 190 for q in others) or \
                    any(math.dist((px, py), q) < 400 for q in docks):
                continue
            zones = [((x + px) / 2, (y + py) / 2, (d + 40) / 2, 50.0, ang), (px - 5 * ux, py - 5 * uy, 180.0, 135.0, ang)]
            i, j = g.cell(px, py)
            i0, i1 = int(min(i, g.cell(x, y)[0])) - 30, int(max(i, g.cell(x, y)[0])) + 30
            j0, j1 = int(min(j, g.cell(x, y)[1])) - 30, int(max(j, g.cell(x, y)[1])) + 30
            s = np.s_[max(j0, 0):j1, max(i0, 0):i1]
            xs = (g.x0 + np.arange(max(i0, 0), min(i1, g.w)) * CELL_UNITS)[None, :]
            ys = (g.y0 + np.arange(max(j0, 0), min(j1, g.w)) * CELL_UNITS)[:, None]
            inside = np.zeros(solid[s].shape, bool)
            for zx, zy, hl, hw, a in zones:
                c_, s_ = math.cos(a), math.sin(a)
                inside |= (np.abs((xs - zx) * c_ + (ys - zy) * s_) <= hl) & (np.abs((ys - zy) * c_ - (xs - zx) * s_) <= hw)
            if (solid[s] & inside).any():
                continue
            rise = float(np.abs(g.H[s][inside] - z).max()) / g.grid.upm
            if rise > MAX_RELIEF_M * 1.6:
                continue
            # beside or behind the base: 0, in front of it: 0.8; the earth to move; a road under it
            front = max(0.0, math.cos(turn)) * 0.8
            cost = front + rise / 12.0 + 0.6 * float((g.road[s][inside] == 2).mean()) * 5 + more / 600.0
            if best is None or cost < best[0]:
                best = (cost, (px, py, ang, px + 115 * ux, py + 115 * uy, zones))
    return best[1] if best is not None else None


class Match:
    """A match's place: its arena (the first chunk cx0, cy0 and `window` chunks a side), bases, docks, attack routes; patch()
    levels the sites in the chunks the game gets: `side` a side from the chunk `first`, the arena and MARGIN chunks round it.
    Plain data in .d (kept on disk: the same match again after a reconnect)."""

    def __init__(self, g, d):
        self.d, self.g = d, g
        self.window = d['window']
        self.cx0, self.cy0 = d['chunk']
        self.centre = (self.cx0 + self.window // 2, self.cy0 + self.window // 2)
        self.side, self.first = self.window + 2 * MARGIN, (self.cx0 - MARGIN, self.cy0 - MARGIN)
        self.round = None                                   # the heights of all of it, the arena's still the world's own
        self.W, self.Z, self.inside = level(g, d['bases'])
        self.D = self.W * (self.Z - g.H)                    # how far each cell's ground goes up or down

    def origin(self):
        """The arena's corner, world units."""
        return self.cx0 * self.g.grid.chunk_units, self.cy0 * self.g.grid.chunk_units

    def corner(self):
        """The map's corner: the arena's and the land round it."""
        return self.first[0] * self.g.grid.chunk_units, self.first[1] * self.g.grid.chunk_units

    def surround(self, session, generate=None, tell=None):
        """The chunks round the arena read (made, where they are not yet), for their heights in the match's map."""
        n, blocks = self.g.n, round_blocks((self.cx0, self.cy0), self.window)
        total, done = sum(b[2] for b in blocks), 0
        H = np.zeros((self.side * n, self.side * n), np.float32)
        with ThreadPoolExecutor(8 if generate is not None else 1) as pool:
            for part in pool.map(lambda b: session.chunks(b[0], b[1], b[2], 1, generate=generate), blocks):
                for (cx, cy), payload in part.items():
                    i, j = (cx - self.first[0]) * n, (cy - self.first[1]) * n
                    H[j:j + n, i:i + n] = chunkgen.parse(payload)['heights']
                done += len(part)
                if tell is not None:
                    tell(f'reading the land round the arena: {done} of {total} chunks')
        self.round = H

    def heights(self):
        """The map's ground as the game gets it (surround() not called: the arena's edge goes on outwards)."""
        n, m = self.g.n, MARGIN * self.g.n
        i, j = (self.cx0 - self.g.cx0) * n, (self.cy0 - self.g.cy0) * n
        s = np.s_[j:j + self.window * n, i:i + self.window * n]
        h = self.g.H[s]
        h = h + self.W[s] * (self.Z[s] - h)
        out = np.pad(h, m, 'edge') if self.round is None else self.round.copy()
        out[m:m + self.window * n, m:m + self.window * n] = h
        return out

    def _moved(self, x, y):
        i = np.clip(((x - self.g.x0) / CELL_UNITS).astype(int), 0, self.g.w - 1)
        j = np.clip(((y - self.g.y0) / CELL_UNITS).astype(int), 0, self.g.w - 1)
        return self.D[j, i], self.inside[j, i]

    def patch(self, cx, cy, payload):
        """The chunk's payload with the sites level, what grew and stood on them gone, its roads and objects on the new
        ground. Unchanged when no site reaches the chunk."""
        n, side = self.g.n, self.g.side
        a, b = cx - self.g.cx0, cy - self.g.cy0
        if not (0 <= a < side and 0 <= b < side):
            return payload
        near = np.s_[max(b * n - 16, 0):(b + 1) * n + 16, max(a * n - 16, 0):(a + 1) * n + 16]
        if not (self.W[near] > 0).any():
            return payload
        s = np.s_[b * n:(b + 1) * n, a * n:(a + 1) * n]
        ox, oy = self.g.grid.chunk_origin(cx, cy)
        out = bytearray(payload)
        p = 20
        count = struct.unpack_from('<I', payload, p)[0]; p += 4
        for _ in range(count):
            p += 2 + struct.unpack_from('<H', payload, p)[0]
        h = np.frombuffer(payload, '<f4', n * n, p).reshape(n, n)
        out[p:p + 4 * n * n] = (h + self.W[s] * (self.Z[s] - h)).astype('<f4').tobytes()
        p += 5 * n * n
        count = struct.unpack_from('<I', payload, p)[0]; p += 4
        for _ in range(count):
            flags, pts = payload[p + 3], struct.unpack_from('<I', payload, p + 8)[0]
            p += 12
            if not flags & chunkgen.ROAD_FLAG_BRIDGE:
                q = np.frombuffer(payload, '<f4', pts * 7, p).reshape(pts, 7).copy()
                q[:, 2] += self._moved(q[:, 0] + ox, q[:, 1] + oy)[0]
                q[:, 5] += self._moved(q[:, 3] + ox, q[:, 4] + oy)[0]
                out[p:p + 28 * pts] = q.astype('<f4').tobytes()
            p += 28 * pts
        at = p
        count = struct.unpack_from('<I', payload, p)[0]; p += 4
        kept = []
        for k in range(count):
            q = p + 32 * k
            kind = payload[q + 2]
            x, y, z = struct.unpack_from('<fff', payload, q + 4)
            d, gone = self._moved(np.array([x + ox]), np.array([y + oy]))
            if gone[0] and kind != chunkgen.KIND_BUILDING:
                continue
            kept.append(payload[q:q + 12] + struct.pack('<f', z + float(d[0])) + payload[q + 16:q + 32])
        return bytes(out[:at]) + struct.pack('<I', len(kept)) + b''.join(kept) + payload[p + 32 * count:]


def round_blocks(chunk, window):
    """The chunks round an arena as rows of at most 4: (cx, cy, how many), the nearest to it first."""
    cx0, cy0 = chunk
    out = []
    for cy in range(cy0 - MARGIN, cy0 + window + MARGIN):
        beside = cy0 <= cy < cy0 + window
        for a, b in ([(cx0 - MARGIN, cx0), (cx0 + window, cx0 + window + MARGIN)] if beside else
                     [(cx0 - MARGIN, cx0 + window + MARGIN)]):
            out += [(cx, cy, min(4, b - cx)) for cx in range(a, b, 4)]
    return sorted(out, key=lambda b: max(cy0 - b[1], b[1] - (cy0 + window - 1), 0))


def level(g, bases):
    """The sites' ground: (weight, height, inside) a cell - new ground = old + weight * (height - old)."""
    W, Z = np.zeros((g.w, g.w), np.float32), np.zeros((g.w, g.w), np.float32)
    inside = np.zeros((g.w, g.w), bool)
    # nothing moves under a house or in the water, and only a little beside them
    hold = np.ones((g.w, g.w), np.float32)
    solid = _dilate(g.house, 1) | g.water
    for k in range(6):
        hold[solid] = np.minimum(hold[solid], k / 6.0)
        solid = _dilate(solid, 1)
    for b in bases:
        d = np.minimum.reduce([_turned(g, z) for z in b['zones']])
        ring = np.abs(d) < 15
        rise = float(np.abs(g.H[ring] - b['z']).max()) if ring.any() else 0.0
        blend = min(max(rise * 3.5, 65.0), 320.0)          # (never steeper than about 1 in 3.5, on even ground)
        t = np.clip(1.0 - d / blend, 0.0, 1.0)
        w = (t * t * (3 - 2 * t)).astype(np.float32) * np.where(d <= 0, 1.0, hold)
        take = w > W
        W[take], Z[take] = w[take], b['z']
        inside |= d <= 20
    return W, Z, inside


class Unfit(ValueError):
    """These starts make no match: why, and which start it is (from 0; -1: none of them)."""

    def __init__(self, text, start=-1):
        super().__init__(text)
        self.start = start


class Arena:
    """One place and size, as the menu shows it: its ground, where a base may stand, starts picked and checked."""

    def __init__(self, g, chunk, window, place):
        self.g = g.crop(*chunk, window)
        self.chunk, self.window, self.place = tuple(chunk), window, tuple(place)
        cu, upm = g.grid.chunk_units, g.grid.upm
        self.side = window * cu
        self.x0, self.y0 = self.g.x0, self.g.y0
        self.box = (self.x0, self.y0, self.x0 + self.side, self.y0 + self.side)
        self.apart = MIN_APART_M * upm
        self.mask = base_mask(self.g, PAD / 2 + cu / 2)    # half a chunk of the world behind each base
        mid = (self.x0 + self.side / 2, self.y0 + self.side / 2)
        self.moved_m = max(abs(mid[0] - place[0]), abs(mid[1] - place[1])) / upm

    def fits(self, x, y):
        m = self.mask.shape[0]
        i, j = int((x - self.x0) / CELL_UNITS) // K, int((y - self.y0) / CELL_UNITS) // K
        return 0 <= i < m and 0 <= j < m and bool(self.mask[j, i])

    def docks(self, starts):
        """Every start's supply dock, in order. Unfit: the starts do not do."""
        out = []
        if not 2 <= len(starts) <= MOST:
            raise Unfit(f'A match needs 2 to {MOST} starts.')
        for k, s in enumerate(starts):
            if not self.fits(*s):
                raise Unfit(f'No base fits at start {k + 1}: the ground is not level and free there.', k)
            for j in range(k):
                if math.dist(s, starts[j]) < self.apart - 60:
                    raise Unfit(f'Starts {j + 1} and {k + 1} are too close: at least {MIN_APART_M:.0f} m.', k)
        _, _, mean, _ = fields(self.g)
        for k, s in enumerate(starts):
            others = [v for v in starts if v is not s]
            enemy = (sum(v[0] for v in others) / len(others), sum(v[1] for v in others) / len(others))
            i, j = (int(v) for v in self.g.cell(*s))
            dock = find_dock(self.g, s, float(mean[j, i]), enemy, self.box, others, [d[:2] for d in out])
            if dock is None:
                raise Unfit(f'No room for the supply dock beside start {k + 1}: move it a little.', k)
            out.append(dock)
        return out

    def town(self, x, y, reach):
        """How much of the square round a point is built up."""
        if getattr(self, 'built', None) is None or self.built[0] != reach:
            self.built = (reach, _box_sum(self.g.house, reach) / (2 * reach + 1) ** 2)
        i, j = (min(max(int(v), 0), self.g.w - 1) for v in self.g.cell(x, y))
        return float(self.built[1][j, i])

    def suggest(self, want):
        """Up to `want` good starts, far from each other (two: with the town between them), the southern one first - the
        player's, the enemy up the screen. Fewer when no more fit, [] when not even two."""
        sites = find_sites(self.g, self.mask, max(48, self.window ** 2 * 28 // 100))

        def done(picked):
            """(the starts, None), or (None, the one without room for a dock)"""
            starts = sorted((sites[k][1:3] for k in picked), key=lambda s: s[1])
            try:
                self.docks(starts)
                return starts, None
            except Unfit as ex:
                return None, starts[ex.start]
        if want == 2:
            for picked in self._pairs(sites)[:12]:
                starts, _ = done(picked)
                if starts is not None:
                    return starts
            return []
        for _ in range(12):
            picked = _spread(sites, want, self.apart, self.side) if len(sites) > 1 else []
            if len(picked) < 2:
                break
            starts, bad = done(picked)
            if starts is not None:
                return starts
            sites = [s for s in sites if s[1:3] != bad]
        return []

    def _pairs(self, sites):
        target = TARGET_M.get(self.window, 900.0) * self.g.grid.upm
        reach = int(target / 3 / CELL_UNITS)
        out = []
        for a in range(len(sites)):
            for b in range(a + 1, len(sites)):
                p, q = sites[a], sites[b]
                d = math.dist(p[1:3], q[1:3])
                if d < self.apart:
                    continue
                mid = ((p[1] + q[1]) / 2, (p[2] + q[2]) / 2)
                built = min(self.town(*mid, reach) / 0.10, 1.0)
                off = math.dist(mid, self.place) / target
                out.append((p[0] + q[0] + abs(p[0] - q[0]) + 1.5 * abs(d - target) / target + 0.9 * off - 0.8 * built, (a, b)))
        return [v for _, v in sorted(out)]


def _spread(sites, want, apart, side):
    """Indices of up to `want` sites at least `apart` from each other: as many as can be, then far apart and good."""
    P = np.array([s[1:3] for s in sites])
    c = np.array([s[0] for s in sites])
    D = np.hypot(P[:, None, 0] - P[None, :, 0], P[:, None, 1] - P[None, :, 1])
    far = max(apart * 1.2, 0.8 * side / math.sqrt(want))   # farther than this is no better
    best, score = [], None
    for seed in range(min(len(sites), 24)):
        for greed in (1.0, 0.0):                           # far from the others; or close together, so that more fit
            picked = [seed]
            while len(picked) < want:
                d = D[picked].min(0)
                v = np.where(d >= apart, (np.minimum(d, far) if greed else -d) / far - 0.35 * c, -np.inf)
                k = int(np.argmax(v))
                if not np.isfinite(v[k]):
                    break
                picked.append(k)
            near = min((D[a, b] for a in picked for b in picked if a != b), default=0.0)
            s = (len(picked), min(near, far) / far - 0.35 * float(c[picked].mean()))
            if score is None or s > score:
                best, score = picked, s
    return best


def _routes(g, squares, starts, k):
    """The attack paths to base k from every other: {Center, Flank, Backdoor: [the points, a list each]} - the fastest
    ways, and two that keep away from those. None: some base can not be reached."""
    base = PAD / 2 + 200
    m = squares[0].shape[0]
    x, y = g.x0 + (np.arange(m) + 0.5) * K * CELL_UNITS, g.y0 + (np.arange(m) + 0.5) * K * CELL_UNITS
    X, Y = np.meshgrid(x, y)
    away = np.minimum.reduce([np.hypot(X - s[0], Y - s[1]) for s in starts]) > base
    out, extra = {}, np.ones((m, m))
    for j, s in enumerate(starts):                         # round the other bases rather than through them
        if j != k:
            extra += np.where(np.maximum(np.abs(X - s[0]), np.abs(Y - s[1])) < PAD / 2 + 60, 1.0, 0.0)
    for kind in ('Center', 'Flank', 'Backdoor'):
        after = g.ways(starts[k], squares, extra)
        if after is None:
            return None
        ways = [g.way(s, starts[k], after) for j, s in enumerate(starts) if j != k]
        if any(w is None for w in ways):
            return None
        out[kind] = ways
        line = np.zeros((m, m), bool)
        for w in ways:
            for p in w:
                line[g.square(*p)] = True
        for r, more in ((4, 1.0), (8, 1.0), (12, 1.0)):    # dearer up to 480 units from it
            extra = extra + np.where(away & _dilate(line, r), more, 0.0)
    return out


def _routes_job(x0, y0, w, squares, starts, k):
    """_routes in a worker process (prebake.LivePool.share)."""
    return _routes(Roads(x0, y0, w), squares, starts, k)


def _branches(g, ways, target):
    """The ways to one base as waypoint paths: [{points, join}] - a way that meets an earlier one ends there and goes on
    along it (join: [that branch, its point], None: it goes to the base itself, the last point in front of it)."""
    out, taken = [], {}                                    # a square of the ways so far -> (branch, the index in its way)
    for b, way in enumerate(ways):
        way = [v for v in way if math.dist(v, target) > PAD * 0.35]
        cut, join = len(way), None
        for k, v in enumerate(way):
            hit = taken.get(g.square(*v))
            if hit is not None:
                cut = k
                at = out[hit[0]]['at']
                later = [j for j, i in enumerate(at) if i > hit[1]]
                join = [hit[0], later[0] if later else len(at) - 1]
                break
        own = way[:cut + 1] if len(way[:cut + 1]) > 1 else way[:2]
        for k, v in enumerate(way[:cut]):
            taken[g.square(*v)] = (b, k)
        pts = _thin(own, gap=700.0 if len(ways) < 2 else 1000.0)
        F = np.array(own)
        out.append(dict(points=[[round(x, 1), round(y, 1)] for x, y in pts], join=join,
                        at=[int(np.argmin(np.hypot(F[:, 0] - x, F[:, 1] - y))) for x, y in pts]))
    for w in out:
        del w['at']
    return out


def compose(a, starts, log=print, tell=None, share=None):
    """The match of these starts (world units, the order the game numbers them in). Unfit: they do not do. share: the
    live pool's (prebake.LivePool.share) - the roads to every base on a worker each (12 bases, 4 km: 18 s in one)."""
    g, grid = a.g, a.g.grid
    t = time.perf_counter()
    starts = [(float(x), float(y)) for x, y in starts]
    docks = a.docks(starts)
    _, cost, mean, relief = fields(g)
    bases = []
    for s, dock in zip(starts, docks):
        i, j = (int(v) for v in g.cell(*s))
        bases.append(dict(x=s[0], y=s[1], z=float(mean[j, i]), relief=float(relief[j, i]), cost=float(cost[j, i]),
                          dock=list(dock[:3]), pile=list(dock[3:5]),
                          zones=[[s[0], s[1], PAD / 2, PAD / 2, 0.0]] + [list(z) for z in dock[5]]))
    W, Z, _ = level(g, bases)
    passable, cost = g.squares(g.H + W * (Z - g.H))
    # only the arena: a way round outside it is no way
    passable[:2], passable[-2:], passable[:, :2], passable[:, -2:] = False, False, False, False
    paths, road, found = {}, 0.0, None

    def at(k):
        if tell is not None:
            tell(f'finding the roads of the attacks: base {min(k + 1, len(starts))} of {len(starts)}')
    if share is not None and len(starts) > 2:
        at(0)
        found = share(_routes_job, [(g.x0, g.y0, g.w, (passable, cost), starts, k) for k in range(len(starts))], at)
    for k in range(len(starts)):
        if found is None:
            at(k)
        there = found[k] if found is not None else _routes(g, (passable, cost), starts, k)
        if there is None:
            raise Unfit(f'Units cannot drive to start {k + 1} from all the others: move it.', k)
        for kind, ways in there.items():                   # '<kind><the attacked base>', as the AI looks them up
            paths[f'{kind}{k + 1}'] = _branches(g, ways, starts[k])
        road = max(road, max(_length(w) for w in there['Center']))
    near = min(math.dist(p, q) for p in starts for q in starts if p is not q)
    log(f'skirmish: {len(bases)} bases, the nearest two {near / grid.upm:.0f} m apart, the longest drive '
        f'{road / grid.upm:.0f} m, ground even to {max(b["relief"] for b in bases):.1f} m, '
        f'{sum(len(w['points']) for ways in paths.values() for w in ways)} path points, in {time.perf_counter() - t:.1f} s')
    return Match(g, dict(version=VERSION, window=a.window, chunk=list(a.chunk), bases=bases, paths=paths,
                         apart_m=near / grid.upm, road_m=road / grid.upm, moved_m=a.moved_m))


# ------------------------------------------------------------------------------------------------- the menu's and the match
def arena(session, lat, lon, window, generate=None, log=print, doing=None, chunk=None, want=0, move=0):
    """The arena round the place (or with its first chunk given) and starts suggested in it: (Arena, [starts]).
    move: 0 the arena stays, 1 it moves when not even two bases fit, 2 it moves when `want` do not."""
    if window not in TARGET_M:
        raise ValueError(f'a skirmish arena is {sorted(TARGET_M)} chunks a side, not {window}')
    grid, tell = session.grid, doing or (lambda text: None)
    x, y = (float(v) for v in grid.to_units(lat, lon))
    cx, cy = grid.chunk_of(x, y)
    here = tuple(chunk) if chunk is not None else (cx - window // 2, cy - window // 2)
    want = min(max(want, 2), MOST)

    def read(cx0, cy0, side, where):
        t = time.perf_counter()
        g = Ground(session, cx0, cy0, side, generate,
                   lambda done, total: tell(f'reading the land {where}: {done} of {total} chunks'))
        log(f'skirmish: {side} x {side} chunks read in {time.perf_counter() - t:.1f} s ({g.incomplete} incomplete)')
        return g
    a = Arena(read(*here, window, 'round the place'), here, window, (x, y))
    tell('looking for the places of the bases')
    starts = a.suggest(want)
    if move == 0 or len(starts) >= (want if move == 2 else 2):
        return a, starts
    best = (len(starts), a, starts)
    for more in SEARCH_HUGE if window > 17 else SEARCH_BIG if window > 13 else SEARCH:
        side = window + 2 * more
        g = read(here[0] - more, here[1] - more, side, 'farther out')
        tell('looking for the places of the bases')
        t = time.perf_counter()
        margin = PAD / 2 + grid.chunk_units / 2
        sites = find_sites(g, base_mask(g, margin), max(160, side * side // 5))
        offers = []
        for oy in range(2 * more + 1):
            for ox in range(2 * more + 1):
                x0, y0 = g.x0 + ox * grid.chunk_units, g.y0 + oy * grid.chunk_units
                e = window * grid.chunk_units - margin
                inside = [s for s in sites if x0 + margin < s[1] < x0 + e and y0 + margin < s[2] < y0 + e]
                if len(inside) < 2:
                    continue
                picked = _spread(inside, want, a.apart, a.side)
                if len(picked) < 2:
                    continue
                off = math.hypot(ox - more, oy - more) / window
                offers.append((-len(picked), 1.5 * off + sum(inside[k][0] for k in picked) / len(picked), ox, oy))
        offers.sort()
        for _, _, ox, oy in offers[:6]:
            at = (g.cx0 + ox, g.cy0 + oy)
            b = Arena(g, at, window, (x, y))
            found = b.suggest(want)
            if len(found) > best[0]:
                best = (len(found), b, found)
            if len(found) >= want:
                break
        log(f'skirmish: {len(sites)} sites, {len(offers)} arenas with two or more, the best {best[0]} of {want} starts, '
            f'in {time.perf_counter() - t:.1f} s')
        if best[0] >= (want if move == 2 else 2):
            break
    return best[1], best[2]


def prepare(session, lat, lon, window, generate=None, log=print, doing=None, chunk=None, starts=None, kept=None,
            fresh=False, share=None):
    """The match: of the starts the menu sent (chunk: its arena's first; kept: the Arena it was shown), or of two found
    here. None: no two bases fit anywhere near."""
    tell = doing or (lambda text: None)

    def whole(m):
        t = time.perf_counter()
        m.surround(session, generate, tell)
        log(f'skirmish: {m.side ** 2 - m.window ** 2} chunks round the arena read in {time.perf_counter() - t:.1f} s')
        return m
    if starts:
        if kept is None or kept.chunk != tuple(chunk) or kept.window != window:
            kept, _ = arena(session, lat, lon, window, generate, log, doing, chunk)
        return whole(compose(kept, starts, log, tell, share))
    grid, cache = session.grid, session.world.cache
    x, y = (float(v) for v in grid.to_units(lat, lon))
    name = ('state', grid.key, f'skirmish_v{VERSION}_g{chunkgen.GEN_VERSION}_w{window}_{int(x)}_{int(y)}.json')
    raw = None if fresh else cache.read(*name)
    if raw:
        try:
            d = json.loads(raw)
            # one chosen while some map data was missing holds for the evening (a reconnect must find the same match)
            if not d['incomplete'] or 0 <= time.time() - d['made'] < KEEP_INCOMPLETE:
                a, _ = arena(session, lat, lon, window, generate, log, doing, d['chunk'])
                return whole(compose(a, d['starts'], log, tell, share))
        except (ValueError, KeyError, TypeError) as ex:
            log(f'skirmish: the stored match could not be used ({ex}), chosen again')
    a, starts = arena(session, lat, lon, window, generate, log, doing, None, 2, 1)
    if len(starts) < 2:
        return None
    m = compose(a, starts, log, tell, share)
    cache.write(json.dumps(dict(version=VERSION, window=window, chunk=list(a.chunk), starts=starts,
                                incomplete=a.g.incomplete, made=time.time())).encode('utf-8'), *name)
    return whole(m)


def preview(a, px):
    """The arena from above for the menu, px a side: RGB rows from the north."""
    g = a.g
    gy, gx = np.gradient(g.H.astype(np.float32))
    shade = np.clip(1.0 + (gx - gy) / CELL_UNITS * 1.1, 0.55, 1.4)
    rgb = np.empty((g.w, g.w, 3), np.float32)
    rgb[:] = PREVIEW_GROUND.get(None)
    for k, col in PREVIEW_GROUND.items():
        if k is not None:
            rgb[np.isin(g.cls, k)] = col
    rgb[_dilate(g.tree > 0, 1)] = (66, 92, 52)
    rgb *= shade[..., None]
    rgb[g.road == 1] = (150, 132, 100)
    rgb[g.road == 2] = (205, 205, 200)
    rgb[g.house] = (158, 66, 52)
    rgb[g.water] = (58, 104, 150)
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    return im.resize((px, px), Image.Resampling.LANCZOS if px < g.w else Image.Resampling.BICUBIC)


def picture(m, path, scale=1):
    """The arena from above (north up): houses, roads, water, the level sites, docks and the attack routes."""
    g = m.g
    h = g.H + m.D
    gy, gx = np.gradient(h)
    shade = np.clip(0.75 - (gx - gy) / CELL_UNITS * 0.9, 0.35, 1.15)
    rgb = np.full((g.w, g.w, 3), (126, 140, 92), np.float32)
    rgb[_dilate(g.tree > 0, 1)] = (84, 108, 66)
    rgb[m.W > 0.02] = (160, 146, 104)
    rgb[m.W > 0.99] = (190, 172, 120)
    rgb *= shade[..., None]
    rgb[g.water] = (70, 110, 150)
    rgb[g.road == 1] = (150, 130, 100)
    rgb[g.road == 2] = (70, 70, 74)
    rgb[g.house] = (150, 60, 50)
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    if scale != 1:
        im = im.resize((int(g.w * scale), int(g.w * scale)), Image.Resampling.LANCZOS)
    dr = ImageDraw.Draw(im)

    def at(x, y):
        i, j = g.cell(x, y)
        return i * scale, (g.w - j) * scale
    cols = {'Center': (255, 220, 60), 'Flank': (120, 220, 255), 'Backdoor': (235, 130, 255)}
    for k, ways in m.d['paths'].items():
        kind = k.rstrip('0123456789')
        if len(m.d['bases']) > 2 and kind != 'Center':
            continue
        for w in ways:
            pts = w['points'] + ([ways[w['join'][0]]['points'][w['join'][1]]] if w['join'] else [])
            dr.line([at(*p) for p in pts], fill=cols[kind], width=3)
            for p in pts:
                q = at(*p)
                dr.ellipse((q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4), fill=cols[kind])
    for k, b in enumerate(m.d['bases']):
        p, q = at(b['x'] - PAD / 2, b['y'] + PAD / 2), at(b['x'] + PAD / 2, b['y'] - PAD / 2)
        dr.rectangle((*p, *q), outline=(40, 90, 255) if k == 0 else (255, 40, 40), width=4)
        dr.text(at(b['x'], b['y']), str(k + 1), fill=(255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0))
        p = at(b['dock'][0], b['dock'][1])
        dr.rectangle((p[0] - 6, p[1] - 6, p[0] + 6, p[1] + 6), fill=(255, 170, 0), outline=(0, 0, 0))
    ox, oy = m.origin()
    e = m.window * g.grid.chunk_units
    dr.rectangle((*at(ox, oy + e), *at(ox + e, oy)), outline=(255, 255, 255), width=2)
    im.save(path)


def main():
    from world import World, load_config                     # noqa: F401
    ap = argparse.ArgumentParser(description='Find the bases of a skirmish at a place.')
    ap.add_argument('lat', type=float)
    ap.add_argument('lon', type=float)
    ap.add_argument('--window', type=int, default=11)
    ap.add_argument('--players', type=int, default=2)
    ap.add_argument('--move', type=int, default=2, help='0 the arena stays, 1 for two bases at least, 2 for all of them')
    ap.add_argument('--png')
    ap.add_argument('--preview', help="the menu's picture, with the ground a base may cover")
    ap.add_argument('--map', action='store_true', help="write the match's base map too")
    a = ap.parse_args()
    root = os.path.dirname(os.path.abspath(os.path.join(__file__, '..')))
    import prebake
    log = print
    world = World(root, log)
    opts = dict(buildings=True, trees=True)
    s = world.open(a.lat, a.lon, opts)
    live = prebake.LivePool(root, a.lat, a.lon, opts, log)
    try:
        last = [0.0]

        def doing(text):
            if time.time() - last[0] > 5:
                last[0] = time.time()
                log('  ' + text)
        t0 = time.perf_counter()
        at, starts = arena(s, a.lat, a.lon, a.window, live.generate, log, doing, None, a.players, a.move)
        log(f'arena {at.chunk}, moved {at.moved_m:.0f} m, {at.mask.mean() * 100:.0f} % of it for the middle of a base, '
            f'{len(starts)} of {a.players} starts, {time.perf_counter() - t0:.1f} s')
        if a.preview:
            im = np.asarray(preview(at, 1024), np.float32).copy()
            half = int(PAD / 2 / CELL_UNITS) // K
            free = Image.fromarray((_dilate(at.mask, half) * 255).astype(np.uint8)).transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            free = np.asarray(free.resize((1024, 1024), Image.Resampling.BILINEAR)) > 127
            im[free] = im[free] * 0.62 + np.array((70, 220, 90)) * 0.38
            Image.fromarray(im.astype(np.uint8)).save(a.preview)
            log(a.preview)
        if len(starts) < 2:
            log('no two bases fit here')
            return 1
        m = compose(at, starts, log, share=live.share)
        if a.png:
            picture(m, a.png)
            log(a.png)
        if a.map:
            import worldmap
            m.surround(s, live.generate)
            log(worldmap.build_match(root, m, log=log, buildings=s.buildings))
    finally:
        live.close()
    return 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
