"""THE REAL BUILDINGS ROUND ANY PLACE ON EARTH (12/12/2026, the owner: "the cities of the whole world", "find the one source with
the most of them and let it be read for the location and made into ours by itself"). HANDOFF/LANDMARKS.md.

around(world, grid) -> the list of buildings that get a model of their own round a place: those whose real shape is known
(overture.py: parts with heights and roofs), the tall ones and the known kinds (cathedrals, castles ...), the best MOST of
them; landmarks.py makes the game's models of them, chunkgen.py puts them down instead of the ordinary house.

The same list for every process and every visit: it belongs to the grid (the 0.05 degree anchor), not to the spot the player
picked, and is kept in <cache>/landmarks/<grid>.json.gz. With no answer from the network the place opens with the hand-made
ones alone (landmarks.json) and the rest comes the next time.

    python realbuildings.py LAT LON         what is found round a place
"""
import base64
import gzip
import json
import math
import os
import sys
import time
import zlib

import numpy as np
from PIL import Image, ImageColor, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'generator'))
import geo                                                  # noqa: E402

import landmarks                                            # noqa: E402
import mvt                                                  # noqa: E402
import overture                                             # noqa: E402

VERSION = 1                     # of what this makes of the tiles: lists of another one are made again
REACH_M = 5500.0                # m from the grid's anchor: the place itself is at most ~2.8 km from it
MOST = 300                      # buildings with a model of their own a place (config.json "real_buildings"; 0 = none)
LONGEST_M = 450.0               # a longer one (a terminal, a hall) stays what the game makes of it
PARTS_MOST = 260                # parts of one building, the biggest first
FLOOR = 3.4                     # m, a storey whose height nobody gave
EXTENT = 4096
EARTH = 40075016.686

KINDS = {'cathedral': 12, 'castle': 12, 'palace': 10, 'fort': 8, 'basilica': 10, 'mosque': 8, 'temple': 8, 'church': 5, 'monastery': 6,
         'synagogue': 5, 'stadium': 6, 'museum': 5, 'government': 5, 'theatre': 5, 'opera': 6, 'monument': 8, 'shrine': 4, 'parliament': 8,
         'train_station': 4, 'library': 3, 'university': 2, 'civic': 2, 'public': 2, 'hotel': 1, 'tower': 8}
SHAPED = {'pyramidal', 'dome', 'onion', 'spherical'}
# castles nobody gave a height (most of Slovakia's): their names tell what they are, guess() how high they stand
CASTLE_WORDS = set('zámok zámek zamek hrad hradný castle schloss burg château chateau castello castillo castelo citadel citadela citadelle '
                   'citadella palác palace palais palazzo palacio pałac palast kaštieľ kastély vár fortress fort замок дворец alcázar '
                   'kasáreň pevnosť'.split())
TOWER_WORDS = set('veža věž wieża tower turm torre tour torony bašta bastion donjon башня'.split())
NO_CASTLE = set('hotel cinema kino restaurant reštaurácia shop bar pub garage parking stop burger casino club fitness residence'.split())


def guess(props, ground):
    """-> (height, its roof's, the roof's shape, the kind) of a building nobody measured; None: the game's own house will do."""
    if props.get('height') or ground < 30:
        return None
    words = set(''.join(c if c.isalpha() else ' ' for c in str(props.get('@name') or '').lower()).split())
    floors, kind = props.get('num_floors') or 0, props.get('class')
    if not words & NO_CASTLE:
        if words & TOWER_WORDS and ground < 260:
            h = max(floors * 4.2, min(34.0, max(14.0, 2.1 * math.sqrt(ground))))
            return h * 1.3, h * .3, 'pyramidal', 'fort'
        if (words & CASTLE_WORDS or kind in ('castle', 'palace', 'fort')) and ground < 9000:
            h = max(floors, 3) * 4.2
            return h + 5.0, 5.0, 'hipped', 'castle'
    if kind in ('cathedral', 'basilica') and ground > 300:
        h = min(30.0, .42 * math.sqrt(ground) + 4.0)
        return h * 1.45, h * .45, 'hipped', kind
    return None


def tile_box(grid):
    """The tiles round the anchor: x0, y0, x1, y1 (the last ones included)."""
    n = 1 << overture.Z
    k = math.cos(math.radians(grid.lat0))
    dlat, dlon = REACH_M / 111320.0, REACH_M / (111320.0 * k)

    def at(lat, lon):
        return (lon + 180.0) / 360.0 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    x0, y0 = at(grid.lat0 + dlat, grid.lon0 - dlon)
    x1, y1 = at(grid.lat0 - dlat, grid.lon0 + dlon)
    return int(x0), int(y0), int(x1), int(y1)


def _wanted(layer, props):
    """What is worth its geometry: the rest of a city's thousands of outlines is not even unpacked."""
    if props.get('is_underground'):
        return False
    return layer == 'building_part' or bool(props.get('has_parts')) or (props.get('height') or 0) >= 12 or \
        (props.get('num_floors') or 0) >= 5 or props.get('class') in KINDS or bool(props.get('@name')) and guess(props, 100.0) is not None


def _clip(ring, lo, hi):
    """A ring cut to the square lo..hi (Sutherland-Hodgman)."""
    for axis, bound, sign in ((0, lo, 1), (0, hi, -1), (1, lo, 1), (1, hi, -1)):
        out = []
        for k, p in enumerate(ring):
            q = ring[k - 1]
            a, b = (q[axis] - bound) * sign, (p[axis] - bound) * sign
            if (a < 0) != (b < 0):
                t = a / (a - b)
                out.append((q[0] + t * (p[0] - q[0]), q[1] + t * (p[1] - q[1])))
            if b >= 0:
                out.append(p)
        ring = out
        if len(ring) < 3:
            return []
    return ring


def read_tiles(tiles):
    """{(x, y): bytes} -> {id: (props, [[outer, hole, ...], ...] in pixels of the whole Earth, whole?)} of buildings and parts."""
    seen = {}
    for (tx, ty), data in sorted(tiles.items()):
        if not data:
            continue
        for layer, (extent, feats) in mvt.decode(data, {'building', 'building_part'}, _wanted).items():
            k = EXTENT / extent
            for gtype, polys, props in feats:
                if gtype != 3 or not props.get('id'):
                    continue
                polys = [[[(p[0] * k, p[1] * k) for p in ring] for ring in poly] for poly in polys]
                flat = [p for poly in polys for p in poly[0]]
                lo, hi = min(min(p) for p in flat), max(max(p) for p in flat)
                seen.setdefault((layer, props['id']), []).append((lo >= 0 and hi <= EXTENT, max(-lo, hi - EXTENT, 0), tx, ty, polys, props))
    out = {'building': {}, 'building_part': {}}
    edge = max((o[1] for pieces in seen.values() for o in pieces), default=0)      # how far the tiles reach past their square
    for (layer, key), pieces in seen.items():
        whole = [p for p in pieces if p[1] < edge - 1]                              # one tile has all of it
        if whole:
            _, _, tx, ty, polys, props = min(whole, key=lambda p: (p[1], p[2], p[3]))
            rings = polys
            use = [(tx, ty, rings)]
        else:                                                                       # cut by the edge: a piece from each
            use = [(tx, ty, [[_clip(r, 0, EXTENT) for r in poly] for poly in polys]) for _, _, tx, ty, polys, _ in pieces]
            props = pieces[0][5]
        polys = []
        for tx, ty, rings in use:
            for poly in rings:
                if poly and len(poly[0]) >= 3:
                    polys.append([[(tx * EXTENT + x, ty * EXTENT + y) for x, y in r] for r in poly if len(r) >= 3])
        if polys:
            out[layer][key] = (props, polys, bool(whole))
    return out


def area(ring):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2


def height_of(props):
    h = props.get('height')
    return float(h) if h else float(props.get('num_floors') or 0) * FLOOR


def score(props, parts, size, ground):
    """How much a building is worth a model of its own; 0: none. parts: the properties of its measured parts; size: its longest
    side in m; ground: its m2."""
    tall = max([height_of(props)] + [height_of(p) for p in parts])
    kind = KINDS.get(props.get('class'), 0)
    name = bool(props.get('@name'))
    if size > LONGEST_M or ground < 12.0 or tall < 4.0:
        return 0.0
    if not (len(parts) >= 2 and (tall >= 11.0 or name or kind) or tall >= 30.0 or kind >= 5 and tall >= 8.0 or
            props.get('roof_shape') in SHAPED and tall >= 15.0):
        return 0.0
    sight = 8.0 if props.get('subtype') == 'entertainment' and name else 0.0       # (a tourist sight, in Overture's words)
    return (6.0 if len(parts) >= 2 else 0.0) + min(len(parts), 50) * 0.5 + min(tall, 420.0) / 7.0 + kind + 4.0 * name + sight + \
        min(math.sqrt(ground), 120.0) / 15.0


def name_of(props):
    """Its English name, else its own."""
    try:
        common = json.loads(props.get('names') or '{}').get('common') or {}
    except (ValueError, AttributeError):
        common = {}
    return str(common.get('en') or props.get('@name') or '')[:60]


def colour(text):
    """A colour as people write it -> one of not too many (#rrggbb), so buildings share their textures; None: none."""
    t = str(text or '').lower().replace('_', '').replace(' ', '')
    if not t:
        return None
    try:
        r = landmarks.rgb(t) if t in landmarks.COLOURS else ImageColor.getrgb(t)[:3]
    except ValueError:
        return None
    top = max(r)                                            # (a pure yellow is a mapper's, not a house's)
    r = [max(v, int(top * .45)) for v in r]
    return '#' + ''.join(f'{max(40, min(240, (v + 10) // 20 * 20)):02x}' for v in r)


def squared(ring, th, px):
    """The tiles' grain (px metres) taken out of a ring: sides that run nearly along the building's axes run along them."""
    n, lines = len(ring), []
    for k in range(n):
        a, b = ring[k], ring[(k + 1) % n]
        ln, d = math.dist(a, b), math.atan2(b[1] - a[1], b[0] - a[0])
        off = (d - th + math.pi / 4) % (math.pi / 2) - math.pi / 4
        if abs(off) < min(0.12, 1.2 * px / max(ln, 0.1)):
            d -= off
        lines.append(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.cos(d), math.sin(d)))
    out = []
    for k in range(n):
        (ax, ay, au, av), (bx, by, bu, bv) = lines[k - 1], lines[k]
        det = au * bv - av * bu
        p = ring[k]
        if abs(det) > 0.2:
            t = ((bx - ax) * bv - (by - ay) * bu) / det
            q = (ax + t * au, ay + t * av)
            if math.dist(q, p) < 2.0 * px:
                p = q
        out.append(p)
    return out


def _near(x, y, ring, by):
    """Is the point within `by` of the ring's line?"""
    for (ax, ay), (bx, by_) in zip(ring, ring[1:] + ring[:1]):
        dx, dy = bx - ax, by_ - ay
        k = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / max(dx * dx + dy * dy, 1e-9)))
        if math.hypot(x - ax - k * dx, y - ay - k * dy) < by:
            return True
    return False


def entry(key, props, polys, parts, whole, value):
    """A building -> landmarks.json's kind of entry, with `solid` parts: everything in metres, x along its long side."""
    n = (1 << overture.Z) * EXTENT
    pts = [p for poly in polys for p in poly[0]]
    X, Y = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    lat0 = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * Y / n))))
    px = EARTH * math.cos(math.radians(lat0)) / n

    def metres(ring):
        return [((x - X) * px, (Y - y) * px) for x, y in ring]
    mr = geo.min_rect(metres(pts))
    if mr is None:
        return None
    cx, cy, L, W, th = mr
    c, s = math.cos(th), math.sin(th)

    def local(ring, fine=0.12):
        r = landmarks.thin(metres(ring), 0.45 * px)
        if len(r) < 3:
            return []
        r = [((x - cx) * c + (y - cy) * s, -(x - cx) * s + (y - cy) * c) for x, y in r]
        r = landmarks.thin(squared(r, 0.0, px), fine)
        while len(r) > 70:
            fine *= 1.6
            r = landmarks.thin(r, fine)
        return [[round(x, 2), round(y, 2)] for x, y in r]
    total = height_of(props)
    solid = []

    def add(p, shape_polys, entire):
        top = height_of(p)
        low = float(p.get('min_height') or (p.get('min_floor') or 0) * FLOOR)
        roof = p.get('roof_shape') or 'flat'
        rh = float(p.get('roof_height') or 0.0)
        if not top:
            top = total or (low + FLOOR + rh)
        if top <= low + 0.05:
            return
        for poly in shape_polys:
            ring = local(poly[0])
            if len(ring) < 3 or area(ring) < 0.25:
                continue
            q = dict(ring=ring, z0=round(low, 2), z1=round(top, 2))
            holes = [h for h in (local(h) for h in poly[1:]) if len(h) >= 3 and area(h) > 1.5]
            if holes:
                q['holes'] = holes
            if roof != 'flat':
                if entire:
                    q['roof'] = roof
                    if rh:
                        q['rh'] = round(min(rh, top - low), 2)
                elif rh:                                    # (half a gable is none: a flat roof at its middle)
                    q['z1'] = round(top - min(rh, top - low) / 2, 2)
            for name, v in (('c', colour(p.get('facade_color'))), ('m', p.get('facade_material')), ('rc', colour(p.get('roof_color'))),
                            ('rm', p.get('roof_material')), ('fl', p.get('num_floors')), ('dir', p.get('roof_direction')),
                            ('across', p.get('roof_orientation') == 'across')):
                if v:
                    q[name] = v
            solid.append(q)
    measured = [p for p in parts if height_of(p[0])]
    if len(measured) >= 2 or measured and not total:
        for p in sorted(parts, key=lambda p: -sum(area(poly[0]) for poly in p[1]) * max(height_of(p[0]), 1.0))[:PARTS_MOST]:
            add(*p)
    ground = sum(area(p['ring']) - sum(area(h) for h in p.get('holes', ())) for p in solid if p['z0'] < 2.5)
    outline = [r for r in (local(poly[0]) for poly in polys) if len(r) >= 3]
    floor = sum(area(poly[0]) - sum(area(h) for h in poly[1:]) for poly in polys) * px * px
    if not outline:
        return None
    if not solid:
        add(props, polys, whole)
    elif ground < 0.55 * floor:                             # what the parts leave open stands as low as they say it does
        lows = sorted(p['z1'] for p in solid if p['z0'] < 2.5) or [p['z1'] for p in solid]
        base = {k: v for k, v in props.items() if not k.startswith('roof')}
        base['height'] = min(lows[len(lows) // 3], total or 99.0, 0.6 * max(p['z1'] for p in solid) + 2.0)
        # ... but as high as what would hang in the air above it (Saint Peter's: its domes are mapped, the church is not);
        # what lies on other parts spans a gate or sits on a shaft (an arch of triumph, a television tower): nothing under it
        hang = []
        for p in solid:
            if p['z0'] > 4.0 and area(p['ring']) > 20.0:
                spots = [landmarks.middle([tuple(v) for v in p['ring']])] + [tuple(v) for v in p['ring']]
                for o in solid:                             # (a shaft of which only the foot is mapped goes on to what it carries)
                    if p['z0'] > 60.0 and o['z0'] < 2.5 and o['z1'] < p['z0'] and 'roof' not in o and area(o['ring']) > .08 * area(p['ring']) and \
                            geo.point_in_poly(*landmarks.middle([tuple(v) for v in o['ring']]), p['ring']) and area(o['ring']) < area(p['ring']):
                        o['z1'] = p['z0']
                if not any(o is not p and o['z0'] < p['z0'] - .5 and o['z1'] > p['z0'] - 1.5 and
                           (any(geo.point_in_poly(x, y, o['ring']) or _near(x, y, o['ring'], .8) for x, y in spots) or
                            geo.point_in_poly(*landmarks.middle([tuple(v) for v in o['ring']]), p['ring'])) for o in solid):
                    hang.append(p['z0'])
        if hang:
            base['height'] = max(min(hang), base['height'] if total else 0.0)
        elif sum(area(p['ring']) for p in solid) > 0.8 * floor:
            base = None
        if base:
            add(base, polys, False)
    if not solid:
        return None
    H = max(p['z1'] for p in solid)
    all_pts = [q for p in solid for q in p['ring']] + [q for r in outline for q in r]
    L, W = 2 * max(abs(q[0]) for q in all_pts), 2 * max(abs(q[1]) for q in all_pts)
    if max(L, W) > LONGEST_M:
        return None
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (Y - cy / px) / n))))
    lon = (X + cx / px) / n * 360.0 - 180.0
    volume = floor * H
    out = dict(name=name_of(props), kind=props.get('class') or props.get('subtype') or '', value=round(value, 1),
               health=int(min(12000, max(1500, 1500 + volume / 25.0)) // 100 * 100), lat=round(lat, 7), lon=round(lon, 7), angle=round(th, 5),
               box=[round(L, 2), round(W, 2), round(H, 2)], solid=solid, outline=outline)
    for name, v in (('c', colour(props.get('facade_color'))), ('m', props.get('facade_material')), ('rc', colour(props.get('roof_color'))),
                    ('rm', props.get('roof_material'))):
        if v:
            out[name] = v
    if props.get('class') == 'bridge_structure':
        out['pad'] = False
    return out


def choose(tiles, most, hand=()):
    """The tiles -> the entries, the best first. hand: landmarks.json's: what stands there already."""
    found = read_tiles(tiles)
    of = {}
    for key, (props, polys, whole) in found['building_part'].items():
        of.setdefault(props.get('building_id'), []).append((props, polys, whole))
    n = (1 << overture.Z) * EXTENT
    ranked = []
    for key, (props, polys, whole) in found['building'].items():
        Y = polys[0][0][0][1]
        px = EARTH / math.cosh(math.pi * (1 - 2 * Y / n)) / n
        pts = [p for poly in polys for p in poly[0]]
        size = math.hypot(max(p[0] for p in pts) - min(p[0] for p in pts), max(p[1] for p in pts) - min(p[1] for p in pts)) * px
        parts, ground = of.get(key, []), sum(area(poly[0]) for poly in polys) * px * px
        if not any(height_of(p[0]) for p in parts):
            known = guess(props, ground)
            if known:
                props = {**props, 'height': known[0], 'roof_height': known[1], 'roof_shape': known[2], 'class': known[3]}
                found['building'][key] = (props, polys, whole)
        v = score(props, [p[0] for p in parts if height_of(p[0])], size, ground)
        if v > 0:
            ranked.append((-v, key))
    out = []
    for v, key in sorted(ranked):
        if len(out) >= most:
            break
        props, polys, whole = found['building'][key]
        e = entry(key, props, polys, of.get(key, []), whole, -v)
        if e is None or any(_same(e, h) for h in hand):
            continue
        out.append(e)
    return out


def _same(e, h):
    """Does the hand-made landmark h stand where e does?"""
    dx = (e['lon'] - h['lon']) * 111320.0 * math.cos(math.radians(h['lat']))
    dy = (e['lat'] - h['lat']) * 111320.0
    c, s = math.cos(h['angle']), math.sin(h['angle'])
    u, v = dx * c + dy * s, -dx * s + dy * c
    by = 45.0 if h['key'] == 'UFO' else 4.0                 # (its saucer hangs beside the foot its box is of)
    return abs(u) < h['box'][0] / 2 + by and abs(v) < h['box'][1] / 2 + by


# ---- WHAT EVERY BUILDING IS (13/12/2026, the owner: "some blocks of flats have walls of glass, and the Aupark looks like a block of
# flats"). The map's tiles give a footprint and a height; Overture's the same footprints with their use, storeys, colour and
# material. A picture of the place, a cell each PLAN_M metres: the number of what stands there.
PLAN_VERSION = 1
PLAN_M = 4.0
USES = {}
for _use, _classes in dict(
        flats='apartments residential dormitory', office='office hotel government embassy',
        trade='commercial retail supermarket department_store mall shop', parking='parking',
        works='industrial warehouse factory manufacture hangar storage_tank transformer_tower depot',
        hall='sports_hall sports_centre stadium grandstand pavilion',
        public='school university college kindergarten hospital civic public library fire_station train_station clinic',
        house='house detached semidetached_house terrace bungalow villa farm cabin hut', shed='garage garages shed carport service kiosk roof',
        church='church cathedral chapel basilica monastery mosque synagogue temple').items():
    USES.update(dict.fromkeys(_classes.split(), _use))
SUBTYPES = dict(residential='flats', commercial='trade', industrial='works', education='public', medical='public', civic='public',
                transportation='public', religious='church', outbuilding='shed')


class Plan:
    """at(lat, lon) -> (use, storeys, '#rrggbb' or '', material), or None: nobody said anything of what stands there."""

    def __init__(self, kept):
        self.x0, self.y0, self.k = kept['x0'], kept['y0'], kept['k']
        self.table = kept['table']
        raw = np.frombuffer(zlib.decompress(base64.b64decode(kept['plan'])), '<u2')
        self.plan = raw.reshape(kept['size'][1], kept['size'][0])

    def at(self, lat, lon):
        n = (1 << overture.Z) * EXTENT
        x = (lon + 180.0) / 360.0 * n
        y = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
        i, j = int((x - self.x0) * self.k), int((y - self.y0) * self.k)
        if not (0 <= j < self.plan.shape[0] and 0 <= i < self.plan.shape[1]) or not self.plan[j, i]:
            return None
        return self.table[self.plan[j, i] - 1]


def what(props):
    """(use, storeys, colour, material) of one building's properties; None: nothing said."""
    kind, sub = str(props.get('class') or ''), str(props.get('subtype') or '')
    use = USES.get(kind) or SUBTYPES.get(sub, '')
    if use == 'flats' and not kind and (props.get('num_floors') or 3) < 3:
        use = 'house'
    floors = int(min(200, max(0, props.get('num_floors') or 0)))
    material = str(props.get('facade_material') or '')
    paint = colour(props.get('facade_color')) or ''
    return (use, floors, paint, material) if use or floors or paint or material else None


def plan(world, grid, ask=True):
    """The place's Plan, or None (no answer yet: the houses are guessed at, as everywhere the map says nothing)."""
    if int(world.cfg.get('real_buildings', MOST)) <= 0:
        return None
    name = ('landmarks', f'{grid.key}_plan{PLAN_VERSION}.json.gz')
    raw = world.cache.read(*name)
    if raw is not None:
        try:
            return Plan(json.loads(gzip.decompress(raw)))
        except (ValueError, OSError, EOFError, KeyError, zlib.error):
            pass
    if not ask:
        return None
    t = time.perf_counter()
    source = overture.Buildings(world.cache, world.net, world.log)
    x0, y0, x1, y1 = tile_box(grid)
    keys = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    tiles = dict(zip(keys, world.io_pool.map(lambda k: source.tile(*k), keys)))
    if any(v is None for v in tiles.values()):
        return None                                         # (kept only whole: what a house looks like must not change between visits)
    k = EARTH * math.cos(math.radians(grid.lat0)) / ((1 << overture.Z) * EXTENT) / PLAN_M      # cells a pixel of the tiles
    size = [int((b - a + 1) * EXTENT * k) + 1 for a, b in ((x0, x1), (y0, y1))]
    im = Image.new('I', size, 0)
    pen = ImageDraw.Draw(im)
    numbers, shapes = {}, []
    for (tx, ty), data in tiles.items():
        for _, (extent, feats) in (mvt.decode(data, {'building'}) if data else {}).items():
            q = EXTENT / extent * k
            ox, oy = (tx - x0) * EXTENT * k, (ty - y0) * EXTENT * k
            for gtype, polys, props in feats:
                it = what(props) if gtype == 3 and not props.get('is_underground') else None
                if it is None:
                    continue
                for poly in polys:
                    ring = [(ox + p[0] * q, oy + p[1] * q) for p in poly[0]]
                    if len(ring) >= 3:
                        shapes.append((-area(ring), ring, it))
    shapes.sort(key=lambda s: s[:2])                        # (the small ones over the big)
    for _, ring, it in shapes:
        number = numbers.setdefault(it, len(numbers) + 1)
        if number < 65535:
            pen.polygon(ring, fill=number)
    cells = np.asarray(im).astype('<u2')
    kept = dict(x0=x0 * EXTENT, y0=y0 * EXTENT, k=k, size=size, table=list(numbers)[:65534],
                plan=base64.b64encode(zlib.compress(cells.tobytes(), 6)).decode('ascii'))
    world.cache.write(gzip.compress(json.dumps(kept, separators=(',', ':')).encode('utf-8'), 1, mtime=0), *name)
    world.log(f'what the buildings are: {len(shapes)} known round the place, {time.perf_counter() - t:.1f} s')
    return Plan(kept)


def around(world, grid, ask=True):
    """The entries of the place, each with its `code` (landmarks.key): the hand-made ones in reach and the found ones.
    ask=False: from the disk only (the worker processes: they get what the server found)."""
    hand = [lm for lm in landmarks.load() if math.hypot((lm['lat'] - grid.lat0) * 111320.0,
                                                        (lm['lon'] - grid.lon0) * 111320.0 * math.cos(math.radians(grid.lat0))) < 2.5 * REACH_M]
    most = int(world.cfg.get('real_buildings', MOST))
    if most <= 0:
        return hand
    name = ('landmarks', f'{grid.key}_{VERSION}.{landmarks.VERSION}_{most}.json.gz')
    kept = None
    raw = world.cache.read(*name)
    if raw is not None:
        try:
            kept = json.loads(gzip.decompress(raw))
        except (ValueError, OSError, EOFError):
            pass
    if kept is None or not kept['complete'] and ask:
        if not ask:
            return hand
        t = time.perf_counter()
        source = overture.Buildings(world.cache, world.net, world.log)
        x0, y0, x1, y1 = tile_box(grid)
        keys = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
        tiles = dict(zip(keys, world.io_pool.map(lambda k: source.tile(*k), keys)))
        none = sum(v is None for v in tiles.values())
        took = time.perf_counter() - t
        if none == len(keys):
            world.log('real buildings: no answer - the place opens with the ordinary houses')
            return hand + (kept['buildings'] if kept else [])
        found = choose(tiles, most, hand)
        for e in found:
            e['code'] = e['key'] = landmarks.key(e)
        kept = dict(complete=not none, buildings=found)
        world.cache.write(gzip.compress(json.dumps(kept, ensure_ascii=False, separators=(',', ':')).encode('utf-8'), 6, mtime=0), *name)
        world.log(f'real buildings: {len(found)} round the place ({", ".join(e["name"] for e in found[:6] if e["name"])} ...), '
                  f'{len(keys)} tiles in {took:.1f} s, {time.perf_counter() - t:.1f} s in all' + (f', {none} tiles did not answer' if none else ''))
    return hand + kept['buildings']


if __name__ == '__main__':
    import world as world_mod
    import worldgrid
    w = world_mod.World(os.path.normpath(os.path.join(HERE, '..')))
    g = worldgrid.WorldGrid(*worldgrid.snap_anchor(float(sys.argv[1]), float(sys.argv[2])))
    for e in around(w, g):
        print(e.get('value', '-'), e['code'], e['name'], e.get('kind', ''), e['box'], len(e.get('solid', ())), 'parts')
