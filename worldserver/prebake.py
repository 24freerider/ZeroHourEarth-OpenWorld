"""PREBAKE: a region's chunks generated ahead, into the disk cache (server.py PREBAKE, protocol 7; the conquest asks).

The conquest's district map sends the camera anywhere in the region at a click; a window there that is not on disk
takes seconds of flat empty ground to come (a chunk is ~40 ms to generate, a 13 x 13 window ~170 of them). So the
region - a square round the spawn, 25 km by default: ~24 400 chunks, ~400 MB - is generated once, in the background,
by worker processes (one World each: the game's models, its own tile caches). What is on disk already is skipped:
the second game in the same place costs nothing. The chunks are the session's own (same anchor, elevation reference,
layers, GEN_VERSION: Session.cache_parts), so the game reads them as if it had asked for them.

Overpass (pitches, squares: sources.OsmExtras) is asked by this process only, one request at a time as always; the
workers read its answers from disk and never ask (offline). A chunk whose Overpass tile is not in yet comes out
incomplete and is not kept (chunkgen): it is made again in a later pass, once the main process has the answers.

Blocks of 8 x 8 chunks, the nearest the spawn first. Worker processes: the cores less two (the game and the server's
own generation keep theirs), at most 4 (each holds a World: the game's models).
"""
import concurrent.futures as cf
import math
import multiprocessing as mp
import os
import threading
import time

BLOCK = 8
_W = {}                                         # in a worker process: its World and Session


def _lower_priority():
    """The game comes first: a worker runs below normal priority (Windows: its priority class; elsewhere: nice)."""
    try:
        if os.name == 'nt':
            import ctypes
            k32 = ctypes.windll.kernel32
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00004000)     # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(10)
    except Exception:
        pass


def _parent_alive(pid):
    if os.name == 'nt':
        import ctypes
        k32 = ctypes.windll.kernel32
        h = k32.OpenProcess(0x00100000, False, pid)                 # SYNCHRONIZE
        if not h:
            return False
        try:
            return k32.WaitForSingleObject(h, 0) == 0x00000102      # WAIT_TIMEOUT: still running
        finally:
            k32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return os.getppid() == pid
    except OSError:
        return False


def _watch_parent(pid):
    """A worker whose server is gone (closed, killed) ends too: on Windows a killed parent leaves its pool's processes
    running - they were found spinning, taking the game's frames."""
    while True:
        time.sleep(2.0)
        if not _parent_alive(pid):
            os._exit(0)


def _init(root, lat, lon, options, parent=None, low=True):
    # one thread of numpy maths each (the cores are the workers'), below the game's priority (the live pool's at the
    # normal one: the game is waiting for what they make)
    for k in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ[k] = '1'
    if low:
        _lower_priority()
    if parent:
        threading.Thread(target=_watch_parent, args=(parent,), daemon=True, name='parent-watch').start()
    import world as world_mod
    w = world_mod.World(root, lambda *a, **k: None)
    w.extras.offline = True
    _W['session'] = w.open(lat, lon, options)


def _bake(cx0, cy0):
    """Generate (and cache) the block's chunks that are not on disk; how many are on disk after it."""
    s = _W['session']
    cache = s.world.cache
    keys = [(cx0 + i, cy0 + j) for j in range(BLOCK) for i in range(BLOCK)]

    def made(k):        # complete, or (27/11/2026) incomplete on disk - waiting for Overpass, made again when visited
        return cache.exists(*s.cache_parts, f'{k[0]}_{k[1]}.gxc') or s.partial_on_disk(k)
    missing = [k for k in keys if not made(k)]
    if missing:
        xs, ys = [k[0] for k in missing], [k[1] for k in missing]
        s.chunks(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
    return sum(1 for k in keys if made(k))


def _gen(cx0, cy0, nx, ny):
    """LIVE: generate a block's payloads (not cached here: the main process keeps them, complete or not)."""
    return _W['session'].gen.generate(cx0, cy0, nx, ny)


def _ping():
    return os.getpid()


def live_workers():
    """The live pool's size: half the cores less two, 1..6 (24 threads: 6; 8: 3)."""
    return max(1, min(6, ((os.cpu_count() or 2) - 2) // 2))


class LivePool:
    """27/11/2026: THE CHUNKS THE GAME ASKS FOR, made on several cores. One worker thread made them before, ~12 chunks a
    second: a jump to a place not made ahead waited ~50 s for its 625 chunks. Worker processes like the prebake's (one
    World each, the same session; Overpass is asked by the main process only - its answers come to the workers from
    disk); the main process takes their payloads and keeps them (the disk cache, the incomplete ones in memory). The
    workers start with the place (loading a World takes seconds) and end with it or with the server."""

    def __init__(self, root, lat, lon, options, log):
        self.log = log
        self.workers = live_workers()
        ctx = mp.get_context('spawn')
        self.pool = cf.ProcessPoolExecutor(max_workers=self.workers, mp_context=ctx, initializer=_init,
                                           initargs=(root, lat, lon, dict(options or {}), os.getpid(), False))
        self.ok = True
        for _ in range(self.workers):                       # start them now, not at the first chunk
            self.pool.submit(_ping)
        log(f'live chunks: {self.workers} worker processes')

    def generate(self, cx0, cy0, nx, ny):
        """The block's payloads, or None when the pool is gone (closed with its place, a worker broken): made in the
        server then. (CancelledError is no Exception since Python 3.8: caught here, or it ends the server's thread.)"""
        if not self.ok:
            return None
        try:
            return self.pool.submit(_gen, cx0, cy0, nx, ny).result()
        except (cf.CancelledError, cf.process.BrokenProcessPool, RuntimeError) as ex:
            self.log(f'live chunks: the pool is gone ({type(ex).__name__})')
            self.ok = False
            return None

    def share(self, fn, jobs, done=None):
        """fn(*job) of every job, on the workers: the results in their order, or None when the pool is gone (the caller
        does them itself then). done(n): so many are in. fn: a module's own function (the workers import it)."""
        if not self.ok:
            return None
        try:
            waiting, out = [self.pool.submit(fn, *job) for job in jobs], []
            for w in waiting:
                out.append(w.result())
                if done is not None:
                    done(len(out))
            return out
        except (cf.CancelledError, cf.process.BrokenProcessPool, RuntimeError) as ex:
            self.log(f'live chunks: the pool is gone ({type(ex).__name__})')
            self.ok = False
            return None

    def close(self):
        self.ok = False
        try:
            self.pool.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass


class Prebake:
    """One region's prebake, on its own thread; progress() -> (done, total, state: 0 running, 1 done, 2 stopped)."""

    def __init__(self, session, lat, lon, options, size_km, log, report, alive):
        self.s, self.lat, self.lon, self.options = session, lat, lon, dict(options or {})
        self.size_km, self.log, self.report, self.alive = size_km, log, report, alive
        self.done = self.total = 0
        self.state = 0
        g = session.grid
        half = size_km * 500.0 * g.upm
        sx, sy = session.spawn[0], session.spawn[1]
        c0 = g.chunk_of(sx - half, sy - half)
        c1 = g.chunk_of(sx + half, sy + half)
        self.chunks = [(cx, cy) for cy in range(c0[1], c1[1] + 1) for cx in range(c0[0], c1[0] + 1)]
        self.total = len(self.chunks)
        self.box = (sx - half, sy - half, sx + half, sy + half)
        sc = session.spawn_chunk
        blocks = {(cx - (cx - c0[0]) % BLOCK, cy - (cy - c0[1]) % BLOCK) for cx, cy in self.chunks}
        self.blocks = sorted(blocks, key=lambda b: (b[0] + BLOCK / 2 - sc[0]) ** 2 + (b[1] + BLOCK / 2 - sc[1]) ** 2)
        self.thread = threading.Thread(target=self._run, daemon=True, name='prebake')

    def start(self):
        self.thread.start()
        return self

    def _on_disk(self, cx, cy):
        return self.s.world.cache.exists(*self.s.cache_parts, f'{cx}_{cy}.gxc') or self.s.partial_on_disk((cx, cy))

    def _count(self):
        return sum(1 for c in self.chunks if self._on_disk(*c))

    def _ask_overpass(self):
        """This process asks Overpass for every vector tile of the box (queued, one at a time); the answers on disk."""
        data, ex, g = self.s.data, self.s.world.extras, self.s.grid
        # the blocks reach past the box (8 x 8 chunks each), and a chunk reads the tiles a little round it
        bx0 = min(b[0] for b in self.blocks) * g.chunk_units - 400.0
        by0 = min(b[1] for b in self.blocks) * g.chunk_units - 400.0
        bx1 = (max(b[0] for b in self.blocks) + BLOCK) * g.chunk_units + 400.0
        by1 = (max(b[1] for b in self.blocks) + BLOCK) * g.chunk_units + 400.0
        tiles = list(data._tile_range(bx0, by0, bx1, by1))
        # one request a kind for each 8 x 8 tiles (~13 km: a whole 25 km box in one would run past Overpass' limits)
        xs = sorted({t[0] for t in tiles})
        ys = sorted({t[1] for t in tiles})
        parts = [[t for t in tiles if t[0] in xs[i:i + 8] and t[1] in ys[j:j + 8]]
                 for i in range(0, len(xs), 8) for j in range(0, len(ys), 8)]
        home = list(data._tile_range(self.s.spawn[0], self.s.spawn[1], self.s.spawn[0], self.s.spawn[1]))[0]
        parts.sort(key=lambda p: min((t[0] - home[0]) ** 2 + (t[1] - home[1]) ** 2 for t in p) if p else 0)
        for part in parts:                                  # the part with the start first
            if not part or not self.alive():
                continue
            try:
                ex.bulk(data.z, part)
            except Exception as e:
                self.log(f'prebake: an Overpass box failed ({e})')
        for k in tiles:                                     # what the box left out: tile by tile, as always
            ex.pitches(data.z, *k)
            ex.squares(data.z, *k)
            ex.elements('power', data.z, *k)                # (17/12/2026) the power lines
            if data.aero_relevant(*k):                      # (05/12/2026) an airfield's tile (or next to one)
                ex.elements('aero', data.z, *k)

    def _run(self):
        t0 = time.perf_counter()
        try:
            self.done = self._count()
            self.report(self.done, self.total, 0)
            if self.done >= self.total:
                self.state = 1
                self.report(self.done, self.total, 1)
                self.log(f'prebake {self.size_km} km: all {self.total} chunks on disk already')
                return
            # Overpass on a thread of its own: it may take minutes; the workers start at once (a chunk whose answers are
            # not in yet waits for a later pass)
            asking = threading.Thread(target=self._ask_overpass, daemon=True, name='prebake-overpass')
            asking.start()
            # (the live pool has its share of the cores: live_workers)
            workers = max(1, min(4, (os.cpu_count() or 2) - 2 - live_workers()))
            self.log(f'prebake {self.size_km} km: {self.total} chunks, {self.done} on disk, {workers} workers')
            ctx = mp.get_context('spawn')                   # the same on every system (fork would copy the server)
            root = self.s.world.root
            ex = self.s.world.extras
            skipped = 0
            with cf.ProcessPoolExecutor(max_workers=workers, mp_context=ctx, initializer=_init,
                                        initargs=(root, self.lat, self.lon, self.options, os.getpid())) as pool:
                # a block goes to the workers once its Overpass tiles are on disk (made before, its chunks would come
                # out incomplete and be thrown away: the work for nothing, and the game's frames for nothing); the
                # nearest first, a few at a time so the nearest stay first as their answers come
                waiting = [b for b in self.blocks if any(not self._on_disk(b[0] + i, b[1] + j)
                                                         for j in range(BLOCK) for i in range(BLOCK)
                                                         if (b[0] + i, b[1] + j) in self._set())]
                inflight = {}
                last = 0.0
                while (waiting or inflight) and self.alive():
                    still = []
                    for b in waiting:
                        # 27/11/2026: a block goes at once - its chunks without Overpass' answers are kept as
                        # incomplete (on disk) and made again when visited after the answers came; it waited for
                        # Overpass before, and where Overpass never answered nothing was made ahead
                        if len(inflight) >= workers * 2:
                            still.append(b)
                        else:
                            inflight[pool.submit(_bake, b[0], b[1])] = b
                    waiting = still
                    if inflight:
                        finished, _ = cf.wait(list(inflight), timeout=2.0, return_when=cf.FIRST_COMPLETED)
                        for f in finished:
                            inflight.pop(f, None)
                            try:
                                f.result()
                            except Exception as e:
                                self.log(f'prebake: a block failed ({e})')
                    else:
                        time.sleep(2.0)
                    if time.perf_counter() - last > 3.0:
                        last = time.perf_counter()
                        self.done = self._count()
                        self.report(self.done, self.total, 0)
                if not self.alive():
                    for f in inflight:
                        f.cancel()
                    self.state = 2
                    self.report(self.done, self.total, 2)
                    self.log('prebake stopped: the place was closed')
                    return
            if skipped:
                self.log(f'prebake: {skipped} blocks left for later (Overpass did not answer for them)')
            self.done = self._count()
            self.state = 1
            self.report(self.done, self.total, 1)
            self.log(f'prebake {self.size_km} km done: {self.done} / {self.total} chunks in '
                     f'{time.perf_counter() - t0:.0f} s (Overpass still owes {self.s.world.extras.pending()} tiles)')
        except Exception as ex:
            self.state = 2
            self.report(self.done, self.total, 2)
            self.log(f'prebake failed: {ex}')

    def _block_ready(self, b):
        """Every Overpass tile the block's chunks read is on disk (remembered once seen)."""
        data, cache, cu = self.s.data, self.s.world.cache, self.s.grid.chunk_units
        ready = self.__dict__.setdefault('_ready_tiles', set())
        for k in data._tile_range(b[0] * cu - 400.0, b[1] * cu - 400.0, (b[0] + BLOCK) * cu + 400.0, (b[1] + BLOCK) * cu + 400.0):
            if k in ready:
                continue
            if all(cache.exists('osm', what, data.z, k[0], f'{k[1]}.json') for what in ('pitch', 'square', 'power')) and \
                    (not data.aero_relevant(*k) or cache.exists('osm', 'aero', data.z, k[0], f'{k[1]}.json')):
                ready.add(k)
            else:
                return False
        return True

    def _set(self):
        s = getattr(self, '_chunkset', None)
        if s is None:
            s = self._chunkset = set(self.chunks)
        return s
