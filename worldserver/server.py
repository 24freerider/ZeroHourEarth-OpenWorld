"""The world server: streams the real world to the game over a local socket.

Start it with the game ("Play OpenWorld.cmd" does) or by hand:   python server.py [--port 47800]

One game connects on 127.0.0.1. It searches for a place, opens a session there, and then asks for blocks of
chunks as the player drives; the server downloads the tiles, generates the chunks and sends them back. Nothing
here is ever waited on by a game frame: the game asks, keeps running, and applies a chunk when it arrives.

Wire format (little endian). Every message, both directions:

    u32 length of the rest   u16 type   u32 request id   payload

A string is u16 byte length + UTF-8. Replies carry the request id of the message they answer.

    game -> server                                       server -> game
    1 HELLO     u32 protocol                             101 HELLO_OK   u32 protocol, string server
    2 SEARCH    string query                             102 PLACES     u16 n, n * (f64 lat, f64 lon, string name, string kind)
    3 OPEN      f64 lat, f64 lon, string name            103 OPENED     see _open()
                [u16 window, u8 layers]  (protocol 2: the window the player chose, odd 3..51, and the layers to
                generate, 1 buildings | 2 roads | 4 trees; the base map for that window is written if missing)
    4 CHUNKS    i32 cx0, i32 cy0, u16 nx, u16 ny         104 CHUNK      i32 cx, i32 cy, u32 raw size, zlib(payload)   (one per chunk)
                                                         105 DONE       (after the last chunk of the request)
    5 POSITION  f64 x, f64 y, f32 heading                -               (the server prefetches tiles ahead)
    6 DESTROYED u64 object id                            -               (remembered: the object stays gone)
    7 CLOSE                                              -
    8 POPULATION u16 n, n * (f64 x, f64 y)               106 POPULATION u16 n, n * (f64 x, f64 y, i32 row, i32 col,
                (protocol 3: world units of the grid)                   u8 status, f32 residents)
                                                         (the 1 km GHS-POP cell of each point: status 0 known,
                                                         1 no data, 2 pending - ask again later)
    9 FARTERRAIN i32 ccx, i32 ccy, u16 step, u16 n      107 FARTERRAIN i32 ccx, i32 ccy, u16 step, u16 n, u8 complete,
                (protocol 4: the horizon's grid, farterrain.py; step in terrain cells)          u32 raw size, zlib(f32 heights[n*n], u8 cover[n*n])
   10 TOWN      u16 n, n * (f64 x, f64 y)               108 TOWN       u16 n, n * (f64 x, f64 y, u8 status, i32 key row,
                (protocol 5: world units of the grid)                   i32 key col, f32 residents, u16 cells, string name)
                                                         (the town of each point, sources.Population.town: status as
                                                         POPULATION; name: the opened place's for the town it lies in)
   11 REGION    u16 radius km, u16 min residents         109 REGION     u16 n, n * (f64 x, f64 y, u32 residents, u8 kind,
                (protocol 6: the conquest mode)                         u8 home, string name)   (World.Session.region:
                                                         the named towns round the spawn, the biggest first; kind 0 city,
                                                         1 town, 2 village; home: the player's town at the start)
   12 REGIONMAP u16 radius km, u16 size (px)            110 REGIONMAP  f64 x0, y0, x1, y1 (world units), u16 w, u16 h,
                (protocol 7: the district map)                         u32 raw size, zlib(RGB rows from the north)
                                                         (regionmap.py: the land, water, roads and hills of the region)
   13 PREBAKE  u16 size km                              111 PREBAKE    u32 done, u32 total, u8 state (0 running,
                (protocol 7: the region's chunks ahead)                 1 done, 2 stopped)   (prebake.py; sent every
                                                         few seconds while it runs, with the PREBAKE's request id)
                                                         199 ERROR      string message

Protocol 3: OPEN's layers may carry 8 = the zombie run (its base map is the "Z" variant, worldmap.py).
Protocol 4: FARTERRAIN (the horizon); a game of protocol 3 never sends it.
Protocol 5: TOWN (the zombie run's towns); an older game never sends it.
Protocol 6: REGION (the conquest mode's towns); an older game never sends it. OPEN's layers may carry 16 = the
conquest mode, its army in bits 5-6 (0 USA, 1 China, 2 GLA): the base map's "C<A|C|G>" variant (worldmap.py).
Protocol 7: REGIONMAP (the conquest's district map); an older game never sends it.
Protocol 8: REGIONMAP may go on with f64 x, y (world units), u16 half (m): the DETAIL - half m each way round x, y
from the street-level tiles (buildings, streets), for the map zoomed in; the reply is the same R_REGIONMAP.
Protocol 10: SATELLITE (the horizon's picture from above, satellite.py: Sentinel-2 cloudless 2023, CC BY-NC-SA 4.0):
   15 SATELLITE i32 ccx, i32 ccy, u16 step, u16 n,      113 SATELLITE  i32 ccx, i32 ccy, u16 step, u16 n, u16 size,
                u16 size (a horizon grid's, px a side)                 u8 complete, u32 raw size, zlib(rgb rows S->N)
Protocol 11: GLOBE (the whole Earth's picture for the globe seen from space, satellite.py, the same source):
   16 GLOBE    u16 width (1024, 2048, 4096)             114 GLOBE      u16 width, u16 height, u8 complete, u32 raw size,
                                                                       zlib(rgb rows N->S, equirectangular, from 180 W)
Protocol 9: SITES (the conquest's real infrastructure, sites.py):
   14 SITES     u16 radius km                           112 SITES      u8 status (0 known, 1 not yet: ask again later),
                                                                        u16 n, n * (f64 x, f64 y, u8 kind, f32 size m,
                                                                        string name)
"""
import argparse
import os
import queue
import socket
import struct
import sys
import threading
import time
import traceback
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import chunkgen                                         # noqa: E402
import worldmap                                         # noqa: E402
import regionmap                                        # noqa: E402
import prebake                                          # noqa: E402
import sites                                            # noqa: E402
import satellite                                        # noqa: E402
from world import World                                 # noqa: E402

PROTOCOL = 11
LAYER_BUILDINGS, LAYER_ROADS, LAYER_TREES, LAYER_ZOMBIES, LAYER_CONQUEST = 1, 2, 4, 8, 16
CONQUEST_ARMY_SHIFT = 5                                 # protocol 6: bits 5-6 the conquest army, 0 A, 1 C, 2 G
M_HELLO, M_SEARCH, M_OPEN, M_CHUNKS, M_POSITION, M_DESTROYED, M_CLOSE, M_POPULATION, M_FARTERRAIN, M_TOWN, M_REGION, M_REGIONMAP, M_PREBAKE, \
    M_SITES, M_SATELLITE, M_GLOBE = 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16
R_HELLO_OK, R_PLACES, R_OPENED, R_CHUNK, R_DONE, R_POPULATION, R_FARTERRAIN, R_TOWN, R_REGION, R_REGIONMAP, R_PREBAKE, \
    R_SITES, R_SATELLITE, R_GLOBE, R_ERROR = 101, 102, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 199


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def pstr(s):
    b = s.encode('utf-8')[:65000]
    return struct.pack('<H', len(b)) + b


def rstr(buf, p):
    n = struct.unpack_from('<H', buf, p)[0]
    return buf[p + 2:p + 2 + n].decode('utf-8', 'replace'), p + 2 + n


class DestroyedStore:
    """Object ids the player destroyed in THIS run (one OPEN): every run starts with the world whole again. Kept in
    memory only - a chunk asked for again during the run still comes with its ruins. A file left by an older server
    (state/<grid>/destroyed.bin, which kept them for ever) is removed."""

    def __init__(self, cache, grid_key):
        self.ids = set()
        self.lock = threading.Lock()
        try:
            os.remove(cache.path('state', grid_key, 'destroyed.bin'))
        except OSError:
            pass

    def add(self, oid):
        with self.lock:
            self.ids.add(oid)


class Connection:
    def __init__(self, server, sock, addr):
        self.server, self.world, self.sock, self.addr = server, server.world, sock, addr
        self.send_lock = threading.Lock()
        self.session = None
        self.destroyed = None
        # chunk requests: (cx, cy) -> (generation, rid). The worker takes the one nearest the game's focus first, so
        # after a fast camera flight the chunks under the camera do not wait behind the ones it has flown past.
        self.pending = {}
        self.pending_cv = threading.Condition()
        self.focus = None              # (cx, cy) in chunks, from M_POSITION
        self.alive = True
        self.generation = 0            # bumped by OPEN: chunk requests of an older session are dropped
        self.far_lock = threading.Lock()
        self.sat_lock = threading.Lock()
        self.live = None               # prebake.LivePool of the open place

    # ---- sending
    def send(self, mtype, rid, payload=b''):
        frame = struct.pack('<IHI', 6 + len(payload), mtype, rid) + payload
        with self.send_lock:
            try:
                self.sock.sendall(frame)
            except OSError:
                self.alive = False

    def error(self, rid, text):
        log('error ->', text)
        self.send(R_ERROR, rid, pstr(text))

    # ---- receiving
    def _recv(self, n):
        buf = bytearray()
        while len(buf) < n:
            part = self.sock.recv(n - len(buf))
            if not part:
                raise ConnectionError('closed')
            buf += part
        return bytes(buf)

    def run(self):
        log(f'game connected from {self.addr[0]}:{self.addr[1]}')
        # 27/11/2026: one thread a live worker process (prebake.LivePool), each sending a block to its process and its
        # answer to the game - nearest the focus first, as before
        for i in range(prebake.live_workers()):
            threading.Thread(target=self._work, daemon=True, name=f'chunks-{i}').start()
        try:
            while self.alive:
                length = struct.unpack('<I', self._recv(4))[0]
                if length < 6 or length > 1 << 20:
                    raise ConnectionError('bad frame')
                body = self._recv(length)
                mtype, rid = struct.unpack_from('<HI', body, 0)
                self._handle(mtype, rid, body[6:])
        except (ConnectionError, OSError):
            pass
        finally:
            self.alive = False
            self._close_live()
            with self.pending_cv:
                self.pending_cv.notify_all()
            try: self.sock.close()
            except OSError: pass
            log('game disconnected')

    def _handle(self, mtype, rid, p):
        if mtype == M_HELLO:
            self.send(R_HELLO_OK, rid, struct.pack('<I', PROTOCOL) + pstr('Zero Hour Earth world server'))
        elif mtype == M_SEARCH:
            query, _ = rstr(p, 0)
            threading.Thread(target=self._search, args=(rid, query), daemon=True).start()
        elif mtype == M_OPEN:
            lat, lon = struct.unpack_from('<dd', p, 0)
            name, q = rstr(p, 16)
            window, layers = self.world.cfg['window_chunks'], LAYER_BUILDINGS | LAYER_ROADS | LAYER_TREES
            if len(p) >= q + 3:                                  # protocol 2
                window, layers = struct.unpack_from('<HB', p, q)
            self.generation += 1
            with self.pending_cv:
                self.pending.clear()
                self.focus = None
            threading.Thread(target=self._open, args=(rid, lat, lon, name, self.generation, window, layers),
                             daemon=True).start()
        elif mtype == M_CHUNKS:
            cx0, cy0, nx, ny = struct.unpack_from('<iiHH', p, 0)
            if nx < 1 or ny < 1 or nx * ny > 400:
                self.error(rid, 'bad chunk request')
                return
            with self.pending_cv:
                for j in range(ny):
                    for i in range(nx):
                        self.pending[(cx0 + i, cy0 + j)] = (self.generation, rid)
                self.pending_cv.notify()
        elif mtype == M_POSITION:
            x, y, heading = struct.unpack_from('<ddf', p, 0)
            s = self.session
            if s is not None:
                with self.pending_cv:
                    old = self.focus
                    self.focus = (x / s.grid.chunk_units - 0.5, y / s.grid.chunk_units - 0.5)
                    # 27/11/2026: a JUMP (the camera a window or more away at once): what was asked for round the old
                    # place is dropped - the game asks again for what it still wants; the new place's chunks first
                    reach = getattr(self, 'window', 25) + 4
                    f = self.focus
                    if old is not None and max(abs(f[0] - old[0]), abs(f[1] - old[1])) > reach:
                        far = [k for k in self.pending if max(abs(k[0] - f[0]), abs(k[1] - f[1])) > reach]
                        for k in far:
                            del self.pending[k]
                        if far:
                            log(f'jump: {len(far)} chunk request(s) round the old place dropped')
                # look two windows ahead in the direction of travel
                import math
                reach = s.grid.chunk_units * max(6, getattr(self, 'window', 7) // 2 + 2)
                s.prefetch(x + math.cos(heading) * reach * 0.6, y + math.sin(heading) * reach * 0.6, reach)
        elif mtype == M_DESTROYED:
            if self.destroyed is not None:
                self.destroyed.add(struct.unpack_from('<Q', p, 0)[0])
        elif mtype == M_POPULATION:
            s = self.session
            n = struct.unpack_from('<H', p, 0)[0]
            out = [struct.pack('<H', n)]
            for i in range(n):
                x, y = struct.unpack_from('<dd', p, 2 + 16 * i)
                row, col, status, value = s.population(x, y) if s is not None else (0, 0, 2, 0.0)
                out.append(struct.pack('<ddiiBf', x, y, row, col, status, value))
            self.send(R_POPULATION, rid, b''.join(out))
        elif mtype == M_TOWN:
            s = self.session
            n = struct.unpack_from('<H', p, 0)[0]
            out = [struct.pack('<H', n)]
            home = None
            if s is not None and getattr(self, 'place_name', ''):
                h = s.town(s.spawn[0], s.spawn[1])
                home = (h[1], h[2]) if h[0] == 0 else None
            for i in range(n):
                x, y = struct.unpack_from('<dd', p, 2 + 16 * i)
                status, kr, kc, residents, cells = s.town(x, y) if s is not None else (2, 0, 0, 0.0, 0)
                name = self.place_name if home is not None and (kr, kc) == home and status == 0 else ''
                out.append(struct.pack('<ddBiifH', x, y, status, kr, kc, residents, min(cells, 65535)) + pstr(name))
            self.send(R_TOWN, rid, b''.join(out))
        elif mtype == M_REGION:
            radius_km, min_pop = struct.unpack_from('<HH', p, 0)
            threading.Thread(target=self._region, args=(rid, radius_km, min_pop), daemon=True, name='region').start()
        elif mtype == M_SITES:
            radius_km = struct.unpack_from('<H', p, 0)[0]
            threading.Thread(target=self._sites, args=(rid, radius_km), daemon=True, name='sites').start()
        elif mtype == M_SATELLITE:
            ccx, ccy, step, n, size = struct.unpack_from('<iiHHH', p, 0)
            threading.Thread(target=self._satellite, args=(rid, ccx, ccy, step, n, size, self.generation), daemon=True,
                             name='satellite').start()
        elif mtype == M_GLOBE:
            width = struct.unpack_from('<H', p, 0)[0]
            threading.Thread(target=self._globe, args=(rid, width, self.generation), daemon=True, name='globe').start()
        elif mtype == M_REGIONMAP:
            radius_km, size = struct.unpack_from('<HH', p, 0)
            centre, half_m = None, 0.0
            if len(p) >= 22:                                # protocol 8: the detail round x, y
                cx, cy, half_m = struct.unpack_from('<ddH', p, 4)
                centre = (cx, cy)
            threading.Thread(target=self._regionmap, args=(rid, radius_km, size, centre, half_m), daemon=True,
                             name='regionmap').start()
        elif mtype == M_PREBAKE:
            size_km = max(2, min(struct.unpack_from('<H', p, 0)[0], 40))
            s, args, generation = self.session, getattr(self, 'open_args', None), self.generation
            if s is None or args is None:
                self.error(rid, 'No place is open.')
            elif getattr(self, 'baking', None) is None or self.baking.s is not s:
                def report(done, total, state, rid=rid):
                    self.send(R_PREBAKE, rid, struct.pack('<IIB', done, total, state))
                self.baking = prebake.Prebake(s, args[0], args[1], args[2], size_km, log, report,
                                              lambda: self.alive and generation == self.generation).start()
        elif mtype == M_FARTERRAIN:
            ccx, ccy, step, n = struct.unpack_from('<iiHH', p, 0)
            threading.Thread(target=self._far, args=(rid, ccx, ccy, step, n, self.generation), daemon=True,
                             name='horizon').start()
        elif mtype == M_CLOSE:
            self.generation += 1
            self.session = None
            self._close_live()
            with self.pending_cv:
                self.pending.clear()

    def _close_live(self):
        live, self.live = getattr(self, 'live', None), None
        if live is not None:
            live.close()

    def _search(self, rid, query):
        try:
            places = self.world.search(query)
        except Exception as ex:
            self.error(rid, str(ex) or 'The place search failed.')
            return
        out = [struct.pack('<H', len(places))]
        for lat, lon, name, kind in places:
            out.append(struct.pack('<dd', lat, lon) + pstr(name) + pstr(kind))
        log(f'search "{query}": {len(places)} place(s)')
        self.send(R_PLACES, rid, b''.join(out))

    def _open(self, rid, lat, lon, name, generation, window, layers):
        t = time.perf_counter()
        # 27/11/2026: up to 51 (8 km) - the game's pathfinder zones are 24 bits now
        if not (3 <= window <= 51) or window % 2 == 0:
            self.error(rid, f'A {window} x {window} window is not possible: pick an odd size from 3 to 51.')
            return
        try:
            # the game loads the base map of exactly this window: write it now if this size is new
            conquest = 'ACG'[min((layers >> CONQUEST_ARMY_SHIFT) & 3, 2)] if layers & LAYER_CONQUEST else ''
            made = worldmap.ensure(self.world.root, window, self.world.cfg['chunk_cells'], log=log,
                                   zombie=bool(layers & LAYER_ZOMBIES) and not conquest, conquest=conquest)
            if made:
                log(f'base map for a {window} x {window} window written: {made}')
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'The base map for a {window} x {window} window could not be written: {ex}')
            return
        try:
            opts = dict(buildings=bool(layers & LAYER_BUILDINGS), trees=bool(layers & LAYER_TREES))
            s = self.world.open(lat, lon, opts)
            self.open_args = (lat, lon, opts)                     # prebake's workers open the very same session
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'This place could not be opened: {ex}')
            return
        if generation != self.generation:
            return
        # the live pool's workers open the same session (a new place: new workers)
        self._close_live()
        try:
            self.live = prebake.LivePool(self.world.root, lat, lon, opts, log)
        except Exception as ex:
            log(f'live chunks: no worker processes ({ex}) - made in the server')
            self.live = None
        self.session = s
        self.window = window
        self.place_name = name
        self.destroyed = DestroyedStore(self.world.cache, s.grid.key)
        g = s.grid
        with self.pending_cv:                                    # the first window: from the spawn outwards
            self.focus = (float(s.spawn_chunk[0]), float(s.spawn_chunk[1]))
        # start downloading the first window right away, before the game asks for it
        s.prefetch(s.spawn[0], s.spawn[1], g.chunk_units * (window // 2 + 2))
        if layers & LAYER_ZOMBIES:
            s.population(s.spawn[0], s.spawn[1])                 # the zombie run: its population tile, now
        out = [struct.pack('<ddfHHii', g.lat0, g.lon0, g.mpc, g.n, window, s.spawn_chunk[0], s.spawn_chunk[1]),
               struct.pack('<ddfff', s.spawn[0], s.spawn[1], s.spawn_z, s.spawn[2], chunkgen.ZBASE),
               struct.pack('<H', len(chunkgen.GROUND_CLASSES))]
        out += [pstr(c) for c in chunkgen.GROUND_CLASSES]
        out.append(pstr(name))
        log(f'opened "{name}" at {lat:.5f},{lon:.5f} in {time.perf_counter() - t:.2f} s: window {window}, layers {layers}, '
            f'anchor {g.lat0},{g.lon0}, '
            f'spawn chunk {s.spawn_chunk}, elevation {s.spawn_elev:.0f} m, {self.world.dem.source["name"]} z{s.gen.demz}')
        self.send(R_OPENED, rid, b''.join(out))

    def _region(self, rid, radius_km, min_pop):
        """The conquest mode's towns (World.Session.region), on its own thread: its tiles may have to come first."""
        s = self.session
        if s is None:
            self.error(rid, 'No place is open.')
            return
        try:
            # 24 towns up to 25 km; a bigger region keeps the same density (50 km: 48 towns)
            km = max(1, min(radius_km, 60))
            towns = s.region(km * 1000.0, min_pop, max_towns=max(24, round(24 * km / 25)))
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'The towns of the region could not be read: {ex}')
            return
        kinds = {'city': 0, 'town': 1, 'village': 2}
        out = [struct.pack('<H', len(towns))]
        for x, y, pop, kind, name, home in towns:
            out.append(struct.pack('<ddIBB', x, y, min(int(pop), 0xFFFFFFFF), kinds.get(kind, 2), 1 if home else 0) + pstr(name))
        log(f'region {radius_km} km: {len(towns)} towns - ' + ', '.join(f'{t[4]} {t[2]}' for t in towns[:8]))
        self.send(R_REGION, rid, b''.join(out))

    def _sites(self, rid, radius_km):
        """The conquest's real infrastructure (sites.py), on its own thread: Overpass may take a minute."""
        s = self.session
        if s is None:
            self.error(rid, 'No place is open.')
            return
        try:
            found = sites.region_sites(s, max(1, min(radius_km, 60)) * 1000.0, log)
        except Exception as ex:
            traceback.print_exc()
            log(f'sites: failed ({ex})')
            found = None
        if found is None:
            self.send(R_SITES, rid, struct.pack('<BH', 1, 0))
            return
        out = [struct.pack('<BH', 0, len(found))]
        for x, y, kind, size, name in found:
            out.append(struct.pack('<ddBf', x, y, kind, size) + pstr(name))
        self.send(R_SITES, rid, b''.join(out))

    def _regionmap(self, rid, radius_km, size, centre=None, half_m=0.0):
        """The conquest's district map (regionmap.py): <ddddHHI> its box in world units, its size and the length of its
        RGB rows (from the north), then those rows deflated. With `centre`: its detail round there (protocol 8)."""
        s = self.session
        if s is None:
            self.error(rid, 'No place is open.')
            return
        try:
            size = 1024 if size not in (256, 512, 1024, 2048) else size
            # (the game asks one detail at a time)
            x0, y0, x1, y1, w, h, rgb = regionmap.render(s, max(1, min(radius_km, 60)) * 1000.0, size, log,
                                                         centre=centre, half_m=float(half_m or 2000))
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'The map of the region could not be drawn: {ex}')
            return
        self.send(R_REGIONMAP, rid, struct.pack('<ddddHHI', x0, y0, x1, y1, w, h, len(rgb)) + zlib.compress(rgb, 6))

    def _satellite(self, rid, ccx, ccy, step, n, size, generation):
        """The horizon's satellite picture (satellite.py), on its own thread, one at a time: its tiles may have to come."""
        s = self.session
        if s is None:
            self.error(rid, 'no session for the satellite picture')
            return
        with self.sat_lock:
            if generation != self.generation or not self.alive:
                return
            try:
                if getattr(s, 'sat', None) is None:
                    s.sat = satellite.Satellite(s)
                payload = s.sat.payload(ccx, ccy, step, n, size)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'satellite {ccx},{ccy} failed: {ex}')
                return
        if generation == self.generation:
            self.send(R_SATELLITE, rid, payload)

    def _globe(self, rid, width, generation):
        """The whole Earth's picture (satellite.py, globe), on its own thread: its 256 tiles may have to come once."""
        s = self.session
        if s is None:
            self.error(rid, 'no session for the globe')
            return
        with self.sat_lock:
            if generation != self.generation or not self.alive:
                return
            try:
                if getattr(s, 'sat', None) is None:
                    s.sat = satellite.Satellite(s)
                payload = s.sat.globe_payload(width)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'globe failed: {ex}')
                return
        if generation == self.generation:
            self.send(R_GLOBE, rid, payload)

    def _far(self, rid, ccx, ccy, step, n, generation):
        """The horizon's grid (farterrain.py), on its own thread: it may wait for land-cover pieces."""
        s = self.session
        if s is None:
            self.error(rid, 'no session for the horizon')
            return
        with self.far_lock:                                 # one at a time: they share the elevation tiles
            if generation != self.generation or not self.alive:
                return
            try:
                payload = s.far.payload(ccx, ccy, step, n)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'horizon {ccx},{ccy} failed: {ex}')
                return
        if generation == self.generation:
            self.send(R_FARTERRAIN, rid, payload)

    def _take(self):
        """The pending chunk nearest the focus and the pending chunks next to it in its row (up to 4 on each side,
        generated in one pass), or None when the connection is gone."""
        with self.pending_cv:
            while self.alive and not self.pending:
                self.pending_cv.wait()
            if not self.alive:
                return None
            f = self.focus
            if f is None:
                key = min(self.pending)                      # nothing known yet: any order will do
            else:
                key = min(self.pending, key=lambda k: (k[0] - f[0]) ** 2 + (k[1] - f[1]) ** 2)
            generation, rid = self.pending[key]
            lo = hi = key[0]
            while lo - 1 >= key[0] - 4 and self.pending.get((lo - 1, key[1]), (None,))[0] == generation:
                lo -= 1
            while hi + 1 <= key[0] + 4 and self.pending.get((hi + 1, key[1]), (None,))[0] == generation:
                hi += 1
            for cx in range(lo, hi + 1):
                del self.pending[(cx, key[1])]
            return generation, rid, lo, key[1], hi - lo + 1, 1

    # ---- chunk generation, nearest the focus first
    def _work(self):
        while True:
            job = self._take()
            if job is None:
                return
            generation, rid, cx0, cy0, nx, ny = job
            s = self.session
            if s is None or generation != self.generation or not self.alive:
                continue
            t = time.perf_counter()
            try:
                live = getattr(self, 'live', None)
                chunks = s.chunks(cx0, cy0, nx, ny, generate=live.generate if live is not None and live.ok else None)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'chunks {cx0},{cy0} {nx}x{ny} failed: {ex}')
                continue
            sent = 0
            gone = self.destroyed.ids if self.destroyed is not None else ()
            for (cx, cy), payload in sorted(chunks.items(), key=lambda kv: (kv[0][1], kv[0][0])):
                if gone:
                    payload = chunkgen.mark_destroyed(payload, gone)
                packed = zlib.compress(payload, 1)
                sent += len(packed)
                self.send(R_CHUNK, rid, struct.pack('<iiI', cx, cy, len(payload)) + packed)
            self.send(R_DONE, rid)
            log(f'chunks {cx0},{cy0} {nx}x{ny}: {1000 * (time.perf_counter() - t):.0f} ms, {sent / 1024:.0f} KB '
                f'(generated {s.stats["generated"]}, cached {s.stats["from_cache"]}; net {self.world.net.stats()})')


class Server:
    def __init__(self, root, port):
        self.world = World(root, log)
        self.port = port or self.world.cfg['port']

    def serve(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind(('127.0.0.1', self.port))
        except OSError as ex:
            log(f'port {self.port} is in use ({ex}) - is another world server already running?')
            return 1
        srv.listen(2)
        log(f'world server listening on 127.0.0.1:{self.port}; cache {self.world.cache.root}')
        while True:
            sock, addr = srv.accept()
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=Connection(self, sock, addr).run, daemon=True, name='game').start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=0)
    a = ap.parse_args()
    root = os.environ.get('ZHE_WORLD_ROOT') or os.path.dirname(HERE)
    return Server(root.rstrip('\\/'), a.port).serve()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
