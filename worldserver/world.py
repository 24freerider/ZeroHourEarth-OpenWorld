"""World and Session: the pieces of the world server wired together.

    world = World(root)                         caches, network, thread pools, the game's building models
    places = world.search('Banska Bystrica')    [(lat, lon, name, kind)]
    s = world.open(lat, lon)                    a session: grid anchored near the place, spawn point on a road
    s.chunks(cx0, cy0, nx, ny)                  {(cx, cy): payload}, from the chunk cache or freshly generated
"""
import concurrent.futures as cf
import json
import math
import os
import threading
import time
import zlib

import numpy as np

import chunkgen
import farterrain
import realbuildings
import sources
import worlddata
import worldgrid

DEFAULT_GAME_DIRS = [
    r'C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour',
]


def prune_stale(cache_root, log=print):
    """(ZeroHourEarth 7/12/2026, the owner: "14 GB of cache - is it needed?") what no server of this version reads any
    more: chunks of an older GEN_VERSION (every bump left the old ones on the disk for good - 5.8 GB of 5.8), and the
    satellite pictures of an older SAT_VERSION (the zlib .bin before the JPEG of version 2). The downloaded sources
    (heights, OSM, tiles) are kept: they would have to come again."""
    import re
    import shutil
    import satellite

    def remove(path):
        size = 0
        for d, _, files in os.walk(path):
            for fn in files:
                try:
                    size += os.path.getsize(os.path.join(d, fn))
                except OSError:
                    pass
        shutil.rmtree(path, ignore_errors=True)
        return size

    freed = 0
    base = os.path.join(cache_root, 'chunks')
    if os.path.isdir(base):
        for place in os.listdir(base):
            pp = os.path.join(base, place)
            if not os.path.isdir(pp):
                continue
            for name in os.listdir(pp):
                m = re.match(r'v(\d+)_', name)
                if m and int(m.group(1)) < chunkgen.GEN_VERSION and os.path.isdir(os.path.join(pp, name)):
                    freed += remove(os.path.join(pp, name))
    base = os.path.join(cache_root, 'sat')
    current = f'v{satellite.SAT_VERSION}_'
    if os.path.isdir(base):
        for grid in os.listdir(base):
            gp = os.path.join(base, grid)
            if grid == satellite.EDITION or not os.path.isdir(gp):     # the edition's own folder: the tiles, the globe
                continue
            for name in os.listdir(gp):
                m = re.match(r'v(\d+)_', name)
                if m and not name.startswith(current) and int(m.group(1)) < satellite.SAT_VERSION:
                    freed += remove(os.path.join(gp, name))
    if freed:
        log(f'cache: {freed / 2**30:.2f} GB of an older chunk / satellite version removed')


def prune_chunks(cache_root, keep, max_bytes, log=print):
    """The chunk cache kept under max_bytes (ZeroHourEarth 25/11/2026: ~400 MB a prebaked region, more with every new
    place): whole places go, the one longest unused first - never `keep` (the session's own grid key). A place's
    last use is the newest file in it. Only chunks: tiles and the rest are small and shared by every place."""
    base = os.path.join(cache_root, 'chunks')
    if not os.path.isdir(base):
        return
    places = []
    total = 0
    for name in os.listdir(base):
        path = os.path.join(base, name)
        if not os.path.isdir(path):
            continue
        size, newest = 0, 0.0
        for d, _, files in os.walk(path):
            for fn in files:
                try:
                    st = os.stat(os.path.join(d, fn))
                except OSError:
                    continue
                size += st.st_size
                newest = max(newest, st.st_mtime, st.st_atime)
        places.append((newest, size, name, path))
        total += size
    if total <= max_bytes:
        return
    import shutil
    for newest, size, name, path in sorted(places):
        if total <= max_bytes:
            break
        if name == keep:
            continue
        shutil.rmtree(path, ignore_errors=True)
        total -= size
        log(f'chunk cache over {max_bytes / 2**30:.1f} GB: {name} ({size / 2**20:.0f} MB, last used '
            f'{time.strftime("%Y-%m-%d", time.localtime(newest))}) removed')


def load_config(root):
    cfg = dict(port=47800, metres_per_cell=2.5, chunk_cells=64, window_chunks=7, tree_spacing=34.0,
               game_dirs=list(DEFAULT_GAME_DIRS), cache_dir='cache', chunk_cache_gb=8.0)
    path = os.path.join(root, 'worldserver', 'config.json')
    try:
        with open(path, encoding='utf-8') as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    env = os.environ.get('CNC_GENERALS_ZH_PATH')
    if env and env.rstrip('\\/') not in [d.rstrip('\\/') for d in cfg['game_dirs']]:
        cfg['game_dirs'].insert(0, env.rstrip('\\/'))
    patch = os.path.join(root, 'game', 'GeneralsXPatch')
    if os.path.isdir(patch):
        cfg['game_dirs'].insert(0, patch)          # the community patch overrides the retail INI
    return cfg


class World:
    def __init__(self, root, log=print):
        self.root, self.log = root, log
        self.cfg = load_config(root)
        cache_dir = self.cfg['cache_dir']
        if not os.path.isabs(cache_dir):
            cache_dir = os.path.join(root, cache_dir)
        self.cache = sources.DiskCache(cache_dir)
        self.net = sources.Net()
        self.io_pool = cf.ThreadPoolExecutor(max_workers=16, thread_name_prefix='tile')
        self.dem = sources.Dem(self.cache, self.net, self.io_pool, log)
        self.vector = sources.VectorTiles(self.cache, self.net, log)
        self.extras = sources.OsmExtras(self.cache, self.net, log)
        self.landcover = sources.WorldCover(self.cache, self.net, log)
        import satellite
        self.snowtiles = satellite.SnowTiles(self.cache, self.net, log)     # (11/12/2026) the picture's snow
        self.population = sources.Population(self.cache, self.net, log)
        self.models = chunkgen.Models.load(self.cfg['game_dirs'], log)

    def search(self, query):
        return sources.geocode(self.net, self.cache, query)

    def open(self, lat, lon, options=None):
        return Session(self, lat, lon, options)


class Session:
    def __init__(self, world, lat, lon, options=None):
        self.world, self.log = world, world.log
        cfg = world.cfg
        a_lat, a_lon = worldgrid.snap_anchor(lat, lon)
        self.grid = worldgrid.WorldGrid(a_lat, a_lon, cfg['metres_per_cell'], cfg['chunk_cells'])
        self.data = worlddata.WorldData(self.grid, world.vector, world.io_pool, world.log, extras=world.extras)
        # Overpass answers in seconds to minutes: ask for the pitches around the place at once (~2 km each way), so
        # they are on disk before the chunks that hold them are made
        x, y = self.grid.to_units(lat, lon)
        r = 2000.0 * self.grid.upm
        keys = list(self.data._tile_range(float(x) - r, float(y) - r, float(x) + r, float(y) + r))
        z = self.data.z

        def ask():
            # ZeroHourEarth 24/11/2026: one request a kind for the whole square (Overpass answers a small query in
            # ~40 s when busy: two a tile, one at a time, took many minutes); what it leaves out, tile by tile
            if not world.extras.offline:
                try:
                    world.extras.bulk(z, keys)
                except Exception as ex:
                    self.log(f'overpass: the box round the spawn failed ({ex})')
            for k in keys:
                world.extras.pitches(z, *k)
                world.extras.squares(z, *k)
        threading.Thread(target=ask, daemon=True, name='overpass-box').start()
        # ESA WorldCover (sources.WorldCover, 10 m): where the trees really stand - woods and copses the map lacks, rows
        # of trees along roads and fields. The ground keeps the player's simple rule (chunkgen._land_cover). A chunk made
        # before its piece has come is made again once it is in (the trees then appear).
        self.data.landcover = world.landcover
        self.data.snowtiles = world.snowtiles       # (11/12/2026) snow patches high up, from the satellite picture
        self.lock = threading.Lock()
        self.stats = dict(generated=0, from_cache=0, gen_seconds=0.0)
        from collections import OrderedDict
        self._partial = OrderedDict()               # (cx, cy) -> (zlib payload, time made): incomplete chunks
        self._partial_lock = threading.Lock()
        self._gen_lock = threading.Lock()           # the generator here: one block at a time

        x, y = self.grid.to_units(lat, lon)
        x, y = float(x), float(y)
        heading = 0.0
        road = self.data.nearest_road(x, y, 400.0 * self.grid.upm)
        if road is not None:
            x, y, heading = road
        self.spawn = (x, y, heading)
        self.spawn_chunk = self.grid.chunk_of(x, y)
        demz = world.dem.zoom_for(self.grid.lat0, self.grid.mpc)
        s_lat, s_lon = self.grid.from_units(np.array([x]), np.array([y]))
        self.spawn_elev = float(world.dem.sample(s_lat, s_lon, demz)[0])
        # one reference elevation per anchor, so cached chunks stay valid for every spawn in the area
        a_elev = float(world.dem.sample(np.array([a_lat]), np.array([a_lon]), demz)[0])
        self.elev0 = round(a_elev / 50.0) * 50.0
        opts = dict(tree_spacing=cfg['tree_spacing'])
        opts.update(options or {})
        # (12/12/2026) the real buildings round the place (realbuildings.py): the server asks the network, its workers read what it
        # found; what they are is a part of the chunks' name - a chunk made without them is not theirs
        self.buildings = []
        if opts.get('buildings', True):
            try:
                self.buildings = realbuildings.around(world, self.grid, ask=not world.extras.offline)
            except Exception as ex:
                self.log(f'real buildings: none here ({ex!r})')
        self.plan = None                            # (13/12/2026) what every building is: its walls (realbuildings.Plan)
        if opts.get('buildings', True) and opts.get('solid'):
            try:
                self.plan = realbuildings.plan(world, self.grid, ask=not world.extras.offline)
            except Exception as ex:
                self.log(f'what the buildings are: not known ({ex!r})')
        self.gen = chunkgen.ChunkGenerator(self.grid, world.dem, self.data, world.models, self.elev0, opts, world.log, real=self.buildings,
                                           plan=self.plan)
        self.spawn_z = self.gen.z_of(self.spawn_elev)
        layers = ''.join(k[0] for k in ('buildings', 'trees') if not opts.get(k, True))   # '' = all on (old caches)
        self.cache_parts = ('chunks', self.grid.key, f'v{chunkgen.GEN_VERSION}_e{int(self.elev0)}_t{int(opts["tree_spacing"])}'
                            + (f'_no{layers}' if layers else '') + ('_s' if opts.get('solid') else '') + ('_k' if self.plan is not None else '')
                            + ('_roads' if opts.get('road_profiles') else '_ovp' if opts.get('overpasses') else '_brg' if opts.get('bridge_models') else '')
                            + ('_w' if opts.get('wires') else '') + ('' if opts.get('power', True) else '_np')
                            + (f'_b{zlib.crc32("".join(b["code"] for b in self.buildings).encode()):08x}' if self.buildings else ''))
        self.far = farterrain.FarTerrain(self)      # the horizon (M_FARTERRAIN)
        # the chunk cache under its limit (config chunk_cache_gb), this place kept; on a thread: it walks the disk
        limit = float(cfg.get('chunk_cache_gb', 8.0)) * 2**30
        def prune(root=world.cache.root, keep=self.grid.key, log=world.log):
            prune_stale(root, log)
            prune_chunks(root, keep, limit, log)
        threading.Thread(target=prune, daemon=True, name='prune').start()

    # ---- chunks
    def _cached(self, cx, cy):
        raw = self.world.cache.read(*self.cache_parts, f'{cx}_{cy}.gxc')
        if raw is None:
            return None
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return None

    def chunks(self, cx0, cy0, nx=1, ny=1, generate=None):
        """Payloads of a block of chunks. Cached chunks are read from disk; the rest is generated in one pass - by
        `generate(cx0, cy0, nx, ny)` (27/11/2026: the live pool's worker processes, prebake.LivePool), else here (one
        block at a time: the generator is not made for threads)."""
        want = [(cx0 + i, cy0 + j) for j in range(ny) for i in range(nx)]
        out = {}
        for key in want:
            p = self._cached(*key)
            if p is not None:
                out[key] = p
        self.stats['from_cache'] += len(out)
        # ZeroHourEarth 27/11/2026: an incomplete chunk (Overpass or WorldCover still on its way) is not kept on disk,
        # and the game asks for it again every 20 s. It was made again from scratch each time: in a fresh install
        # (nothing from Overpass yet) the server went round the same hundreds of incomplete chunks and never came to
        # the window's new strip - the world stood still. Now the incomplete one is kept in memory and given again
        # until what it waited for has come; only then is it made again (and kept on disk if complete)
        for key in want:
            if key in out:
                continue
            p = self._partial_get(key)
            if p is not None:
                out[key] = p
                self.stats['partial'] = self.stats.get('partial', 0) + 1
        missing = [k for k in want if k not in out]
        if missing:
            xs, ys = [k[0] for k in missing], [k[1] for k in missing]
            bx0, by0 = min(xs), min(ys)
            bnx, bny = max(xs) - bx0 + 1, max(ys) - by0 + 1
            t = time.perf_counter()
            made = None
            if generate is not None:
                try:
                    made = generate(bx0, by0, bnx, bny)
                except Exception as ex:                     # a worker gone (killed, out of memory): made here
                    self.log(f'live chunks: a worker failed ({ex}) - made in the server')
            if made is None:
                with self._gen_lock:
                    made = self.gen.generate(bx0, by0, bnx, bny)
            if generate is not None:
                self._inputs_asked(missing)                 # the workers never ask Overpass: this process does
            self.stats['gen_seconds'] += time.perf_counter() - t
            for key in missing:
                p = made[key]
                out[key] = p
                self.stats['generated'] += 1
                if not (p[6] & 1):                       # incomplete (a tile was unreachable): do not keep
                    self.world.cache.write(zlib.compress(p, 6), *self.cache_parts, f'{key[0]}_{key[1]}.gxc')
                    self._partial_drop(key)
                else:
                    self._partial_put(key, p)
        return out

    # ---- incomplete chunks, kept in memory until what they wait for has come
    PARTIAL_MAX = 3000          # ~15 KB each compressed: ~45 MB at most
    PARTIAL_RETRY = 90.0        # s: inputs known but still incomplete (an unreachable vector tile): made again this often

    # 27/11/2026: and ON DISK (beside the complete ones: <cache_parts>_partial) when they wait for Overpass / WorldCover:
    # the prebake makes them too, so a region where Overpass is slow is still made ahead (it waited for Overpass before,
    # and made nothing where it did not answer); the game gets them until the answers come, then they are made again
    def _partial_name(self, key):
        return (*self.cache_parts[:-1], self.cache_parts[-1] + '_partial', f'{key[0]}_{key[1]}.gxc')

    def partial_on_disk(self, key):
        return self.world.cache.exists(*self._partial_name(key))

    def _partial_put(self, key, payload):
        waited = not self._inputs_known(*key)       # incomplete for want of Overpass / WorldCover (else a vector tile)
        packed = zlib.compress(payload, 1)
        with self._partial_lock:
            self._partial[key] = (packed, time.time(), waited)
            self._partial.move_to_end(key)
            while len(self._partial) > self.PARTIAL_MAX:
                self._partial.popitem(last=False)
        if waited:
            self.world.cache.write(packed, *self._partial_name(key))

    def _partial_drop(self, key):
        with self._partial_lock:
            self._partial.pop(key, None)
        try:
            os.remove(self.world.cache.path(*self._partial_name(key)))
        except OSError:
            pass

    def _partial_get(self, key):
        """The kept incomplete payload of a chunk while what it waits for is still missing, else None (make it again)."""
        with self._partial_lock:
            e = self._partial.get(key)
        if e is None:
            raw = self.world.cache.read(*self._partial_name(key))     # made by the prebake, or by an earlier game
            if raw is None:
                return None
            e = (raw, time.time(), True)
            with self._partial_lock:
                self._partial[key] = e
        packed, made, waited = e
        # made while Overpass / WorldCover had not answered: again as soon as they have; made with them (a vector tile
        # was unreachable): again at most every PARTIAL_RETRY s
        again = self._inputs_known(*key) if waited else time.time() - made >= self.PARTIAL_RETRY
        if again:
            with self._partial_lock:                # (the disk copy stays until the complete one is written)
                self._partial.pop(key, None)
            return None
        try:
            return zlib.decompress(packed)
        except zlib.error:
            self._partial_drop(key)
            return None

    def _inputs_asked(self, keys):
        """The vector tiles of these chunks asked of Overpass (pitches, squares), as data.gather does when the chunks
        are made here: made in a worker (offline), nothing asks for them otherwise."""
        ex = self.world.extras
        if ex is None or ex.offline:
            return
        m = chunkgen.MARGIN * worldgrid.CELL_UNITS
        cu = self.grid.chunk_units
        x0 = min(k[0] for k in keys) * cu - m
        y0 = min(k[1] for k in keys) * cu - m
        x1 = (max(k[0] for k in keys) + 1) * cu + m
        y1 = (max(k[1] for k in keys) + 1) * cu + m
        for k in self.data._tile_range(x0, y0, x1, y1):
            ex.areas('pitch', self.data.z, *k)
            ex.areas('square', self.data.z, *k)
        self.data.aero_known(x0, y0, x1, y1)            # (05/12/2026) the airfields round them (asks what is missing)

    def _inputs_known(self, cx, cy):
        """Have Overpass (pitches, squares) and WorldCover answered for the chunk and its margin? Cheap: disk / memory
        lookups only; what is missing is asked for (rate limited) as a side effect."""
        g = self.grid
        m = chunkgen.MARGIN * worldgrid.CELL_UNITS
        x0, y0 = g.chunk_origin(cx, cy)
        xa, ya, xb, yb = x0 - m, y0 - m, x0 + g.chunk_units + m, y0 + g.chunk_units + m
        ex = self.world.extras
        if ex is not None:
            for k in self.data._tile_range(xa, ya, xb, yb):
                for what in ('pitch', 'square'):
                    if ex.areas(what, self.data.z, *k) is None:
                        return False
            if not self.data.aero_known(xa, ya, xb, yb):
                return False
        lc = self.data.landcover
        if lc is not None:
            lat, lon = g.from_units(np.array([xa, xb, xa, xb]), np.array([ya, ya, yb, yb]))
            if lc.sample(lat, lon) is None:
                return False
        return True

    def prefetch(self, x, y, radius_units):
        """Start downloading the tiles around a position before any chunk there is asked for."""
        s, w = self.grid.from_units(x - radius_units, y - radius_units)
        n, e = self.grid.from_units(x + radius_units, y + radius_units)
        self.world.dem.prefetch(float(s), float(w), float(n), float(e), self.gen.demz)
        self.data.prefetch(x - radius_units, y - radius_units, x + radius_units, y + radius_units)

    def population(self, x, y):
        """(row, col, status, residents) of the 1 km population cell at world units (x, y) (sources.Population)."""
        lat, lon = self.grid.from_units(np.array([float(x)]), np.array([float(y)]))
        pop = self.world.population
        row, col = pop.cell(float(lat[0]), float(lon[0]))
        status, value = pop.population(row, col)
        return row, col, status, value

    def region(self, radius_m, min_pop=300, max_towns=24):
        """The conquest mode's towns round the spawn: [(x, y, population, kind, name, home)], world units, the biggest
        first, at most max_towns of at least min_pop residents (sources.places); home: the one nearest the spawn
        (within 3 km), the player's at the start - always in the list."""
        sx, sy = self.spawn[0], self.spawn[1]
        upm = self.grid.upm
        r = radius_m * upm
        s, w = self.grid.from_units(sx - r, sy - r)
        n, e = self.grid.from_units(sx + r, sy + r)
        found = sources.places(self.world.cache, self.world.net, float(s), float(w), float(n), float(e), self.log)
        towns = []
        for lat, lon, name, kind, pop in found:
            x, y = self.grid.to_units(lat, lon)
            x, y = float(x), float(y)
            d = math.hypot(x - sx, y - sy)
            if d <= r:
                towns.append([x, y, pop, kind, name, False, d])
        # ZeroHourEarth 25/11/2026: a place OSM gives no population (common outside Slovakia, where many villages have
        # none tagged) takes its town's from GHS-POP (sources.Population.town: the 1 km cells round it) - else every
        # such village would be left out by min_pop. Its tiles may have to come first: asked again for up to 20 s.
        # A town of GHS-POP may hold several places (a city and the villages grown onto it, two villages in one): the
        # places of unknown population share its residents; where a place of known population (the city) is in it too,
        # one of unknown population takes only its own 1 km cell.
        pop = self.world.population
        unknown = [t for t in towns if t[2] <= 0]
        deadline = time.time() + 20.0
        keyed = {}                                                  # id(place) -> (status, key, residents, cell)
        while time.time() < deadline:
            pending = False
            for t in towns:
                if id(t) in keyed and keyed[id(t)][0] != sources.Population.PENDING:
                    continue
                lat, lon = self.grid.from_units(np.array([t[0]]), np.array([t[1]]))
                row, col = pop.cell(float(lat[0]), float(lon[0]))
                status, kr, kc, residents, _ = pop.town(row, col)
                cstatus, cell = pop.population(row, col)
                keyed[id(t)] = (status, (kr, kc), residents, cell if cstatus == sources.Population.KNOWN else 0.0)
                pending = pending or status == sources.Population.PENDING
            if not pending or not unknown:
                break
            time.sleep(1.0)
        known_keys = {keyed[id(t)][1] for t in towns if t[2] > 0 and id(t) in keyed}
        sharing = {}
        for t in unknown:
            sharing.setdefault(keyed.get(id(t), (None, None))[1], []).append(t)
        for t in unknown:
            status, key, residents, cell = keyed.get(id(t), (sources.Population.PENDING, None, 0.0, 0.0))
            if status != sources.Population.KNOWN:
                continue
            if key in known_keys or t[3] == 'village':
                # a village (OSM's kind) or a place grown onto a known town: its own cell - a village on the edge of
                # a city outside the region took the whole city's people
                t[2] = int(cell)
            else:
                t[2] = int(residents / max(1, len(sharing.get(key, [t]))))
        filled = sum(1 for t in towns if t[2] > 0)
        if filled:
            self.log(f'region: {len(towns)} places, {filled} with a population')
        home = min(towns, key=lambda t: t[6], default=None)
        if home is not None and home[6] <= 3000.0 * upm:
            home[5] = True
        keep = sorted((t for t in towns if t[2] >= min_pop and not t[5]), key=lambda t: -t[2])[:max_towns - 1]
        if home is not None and home[5]:
            keep.insert(0, home)
        return [tuple(t[:6]) for t in keep]

    def town(self, x, y):
        """(status, key_row, key_col, residents, cells) of the town at world units (x, y) (sources.Population.town)."""
        lat, lon = self.grid.from_units(np.array([float(x)]), np.array([float(y)]))
        pop = self.world.population
        row, col = pop.cell(float(lat[0]), float(lon[0]))
        return pop.town(row, col)

    def describe(self):
        g = self.grid
        return dict(anchor=(g.lat0, g.lon0), metres_per_cell=g.mpc, chunk_cells=g.n, units_per_metre=g.upm,
                    spawn=self.spawn, spawn_chunk=self.spawn_chunk, spawn_z=self.spawn_z, elev0=self.elev0,
                    spawn_elev=self.spawn_elev, dem_zoom=self.gen.demz, dem_source=self.world.dem.source['name'],
                    style=self.gen.style)
