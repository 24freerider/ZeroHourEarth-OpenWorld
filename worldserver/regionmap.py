"""The conquest's district map: a picture of the region (server.py REGIONMAP, the game's GXConquestMap).

The land from the Shortbread vector tiles at zoom 10 (the ones sources.places reads for the towns: one tile is about
25 km a side here, a region needs a few): forests and woods, fields, meadows, built-up land, water and rivers, the
main roads; shaded by the hills (the elevation tiles, about 120 m a sample). North up; the box is the session's world
units (worldgrid: what the game calls absolute), so the game lays it under its towns as it is.
"""
import gzip
import math
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import mvt
import sources

Z = 10

# Shortbread land kinds -> colour (a map's, muted: the towns and armies are drawn over it)
LAND = {
    'forest': (74, 104, 62), 'wood': (74, 104, 62), 'scrub': (112, 132, 86), 'heath': (128, 138, 96),
    'meadow': (148, 168, 104), 'grass': (148, 168, 104), 'grassland': (148, 168, 104), 'park': (132, 160, 100),
    'village_green': (140, 166, 102), 'recreation_ground': (140, 166, 102), 'orchard': (128, 156, 92),
    'vineyard': (150, 150, 96), 'allotments': (156, 160, 108), 'cemetery': (130, 146, 112),
    'farmland': (196, 186, 136), 'farmyard': (180, 168, 136),
    'residential': (168, 158, 148), 'commercial': (172, 152, 146), 'retail': (172, 152, 146),
    'industrial': (160, 152, 160), 'railway': (150, 146, 144), 'military': (150, 140, 130),
    'quarry': (170, 160, 150), 'landfill': (150, 140, 120), 'brownfield': (160, 150, 130),
    'bare_rock': (160, 156, 150), 'sand': (210, 196, 150), 'beach': (210, 196, 150), 'swamp': (110, 140, 120),
    'wet_meadow': (126, 150, 112), 'marsh': (110, 140, 120), 'bog': (110, 134, 116), 'glacier': (230, 236, 240),
}
BASE = (184, 178, 128)                 # what no polygon covers: open fields
WATER = (82, 122, 164)
ROADS = {'motorway': ((226, 146, 58), 4), 'trunk': ((232, 168, 70), 3), 'primary': ((238, 204, 104), 3),
         'secondary': ((242, 228, 170), 2), 'tertiary': ((236, 232, 214), 1)}
RAIL = ((90, 84, 84), 1)
RIVERS = {'river': 3, 'canal': 2}
# the detail (protocol 8): widths in metres, drawn at a couple of metres a pixel
ROADS_M = {'motorway': ((226, 146, 58), 22.0), 'trunk': ((232, 168, 70), 16.0), 'primary': ((238, 204, 104), 12.0),
           'secondary': ((242, 228, 170), 10.0), 'tertiary': ((236, 232, 214), 8.0),
           'unclassified': ((228, 224, 210), 6.0), 'residential': ((228, 224, 210), 6.0),
           'living_street': ((228, 224, 210), 5.0), 'pedestrian': ((214, 206, 196), 5.0),
           'service': ((214, 210, 198), 3.5), 'track': ((176, 150, 110), 3.0)}
RAIL_M = ((90, 84, 84), 3.0)
RIVERS_M = {'river': 24.0, 'canal': 12.0, 'stream': 3.0, 'ditch': 2.0, 'drain': 2.0}
BUILDING = (150, 132, 122)
BUILDING_EDGE = (96, 84, 78)


def px_wide(metres, mpp):
    return max(1, int(round(metres / mpp)))


def _tile(cache, net, z, tx, ty, log):
    src = sources.VECTOR_SOURCE
    data = cache.read('vec', src['name'], z, tx, f'{ty}.{src["ext"]}')
    if data is None:
        status, data = net.get(src['url'].format(z=z, x=tx, y=ty))
        if status in (204, 404):
            data = b''
        elif status != 200:
            log(f'region map: tile {z}/{tx}/{ty} failed ({status})')
            return None
        cache.write(data, 'vec', src['name'], z, tx, f'{ty}.{src["ext"]}')
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    return data


def render(session, radius_m, size=1024, log=print, centre=None, half_m=2000.0):
    """(x0, y0, x1, y1, width, height, rgb bytes - rows from the north) of the region round the spawn; or, with
    `centre` (world units, protocol 8), the DETAIL: half_m each way round it from the street-level tiles (zoom 14:
    the buildings too, the roads as wide as they are), for the map zoomed in past what the region's picture shows."""
    t0 = time.perf_counter()
    world, grid = session.world, session.grid
    upm = grid.upm
    detail = centre is not None
    if detail:
        half = max(250.0, min(half_m, 5000.0)) * upm
        sx, sy = float(centre[0]), float(centre[1])
    else:
        half = radius_m * 1.12 * upm
        sx, sy = session.spawn[0], session.spawn[1]
    z = sources.VECTOR_SOURCE.get('z', 14) if detail else Z
    x0, y0, x1, y1 = sx - half, sy - half, sx + half, sy + half
    W = H = size
    s, w = grid.from_units(x0, y0)
    n, e = grid.from_units(x1, y1)
    s, w, n, e = float(s), float(w), float(n), float(e)

    def to_px(lat, lon):
        x, y = grid.to_units(lat, lon)
        return (np.asarray(x) - x0) / (x1 - x0) * W, (y1 - np.asarray(y)) / (y1 - y0) * H

    img = Image.new('RGB', (W, H), BASE)
    draw = ImageDraw.Draw(img)
    nt = 2 ** z

    def tile_xy(lat, lon):
        return (int((lon + 180.0) / 360.0 * nt),
                int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * nt))

    tx0, ty0 = tile_xy(n, w)
    tx1, ty1 = tile_xy(s, e)
    layers = {'land': [], 'water_polygons': [], 'water_lines': [], 'streets': []}
    if detail:
        layers['buildings'] = []
    for tx in range(tx0, tx1 + 1):
        for ty in range(ty0, ty1 + 1):
            data = _tile(world.cache, world.net, z, tx, ty, log)
            if not data:
                continue
            dec = mvt.decode(data, set(layers))
            for name in layers:
                extent, feats = dec.get(name, (4096, []))
                for gtype, parts, p in feats:
                    # lines: their paths; polygons (mvt: [[exterior, hole, ...], ...]): (ring, is a hole)
                    paths = [(pts, False) for pts in parts] if gtype != 3 else \
                        [(ring, k > 0) for poly in parts for k, ring in enumerate(poly)]
                    rings = []
                    for pts, hole in paths:
                        if len(pts) < 2:
                            continue
                        a = np.asarray(pts, float)
                        fx = (tx + a[:, 0] / extent) / nt
                        fy = (ty + a[:, 1] / extent) / nt
                        lon = fx * 360.0 - 180.0
                        lat = np.degrees(np.arctan(np.sinh(np.pi * (1.0 - 2.0 * fy))))
                        px, py = to_px(lat, lon)
                        rings.append((list(zip(px.tolist(), py.tolist())), hole))
                    if rings:
                        layers[name].append((gtype, rings, p))

    def kind(p):
        return str(p.get('kind', ''))

    # the land: the big kinds first (fields under woods under towns)
    order = {k: i for i, k in enumerate(('farmland', 'meadow', 'grass', 'grassland', 'orchard', 'vineyard', 'scrub',
                                         'heath', 'forest', 'wood'))}
    land = sorted((f for f in layers['land'] if f[0] == 3 and kind(f[2]) in LAND), key=lambda f: order.get(kind(f[2]), 50))
    for _, rings, p in land:
        for ring, hole in rings:                                    # a hole (a clearing): the open fields again
            if len(ring) >= 3:
                draw.polygon(ring, fill=BASE if hole else LAND[kind(p)])
    for gtype, rings, p in layers['water_polygons']:
        if gtype == 3:
            for ring, hole in rings:                                # a hole: an island
                if len(ring) >= 3:
                    draw.polygon(ring, fill=BASE if hole else WATER)
    mpp = (x1 - x0) / upm / W                                       # metres a pixel
    for gtype, rings, p in layers['water_lines']:
        width = px_wide(RIVERS_M.get(kind(p), 3.0), mpp) if detail else RIVERS.get(kind(p), 1)
        for ring, _ in rings:
            draw.line(ring, fill=WATER, width=width)
    # the detail's buildings (each its own shape at a couple of metres a pixel)
    for gtype, rings, p in layers.get('buildings', ()):
        if gtype == 3:
            for ring, hole in rings:
                if len(ring) >= 3 and not hole:
                    draw.polygon(ring, fill=BUILDING, outline=BUILDING_EDGE)

    # the hills: the elevation on a coarse grid, shaded from the north-west, laid over the land
    try:
        g = 256
        xs = x0 + (np.arange(g) + 0.5) / g * (x1 - x0)
        ys = y1 - (np.arange(g) + 0.5) / g * (y1 - y0)
        gx, gy = np.meshgrid(xs, ys)
        lat, lon = grid.from_units(gx.ravel(), gy.ravel())
        dz = world.dem.zoom_for(float(lat.mean()), (x1 - x0) / upm / g)
        elev = world.dem.sample(lat, lon, dz).reshape(g, g)
        cell = (x1 - x0) / upm / g                                  # metres a sample
        dzdx = np.gradient(elev, axis=1) / cell
        dzdy = -np.gradient(elev, axis=0) / cell                    # rows go south
        # light from the north-west, 45 degrees up; exaggerated three times (a region's hills are gentle at this size)
        nx, ny, nz = -dzdx * 3.0, -dzdy * 3.0, np.ones_like(elev)
        norm = np.sqrt(nx * nx + ny * ny + nz * nz)
        lx, ly, lz = -0.5, 0.5, 0.7071
        shade = (nx * lx + ny * ly + nz * lz) / norm / 0.7071        # 1 on the flat
        shade = np.clip(0.55 + 0.45 * shade, 0.45, 1.2)
        sh = Image.fromarray((np.clip(shade / 1.2, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR)
        a = np.asarray(img, np.float32) * (np.asarray(sh, np.float32)[..., None] / 255.0 * 1.2)
        img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
        draw = ImageDraw.Draw(img)
    except Exception as ex:                                         # offline: the map without its hills
        log(f'region map: no hill shading ({ex})')

    # the roads and railways over the shading (the detail: every street, as wide as it is; the smaller ones first)
    def style_of(k):
        if detail:
            st = ROADS_M.get(k) or (RAIL_M if k in ('rail',) else None)
            return None if st is None else (st[0], px_wide(st[1], mpp))
        return ROADS.get(k) or (RAIL if k in ('rail',) else None)

    streets = [(rings, style_of(kind(p))) for gtype, rings, p in layers['streets'] if gtype == 2]
    streets = sorted((f for f in streets if f[1] is not None), key=lambda f: f[1][1])
    for rings, style in streets:
        for ring, _ in rings:
            draw.line(ring, fill=(40, 36, 30), width=style[1] + 2)
    for rings, style in streets:
        for ring, _ in rings:
            draw.line(ring, fill=style[0], width=style[1])
    if not detail:
        img = img.filter(ImageFilter.SMOOTH)
    log(f'region map: {W} x {H}, {sum(len(v) for v in layers.values())} features, '
        f'{(tx1 - tx0 + 1) * (ty1 - ty0 + 1)} tiles, {time.perf_counter() - t0:.1f} s')
    return x0, y0, x1, y1, W, H, img.tobytes()
