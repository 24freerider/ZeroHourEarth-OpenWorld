"""The conquest's SITES: the region's real infrastructure worth fighting for (protocol 9, server.py M_SITES).

Power plants, airports, military grounds, big works, hospitals, radio masts and railway stations within the region,
from OpenStreetMap: ONE Overpass request for the region's box, kept on disk for good (the same box always gives the
same sites). Overpass is slow and often does not answer: until its answer is on disk the street-level vector tiles
serve (airfields, works, quarries, hospitals, towers, stations - no power plants or military grounds), and Overpass is
asked in the background for the next game. Each site: its middle in world units, its kind, a size (the radius of its
grounds, metres) and its name.
"""
import concurrent.futures
import gzip
import json
import math
import threading
import time

import mvt
from sources import OVERPASS, VECTOR_SOURCE, lonlat_to_merc, merc_to_lonlat

# kind codes (GXConquest.h SITE_*)
POWER, AIRPORT, MILITARY, INDUSTRY, HOSPITAL, TOWER, STATION = 1, 2, 3, 4, 5, 6, 7
NAMES = {POWER: 'Power plant', AIRPORT: 'Airfield', MILITARY: 'Military base', INDUSTRY: 'Works', HOSPITAL: 'Hospital',
         TOWER: 'Radio mast', STATION: 'Station'}
# how many of a kind the region keeps (the biggest), and how far apart two of a kind must be (m)
KEEP = {POWER: 4, AIRPORT: 3, MILITARY: 4, INDUSTRY: 6, HOSPITAL: 4, TOWER: 3, STATION: 5}
APART = {POWER: 800, AIRPORT: 2000, MILITARY: 1200, INDUSTRY: 1000, HOSPITAL: 800, TOWER: 1500, STATION: 1200}

QUERY = ('[out:json][timeout:{t}];('
         'nwr["power"="plant"]({b});'
         'nwr["aeroway"="aerodrome"]({b});'
         'nwr["landuse"="military"]({b});nwr["military"~"^(barracks|base|airfield|training_area)$"]({b});'
         'nwr["man_made"="works"]({b});way["landuse"="industrial"]["name"]({b});relation["landuse"="industrial"]["name"]({b});'
         'nwr["amenity"="hospital"]({b});'
         'nwr["man_made"~"^(mast|tower|communications_tower)$"]["tower:type"~"communication"]({b});'
         'nwr["man_made"="communications_tower"]({b});'
         'node["railway"="station"]["train"!="no"]({b});'
         ');out tags bb;')


def _kind(tags):
    if tags.get('power') == 'plant':
        return POWER
    if tags.get('aeroway') == 'aerodrome':
        return AIRPORT
    if tags.get('landuse') == 'military' or tags.get('military') in ('barracks', 'base', 'airfield', 'training_area'):
        return MILITARY
    if tags.get('amenity') == 'hospital':
        return HOSPITAL
    if tags.get('man_made') == 'communications_tower' or 'communication' in tags.get('tower:type', ''):
        return TOWER
    if tags.get('railway') == 'station':
        return STATION
    if tags.get('man_made') == 'works' or tags.get('landuse') == 'industrial':
        return INDUSTRY
    return 0


def _metres(lat, dlat, dlon):
    return dlat * 111320.0, dlon * 111320.0 * math.cos(math.radians(lat))


_asking = set()
_asking_lock = threading.Lock()


def _overpass(cache, net, key, box, log, timeout):
    """The box's Overpass answer onto disk (a background thread: the next game in the region has it)."""
    q = QUERY.format(t=timeout, b=box)
    t0 = time.perf_counter()
    try:
        for url in OVERPASS:
            status, raw = net.get(url, timeout=timeout + 30, params={'data': q})
            if status == 200 and raw[:1] == b'{':
                try:
                    js = json.loads(raw.decode('utf-8'))
                except ValueError:
                    continue
                cache.write(json.dumps(js).encode('utf-8'), 'osm', 'sites', key)
                log(f'sites: {len(js.get("elements", ()))} elements from Overpass in {time.perf_counter() - t0:.1f} s '
                    f'(kept for the next game here)')
                return
            time.sleep(1.0)
        log('sites: Overpass did not answer (the tiles\' sites serve)')
    finally:
        with _asking_lock:
            _asking.discard(key)


def _from_tiles(session, s, w, n, e, log):
    """The sites the street-level vector tiles carry (z14 Shortbread): airfields (their label, their runways),
    big works and quarries, hospitals, towers, railway stations - [(lat, lon, kind, size_m, name)]."""
    cache, net = session.world.cache, session.world.net
    src = VECTOR_SOURCE
    z = 14
    nn = float(1 << z)
    mx0, my0 = lonlat_to_merc(w, n)
    mx1, my1 = lonlat_to_merc(e, s)
    tx0, ty0, tx1, ty1 = int(float(mx0) * nn), int(float(my0) * nn), int(float(mx1) * nn), int(float(my1) * nn)
    lat_c = (s + n) / 2.0
    tile_m = 40075016.7 * math.cos(math.radians(lat_c)) / nn
    out = []

    def one(tx, ty):
        data = cache.read('vec', src['name'], z, tx, f'{ty}.{src["ext"]}')
        if data is None:
            status, data = net.get(src['url'].format(z=z, x=tx, y=ty))
            if status in (204, 404):
                data = b''
            elif status != 200:
                return []
            cache.write(data, 'vec', src['name'], z, tx, f'{ty}.{src["ext"]}')
        if data[:2] == b'\x1f\x8b':
            data = gzip.decompress(data)
        if not data:
            return []
        layers = mvt.decode(data, {'land', 'sites', 'pois', 'public_transport', 'streets'})
        got = []

        def at(px, py, extent):
            lon, lat = merc_to_lonlat((tx + px / extent) / nn, (ty + py / extent) / nn)
            return float(lat), float(lon)

        def box_size(pts, extent):
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            return (max(xs) - min(xs)) / extent * tile_m, (max(ys) - min(ys)) / extent * tile_m

        for name, (extent, feats) in layers.items():
            for gtype, parts, p in feats:
                kind = str(p.get('kind', ''))
                label = p.get('name') if isinstance(p.get('name'), str) else None
                if name == 'public_transport' and gtype == 1 and kind in ('aerodrome', 'station'):
                    for pts in parts:
                        for px, py in pts:
                            if 0 <= px < extent and 0 <= py < extent:
                                got.append((*at(px, py, extent), AIRPORT if kind == 'aerodrome' else STATION,
                                            600.0 if kind == 'aerodrome' else 150.0, label))
                elif name == 'streets' and gtype == 2 and kind == 'runway':
                    for line in parts:
                        if len(line) >= 2:
                            mx, my = box_size(line, extent)
                            cx, cy = sum(q[0] for q in line) / len(line), sum(q[1] for q in line) / len(line)
                            if 0 <= cx < extent and 0 <= cy < extent:
                                got.append((*at(cx, cy, extent), AIRPORT, max(300.0, math.hypot(mx, my) / 2.0), label))
                elif gtype == 3 and ((name == 'land' and kind in ('industrial', 'quarry')) or (name == 'sites' and kind == 'hospital')):
                    for rings in parts:
                        ring = rings[0] if rings else []
                        if len(ring) < 3:
                            continue
                        mx, my = box_size(ring, extent)
                        cx, cy = sum(q[0] for q in ring) / len(ring), sum(q[1] for q in ring) / len(ring)
                        if not (0 <= cx < extent and 0 <= cy < extent):
                            continue
                        got.append((*at(cx, cy, extent), HOSPITAL if kind == 'hospital' else INDUSTRY,
                                    max(60.0, math.sqrt(mx * my) / 2.0), label))
                elif name == 'pois' and gtype == 1 and (p.get('man_made') == 'tower' or p.get('amenity') == 'hospital'):
                    for pts in parts:
                        for px, py in pts:
                            if 0 <= px < extent and 0 <= py < extent:
                                got.append((*at(px, py, extent), TOWER if p.get('man_made') == 'tower' else HOSPITAL,
                                            80.0 if p.get('man_made') == 'tower' else 120.0, label))
        return got

    tiles = [(tx, ty) for tx in range(tx0, tx1 + 1) for ty in range(ty0, ty1 + 1)]
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        for got in ex.map(lambda t: one(*t), tiles):
            out += got
    log(f'sites: {len(out)} candidates from {len(tiles)} street-level tiles in {time.perf_counter() - t0:.1f} s')
    return out


def region_sites(session, radius_m, log=print, timeout=90):
    """[(x, y, kind, size_m, name)] round the spawn, world units: from Overpass when the region's answer is on disk
    (power plants and military grounds too), else from the street-level tiles at once - Overpass is asked meanwhile, in
    the background, for the next game here."""
    grid, cache, net = session.grid, session.world.cache, session.world.net
    sx, sy = session.spawn[0], session.spawn[1]
    r = radius_m * grid.upm
    s, w = grid.from_units(sx - r, sy - r)
    n, e = grid.from_units(sx + r, sy + r)
    s, w, n, e = float(s), float(w), float(n), float(e)
    key = f'{s:.3f}_{w:.3f}_{n:.3f}_{e:.3f}.json'
    data = cache.read('osm', 'sites', key)
    js = None
    if data:
        try:
            js = json.loads(data.decode('utf-8'))
        except ValueError:
            js = None
    candidates = []                                         # (lat, lon, kind, size_m, name)
    if js is None:
        with _asking_lock:
            fresh = key not in _asking
            _asking.add(key)
        if fresh and not getattr(net, 'offline', False):
            threading.Thread(target=_overpass, args=(cache, net, key, f'{s:.5f},{w:.5f},{n:.5f},{e:.5f}', log, timeout),
                             daemon=True, name='sites-overpass').start()
        candidates = _from_tiles(session, s, w, n, e, log)
    found = []
    for lat, lon, kind, size, name in candidates:
        x, y = grid.to_units(lat, lon)
        x, y = float(x), float(y)
        if math.hypot(x - sx, y - sy) > r or (kind == INDUSTRY and size < 180):
            continue
        found.append((x, y, kind, size, str(name or NAMES[kind])))
    for el in (js or {}).get('elements', ()):
        tags = el.get('tags') or {}
        kind = _kind(tags)
        if not kind:
            continue
        if el.get('type') == 'node':
            lat, lon, size = el.get('lat'), el.get('lon'), 120.0
        else:
            b = el.get('bounds')
            if not b:
                continue
            lat, lon = (b['minlat'] + b['maxlat']) / 2.0, (b['minlon'] + b['maxlon']) / 2.0
            hy, hx = _metres(lat, b['maxlat'] - b['minlat'], b['maxlon'] - b['minlon'])
            size = max(60.0, math.sqrt(hx * hy) / 2.0)
        if lat is None or lon is None:
            continue
        # a small solar field or a hospital's annex is no prize: by size
        if kind == POWER and tags.get('plant:source') == 'solar' and size < 150:
            continue
        if kind == INDUSTRY and size < 180:
            continue
        x, y = grid.to_units(lat, lon)
        x, y = float(x), float(y)
        if math.hypot(x - sx, y - sy) > r:
            continue
        name = tags.get('name') or tags.get('operator') or NAMES[kind]
        found.append((x, y, kind, size, str(name)))
    # the biggest of a kind first, no two of a kind closer than APART, at most KEEP of a kind
    out = []
    for kind in NAMES:
        mine = sorted((f for f in found if f[2] == kind), key=lambda f: -f[3])
        kept = []
        for f in mine:
            if len(kept) >= KEEP[kind]:
                break
            if any(math.hypot(f[0] - k[0], f[1] - k[1]) < APART[kind] * grid.upm for k in kept):
                continue
            kept.append(f)
        out += kept
    log('sites: ' + ', '.join(f'{NAMES[f[2]]} "{f[4]}"' for f in out[:12]) + (f' (+{len(out) - 12})' if len(out) > 12 else ''))
    return out
