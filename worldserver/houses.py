"""Ordinary houses as simple bodies (12/12/2026, the owner: "from afar it may load simplified models, not the detailed ones - no need
to click on them or anything").

Near the camera a house of the map is one or more of the game's own models, chosen to fit its footprint. Past the ring of game
objects those were up to 9000 more full models, four draws each. Here every house gets a second look that costs next to nothing:
its true footprint pulled up to its height, with a flat or a pitched roof, a kind of wall (a small picture the game paints itself),
a colour, and the roof's colour from the satellite picture. The game lays sixteen chunks' houses into one buffer and draws them
together (engine GXFarHouses.cpp).

A chunk's payload (chunkgen.py) ends with them: u32 'HSE1', u32 count, and a house
    u64 id      its game objects' ids are id << 8 | n (a house whose pieces all fell is drawn no more)
    f32 z       the ground it stands on, world z
    f32 high    its walls, world units (a pitched roof comes on top)
    u8  corners, u8 wall (WALLS), u8 roof (0 flat, 1 a saddle, 2 a hip), u8 storeys
    u8*3 the walls' colour, u8*3 the roof's, u16 how many indices
    i16*2 * corners   the footprint, counter-clockwise, 1/8 world unit from the chunk's corner
    u8  * indices     a flat roof's triangles (a pitched one has none: its footprint is a rectangle, the game finds the ridge)
    and where the roof's bit 0x80 is set (a SOLID house, 13/12/2026, the owner: "the bigger buildings in one piece near too"):
    u8 n, f32*2 * n   its objects' boxes, length and width: object n of it (id & 255) is unseen, the body is drawn near as well
An older game reads the water before it and stops there.

Plain Python and numpy: the same on every platform the server runs on.
"""
import math
import struct

import numpy as np

import geo
import landmarks

MAGIC = 0x31455348                      # 'HSE1'
GRAIN = 8.0                             # steps a world unit
HOUSE = struct.Struct('<QffBBBB3B3BH')
MOST_CORNERS = 48
WALLS = ['plaster', 'panel', 'brick', 'glass', 'office', 'metal']
PLASTER, PANEL, BRICK, GLASS, OFFICE, METAL = range(6)
FLAT, SADDLE, HIP = range(3)
SOLID = 0x80
SOLID_M2 = 700.0                        # a house this big is one body near too, as is every one that took more than one model
NOT_SOLID = {'church', 'fuel', 'hangar', 'air_base', 'air_civil', 'shed'}     # (the game's own models are the better look)

# what stands there when the map does not say how high it is (m), by chunkgen's class
HEIGHTS = {'house': 5.6, 'oldtown': 12.5, 'apt': 15.0, 'tower': 60.0, 'shop': 5.5, 'civic': 11.0, 'hospital': 15.0, 'school': 10.0,
           'church': 12.0, 'industrial': 8.0, 'farm': 5.0, 'farmhall': 6.5, 'shed': 2.8, 'hangar': 9.0, 'terminal': 12.0, 'fuel': 5.0,
           'pub': 7.0, 'sporthall': 9.0, 'mall': 10.0, 'air_base': 6.0, 'air_civil': 6.0}
PAINT = {
    PANEL: ['#e6dcc4', '#e9d9a6', '#e2bb9d', '#cbd6b6', '#bccbd4', '#dcdad2', '#e0cfae', '#d6c3b8', '#c8d4c6'],
    PLASTER: ['#e8dfc9', '#e2d2a8', '#dcc5a6', '#d8d3c6', '#cfd2c3', '#e3c6a4', '#d9ccb4', '#cdbfa6', '#e5dcd0'],
    BRICK: ['#8f5844', '#9c6a50', '#a87a5c', '#7f5242', '#b08a6c'],
    GLASS: ['#7d95a6', '#8aa0ac', '#6f8796', '#9aa9ae'],
    OFFICE: ['#c9c7c0', '#bdbbb2', '#d3cec2', '#b4b6b4'],
    METAL: ['#b9bdbe', '#a9b3b8', '#c4c0b4', '#9fa8a2', '#b7b0a2'],
}
SAND = ['#d9c7a0', '#cfba92', '#e0d2b2', '#c9b389', '#d6c8ab']      # Arabia, North Africa, Central Asia
PITCHED = {'house', 'oldtown', 'farm', 'farmhall', 'church', 'pub'}
TILES = np.array([150.0, 88.0, 66.0])
GREY = np.array([128.0, 126.0, 122.0])


def _wall(cls, style, high_m, area_m2, seed):
    if cls in ('industrial', 'farmhall', 'shed', 'hangar', 'air_base', 'air_civil', 'fuel', 'sporthall', 'mall'):
        return METAL
    if cls in ('tower', 'terminal') or high_m >= 45.0:
        return GLASS if seed % 3 else OFFICE
    if cls == 'apt':
        if style == 'eu' and high_m >= 9.0:
            return PANEL                                    # (Berlin and east of it)
        if style == 'america' and high_m >= 9.0:
            return OFFICE if seed % 5 == 0 else BRICK
        return OFFICE if high_m >= (20.0 if style == 'asia' else 32.0) else PLASTER
    if cls in ('civic', 'hospital', 'school') or (cls == 'shop' and area_m2 > 600.0):
        return OFFICE if seed % 2 else PLASTER
    if cls in ('house', 'oldtown', 'pub', 'shop') and style in ('eu', 'west') and seed % 7 == 0 or style == 'america' and seed % 5 < 2:
        return BRICK
    return PLASTER


def region(lat, lon):
    """chunkgen's building set by where the place is, its 'eu' told apart: blocks of panels stand in Central and Eastern Europe."""
    import gconst
    style = gconst.region_style(lat, lon)
    if style == 'eu':
        return 'america' if lon < -25.0 else 'west' if lon < 9.5 or lat < 42.0 or lon > 100.0 else 'eu'
    return style


def _hex(text):
    return [int(text[k:k + 2], 16) for k in (1, 3, 5)]


def _clip(rgb):
    return [int(v) for v in np.clip(np.round(rgb), 0, 255)]


def _roof_colour(picture, shape, style, seed):
    """The picture's colour where the house stands, without the green of the gardens its ten metres mix in."""
    if picture is None:
        base = TILES if shape != FLAT and style != 'america' else GREY
        return _clip(base * (0.88 + (seed >> 5) % 9 * 0.03))
    r, g, b = (float(v) for v in picture)
    g = min(g, (r + b) / 2.0 + 2.0)
    lum = (r + g + b) / 3.0
    rgb = (np.array([r, g, b]) - lum) * 1.3 + lum * 1.08 + 10.0
    if shape != FLAT and style in ('eu', 'west') and r - b > 8.0:     # a warm one under a pitched roof: tiles
        rgb = rgb * 0.45 + TILES * (0.55 * np.clip(lum / 105.0, 0.75, 1.3))
    return _clip(np.clip(rgb * (0.95 + (seed >> 5) % 5 * 0.025), 48.0, 222.0))


def _outline(ring, upm):
    """The footprint the body stands on: counter-clockwise, without corners that are none, MOST_CORNERS at most; None: no area."""
    ring = landmarks.ccw([(float(x), float(y)) for x, y in ring])
    by = 0.35 * upm
    out = landmarks.thin(ring, by) if len(ring) > 4 else ring
    while len(out) > MOST_CORNERS:
        by *= 1.5
        out = landmarks.thin(out, by)
    return out if len(out) >= 3 and landmarks.area2(out) > 1.0 else None


def boxes(b, rect, upm):
    """What a solid house blocks and takes hits with: [(x, y, length, width)] along its rectangle's angle, the biggest first. A full
    rectangle is one; a court, an L or a U is a few, so that its yard stays free."""
    cx, cy, L, W, th = rect
    if b.area > 0.72 * L * W:
        return [(cx, cy, L, W)]
    c, s, ring = math.cos(th), math.sin(th), b.ring.tolist()
    nu, nv = (min(16, max(1, int(round(d / (6.0 * upm))))) for d in (L, W))
    du, dv, runs, open_ = L / nu, W / nv, [], {}
    for j in range(nv + 1):
        row, i = {}, 0
        while j < nv and i < nu:
            k = i
            while k < nu and geo.point_in_poly(cx + ((k + .5) * du - L / 2) * c - ((j + .5) * dv - W / 2) * s,
                                               cy + ((k + .5) * du - L / 2) * s + ((j + .5) * dv - W / 2) * c, ring):
                k += 1
            if k > i:
                row[(i, k)] = open_.pop((i, k), j)
            i = k + 1
        runs += [(i, k, j0, j) for (i, k), j0 in open_.items()]
        open_ = row
    out = []
    for i, k, j0, j1 in runs:
        u, v = (i + k) / 2 * du - L / 2, (j0 + j1) / 2 * dv - W / 2
        out.append((cx + u * c - v * s, cy + u * s + v * c, (k - i) * du, (j1 - j0) * dv))
    out.sort(key=lambda q: -q[2] * q[3])
    return out[:12] or [(cx, cy, L, W)]


def body(b, rect, cls, oid, z, ox, oy, upm, style, seed, picture, solid=None):
    """One house's record, or None. b: worlddata.Building, rect: its smallest rectangle, picture: the satellite's colour there."""
    cx, cy, L, W, th = rect
    area_m2 = b.area / upm ** 2
    known = b.height_m > 0
    high_m = float(b.height_m) if known else HEIGHTS.get(cls, 6.0) * (0.9 + (seed >> 2) % 5 * 0.05)
    high_m = min(max(high_m, 2.4), 830.0)
    if W > L:
        L, W, th = W, L, th + math.pi / 2
    shape = FLAT
    if cls in PITCHED and style in ('eu', 'west', 'america') and W < 17.0 * upm and L < 5.0 * W and b.area > 0.80 * L * W and high_m < 26.0:
        shape = HIP if (seed >> 8) % 4 == 0 and L < 2.2 * W else SADDLE
    if shape != FLAT:
        c, s = math.cos(th), math.sin(th)
        k = math.sqrt(min(1.0, b.area / max(L * W, 1.0)))   # (as much ground as it really covers)
        u, v = L / 2 * k, W / 2 * k
        ring = [(cx - u * c + v * s, cy - u * s - v * c), (cx + u * c + v * s, cy + u * s - v * c),
                (cx + u * c - v * s, cy + u * s + v * c), (cx - u * c - v * s, cy - u * s + v * c)]
        if known:                                           # (the map's height is the ridge's: the roof rises a third of its depth)
            high_m = max(2.4, high_m - 0.34 * W / upm)
        index = b''
    else:
        ring = _outline(b.ring, upm)
        if ring is None:
            return None
        at = {}
        for k, p in enumerate(ring):
            at.setdefault(p, k)
        index = bytes(at[p] for t in landmarks.triangles(ring) for p in t)
        if not index:
            return None
    xy = np.round((np.array(ring) - (ox, oy)) * GRAIN)
    if np.abs(xy).max() > 32767:
        return None                                         # (over 600 m past its chunk: none such)
    wall = _wall(cls, style, high_m, area_m2, seed)
    paint = SAND if style == 'me' and wall in (PLASTER, OFFICE) else PAINT[wall]
    colour = _hex(paint[(seed >> 4) % len(paint)])
    storey = 2.8 if wall == PANEL else 4.2 if wall == METAL else 3.2
    return HOUSE.pack(oid, z, high_m * upm, len(ring), wall, shape | (SOLID if solid else 0), min(255, max(1, int(round(high_m / storey)))), *colour,
                      *_roof_colour(picture, shape, style, seed), len(index)) + xy.astype('<i2').tobytes() + index + (
                          struct.pack(f'<B{2 * len(solid)}f', len(solid), *(d for q in solid for d in q[2:])) if solid else b'')


def section(made, found, ox, oy):
    """A chunk's houses as its payload's end. found: [(building, its rectangle, class, id, seed, its boxes or None)] (chunkgen._chunk_buildings)."""
    upm, style = made.grid.upm, region(made.grid.lat0, made.grid.lon0)
    pictures = None
    tiles = getattr(made.gen.data, 'snowtiles', None)
    if found and tiles is not None:
        lat, lon = made.grid.from_units(np.array([f[0].cx for f in found]), np.array([f[0].cy for f in found]))
        pictures = tiles.colours(lat, lon)
    out = []
    for k, (b, rect, cls, oid, seed, solid) in enumerate(found):
        z = float(made._z_at(np.array([b.cx]), np.array([b.cy]))[0])
        one = body(b, rect, cls, oid, z, ox, oy, upm, style, seed,
                   None if pictures is None or np.isnan(pictures[k, 0]) else pictures[k], solid)
        if one is not None:
            out.append(one)
    return struct.pack('<II', MAGIC, len(out)) + b''.join(out)


def parse(payload, p):
    """The houses at `p` of a chunk's payload (tests, the preview): [dict]."""
    if len(payload) < p + 8 or struct.unpack_from('<I', payload, p)[0] != MAGIC:
        return []
    count, p, out = struct.unpack_from('<I', payload, p + 4)[0], p + 8, []
    for _ in range(count):
        v = HOUSE.unpack_from(payload, p)
        p += HOUSE.size
        n, m = v[3], v[13]
        ring = np.frombuffer(payload, '<i2', 2 * n, p).reshape(n, 2) / GRAIN
        p += 4 * n
        out.append(dict(id=v[0], z=v[1], high=v[2], wall=v[4], roof=v[5] & 127, boxes=[], storeys=v[6], colour=v[7:10], top=v[10:13], ring=ring,
                        index=np.frombuffer(payload, np.uint8, m, p)))
        p += m
        if v[5] & SOLID:
            out[-1]['boxes'] = np.frombuffer(payload, '<f4', 2 * payload[p], p + 1).reshape(-1, 2).tolist()
            p += 1 + 8 * payload[p]
    if p != len(payload):
        raise ValueError(f'the houses end at {p}, the payload at {len(payload)}')
    return out
