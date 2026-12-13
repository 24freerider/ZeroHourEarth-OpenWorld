"""SATELLITE: the horizon's land seen from above - Sentinel-2 cloudless 2023 by EOX IT Services GmbH (contains modified
Copernicus Sentinel data 2023), https://s2maps.eu, licensed CC BY-NC-SA 4.0: NON-COMMERCIAL use only, shared under the
same licence, with this attribution (the owner chose this source on 27/11/2026, over the 2016 edition's CC BY 4.0).

Protocol 10: SATELLITE (server.py), one picture for one horizon grid (farterrain.py): the same ccx, ccy, step, n, and
its size in pixels. The picture covers exactly the grid's vertices - pixel (u, v) is world x = x0 + (u + 0.5) / size *
span (west to east), y likewise from the SOUTH (row 0 is the southern edge, as the grid's rows are) - so the game lays it
on the mesh with u = i / (n - 1), v = j / (n - 1), and no projection of its own.

The tiles (256 px JPEG, Web Mercator, EOX's WMTS) are fetched at the zoom whose pixel is about the picture's (z14 at
most: the data's own 10 m), kept on disk for good (cache/sat/<edition>/z/x/y.jpg); a finished picture too
(cache/sat/<grid>/...). A tile that does not come leaves its part grey and the picture incomplete: not kept, asked for
again by the game."""
import concurrent.futures as cf
import io
import math
import struct
import threading
import time
import zlib

import numpy as np

EDITION = '2023'
URL = 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-' + EDITION + '_3857/default/g/{z}/{y}/{x}.jpg'
ATTRIBUTION = 'Sentinel-2 cloudless 2023 by EOX (s2maps.eu), modified Copernicus Sentinel data, CC BY-NC-SA 4.0'
SAT_VERSION = 2                 # bump when a picture for the same request comes out different (2: kept as JPEG)
JPEG_QUALITY = 92               # a kept picture (7/12/2026: zlib took 5.5 MB a 2048 picture, JPEG ~1; the tiles are JPEG)
WATER_VERSION = 1               # the same for a picture's water (water)
WATER_FLAG = 0x8000             # protocol 18: in the size asked for - the water is wanted too
WATER_WAIT = 20.0               # s a request waits for land cover pieces still on their way
GLOBE_VERSION = 1               # the same for the whole Earth's picture (globe)
MAX_ZOOM = 14
MAX_SIZE = 2048
MAX_TILES = 400                 # a picture never asks for more (a wrong request must not fetch a country)
RETRY = 120.0                   # s before a tile that failed is asked for again


class Satellite:
    def __init__(self, session):
        self.s = session
        self.world = session.world
        self.log = session.log
        self.pool = cf.ThreadPoolExecutor(max_workers=8, thread_name_prefix='sat')
        self.failed = {}
        self.lock = threading.Lock()

    # ---- tiles
    def _tile(self, z, x, y):
        """The tile's JPEG bytes (disk, else EOX), or None."""
        parts = ('sat', EDITION, z, x, f'{y}.jpg')
        raw = self.world.cache.read(*parts)
        if raw is not None:
            return raw
        key = (z, x, y)
        with self.lock:
            t = self.failed.get(key)
            if t is not None and time.time() - t < RETRY:
                return None
        if self.world.net.offline:
            return None
        try:
            r = self.world.net._session().get(URL.format(z=z, x=x, y=y), timeout=30)
            if r.status_code == 200 and r.content[:2] == b'\xff\xd8':
                self.world.cache.write(r.content, *parts)
                return r.content
        except Exception:
            pass
        with self.lock:
            self.failed[key] = time.time()
        return None

    @staticmethod
    def _decode(raw):
        from PIL import Image
        try:
            return np.asarray(Image.open(io.BytesIO(raw)).convert('RGB'), np.uint8)
        except Exception:
            return None

    @staticmethod
    def _encode(data, size):
        """A picture kept on the disk: JPEG, colour not subsampled (4:4:4) - its rows as they are (south first)."""
        from PIL import Image
        buf = io.BytesIO()
        Image.fromarray(np.frombuffer(data, np.uint8).reshape(size, size, 3), 'RGB').save(
            buf, 'JPEG', quality=JPEG_QUALITY, subsampling=0, optimize=True)
        return buf.getvalue()

    # ---- a picture
    def _parts(self, ccx, ccy, step, n, size):
        return ('sat', self.s.grid.key, f'v{SAT_VERSION}_{EDITION}', f's{step}_n{n}_{ccx}_{ccy}_{size}.jpg')

    def build(self, ccx, ccy, step, n, size):
        """(rgb bytes size * size * 3, rows south to north; complete)."""
        size = max(64, min(MAX_SIZE, int(size)))
        parts = self._parts(ccx, ccy, step, n, size)
        raw = self.world.cache.read(*parts)
        if raw is not None:
            a = self._decode(raw)
            if a is not None and a.shape == (size, size, 3):
                return a.tobytes(), True
        t0 = time.perf_counter()
        g = self.s.grid
        h = (n - 1) // 2
        cell = g.chunk_units / g.n
        span = 2 * h * step * cell
        x0 = ccx * g.chunk_units - h * step * cell
        y0 = ccy * g.chunk_units - h * step * cell
        k = (np.arange(size) + 0.5) / size * span
        xs = (x0 + k)[None, :].repeat(size, 0)
        ys = (y0 + k)[:, None].repeat(size, 1)                  # row 0: the south
        lat, lon = g.from_units(xs.ravel(), ys.ravel())
        lat = np.clip(lat, -85.0, 85.0)
        # the zoom whose pixel is about the picture's (Web Mercator: 156543 m at z0 on the equator)
        px_m = span / size / g.upm
        z = int(round(math.log2(156543.034 * math.cos(math.radians(g.lat0)) / max(px_m, 1.0))))
        z = max(3, min(MAX_ZOOM, z))
        scale = 256.0 * (1 << z)
        mx = (lon + 180.0) / 360.0 * scale
        my = (1.0 - np.log(np.tan(np.radians(lat)) + 1.0 / np.cos(np.radians(lat))) / math.pi) / 2.0 * scale
        tx0, tx1 = int(mx.min() // 256), int(mx.max() // 256)
        ty0, ty1 = int(my.min() // 256), int(my.max() // 256)
        tiles = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
        if len(tiles) > MAX_TILES:
            raise ValueError(f'{len(tiles)} tiles for one picture (z{z})')
        mosaic = np.full(((ty1 - ty0 + 1) * 256, (tx1 - tx0 + 1) * 256, 3), 110, np.uint8)
        missing = 0
        for (x, y), raw_tile in zip(tiles, self.pool.map(lambda t: self._tile(z, t[0], t[1]), tiles)):
            a = self._decode(raw_tile) if raw_tile is not None else None
            if a is None or a.shape[0] != 256 or a.shape[1] != 256:
                missing += 1
                continue
            mosaic[(y - ty0) * 256:(y - ty0 + 1) * 256, (x - tx0) * 256:(x - tx0 + 1) * 256] = a
        # bilinear from the mosaic
        fx = mx - tx0 * 256 - 0.5
        fy = my - ty0 * 256 - 0.5
        H, W = mosaic.shape[0], mosaic.shape[1]
        ix = np.clip(np.floor(fx).astype(np.int64), 0, W - 2)
        iy = np.clip(np.floor(fy).astype(np.int64), 0, H - 2)
        wx = np.clip(fx - ix, 0.0, 1.0)[:, None]
        wy = np.clip(fy - iy, 0.0, 1.0)[:, None]
        m = mosaic.astype(np.float32)
        rgb = (m[iy, ix] * (1 - wx) * (1 - wy) + m[iy, ix + 1] * wx * (1 - wy) +
               m[iy + 1, ix] * (1 - wx) * wy + m[iy + 1, ix + 1] * wx * wy)
        data = np.clip(rgb + 0.5, 0, 255).astype(np.uint8).tobytes()
        complete = missing == 0
        if complete:
            self.world.cache.write(self._encode(data, size), *parts)
        self.log(f'satellite {size}x{size} for the horizon every {step} cell(s) round chunk {ccx},{ccy}: z{z}, '
                 f'{len(tiles)} tiles, {1000 * (time.perf_counter() - t0):.0f} ms'
                 + ('' if complete else f' ({missing} tile(s) missing: asked again later)'))
        return data, complete

    # ---- its water (protocol 18)
    def water(self, ccx, ccy, step, n, size):
        """(uint8 size * size, rows south to north: 255 = water, softened over a pixel or two; complete). What of the picture
        is water, for the game to lay its own water on (12/12/2026, the owner: "water made everywhere in the world"): ESA
        WorldCover's class 80, and no class at all (the open sea), from the overview whose pixel is about the picture's."""
        parts = ('sat', self.s.grid.key, f'w{WATER_VERSION}', f's{step}_n{n}_{ccx}_{ccy}_{size}.bin')
        raw = self.world.cache.read(*parts)
        if raw is not None:
            try:
                data = zlib.decompress(raw)
                if len(data) == size * size:
                    return data, True
            except zlib.error:
                pass
        t0 = time.perf_counter()
        g = self.s.grid
        h = (n - 1) // 2
        cell = g.chunk_units / g.n
        span = 2 * h * step * cell
        k = (np.arange(size) + 0.5) / size * span - h * step * cell
        px_m = span / size / g.upm
        level = int(max(0, min(6, round(math.log2(max(px_m, 9.26) / 9.26)))))
        lc = self.world.landcover
        out = np.zeros((size, size), np.uint8)
        waited, rows = time.perf_counter(), 256
        todo = list(range(0, size, rows))
        while todo:
            left = []
            for r0 in todo:                                     # a band at a time: the whole is 4 million places
                ys = ccy * g.chunk_units + k[r0:r0 + rows]
                xs = ccx * g.chunk_units + k
                lat, lon = g.from_units(np.tile(xs, len(ys)), np.repeat(ys, size))
                c, missing = lc.sample(lat, lon, level, unknown=lc.UNKNOWN)
                out[r0:r0 + rows] = (((c == 80) | (c == 0)) * 255).reshape(len(ys), size)
                if missing:
                    left.append(r0)
            todo = left
            if todo:
                if self.world.net.offline or time.perf_counter() - waited > WATER_WAIT:
                    break
                time.sleep(0.5)
        complete = not todo
        m = out.astype(np.uint16)                               # 1-2-1 both ways, twice: the classes' pixels are squares
        for _ in range(2):
            p = np.pad(m, 1, 'edge')
            p = p[:, :-2] + 2 * p[:, 1:-1] + p[:, 2:]
            m = (p[:-2] + 2 * p[1:-1] + p[2:] + 8) // 16
        data = np.minimum(m, 255).astype(np.uint8).tobytes()
        if complete:
            self.world.cache.write(zlib.compress(data, 6), *parts)
        self.log(f'water {size}x{size} for the horizon every {step} cell(s) round chunk {ccx},{ccy}: land cover level {level}, '
                 f'{100.0 * float(out.mean()) / 255.0:.0f} % water, {1000 * (time.perf_counter() - t0):.0f} ms'
                 + ('' if complete else ' (land cover incomplete: asked again later)'))
        return data, complete

    # ---- the whole Earth (protocol 11, GLOBE): the game's globe when the camera goes up to space
    def globe(self, width):
        """(rgb bytes width * width/2 * 3, rows NORTH to south, equirectangular: column 0 at 180 W; complete). From the
        Web Mercator tiles at the zoom whose width is about the picture's (z4: 256 tiles for 4096 px); past the tiles'
        85 degrees the last row goes on to the pole."""
        width = 4096 if int(width) >= 4096 else 2048 if int(width) >= 2048 else 1024
        height = width // 2
        parts = ('sat', EDITION, 'globe', f'v{GLOBE_VERSION}_{width}.bin')
        raw = self.world.cache.read(*parts)
        if raw is not None:
            try:
                data = zlib.decompress(raw)
                if len(data) == width * height * 3:
                    return data, True
            except zlib.error:
                pass
        t0 = time.perf_counter()
        z = max(2, min(6, int(round(math.log2(width / 256.0)))))
        nt = 1 << z
        tiles = [(x, y) for y in range(nt) for x in range(nt)]
        mosaic = np.full((nt * 256, nt * 256, 3), 40, np.uint8)
        missing = 0
        for (x, y), raw_tile in zip(tiles, self.pool.map(lambda t: self._tile(z, t[0], t[1]), tiles)):
            a = self._decode(raw_tile) if raw_tile is not None else None
            if a is None or a.shape[0] != 256 or a.shape[1] != 256:
                missing += 1
                continue
            mosaic[y * 256:(y + 1) * 256, x * 256:(x + 1) * 256] = a
        # each picture pixel's centre: its lon, lat -> the mosaic's pixel (bilinear)
        lon = (np.arange(width) + 0.5) / width * 360.0 - 180.0
        lat = 90.0 - (np.arange(height) + 0.5) / height * 180.0
        lat = np.clip(lat, -85.05, 85.05)
        scale = 256.0 * nt
        mx = (lon + 180.0) / 360.0 * scale - 0.5
        my = (1.0 - np.log(np.tan(np.radians(lat)) + 1.0 / np.cos(np.radians(lat))) / math.pi) / 2.0 * scale - 0.5
        W = mosaic.shape[1]
        ix = np.floor(mx).astype(np.int64)
        wx = (mx - ix)[None, :, None]
        ix0, ix1 = ix % W, (ix + 1) % W                     # round the date line
        iy = np.clip(np.floor(my).astype(np.int64), 0, mosaic.shape[0] - 2)
        wy = np.clip(my - iy, 0.0, 1.0)[:, None, None]
        out = np.empty((height, width, 3), np.uint8)
        for r0 in range(0, height, 128):                    # in bands: the whole in float32 would be ~400 MB at 4096
            r1 = min(height, r0 + 128)
            a, b = mosaic[iy[r0:r1]], mosaic[iy[r0:r1] + 1]
            top = a[:, ix0].astype(np.float32) * (1 - wx) + a[:, ix1].astype(np.float32) * wx
            bot = b[:, ix0].astype(np.float32) * (1 - wx) + b[:, ix1].astype(np.float32) * wx
            out[r0:r1] = np.clip(top * (1 - wy[r0:r1]) + bot * wy[r0:r1] + 0.5, 0, 255).astype(np.uint8)
        data = out.tobytes()
        complete = missing == 0
        if complete:
            self.world.cache.write(zlib.compress(data, 6), *parts)
        self.log(f'satellite globe {width}x{height}: z{z}, {len(tiles)} tiles, {1000 * (time.perf_counter() - t0):.0f} ms'
                 + ('' if complete else f' ({missing} tile(s) missing: asked again later)'))
        return data, complete

    def globe_payload(self, width):
        """R_GLOBE: u16 width, u16 height, u8 complete, u32 raw size, zlib(rgb[w*h*3], rows north to south)."""
        data, complete = self.globe(width)
        w = 4096 if int(width) >= 4096 else 2048 if int(width) >= 2048 else 1024
        return struct.pack('<HHBI', w, w // 2, 1 if complete else 0, len(data)) + zlib.compress(data, 1)

    def payload(self, ccx, ccy, step, n, size):
        """R_SATELLITE: i32 ccx, i32 ccy, u16 step, u16 n, u16 size, u8 complete, u32 raw size, zlib(rgb[size*size*3],
        rows south to north; with WATER_FLAG in the size asked for: then water[size*size])."""
        wanted = int(size) & WATER_FLAG
        size = max(64, min(MAX_SIZE, int(size) & ~WATER_FLAG))
        data, complete = self.build(ccx, ccy, step, n, size)
        if wanted:
            mask, whole = self.water(ccx, ccy, step, n, size)
            data, complete = data + mask, complete and whole
        return struct.pack('<iiHHHBI', ccx, ccy, step, n, size, 1 if complete else 0, len(data)) + zlib.compress(data, 1)


# --------------------------------------------------------------------------------------------- snow patches
SNOW_ZOOM = 14                  # the data's own ~10 m (6-7 m a pixel at the Alps' latitude)
SNOW_LUM = 175.0                # a snow pixel: bright,
SNOW_SPREAD = 40.0              # grey-white (max - min of r, g, b),
SNOW_BLUE = 4.0                 # and blue no less than red - 4 (sunlit limestone and granite are warmer)
# (12/12/2026, the owner: "the high hills are too rocky") how green the picture is: (2g - r - b) / (r + g + b). Measured on
# the tiles of the Tatras, the Low Tatras, the Dolomites and the Jungfrau against ESA WorldCover (medians): woods 0.39-0.45,
# grass 0.16-0.37, moss and lichen 0.07-0.11, bare ground 0.03-0.07, snow 0.00-0.03
GREEN_NONE, GREEN_FULL = 0.05, 0.17


class SnowTiles:
    """(11/12/2026, the owner: "snow where the satellite's texture is whiter") The snow patches the summer picture
    shows - a shaded cirque's snowfield, a glacier's tongue - that ESA WorldCover's year composite leaves out. The same
    EOX tiles as the horizon (cache/sat/<edition>/14/x/y.jpg, shared with it, ~9 KB each); chunkgen asks only for the
    cells high up on open ground (a whole Tatras ~400 tiles, ~4 MB). Like sources.WorldCover it never waits: a tile not
    on disk is fetched in the background and the chunk comes out incomplete (made again once it is in).
    A pixel is snow when bright, neutral and not warm (Tatras' granite and the Dolomites' limestone stay rock: tested
    11/12/2026 - Tatras 0.1 %, Sella 2.4 %, Jungfrau 35 % of the pixels); a lone pixel is not (3 x 3 majority)."""

    def __init__(self, cache, net, log=print):
        import sources
        self.cache, self.net, self.log = cache, net, log
        self.masks = sources.LRU(256)               # (x, y) -> uint8 2 x 256 x 256: 1 = snow; how green, 0..255 (128 KB)
        self.pictures = sources.LRU(48)             # (x, y) -> uint8 256 x 256 x 3 (196 KB): the roofs' colours
        self.cv = threading.Condition()
        self.queue, self.queued, self.failed = [], set(), {}
        self.threads = []
        self.fetched = self.errors = 0

    @staticmethod
    def classify(rgb):
        """uint8 (h, w) 1 = snow, from an RGB tile."""
        f = rgb.astype(np.float32)
        r, g, b = f[..., 0], f[..., 1], f[..., 2]
        lum = 0.299 * r + 0.587 * g + 0.114 * b
        m = ((lum > SNOW_LUM) & (f.max(-1) - f.min(-1) < SNOW_SPREAD) & (b >= r - SNOW_BLUE)).astype(np.float32)
        p = np.pad(m, 1, mode='edge')
        n = sum(p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1))
        return ((m > 0) & (n >= 3)).astype(np.uint8)

    @staticmethod
    def greenness(rgb):
        """uint8 (h, w): 0 no green at all (rock, snow) .. 255 a meadow (GREEN_NONE..GREEN_FULL), over 3 x 3 pixels."""
        f = rgb.astype(np.float32)
        p = np.pad(f, ((1, 1), (1, 1), (0, 0)), mode='edge')
        f = sum(p[1 + dy:p.shape[0] - 1 + dy, 1 + dx:p.shape[1] - 1 + dx] for dy in (-1, 0, 1) for dx in (-1, 0, 1)) / 9.0
        e = (2.0 * f[..., 1] - f[..., 0] - f[..., 2]) / (f.sum(-1) + 1.0)
        return (np.clip((e - GREEN_NONE) / (GREEN_FULL - GREEN_NONE), 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    def _mask(self, x, y):
        key = (x, y)
        m = self.masks.get(key)
        if m is not None:
            return m
        raw = self.cache.read('sat', EDITION, SNOW_ZOOM, x, f'{y}.jpg')
        if raw is None:
            self._ask(key)
            return None
        a = Satellite._decode(raw)
        if a is None or a.shape != (256, 256, 3):
            return None
        m = np.stack([self.classify(a), self.greenness(a)])
        self.masks.put(key, m)
        return m

    def colours(self, lat, lon, wait=4.0):
        """(12/12/2026, houses.py: the roofs) The picture's own colours at lat / lon, float32 (n, 3), bilinear; nan where its
        tile did not come within `wait` s (a chunk is not made again for a roof's colour)."""
        lat = np.clip(np.asarray(lat, float), -85.0, 85.0)
        lon = np.asarray(lon, float)
        scale = 256.0 * (1 << SNOW_ZOOM)
        mx = (lon + 180.0) / 360.0 * scale
        my = (1.0 - np.log(np.tan(np.radians(lat)) + 1.0 / np.cos(np.radians(lat))) / math.pi) / 2.0 * scale
        tx, ty = (mx // 256).astype(np.int64), (my // 256).astype(np.int64)
        out = np.full((len(lat), 3), np.nan, np.float32)
        until = time.time() + wait
        for key in sorted(set(zip(tx.tolist(), ty.tolist()))):
            a = self._picture(key)
            while a is None and time.time() < until and not self.net.offline:
                with self.cv:
                    t = self.failed.get(key)
                if t is not None and time.time() - t < RETRY:
                    break
                time.sleep(0.05)
                a = self._picture(key)
            if a is None:
                continue
            sel = (tx == key[0]) & (ty == key[1])
            fx, fy = np.clip(mx[sel] - key[0] * 256 - 0.5, 0.0, 254.999), np.clip(my[sel] - key[1] * 256 - 0.5, 0.0, 254.999)
            ix, iy = fx.astype(np.int64), fy.astype(np.int64)
            wx, wy = (fx - ix)[:, None], (fy - iy)[:, None]
            out[sel] = (a[iy, ix] * (1 - wx) * (1 - wy) + a[iy, ix + 1] * wx * (1 - wy) +
                        a[iy + 1, ix] * (1 - wx) * wy + a[iy + 1, ix + 1] * wx * wy)
        return out

    def _picture(self, key):
        a = self.pictures.get(key)
        if a is None:
            raw = self.cache.read('sat', EDITION, SNOW_ZOOM, key[0], f'{key[1]}.jpg')
            if raw is None:
                self._ask(key)
                return None
            a = Satellite._decode(raw)
            if a is None or a.shape != (256, 256, 3):
                return None
            self.pictures.put(key, a)
        return a

    def _ask(self, key):
        with self.cv:
            t = self.failed.get(key)
            if key in self.queued or (t is not None and time.time() - t < RETRY):
                return
            self.queued.add(key)
            self.queue.append(key)
            if len(self.threads) < 4 and len(self.queue) > len(self.threads) - 1:
                th = threading.Thread(target=self._run, name='satsnow', daemon=True)
                self.threads.append(th)
                th.start()
            self.cv.notify()

    def _run(self):
        while True:
            with self.cv:
                while not self.queue:
                    self.cv.wait()
                x, y = key = self.queue.pop(0)
            ok = False
            if not self.net.offline:
                try:
                    r = self.net._session().get(URL.format(z=SNOW_ZOOM, x=x, y=y), timeout=30)
                    if r.status_code == 200 and r.content[:2] == b'\xff\xd8':
                        self.cache.write(r.content, 'sat', EDITION, SNOW_ZOOM, x, f'{y}.jpg')
                        self.fetched += 1
                        ok = True
                except Exception:
                    pass
            with self.cv:
                self.queued.discard(key)
                if not ok:
                    self.failed[key] = time.time()
                    self.errors += 1

    def sample(self, lat, lon):
        """(bool snow, how green 0..1) at lat / lon (arrays of one shape; bilinear in the tile's masks, so their edges are
        not the pixels' steps), or None while a tile is still on its way (every missing one is asked for)."""
        lat = np.clip(np.asarray(lat, float), -85.0, 85.0)
        lon = np.asarray(lon, float)
        scale = 256.0 * (1 << SNOW_ZOOM)
        mx = (lon + 180.0) / 360.0 * scale
        my = (1.0 - np.log(np.tan(np.radians(lat)) + 1.0 / np.cos(np.radians(lat))) / math.pi) / 2.0 * scale
        tx = (mx // 256).astype(np.int64)
        ty = (my // 256).astype(np.int64)
        out = np.zeros(lat.shape, bool)
        green = np.zeros(lat.shape, np.float32)
        missing = False
        for x, y in set(zip(tx.ravel().tolist(), ty.ravel().tolist())):
            m = self._mask(x, y)
            if m is None:
                missing = True
                continue
            if missing:
                continue                                    # (still asks for the rest)
            sel = (tx == x) & (ty == y)
            fx = np.clip(mx[sel] - x * 256 - 0.5, 0.0, 255.0)
            fy = np.clip(my[sel] - y * 256 - 0.5, 0.0, 255.0)
            ix = np.minimum(fx.astype(np.int64), 254)
            iy = np.minimum(fy.astype(np.int64), 254)
            wx, wy = fx - ix, fy - iy
            v = [(a[iy, ix] * (1 - wx) * (1 - wy) + a[iy, ix + 1] * wx * (1 - wy) +
                  a[iy + 1, ix] * (1 - wx) * wy + a[iy + 1, ix + 1] * wx * wy) for a in m]
            out[sel] = v[0] >= 0.5
            green[sel] = v[1] / 255.0
        return None if missing else (out, green)
