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
        rows south to north)."""
        size = max(64, min(MAX_SIZE, int(size)))
        data, complete = self.build(ccx, ccy, step, n, size)
        return struct.pack('<iiHHHBI', ccx, ccy, step, n, size, 1 if complete else 0, len(data)) + zlib.compress(data, 1)
