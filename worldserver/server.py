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
                (protocol 18: bit 15 of the size - its water too: size * size bytes after the rgb, 255 = water)
Protocol 11: GLOBE (the whole Earth's picture for the globe seen from space, satellite.py, the same source):
   16 GLOBE    u16 width (1024, 2048, 4096)             114 GLOBE      u16 width, u16 height, u8 complete, u32 raw size,
                                                                       zlib(rgb rows N->S, equirectangular, from 180 W)
Protocol 12: the PREPARATION before the game starts (11/12/2026, the owner: "prepare it all before I go in, and say
what it does"). The game asks for its horizon's grids and satellite pictures ahead, while the player still waits in the
menu; they are made (tiles downloaded) and kept until the game, started, asks for them. While it prepares, the server
says what it is doing:
   17 WARM     u16 n, n * (i32 ccx, i32 ccy, u16 step,   115 STATUS     u8 flags (1: the WARM is done), u16 warm done,
                u16 n, u16 size)  (size 0: no picture)                u16 warm total, u16 chunks waiting, u16 chunks
                n = 0: the game is in - no more STATUS                 being made, string what the server is doing
                                                                     (every half second while the game prepares)
Protocol 13: OPEN's layers may carry 128 = a SKIRMISH (12/12/2026, skirmish.py): two level base sites are found near the
place and the match's own base map is written ("S" variant: starts, supplies, attack paths, the real ground). OPENED's
spawn is then the player's base and its spawn chunk the arena's middle; the chunks come with the two sites level. ERROR
when no two bases fit anywhere near.
Protocol 14: the skirmish's menu (12/12/2026): the arena of a place drawn before it is opened, its starts clicked there.
   18 ARENA     f64 lat, f64 lon, u16 window, u8 want,   116 ARENA     i32 cx0, i32 cy0, u16 window, f64 x0, f64 y0 (the
                u8 move, u8 given, i32 cx0, i32 cy0                    corner, world units), f32 side, f32 base's side,
                (skirmish.arena: want starts suggested;                f32 least distance of two starts (units), f32 moved
                move 0 the arena stays, 1 it may move when             m, u16 incomplete chunks, u8 n, n * (f32 x, f32 y)
                not two fit, 2 when `want` do not; given               from the corner, u16 mask side, u16 picture px,
                1: its first chunk)                                    u32 raw size, zlib(mask rows from the south: 1 a
                                                                       base's middle may be there; RGB rows from the north)
                                                         (STATUS every half second meanwhile)
   19 STARTS    i32 cx0, i32 cy0, u16 window, u8 n,      117 STARTS    u8 ok, u8 the bad start (255 none), string why,
                n * (f32 x, f32 y)                                     u8 n, n * (f32 x, f32 y) of their supply docks
OPEN of a skirmish goes on with i32 cx0, i32 cy0, u8 the player's start (255: any), u8 n, n * (f32 x, f32 y): the match of
these starts, numbered in this order. n = 0 (or nothing): two bases found by the server, as protocol 13.
Protocol 15: an arena kept for good (12/12/2026, HANDOFF/MULTIPLAYER.md): one file the game plays without a server.
   20 PACK      a skirmish's OPEN, the same body         118 PACK      string the map's name, the rest the file
                (nothing is opened for play)                           (arenapack.py; STATUS every half second meanwhile)
   21 LOOK      f64 lat, f64 lon                         (nothing: what is asked after it is answered for that place - the
                                                         horizon and the satellite of an arena played from its file)
Protocol 16 (12/12/2026): the real world goes on past a skirmish's arena. OPENED ends with u8: the chunks of it on each side
(skirmish.MARGIN; 0 outside a skirmish); its window counts them, the arena is what is left in the middle.
(12/12/2026, protocol 17) 22 BUILDINGS: u16 the cells between the samples of the horizon's finest grid -> 119 BUILDINGS: u32 raw size,
zlib(the place's real buildings as light bodies, for where they are no objects: past the window, in the zoomed-out view - farmodels.py)
(13/12/2026, protocol 19) OPEN outside a skirmish gives SOLID houses (houses.py); 23 SIGHTS: u16 as BUILDINGS' -> 120 SIGHTS (sights.py)
(13/12/2026, protocol 20) OPEN outside a skirmish adds BRG1 after HSE1 in each chunk (bridges.py).
(13/12/2026, protocol 21) BRG1 styles 4..6 for elevated carriageways, ramps and overpasses.
(13/12/2026, protocol 22) Bridge road flags 2 and 4 select TwoLane and TwoLaneDarkDotted.
(17/12/2026, protocol 23) OPEN outside a skirmish ends each chunk with the power lines' wires, PWL1 (chunkgen._chunk_wires):
its section, then u32 its size and 'PWL1' - found from the end, before HSE1 / BRG1 are read.
GXRoadPortal props carry road width in scale and face the open road. Open World only.
(12/12/2026) 30 RELIEVE, from a newly started server to one that still runs: string its code's stamp -> 130 RELIEVED u8: 1 the
old one ends (its code is another, no game is connected), 0 it stays. Before, an old server kept the port after an update.
Protocol 9: SITES (the conquest's real infrastructure, sites.py):
   14 SITES     u16 radius km                           112 SITES      u8 status (0 known, 1 not yet: ask again later),
                                                                        u16 n, n * (f64 x, f64 y, u8 kind, f32 size m,
                                                                        string name)
"""
import argparse
import math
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
import famous
import landmarks                                        # noqa: E402
import farmodels                                        # noqa: E402
import sights
import wireart                                          # noqa: E402
import powerart                                         # noqa: E402
import skirmish                                         # noqa: E402
import arenapack                                        # noqa: E402
from world import World                                 # noqa: E402

PROTOCOL = 23
LAYER_BUILDINGS, LAYER_ROADS, LAYER_TREES, LAYER_ZOMBIES, LAYER_CONQUEST = 1, 2, 4, 8, 16
CONQUEST_ARMY_SHIFT = 5                                 # protocol 6: bits 5-6 the conquest army, 0 A, 1 C, 2 G
LAYER_SKIRMISH = 128                                    # protocol 13: a skirmish (skirmish.py): its own base map
OPEN_NO_POWER = 1                                       # protocol 23: a byte after the layers, outside a skirmish (DEV: power lines off)
M_HELLO, M_SEARCH, M_OPEN, M_CHUNKS, M_POSITION, M_DESTROYED, M_CLOSE, M_POPULATION, M_FARTERRAIN, M_TOWN, M_REGION, M_REGIONMAP, M_PREBAKE, \
    M_SITES, M_SATELLITE, M_GLOBE, M_WARM, M_ARENA, M_STARTS, M_PACK, M_LOOK, M_BUILDINGS, M_SIGHTS = range(1, 24)
R_HELLO_OK, R_PLACES, R_OPENED, R_CHUNK, R_DONE, R_POPULATION, R_FARTERRAIN, R_TOWN, R_REGION, R_REGIONMAP, R_PREBAKE, \
    R_SITES, R_SATELLITE, R_GLOBE, R_STATUS, R_ARENA, R_STARTS, R_PACK, R_BUILDINGS, R_SIGHTS = range(101, 121)
R_ERROR = 199
M_RELIEVE, R_RELIEVED = 30, 130
STAMP = str(max(os.path.getmtime(os.path.join(HERE, f)) for f in os.listdir(HERE) if f.endswith('.py')))     # this code's
ARENA_PX = 1024                                         # the side of the arena's picture (protocol 14)
STATUS_EVERY = 0.5                                      # s: protocol 12, while the game prepares


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def pstr(s):
    b = s.encode('utf-8')[:65000]
    return struct.pack('<H', len(b)) + b


def rstr(buf, p):
    n = struct.unpack_from('<H', buf, p)[0]
    return buf[p + 2:p + 2 + n].decode('utf-8', 'replace'), p + 2 + n


def opened(s, match, name, window, mine=0):
    """OPENED's body: the session's grid, its window and where the player comes in (a match: at his base, looking at the
    nearest other one). An arena's file carries the same (arenapack.py)."""
    g = s.grid
    middle, margin = s.spawn_chunk, 0
    if match is not None:
        middle, window, margin = match.centre, match.side, skirmish.MARGIN
    spawn = (s.spawn[0], s.spawn[1], s.spawn_z, s.spawn[2])
    if match is not None:
        bases = match.d['bases']
        a = bases[mine if mine < len(bases) else 0]
        b = min((q for q in bases if q is not a), key=lambda q: math.hypot(q['x'] - a['x'], q['y'] - a['y']))
        spawn = (a['x'], a['y'], a['z'], math.atan2(b['y'] - a['y'], b['x'] - a['x']))
    out = [struct.pack('<ddfHHii', g.lat0, g.lon0, g.mpc, g.n, window, middle[0], middle[1]),
           struct.pack('<ddfff', *spawn, chunkgen.ZBASE),
           struct.pack('<H', len(chunkgen.GROUND_CLASSES))]
    out += [pstr(c) for c in chunkgen.GROUND_CLASSES]
    return b''.join(out) + pstr(name) + struct.pack('<B', margin)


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
        self.match = None              # skirmish.Match of the open place, when it is a skirmish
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
        self.game_protocol = 0         # from HELLO
        self.making = 0                # chunks being made now (the workers; under pending_cv)
        # protocol 12: the preparation - the horizon's grids and pictures made ahead (key -> payload, taken by the game's
        # own request), what the server is doing, and whether the game still prepares (STATUS is sent while it does)
        self.warmed = {}
        self.warm_lock = threading.Lock()
        self.warm_done = self.warm_total = 0
        self.warm_finished = False
        self.doing = ''
        self.preparing = False
        # protocol 14: the place the skirmish's menu shows: its session and workers (OPEN takes them over), its arena
        self.arena = None              # skirmish.Arena
        self.arena_place = None        # (lat, lon)
        self.arena_session = None
        self.arena_live = None
        self.arena_lock = threading.Lock()
        self.arena_serial = 0          # the newest ARENA: an older one still in the works is not sent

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
            self.server.games.discard(self)
            self._close_live()
            self._close_arena()
            with self.pending_cv:
                self.pending_cv.notify_all()
            try: self.sock.close()
            except OSError: pass
            log('game disconnected')

    def _handle(self, mtype, rid, p):
        if mtype == M_HELLO:
            if len(p) >= 4:
                self.game_protocol = struct.unpack_from('<I', p, 0)[0]
            self.server.games.add(self)
            self.send(R_HELLO_OK, rid, struct.pack('<I', PROTOCOL) + pstr('Zero Hour Earth world server'))
        elif mtype == M_RELIEVE:
            go = rstr(p, 0)[0] != STAMP and not self.server.games
            self.send(R_RELIEVED, rid, struct.pack('<B', int(go)))
            if go:
                log('a newer world server takes over')
                self.server.listening.close()
                os._exit(0)
        elif mtype == M_SEARCH:
            query, _ = rstr(p, 0)
            threading.Thread(target=self._search, args=(rid, query), daemon=True).start()
        elif mtype in (M_OPEN, M_PACK):
            lat, lon = struct.unpack_from('<dd', p, 0)
            name, q = rstr(p, 16)
            window, layers = self.world.cfg['window_chunks'], LAYER_BUILDINGS | LAYER_ROADS | LAYER_TREES
            if len(p) >= q + 3:                                  # protocol 2
                window, layers = struct.unpack_from('<HB', p, q)
            look = 0                                             # protocol 23: more of the place's look (not in a skirmish)
            if not layers & LAYER_SKIRMISH and len(p) >= q + 4:
                look = p[q + 3]
            match = None                                         # protocol 14: (first chunk, the player's start, the starts)
            if layers & LAYER_SKIRMISH and len(p) >= q + 13:
                cx0, cy0, mine, n = struct.unpack_from('<iiBB', p, q + 3)
                if n:
                    match = ((cx0, cy0), mine, [struct.unpack_from('<ff', p, q + 13 + 8 * i) for i in range(n)])
            if mtype == M_PACK:
                self.arena_serial += 1
                if match is None:
                    self.error(rid, 'Pick a place and its starts first.')
                    return
                threading.Thread(target=self._pack, args=(rid, self.arena_serial, lat, lon, name, window, match), daemon=True,
                                 name='pack').start()
                return
            self.generation += 1
            with self.pending_cv:
                self.pending.clear()
                self.focus = None
            with self.warm_lock:
                self.warmed.clear()
            self.warm_done = self.warm_total = 0
            self.warm_finished = False
            self.doing = 'opening the place'
            self.preparing = self.game_protocol >= 12
            if self.preparing:
                threading.Thread(target=self._status, args=(self.generation,), daemon=True, name='status').start()
            threading.Thread(target=self._open, args=(rid, lat, lon, name, self.generation, window, layers, match, look),
                             daemon=True).start()
        elif mtype == M_ARENA:
            lat, lon, window, want, move, given, cx0, cy0 = struct.unpack_from('<ddHBBBii', p, 0)
            self.arena_serial += 1
            threading.Thread(target=self._arena, args=(rid, self.arena_serial, lat, lon, window, want, move,
                                                       (cx0, cy0) if given else None), daemon=True, name='arena').start()
        elif mtype == M_STARTS:
            cx0, cy0, window, n = struct.unpack_from('<iiHB', p, 0)
            starts = [struct.unpack_from('<ff', p, 11 + 8 * i) for i in range(n)]
            threading.Thread(target=self._starts, args=(rid, (cx0, cy0), window, starts), daemon=True, name='starts').start()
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
        elif mtype == M_BUILDINGS:
            step = struct.unpack_from('<H', p, 0)[0]
            threading.Thread(target=self._buildings, args=(rid, step, self.generation), daemon=True, name='buildings').start()
        elif mtype == M_SIGHTS:
            step = struct.unpack_from('<H', p, 0)[0]
            threading.Thread(target=self._sights, args=(rid, step, self.generation), daemon=True, name='sights').start()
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
        elif mtype == M_WARM:
            n = struct.unpack_from('<H', p, 0)[0]
            if n == 0:
                self.preparing = False                      # the game is in
                with self.warm_lock:
                    left = len(self.warmed)
                if left:
                    log(f'prepare: the game is in ({left} horizon piece(s) made ahead not asked for yet)')
            else:
                jobs = [struct.unpack_from('<iiHHH', p, 2 + 14 * i) for i in range(n)]
                threading.Thread(target=self._warm, args=(jobs, self.generation), daemon=True, name='warm').start()
        elif mtype == M_LOOK:
            self._look(*struct.unpack_from('<dd', p, 0))         # (here: what comes next is asked of it)
        elif mtype == M_CLOSE:
            self.generation += 1
            self.preparing = False
            self.session = None
            self._close_live()
            self._close_arena()
            with self.pending_cv:
                self.pending.clear()

    def _close_arena(self):
        """The menu's place let go (its workers closed)."""
        self.arena_serial += 1
        with self.arena_lock:
            live, self.arena_live = self.arena_live, None
            self.arena = self.arena_place = self.arena_session = None
        if live is not None:
            live.close()

    def _arena(self, rid, serial, lat, lon, window, want, move, chunk):
        """The skirmish's menu: the arena of a place (skirmish.arena), on its own thread - a new place's chunks are made
        first."""
        t = time.perf_counter()
        tell, done = self._arena_tell(serial)
        shown = None
        try:
            with self.arena_lock:
                if serial != self.arena_serial:
                    return
                live = self._arena_at(lat, lon)
                s = self.arena_session
                a, starts = skirmish.arena(self.arena_session, lat, lon, window,
                                           live.generate if live is not None and live.ok else None, log, tell, chunk, want, move)
                self.arena = a
            m = a.mask.shape[0]
            raw = a.mask.astype('u1').tobytes() + skirmish.preview(a, ARENA_PX).tobytes()
            out = [struct.pack('<iiHddffffH', *a.chunk, window, a.x0, a.y0, a.side, skirmish.PAD, a.apart, a.moved_m,
                               min(a.g.incomplete, 65535)), struct.pack('<B', len(starts))]
            out += [struct.pack('<ff', x - a.x0, y - a.y0) for x, y in starts]
            out += [struct.pack('<HHI', m, ARENA_PX, len(raw)), zlib.compress(raw, 1)]
            if serial == self.arena_serial:
                log(f'arena at {lat:.5f},{lon:.5f}: window {window}, chunk {a.chunk}, moved {a.moved_m:.0f} m, '
                    f'{len(starts)} of {want} starts, {time.perf_counter() - t:.1f} s')
                self.send(R_ARENA, rid, b''.join(out))
                shown = a
        except InterruptedError:
            pass                                             # a newer one, or the menu was left
        except Exception as ex:
            traceback.print_exc()
            if serial == self.arena_serial:
                self.error(rid, f'This place could not be read: {ex}')
        finally:
            done.set()
        if shown is not None and live is not None:
            self._arena_round(serial, s, live, shown)

    def _arena_round(self, serial, s, live, a):
        """The chunks round the arena the menu shows, made on its workers while the player looks at it: START waits for them.
        It ends with the menu's place (a newer one, the match opened, the menu left)."""
        t, blocks, at = time.perf_counter(), skirmish.round_blocks(a.chunk, a.window), [0]
        lock = threading.Lock()

        def work():
            while serial == self.arena_serial and self.alive and live.ok:
                with lock:
                    k, at[0] = at[0], at[0] + 1
                if k >= len(blocks):
                    return
                cx, cy, n = blocks[k]
                s.chunks(cx, cy, n, 1, generate=live.generate)
        try:
            hands = [threading.Thread(target=work, daemon=True, name='arena-round') for _ in range(4)]
            for h in hands:
                h.start()
            for h in hands:
                h.join()
            if serial == self.arena_serial:
                log(f'the land round the arena is ready ({sum(b[2] for b in blocks)} chunks, {time.perf_counter() - t:.1f} s)')
        except Exception as ex:
            log(f'the land round the arena: {ex}')

    def _arena_tell(self, serial):
        """What the menu's work does, said to the game every STATUS_EVERY s until done is set: (tell, done). tell raises
        InterruptedError once the work is not wanted any more."""
        doing, done = ['opening the place'], threading.Event()

        def status():
            while not done.wait(STATUS_EVERY) and self.alive and serial == self.arena_serial:
                self.send(R_STATUS, 0, struct.pack('<BHHHH', 0, 0, 0, 0, 0) + pstr(doing[0]))

        def tell(text):
            if serial != self.arena_serial or not self.alive:
                raise InterruptedError
            doing[0] = text
        threading.Thread(target=status, daemon=True, name='arena-status').start()
        return tell, done

    def _arena_at(self, lat, lon):
        """The menu's place opened, with its workers (under arena_lock): the workers."""
        if self.arena_place != (lat, lon):
            if self.arena_live is not None:
                self.arena_live.close()
            self.arena = self.arena_live = None
            opts = dict(buildings=True, trees=True)
            self.arena_session = self.world.open(lat, lon, opts)
            self.arena_place = (lat, lon)
            try:
                self.arena_live = prebake.LivePool(self.world.root, lat, lon, opts, log)
            except Exception as ex:
                log(f'arena: no worker processes ({ex}) - made in the server')
        return self.arena_live

    def _pack(self, rid, serial, lat, lon, name, window, wanted):
        """The menu's arena with its starts as one file (arenapack.py), on its own thread: the match is made as for play,
        its map written, and all of it put together."""
        t = time.perf_counter()
        tell, done = self._arena_tell(serial)
        try:
            with self.arena_lock:
                if serial != self.arena_serial:
                    return
                live = self._arena_at(lat, lon)
                s, ok = self.arena_session, live is not None and live.ok
                cu = s.grid.chunk_units
                starts = [(wanted[0][0] * cu + x, wanted[0][1] * cu + y) for x, y in wanted[2]]
                kept = self.arena if self.arena is not None and not self.arena.g.incomplete else None     # (else: read again)
                folder, data = arenapack.make(self.world.root, s, lat, lon, name, window, wanted[0], starts,
                                              lambda match: opened(s, match, name, window), live.generate if ok else None, log,
                                              tell, kept, live.share if ok else None)
            if serial == self.arena_serial:
                log(f'packed in {time.perf_counter() - t:.1f} s')
                self.send(R_PACK, rid, pstr(folder) + data)
        except InterruptedError:
            pass
        except (skirmish.Unfit, arenapack.Incomplete) as ex:
            if serial == self.arena_serial:
                self.error(rid, str(ex))
        except Exception as ex:
            traceback.print_exc()
            if serial == self.arena_serial:
                self.error(rid, f'This arena could not be packed: {ex}')
        finally:
            done.set()

    def _look(self, lat, lon):
        """The place whose horizon is asked for next: an arena played from its file has all the rest."""
        self.generation += 1
        with self.pending_cv:
            self.pending.clear()
        with self.warm_lock:
            self.warmed.clear()
        self.preparing = False
        self._close_arena()
        self._close_live()
        self.session = self.match = self.destroyed = None
        try:
            self.session = self.world.open(lat, lon, dict(buildings=True, trees=True))
            self._model(self.session)                            # (its real buildings: pruned since, or never here)
            log(f'looking round {lat:.5f},{lon:.5f} (an arena played from its file)')
        except Exception as ex:
            log(f'the place {lat:.5f},{lon:.5f} could not be opened ({ex}): no horizon')

    def _starts(self, rid, chunk, window, starts):
        """Do the menu's starts make a match: each one's supply dock, or which start does not do and why."""
        bad, why, docks = 255, '', []
        with self.arena_lock:
            a = self.arena
            if a is None or a.chunk != chunk or a.window != window:
                why = 'This arena is not here any more: pick the place again.'
            else:
                try:
                    docks = a.docks([(a.x0 + x, a.y0 + y) for x, y in starts])
                except skirmish.Unfit as ex:
                    bad, why = ex.start if ex.start >= 0 else 255, str(ex)
        self.send(R_STARTS, rid, struct.pack('<BB', 0 if why else 1, bad) + pstr(why) + struct.pack('<B', len(docks))
                  + b''.join(struct.pack('<ff', d[0] - a.x0, d[1] - a.y0) for d in docks))

    def _model(self, session):
        """The models of the place's real buildings that are not in the staged game yet, on the live pool's cores."""
        live = self.live

        def doing(text):
            self.doing = text
        landmarks.ensure(self.world.root, session.buildings, log, live.share if live is not None and live.ok else None, doing)

    def _close_live(self):
        live, self.live = getattr(self, 'live', None), None
        if live is not None:
            live.close()

    def _search(self, rid, query):
        try:
            places = self.world.search(query) if query.strip() not in ('', '*') else famous.places()     # (12/12/2026)
        except Exception as ex:
            self.error(rid, str(ex) or 'The place search failed.')
            return
        out = [struct.pack('<H', len(places))]
        for lat, lon, name, kind in places:
            out.append(struct.pack('<dd', lat, lon) + pstr(name) + pstr(kind))
        log(f'search "{query}": {len(places)} place(s)')
        self.send(R_PLACES, rid, b''.join(out))

    def _open(self, rid, lat, lon, name, generation, window, layers, wanted=None, look=0):
        t = time.perf_counter()
        # 27/11/2026: up to 51 (8 km) - the game's pathfinder zones are 24 bits now
        if not (3 <= window <= 51) or window % 2 == 0:
            self.error(rid, f'A {window} x {window} window is not possible: pick an odd size from 3 to 51.')
            return
        try:
            # the game loads the base map of exactly this window: write it now if this size is new (a skirmish has a map of
            # its own, written below once its bases are found)
            match = None
            conquest = 'ACG'[min((layers >> CONQUEST_ARMY_SHIFT) & 3, 2)] if layers & LAYER_CONQUEST else ''
            made = '' if layers & LAYER_SKIRMISH else worldmap.ensure(
                self.world.root, window, self.world.cfg['chunk_cells'], log=log,
                zombie=bool(layers & LAYER_ZOMBIES) and not conquest, conquest=conquest)
            if made:
                log(f'base map for a {window} x {window} window written: {made}')
            wireart.ensure(self.world.root, self.world.cfg['game_dirs'], log)     # (12/12/2026) the barbed wire's model
            powerart.ensure(self.world.root, log)                                  # (17/12/2026) the power lines' pylons
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'The base map for a {window} x {window} window could not be written: {ex}')
            return
        try:
            opts = dict(buildings=bool(layers & LAYER_BUILDINGS), trees=bool(layers & LAYER_TREES),
                        bridge_models=self.game_protocol >= 20 and not layers & LAYER_SKIRMISH,
                        overpasses=self.game_protocol >= 21 and not layers & LAYER_SKIRMISH,
                        road_profiles=self.game_protocol >= 22 and not layers & LAYER_SKIRMISH,
                        wires=self.game_protocol >= 23 and not layers & LAYER_SKIRMISH and not look & OPEN_NO_POWER,
                        power=not look & OPEN_NO_POWER,
                        solid=self.game_protocol >= 19 and not layers & LAYER_SKIRMISH)     # (houses.py: one piece near too)
            # the place the skirmish's menu showed: its session, workers and arena go on
            kept = took = None
            self.arena_serial += 1                               # (one still being read for the menu stops)
            with self.arena_lock:
                if self.arena_place == (lat, lon) and opts['buildings'] and opts['trees'] and not opts['solid']:
                    s, took, kept = self.arena_session, self.arena_live, self.arena
                    self.arena_live = self.arena = self.arena_place = self.arena_session = None
            if took is None or not took.ok:
                if took is not None:
                    took.close()
                    took = None
                s = self.world.open(lat, lon, opts)
            if not kept or not wanted:
                self._close_arena()
            self.open_args = (lat, lon, opts)                     # prebake's workers open the very same session
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'This place could not be opened: {ex}')
            return
        if generation != self.generation:
            if took is not None:
                took.close()
            return
        # the live pool's workers open the same session (a new place: new workers)
        self._close_live()
        try:
            self.live = took if took is not None else prebake.LivePool(self.world.root, lat, lon, opts, log)
        except Exception as ex:
            log(f'live chunks: no worker processes ({ex}) - made in the server')
            self.live = None
        # (12/12/2026) the real buildings of this place (realbuildings.py found them with the session): their game objects into
        # its map.ini, their models into the staged game - before the game loads the map
        try:
            if not layers & LAYER_SKIRMISH:
                worldmap.put_buildings(self.world.root, window, s.buildings, zombie=bool(layers & LAYER_ZOMBIES) and not conquest,
                                       conquest=conquest)
            self._model(s)
        except Exception as ex:
            traceback.print_exc()
            self.error(rid, f'The buildings of this place could not be written: {ex}')
            return
        if generation != self.generation:
            return
        if layers & LAYER_SKIRMISH:
            try:
                live = self.live

                def doing(text):
                    self.doing = text
                starts = None
                if wanted is not None:                           # (from the arena's corner: world units)
                    cu = s.grid.chunk_units
                    starts = [(wanted[0][0] * cu + x, wanted[0][1] * cu + y) for x, y in wanted[2]]
                match = skirmish.prepare(s, lat, lon, window, live.generate if live is not None and live.ok else None, log, doing,
                                         chunk=wanted[0] if wanted is not None else None, starts=starts, kept=kept,
                                         share=live.share if live is not None and live.ok else None)
                if generation != self.generation:
                    return
                if match is None:
                    self.error(rid, 'No level ground for two bases near this place: pick a village or a small town.')
                    return
                self.doing = 'writing the map of the match'
                log(f'the map of the match: {worldmap.build_match(self.world.root, match, log=log, buildings=s.buildings)}')
            except skirmish.Unfit as ex:
                self.error(rid, str(ex))
                return
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'The skirmish could not be prepared here: {ex}')
                return
            finally:
                self.doing = ''
        self.session = s
        self.match = match
        if match is not None:
            window = match.side                                  # (the arena and the land round it)
        self.window = window
        self.place_name = name
        self.destroyed = DestroyedStore(self.world.cache, s.grid.key)
        with self.pending_cv:                                    # the first window: from the spawn outwards
            middle = match.centre if match is not None else s.spawn_chunk
            self.focus = (float(middle[0]), float(middle[1]))
        # start downloading the first window right away, before the game asks for it
        s.prefetch(s.spawn[0], s.spawn[1], s.grid.chunk_units * (window // 2 + 2))
        if layers & LAYER_ZOMBIES:
            s.population(s.spawn[0], s.spawn[1])                 # the zombie run: its population tile, now
        body = opened(s, match, name, window, wanted[1] if wanted is not None else 0)
        g = s.grid
        log(f'opened "{name}" at {lat:.5f},{lon:.5f} in {time.perf_counter() - t:.2f} s: window {window}, layers {layers}, '
            f'anchor {g.lat0},{g.lon0}, '
            f'spawn chunk {s.spawn_chunk}, elevation {s.spawn_elev:.0f} m, {self.world.dem.source["name"]} z{s.gen.demz}')
        self.send(R_OPENED, rid, body)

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
            with self.warm_lock:
                payload = self.warmed.pop(('sat', ccx, ccy, step, n, size), None)
            try:
                if getattr(s, 'sat', None) is None:
                    s.sat = satellite.Satellite(s)
                if payload is None:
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

    def _buildings(self, rid, step, generation):
        """The place's real buildings as they are seen from afar (farmodels.py), on its own thread."""
        s = self.session
        if s is None:
            self.error(rid, 'no session for the real buildings')
            return
        with self.far_lock:                                 # (the elevation tiles, as the horizon)
            if generation != self.generation or not self.alive:
                return
            t = time.perf_counter()
            try:
                payload = farmodels.payload(s, self.world.root, step)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'the real buildings from afar failed: {ex}')
                return
        log(f'the real buildings from afar: {len(payload) / 2 ** 20:.1f} MB in {time.perf_counter() - t:.2f} s')
        if generation == self.generation:
            self.send(R_BUILDINGS, rid, payload)

    def _sights(self, rid, step, generation):
        s = self.session
        if s is None:
            self.error(rid, 'no session for the sights')
            return
        with self.far_lock:
            if generation != self.generation or not self.alive:
                return
            try:
                payload = sights.payload(s, step)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'the sights failed: {ex}')
                return
        if generation == self.generation:
            self.send(R_SIGHTS, rid, payload)

    def _far(self, rid, ccx, ccy, step, n, generation):
        """The horizon's grid (farterrain.py), on its own thread: it may wait for land-cover pieces."""
        s = self.session
        if s is None:
            self.error(rid, 'no session for the horizon')
            return
        with self.far_lock:                                 # one at a time: they share the elevation tiles
            if generation != self.generation or not self.alive:
                return
            with self.warm_lock:
                payload = self.warmed.pop(('far', ccx, ccy, step, n), None)
            try:
                if payload is None:
                    payload = s.far.payload(ccx, ccy, step, n)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'horizon {ccx},{ccy} failed: {ex}')
                return
        if generation == self.generation:
            self.send(R_FARTERRAIN, rid, payload)

    # ---- protocol 12: the preparation
    def _warm(self, jobs, generation):
        """The horizon's grids and satellite pictures the game will ask for once it starts, made now (their tiles
        downloaded) and kept in self.warmed until it does: the nearest first. Its own thread; one at a time, as the game's
        own requests (far_lock, sat_lock)."""
        s = self.session
        t0 = time.perf_counter()
        self.warm_total = sum(2 if size else 1 for _, _, _, _, size in jobs)
        self.warm_done = 0
        for ccx, ccy, step, n, size in jobs:
            if s is None or generation != self.generation or not self.alive:
                return
            km = step * (n - 1) / 2 * s.grid.mpc / 1000.0
            what = f'{km:.0f} km' if km >= 2 else f'{km * 1000:.0f} m'
            try:
                self.doing = f'the horizon {what} round: heights and land cover'
                with self.far_lock:
                    payload = s.far.payload(ccx, ccy, step, n)
                with self.warm_lock:
                    self.warmed[('far', ccx, ccy, step, n)] = payload
                self.warm_done += 1
                if size:
                    self.doing = f'the satellite picture {what} round ({size & ~satellite.WATER_FLAG} px)'
                    with self.sat_lock:
                        if getattr(s, 'sat', None) is None:
                            s.sat = satellite.Satellite(s)
                        payload = s.sat.payload(ccx, ccy, step, n, size)
                    with self.warm_lock:
                        self.warmed[('sat', ccx, ccy, step, n, size)] = payload
                    self.warm_done += 1
            except Exception as ex:
                traceback.print_exc()
                log(f'prepare: horizon {ccx},{ccy} step {step} failed ({ex})')
                self.warm_done += 2 if size else 1
        if generation == self.generation:
            self.warm_finished = True
            self.doing = 'the horizon is ready'
            log(f'prepare: the horizon made ahead in {time.perf_counter() - t0:.1f} s ({len(jobs)} levels)')

    def _status(self, generation):
        """STATUS every STATUS_EVERY s while the game prepares (protocol 12)."""
        while self.alive and self.preparing and generation == self.generation:
            with self.pending_cv:
                waiting, making = len(self.pending), self.making
            text = self.doing
            if making or waiting:
                chunks = f'making chunks ({making} in the works, {waiting} waiting)'
                text = chunks if not text or self.warm_finished else f'{chunks}; {text}'
            flags = 1 if self.warm_finished else 0
            self.send(R_STATUS, 0, struct.pack('<BHHHH', flags, min(self.warm_done, 65535), min(self.warm_total, 65535),
                                               min(waiting, 65535), min(making, 65535)) + pstr(text))
            time.sleep(STATUS_EVERY)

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
            with self.pending_cv:
                self.making += nx * ny
            try:
                live = getattr(self, 'live', None)
                chunks = s.chunks(cx0, cy0, nx, ny, generate=live.generate if live is not None and live.ok else None)
            except Exception as ex:
                traceback.print_exc()
                self.error(rid, f'chunks {cx0},{cy0} {nx}x{ny} failed: {ex}')
                continue
            finally:
                with self.pending_cv:
                    self.making -= nx * ny
            sent = 0
            gone = self.destroyed.ids if self.destroyed is not None else ()
            match = self.match
            for (cx, cy), payload in sorted(chunks.items(), key=lambda kv: (kv[0][1], kv[0][0])):
                if gone:
                    payload = chunkgen.mark_destroyed(payload, gone)
                if match is not None:
                    payload = match.patch(cx, cy, payload)       # (the skirmish's two level sites)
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
        self.games = set()             # the connections of games (they said HELLO)
        self.listening = None

    def _bind(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # (Windows' SO_REUSEADDR would let two servers have the port at once, the old one answering)
        srv.setsockopt(socket.SOL_SOCKET, getattr(socket, 'SO_EXCLUSIVEADDRUSE', socket.SO_REUSEADDR), 1)
        try:
            srv.bind(('127.0.0.1', self.port))
            return srv
        except OSError:
            srv.close()
            return None

    def _relieve(self):
        """Ask the server that has the port to end, if it is of another version and no game is connected."""
        try:
            with socket.create_connection(('127.0.0.1', self.port), 2.0) as s:
                body = pstr(STAMP)
                s.sendall(struct.pack('<IHI', 6 + len(body), M_RELIEVE, 1) + body)
                got = b''
                while len(got) < 11:
                    part = s.recv(11 - len(got))
                    if not part:
                        return False
                    got += part
                return struct.unpack('<IHIB', got)[1::2] == (R_RELIEVED, 1)
        except OSError:
            return False

    def serve(self):
        srv = self._bind()
        if srv is None and self._relieve():
            for _ in range(40):
                time.sleep(0.25)
                srv = self._bind()
                if srv is not None:
                    break
        if srv is None:
            log(f'port {self.port} is in use: another world server already runs')
            return 1
        srv.listen(2)
        self.listening = srv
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
