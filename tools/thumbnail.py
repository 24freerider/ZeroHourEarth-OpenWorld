#!/usr/bin/env python3
"""YouTube thumbnail: ZERO:HOUR EARTH - ROADCRAFT (12/12/2026).

The owner's idea: the dozer, the Earth behind it, hills. Made from what is on this machine, nothing downloaded:
  - the dozer: the game's own portrait of it (SACDozer_L in Zero Hour's EnglishZH.big), as a unit card;
  - the hills: the High Tatras from the world server's elevation cache (Mapterhorn, zoom 9), seen from the Poprad
    basin at golden hour, a new road running across the fields towards them (asphalt, then gravel, then the bare bed);
  - the Earth: drawn here (rough coastlines, clouds, atmosphere, city lights on its night side).

Run (from the mod's folder):
  worldserver\\.venv\\Scripts\\python.exe tools\\thumbnail.py                  -> thumbnails\\roadcraft.jpg / .png
  ... tools\\thumbnail.py --title ROADWORKS --out thumbnails\\roadworks       (another title)
  ... tools\\thumbnail.py --preview                                         (half the resolution, quick)
The terrain needs Mapterhorn z9 tiles 283-284 / 175 in cache\\dem\\mapterhorn (there once the High Tatras were played).
Credits for the video's description: terrain Mapterhorn (Copernicus DEM GLO-30 and national LiDAR); the dozer's portrait
is EA's (Command & Conquer Generals Zero Hour).
"""
import argparse
import glob
import math
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W1, H1 = 1280, 720
ZH_DEFAULT = r'C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour'


# ------------------------------------------------------------------------------------------------ noise
def _hash(i, j, seed):
    n = (i * 374761393 + j * 668265263 + seed * 2246822519) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF).astype(np.float32) / 65535.0


def vnoise(x, y, seed):
    xf0 = np.floor(x)
    yf0 = np.floor(y)
    fx = (x - xf0).astype(np.float32)
    fy = (y - yf0).astype(np.float32)
    xi = xf0.astype(np.int64)
    yi = yf0.astype(np.int64)
    u = fx * fx * (3 - 2 * fx)
    v = fy * fy * (3 - 2 * fy)
    a = _hash(xi, yi, seed)
    b = _hash(xi + 1, yi, seed)
    c = _hash(xi, yi + 1, seed)
    d = _hash(xi + 1, yi + 1, seed)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def fbm(x, y, octaves, seed, lac=2.03, gain=0.5):
    s = 0.0
    amp = 0.5
    tot = 0.0
    for o in range(octaves):
        s = s + amp * vnoise(x, y, seed + 17 * o)
        tot += amp
        x = x * lac
        y = y * lac
        amp *= gain
    return s / tot


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def bump(x, a, b, w):
    return smoothstep(a - w, a + w, x) * (1.0 - smoothstep(b - w, b + w, x))


def mix(a, b, t):
    """a to b by t; a colour (..., 3) by a weight without the channel axis."""
    t = np.asarray(t, np.float32)
    rgb = (np.ndim(a) and np.shape(a)[-1] == 3) or (np.ndim(b) and np.shape(b)[-1] == 3)
    if rgb and t.ndim and t.shape[-1] != 3:
        t = t[..., None]
    return a + (b - a) * t


def C(*v):
    return np.array(v, np.float32)


def blurf(a, radius, scale=255.0):
    """A float image blurred (PIL's Gaussian blur, 8-bit inside: enough for glows)."""
    im = Image.fromarray(np.clip(a * scale + 0.5, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(im, np.float32) / scale


# ------------------------------------------------------------------------------------------------ the dozer's portrait
def big_entries(path):
    with open(path, 'rb') as f:
        head = f.read(16)
        if head[:4] not in (b'BIGF', b'BIG4'):
            return []
        n = struct.unpack('>I', head[8:12])[0]
        out = []
        for _ in range(n):
            off, size = struct.unpack('>II', f.read(8))
            name = bytearray()
            while True:
                c = f.read(1)
                if not c or c == b'\0':
                    break
                name += c
            out.append((name.decode('latin-1'), off, size))
        return out


def big_read(zh, name):
    for big in sorted(glob.glob(os.path.join(zh, '*.big'))):
        for n, off, size in big_entries(big):
            if n.lower() == name.lower():
                with open(big, 'rb') as f:
                    f.seek(off)
                    return f.read(size)
    return None


def dozer_portrait(zh):
    """SACDozer_L: the USA dozer's selection portrait (120 x 96), as Zero Hour's INI maps it."""
    import io
    import re
    ini = big_read(zh, r'Data\INI\MappedImages\TextureSize_512\SAUserInterface512.INI')
    tex, box = 'SAUserInterface512_001.tga', (123, 393, 243, 489)
    if ini:
        m = re.search(r'^MappedImage\s+SACDozer_L\s*\n(.*?)^End', ini.decode('latin-1').replace('\r', ''), re.S | re.M)
        if m:
            t = re.search(r'Texture\s*=\s*(\S+)', m.group(1))
            c = re.search(r'Left:(\d+)\s+Top:(\d+)\s+Right:(\d+)\s+Bottom:(\d+)', m.group(1))
            if t and c:
                tex, box = t.group(1), tuple(int(v) for v in c.groups())
    raw = big_read(zh, 'Data\\English\\Art\\Textures\\' + tex) or big_read(zh, 'Art\\Textures\\' + tex)
    if raw is None:
        sys.exit('the dozer\'s portrait (%s) is not in %s' % (tex, zh))
    return Image.open(io.BytesIO(raw)).convert('RGB').crop(box)


# ------------------------------------------------------------------------------------------------ the terrain
def load_dem(z=9, xs=(283, 284), ys=(175,)):
    for cache in (os.path.join(ROOT, 'cache', 'dem', 'mapterhorn'), os.path.join(ROOT, 'worldserver', 'cache', 'dem', 'mapterhorn')):
        if all(os.path.exists(os.path.join(cache, str(z), str(x), '%d.webp' % y)) for x in xs for y in ys):
            break
    else:
        sys.exit('the High Tatras\' elevation tiles (Mapterhorn z%d %s / %s) are not in the cache' % (z, xs, ys))
    rows = []
    for y in ys:
        row = []
        for x in xs:
            a = np.asarray(Image.open(os.path.join(cache, str(z), str(x), '%d.webp' % y)).convert('RGB'), np.float32)
            row.append(a[..., 0] * 256.0 + a[..., 1] + a[..., 2] / 256.0 - 32768.0)
        rows.append(np.hstack(row))
    return np.vstack(rows).astype(np.float32), xs[0] * 512, ys[0] * 512


def merc(lat, lon, z=9):
    n = 512 * 2 ** z
    return (lon + 180.0) / 360.0 * n, (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n


def bilinear(a, r, c):
    h, w = a.shape[:2]
    r = np.clip(r, 0, h - 1.001)
    c = np.clip(c, 0, w - 1.001)
    r0 = r.astype(np.int32)
    c0 = c.astype(np.int32)
    fr = (r - r0).astype(np.float32)
    fc = (c - c0).astype(np.float32)
    if a.ndim == 3:
        fr = fr[..., None]
        fc = fc[..., None]
    return (a[r0, c0] * (1 - fc) + a[r0, c0 + 1] * fc) * (1 - fr) + (a[r0 + 1, c0] * (1 - fc) + a[r0 + 1, c0 + 1] * fc) * fr


class Terrain:
    def __init__(self, cam_lat, cam_lon, cam_agl, yaw_deg, sun_az, sun_el):
        self.dem, self.X0, self.Y0 = load_dem()
        X, Y = merc(cam_lat, cam_lon)
        self.mpp = 2 * math.pi * 6378137.0 * math.cos(math.radians(cam_lat)) / (512 * 2 ** 9)
        self.cc = X - self.X0
        self.cr = Y - self.Y0
        self.cam_h = float(bilinear(self.dem, np.array([self.cr]), np.array([self.cc]))[0]) + cam_agl
        yaw = math.radians(yaw_deg)
        self.fwd = (math.sin(yaw), math.cos(yaw))			# (east, north)
        self.right = (math.cos(yaw), -math.sin(yaw))
        az, el = math.radians(sun_az), math.radians(sun_el)
        self.sun = C(math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el))
        self.sun_h = (math.sin(az), math.cos(az))
        gr, gc = np.gradient(self.dem)
        self.gx = (gc / self.mpp).astype(np.float32)		# dh / d east
        self.gy = (-gr / self.mpp).astype(np.float32)		# dh / d north
        self.shadow = self._shadow(az, el)

    def _shadow(self, az, el, steps=320):
        """1: in the sun, 0: in a mountain's shadow (marched towards the sun over the DEM, a soft edge)."""
        h, w = self.dem.shape
        rr, cc = np.mgrid[0:h, 0:w].astype(np.float32)
        de, dn = math.sin(az), math.cos(az)
        best = np.full(self.dem.shape, -1e9, np.float32)
        t = math.tan(el)
        for s in range(1, steps):
            hh = bilinear(self.dem, rr - dn * s, cc + de * s)
            np.maximum(best, hh - s * self.mpp * t, out=best)
        lit = np.clip(1.0 - (best - self.dem) / 60.0, 0.0, 1.0)
        img = Image.fromarray((lit * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))
        return np.asarray(img, np.float32) / 255.0

    def ground(self, east, north):
        """The ground's height at (east, north) metres from the camera, the Earth's curve taken off."""
        h = bilinear(self.dem, self.cr - north / self.mpp, self.cc + east / self.mpp)
        return h - (east * east + north * north) / (2 * 6371000.0) * 0.87

    def colour(self, east, north, h, dist):
        """The ground's colour lit (fields, woods, dwarf pine, meadows, rock, snow; the sun, its shadows; haze)."""
        r = self.cr - north / self.mpp
        c = self.cc + east / self.mpp
        gx = bilinear(self.gx, r, c)
        gy = bilinear(self.gy, r, c)
        sh = bilinear(self.shadow, r, c)
        slope = np.sqrt(gx * gx + gy * gy)
        nz = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
        lam = np.clip((-gx * self.sun[0] - gy * self.sun[1] + self.sun[2]) * nz, 0.0, 1.0)
        hn = h + (fbm(east / 900.0, north / 900.0, 3, 11) - 0.5) * 280.0
        n1 = fbm(east / 70.0, north / 70.0, 3, 21)
        near = 1.0 - smoothstep(1500.0, 5000.0, dist)
        # fields: long strips, each its own crop; hedges between them (near)
        a = 0.42
        fv = (-east * math.sin(a) + north * math.cos(a)) / 42.0
        row = np.floor(fv).astype(np.int64)
        fu = (east * math.cos(a) + north * math.sin(a)) / (180.0 + 160.0 * _hash(row, row, 9)) + _hash(row, row, 7) * 7.0
        pick = (_hash(np.floor(fu).astype(np.int64), row, 5) * 6).astype(np.int32)
        pal = np.array([[0.47, 0.55, 0.20], [0.62, 0.58, 0.26], [0.36, 0.48, 0.17], [0.70, 0.56, 0.30],
                        [0.52, 0.44, 0.24], [0.33, 0.42, 0.16]], np.float32)
        fields = mix(C(0.50, 0.50, 0.22), pal[np.clip(pick, 0, 5)], near)
        furrow = 1.0 - 0.10 * near * (0.5 + 0.5 * np.sin(fv * 42.0 / 1.6 * 2 * math.pi)) * (pick % 2 == 0)
        fields = fields * ((0.86 + 0.28 * n1) * furrow)[..., None]
        edge = np.minimum(np.minimum(fu % 1.0, 1.0 - fu % 1.0) * 230.0, np.minimum(fv % 1.0, 1.0 - fv % 1.0) * 42.0)
        fields = fields * (1.0 - 0.35 * (edge < 2.2) * near)[..., None]
        woods = np.maximum(smoothstep(0.60, 0.66, fbm(east / 1400.0, north / 1400.0, 4, 31)),
                           smoothstep(0.74, 0.78, fbm(east / 260.0, north / 260.0, 3, 33)))
        crowns = 0.75 + 0.5 * fbm(east / 9.0, north / 9.0, 2, 41) * near + 0.25 * (1 - near)
        forest = C(0.085, 0.165, 0.075) * crowns[..., None]
        col = fields
        col = mix(col, forest, np.maximum(woods, smoothstep(880, 980, hn)) * (1.0 - smoothstep(1480, 1580, hn)))
        col = mix(col, C(0.21, 0.26, 0.11) * (0.8 + 0.4 * n1)[..., None], smoothstep(1480, 1580, hn) * (1.0 - smoothstep(1780, 1880, hn)))
        col = mix(col, C(0.42, 0.40, 0.24) * (0.8 + 0.4 * n1)[..., None], smoothstep(1780, 1880, hn))
        rock = C(0.47, 0.45, 0.42) * (0.75 + 0.5 * fbm(east / 40.0, north / 40.0, 3, 51))[..., None]
        col = mix(col, rock, np.clip(smoothstep(0.55, 0.95, slope) * smoothstep(1200, 1600, hn) + smoothstep(2000, 2250, hn), 0, 1))
        snow = smoothstep(2120, 2260, hn + 260 * (fbm(east / 250.0, north / 250.0, 3, 61) - 0.5)) * (1.0 - smoothstep(1.05, 1.5, slope))
        col = mix(col, C(0.93, 0.94, 0.97), snow)
        # light: the low sun (gold) in and out of the mountains' shadows, the sky's (blue) everywhere
        lit = C(0.40, 0.45, 0.60) * (0.6 + 0.4 * nz)[..., None] + C(1.32, 1.04, 0.74) * (lam * sh)[..., None] * 1.25
        col = col * lit
        # haze: golden towards the sun, blue-violet away from it
        de = east / np.maximum(dist, 1.0)
        dn = north / np.maximum(dist, 1.0)
        sunward = np.clip(de * self.sun_h[0] + dn * self.sun_h[1], 0, 1) ** 2
        haze = mix(C(0.56, 0.57, 0.72), C(0.98, 0.76, 0.54), sunward)
        t = (1.0 - np.exp(-dist / 32000.0)) * 0.80
        return mix(col, haze, t)

    def render(self, W, H, f, h0, K, zmin=40.0, zmax=46000.0):
        """The terrain seen from the camera: RGB and coverage (heightfield columns, front to back)."""
        rgb = np.zeros((H, W, 3), np.float32)
        cover = np.zeros((H, W), bool)
        depth = np.full((H, W), np.inf, np.float32)
        zz = (zmin * (zmax / zmin) ** (np.arange(K, dtype=np.float64) / (K - 1)))[:, None].astype(np.float32)
        rows = np.arange(H, dtype=np.float32) + 0.5
        step = 256
        for c0 in range(0, W, step):
            c1 = min(W, c0 + step)
            u = ((np.arange(c0, c1, dtype=np.float32) + 0.5 - W / 2) / f)[None, :]
            east = zz * (self.fwd[0] + u * self.right[0])
            north = zz * (self.fwd[1] + u * self.right[1])
            h = self.ground(east, north)
            y = h0 - (h - self.cam_h) / zz * f
            m = np.minimum.accumulate(y, axis=0)
            prev = np.vstack([np.full((1, c1 - c0), np.inf, np.float32), m[:-1]])
            vis = y < prev
            comp = np.full(vis.shape, -1, np.int64)
            comp[vis] = np.arange(int(vis.sum()))
            ks, cs = np.nonzero(vis)
            de = east[ks, cs]
            dn = north[ks, cs]
            dist = np.sqrt(de * de + dn * dn)
            col = self.colour(de, dn, h[ks, cs] + 0.0, dist)
            for j in range(c1 - c0):
                k = np.searchsorted(-m[:, j], -rows, side='left')
                ok = k < K
                if not ok.any():
                    continue
                ci = comp[k[ok], j]
                rgb[ok, c0 + j] = col[ci]
                cover[ok, c0 + j] = True
                depth[ok, c0 + j] = zz[k[ok], 0]
        return rgb, cover, depth


# ------------------------------------------------------------------------------------------------ the Earth
AFRICA = [(-5.9, 35.8), (-6.8, 34.0), (-9.6, 30.4), (-11.5, 28.0), (-13.2, 27.6), (-14.5, 26.1), (-16.0, 23.7), (-17.1, 20.9),
          (-16.3, 19.0), (-16.5, 16.0), (-17.5, 14.7), (-16.7, 12.4), (-15.0, 10.9), (-13.3, 9.0), (-11.5, 6.9), (-7.5, 4.4),
          (-4.0, 5.2), (1.2, 6.1), (4.5, 6.3), (6.0, 4.3), (8.6, 4.6), (9.7, 3.0), (9.4, 0.5), (9.0, -1.0), (11.8, -4.8),
          (12.2, -6.0), (13.3, -8.8), (13.6, -12.4), (11.8, -17.2), (14.5, -22.9), (15.2, -26.6), (16.5, -28.6), (18.4, -33.9),
          (20.0, -34.8), (25.6, -34.0), (28.0, -32.7), (31.0, -29.9), (32.9, -26.0), (35.4, -23.9), (34.8, -19.8), (36.9, -17.8),
          (40.7, -14.5), (40.5, -10.5), (39.3, -6.8), (39.7, -4.0), (41.6, -1.7), (44.0, 1.5), (47.5, 4.9), (49.9, 8.5),
          (51.3, 11.8), (49.0, 11.3), (45.0, 10.5), (43.3, 11.6), (42.5, 13.5), (41.2, 14.6), (39.5, 15.6), (38.5, 18.0),
          (37.2, 19.6), (36.9, 22.0), (35.5, 23.9), (33.9, 27.2), (32.6, 29.9), (32.3, 31.3), (30.0, 31.4), (25.2, 31.6),
          (23.0, 32.6), (20.0, 32.1), (19.0, 30.3), (15.6, 31.6), (13.2, 32.9), (11.1, 33.3), (10.1, 34.3), (10.8, 35.7),
          (11.0, 37.0), (9.8, 37.3), (8.6, 36.9), (6.5, 37.1), (3.0, 36.8), (0.0, 35.9), (-2.2, 35.1), (-5.3, 35.9)]
EURASIA = [(-5.6, 36.0), (-6.3, 36.8), (-7.4, 37.2), (-8.9, 37.0), (-8.8, 38.5), (-9.5, 38.8), (-8.9, 40.5), (-8.7, 42.0),
           (-9.3, 43.0), (-8.0, 43.7), (-5.0, 43.5), (-1.8, 43.4), (-1.3, 44.5), (-1.2, 46.0), (-2.5, 47.3), (-4.7, 48.0),
           (-3.0, 48.8), (-1.6, 48.6), (-1.4, 49.7), (0.2, 49.5), (1.6, 50.4), (2.5, 51.1), (3.6, 51.4), (4.7, 52.9), (6.0, 53.5),
           (8.5, 53.6), (8.6, 55.0), (8.1, 56.6), (10.6, 57.7), (8.0, 58.0), (5.6, 58.9), (5.3, 60.4), (5.0, 62.0), (7.0, 62.7),
           (10.0, 64.0), (12.5, 66.0), (14.4, 67.3), (16.0, 68.5), (18.9, 69.6), (23.7, 70.7), (25.8, 71.1), (28.0, 71.0),
           (31.1, 70.4), (33.0, 69.4), (36.0, 69.1), (40.0, 67.8), (41.2, 66.8), (44.0, 68.4), (53.0, 68.4), (58.0, 68.9),
           (66.0, 69.5), (69.0, 72.9), (73.0, 72.5), (80.0, 73.5), (100.0, 77.0), (130.0, 72.0), (130.0, 40.0), (121.0, 31.0),
           (110.0, 21.0), (108.0, 15.0), (106.5, 10.5), (104.0, 10.5), (100.0, 13.5), (99.0, 10.0), (100.3, 6.5), (103.5, 1.3),
           (100.0, 3.5), (98.5, 8.0), (98.0, 16.0), (94.5, 18.0), (92.0, 21.0), (89.0, 21.8), (86.9, 20.8), (85.0, 19.3),
           (82.3, 16.6), (80.3, 15.5), (80.3, 13.0), (79.8, 10.3), (77.5, 8.1), (76.3, 9.8), (75.0, 12.8), (74.0, 15.4),
           (72.8, 19.0), (72.6, 21.2), (70.0, 22.4), (68.9, 22.9), (67.0, 24.8), (61.6, 25.2), (57.3, 25.8), (56.3, 26.3),
           (56.7, 24.4), (58.6, 23.6), (59.8, 22.4), (58.8, 20.5), (57.7, 19.0), (55.3, 17.3), (52.2, 15.6), (48.7, 14.0),
           (45.0, 12.8), (43.5, 12.7), (42.7, 15.0), (42.5, 16.8), (40.9, 19.5), (39.1, 21.5), (38.1, 24.1), (36.6, 25.9),
           (35.2, 28.0), (34.9, 29.5), (34.3, 27.7), (32.6, 29.9), (32.3, 31.3)]
LANDS = [
    AFRICA, EURASIA,
    [(-80.0, 10.0), (-75.0, 11.0), (-71.0, 12.5), (-62.0, 10.7), (-60.0, 8.5), (-55.0, 6.0), (-51.0, 4.0), (-50.0, 0.0),
     (-48.0, -1.0), (-44.0, -2.5), (-39.0, -3.5), (-35.2, -5.5), (-34.8, -8.0), (-37.0, -11.0), (-39.0, -15.0), (-39.7, -19.0),
     (-41.0, -22.0), (-44.0, -23.0), (-48.5, -26.0), (-48.7, -28.5), (-51.0, -31.0), (-53.0, -34.0), (-56.5, -36.0),
     (-57.5, -38.5), (-62.0, -39.0), (-65.0, -42.0), (-67.0, -46.0), (-69.0, -51.0), (-68.5, -54.0), (-72.0, -53.0),
     (-75.0, -47.0), (-73.5, -42.0), (-73.0, -37.0), (-71.5, -30.0), (-70.3, -18.0), (-76.0, -14.0), (-81.0, -5.0),
     (-80.0, 0.0), (-78.0, 2.0), (-77.5, 7.0)],
    [(-52.6, 47.5), (-55.5, 51.5), (-61.5, 56.5), (-64.5, 60.3), (-78.0, 62.5), (-80.0, 73.0), (-130.0, 73.0), (-130.0, 25.0),
     (-97.0, 25.5), (-90.0, 29.5), (-84.0, 30.0), (-82.5, 27.0), (-80.2, 25.5), (-80.1, 27.0), (-81.3, 30.5), (-79.0, 33.0),
     (-76.0, 35.0), (-76.0, 37.0), (-74.0, 39.5), (-70.0, 41.5), (-70.0, 43.5), (-66.0, 44.5), (-64.0, 45.5), (-61.0, 45.5),
     (-60.0, 46.5), (-64.5, 48.5), (-66.0, 50.0), (-60.0, 50.2), (-57.0, 51.5)],
    [(-43.5, 60.0), (-48.0, 61.0), (-51.7, 64.2), (-53.5, 66.9), (-54.0, 69.0), (-56.0, 72.5), (-60.0, 76.0), (-70.0, 77.5),
     (-60.0, 82.0), (-30.0, 83.5), (-20.0, 81.0), (-18.5, 77.0), (-21.5, 72.5), (-22.0, 70.5), (-25.0, 68.5), (-32.0, 68.0),
     (-37.6, 65.6), (-40.0, 64.0), (-42.0, 61.5)],
    [(-22.0, 64.0), (-24.0, 65.5), (-22.0, 66.4), (-18.0, 66.2), (-14.5, 66.4), (-13.5, 65.3), (-15.0, 64.3), (-18.0, 63.4),
     (-21.0, 63.8)],
    [(-5.7, 50.1), (-3.5, 50.3), (-1.0, 50.8), (1.4, 51.2), (1.6, 52.7), (0.3, 53.4), (-0.1, 54.1), (-1.2, 54.6), (-1.6, 55.6),
     (-2.1, 57.1), (-1.8, 57.6), (-3.0, 58.6), (-5.0, 58.6), (-6.2, 57.5), (-5.6, 56.4), (-5.1, 55.0), (-4.9, 54.6),
     (-3.4, 54.9), (-3.0, 54.0), (-3.0, 53.4), (-4.6, 53.3), (-4.2, 52.4), (-5.1, 51.7), (-3.0, 51.5), (-4.2, 51.2), (-5.0, 50.6)],
    [(-6.4, 52.2), (-6.2, 53.3), (-5.5, 54.5), (-6.2, 55.2), (-7.3, 55.3), (-8.5, 54.9), (-8.6, 54.3), (-10.0, 54.2), (-9.9, 53.4),
     (-9.0, 53.2), (-9.9, 52.2), (-10.4, 51.9), (-9.5, 51.6), (-8.2, 51.8), (-7.0, 52.1)],
    [(49.3, -12.0), (50.5, -15.5), (49.8, -17.0), (48.0, -22.0), (47.1, -24.9), (45.2, -25.6), (43.6, -23.4), (44.0, -20.0),
     (44.4, -16.2), (46.3, -15.7), (47.9, -13.5)],
    [(52.0, 71.0), (55.0, 70.5), (60.0, 72.0), (69.0, 76.5), (63.0, 76.5), (55.0, 74.0)],
    [(11.0, 78.5), (17.0, 80.0), (27.0, 80.0), (25.0, 77.0), (16.0, 76.5)],
    [(79.9, 6.0), (80.1, 9.8), (81.9, 7.5), (81.5, 6.2), (80.6, 5.9)],
]
SEAS = [
    # the Mediterranean (and the Adriatic, the Aegean)
    [(-5.6, 36.0), (-4.4, 36.7), (-2.0, 36.8), (-0.5, 38.3), (-0.3, 39.5), (0.9, 40.8), (2.2, 41.4), (3.2, 42.1), (3.0, 43.2),
     (4.8, 43.4), (5.4, 43.3), (7.3, 43.7), (8.9, 44.4), (10.3, 43.6), (11.0, 42.4), (12.3, 41.7), (14.2, 40.8), (15.6, 40.1),
     (15.6, 38.2), (16.6, 38.4), (17.1, 39.0), (16.6, 39.7), (17.2, 40.4), (18.5, 39.8), (18.5, 40.2), (17.9, 40.6), (16.9, 41.1),
     (16.2, 41.9), (14.2, 42.5), (13.5, 43.6), (12.3, 44.4), (12.3, 45.4), (13.8, 45.6), (14.4, 45.3), (15.9, 43.5), (18.1, 42.6),
     (19.4, 41.8), (19.4, 40.4), (20.0, 39.6), (20.7, 38.8), (21.3, 37.9), (21.7, 36.8), (22.5, 36.4), (23.0, 36.6), (23.2, 37.4),
     (23.7, 37.9), (24.0, 38.2), (22.9, 39.4), (23.0, 40.4), (24.4, 40.9), (26.0, 40.8), (26.4, 40.2), (26.2, 39.4), (26.9, 38.4),
     (27.2, 37.0), (28.3, 36.7), (29.6, 36.2), (30.6, 36.8), (32.0, 36.5), (34.0, 36.3), (34.6, 36.8), (36.2, 36.6), (35.8, 35.4),
     (35.8, 34.4), (35.5, 33.9), (35.0, 32.8), (34.6, 31.8), (34.2, 31.3), (32.3, 31.3), (30.0, 31.5), (29.9, 31.2), (25.2, 31.6),
     (23.0, 32.6), (20.0, 32.1), (19.0, 30.3), (15.6, 31.6), (13.2, 32.9), (11.1, 33.3), (10.4, 33.7), (10.1, 34.3), (10.8, 35.7),
     (11.0, 37.0), (9.8, 37.3), (6.5, 37.1), (3.0, 36.8), (0.0, 35.9), (-2.2, 35.1), (-5.3, 35.9)],
    # the Sea of Marmara's way: the Black Sea
    [(28.0, 41.6), (29.0, 41.2), (31.0, 41.1), (33.0, 41.9), (35.0, 42.0), (36.3, 41.3), (38.0, 40.9), (39.7, 41.0), (41.6, 41.6),
     (41.5, 42.6), (40.0, 43.4), (38.0, 44.4), (37.8, 44.7), (36.6, 45.3), (35.4, 45.0), (34.4, 44.5), (33.5, 44.5), (32.5, 45.4),
     (33.6, 45.9), (32.0, 46.5), (30.7, 46.5), (30.0, 45.8), (29.7, 45.2), (28.7, 44.2), (27.9, 43.2), (28.0, 42.0)],
    [(35.5, 45.4), (36.6, 45.4), (38.0, 46.5), (39.2, 47.2), (37.0, 47.0), (35.3, 46.4)],
    # the Caspian
    [(47.5, 45.5), (49.0, 46.5), (51.9, 47.1), (53.0, 46.8), (53.2, 45.3), (51.3, 44.5), (51.2, 43.6), (52.7, 42.0), (52.9, 41.0),
     (52.9, 40.0), (53.9, 38.0), (54.0, 37.4), (53.9, 36.9), (51.5, 36.8), (50.0, 37.4), (49.0, 38.4), (48.9, 38.8), (49.6, 40.4),
     (49.0, 41.6), (47.8, 42.9), (47.5, 43.0), (47.3, 44.0), (47.0, 44.8)],
    # the Persian Gulf
    [(56.4, 27.1), (54.0, 26.6), (51.4, 27.9), (50.8, 28.9), (50.3, 30.1), (48.5, 30.0), (47.9, 29.4), (48.6, 28.4), (49.6, 27.1),
     (50.1, 26.4), (50.8, 25.5), (51.6, 25.9), (51.6, 24.6), (52.6, 24.2), (54.6, 24.4), (55.3, 25.3), (56.2, 26.0), (56.4, 26.6)],
    # the Skagerrak, the Kattegat, the Baltic, the Gulfs of Bothnia and Finland
    [(8.0, 58.0), (10.5, 59.0), (11.2, 59.0), (11.9, 57.7), (12.6, 56.0), (13.0, 55.4), (14.2, 55.4), (16.3, 56.6), (16.5, 58.3),
     (18.1, 59.3), (18.9, 60.0), (17.2, 61.0), (17.4, 62.4), (19.0, 63.5), (21.0, 64.3), (22.1, 65.6), (24.1, 65.8), (25.5, 65.0),
     (21.6, 63.1), (21.5, 61.5), (21.4, 60.6), (22.9, 59.8), (25.0, 60.2), (28.0, 60.5), (30.2, 59.9), (28.0, 59.5), (24.8, 59.4),
     (23.4, 59.0), (23.5, 58.4), (24.1, 57.0), (21.0, 57.0), (21.1, 55.7), (20.0, 54.9), (18.7, 54.4), (16.0, 54.3), (14.3, 53.9),
     (13.0, 54.5), (11.0, 54.0), (10.0, 54.6), (10.9, 55.5), (10.5, 56.2), (10.6, 57.7), (9.0, 57.9)],
    # the White Sea
    [(34.8, 66.0), (32.5, 64.5), (36.0, 64.5), (40.5, 64.5), (44.0, 66.3), (41.2, 66.8), (38.0, 66.0)],
]
ISLANDS = [
    [(12.4, 37.8), (13.4, 38.2), (15.6, 38.3), (15.1, 37.4), (15.1, 36.7), (14.4, 36.8), (12.5, 37.6)],
    [(8.4, 39.0), (8.2, 40.9), (9.2, 41.3), (9.8, 40.5), (9.6, 39.2), (8.9, 38.9)],
    [(8.6, 41.4), (8.6, 42.6), (9.4, 43.0), (9.5, 42.0), (9.2, 41.4)],
    [(23.5, 35.3), (24.5, 35.6), (26.3, 35.3), (25.0, 34.9), (23.6, 35.2)],
    [(32.3, 34.8), (32.9, 35.4), (34.6, 35.7), (34.0, 35.0), (33.0, 34.6)],
    [(2.4, 39.6), (3.5, 39.9), (3.2, 39.3)],
    [(10.9, 55.5), (12.6, 56.0), (12.4, 55.0), (11.2, 55.2)],
]
CITIES = [(37.6, 55.8, 1.0), (30.3, 59.9, 0.7), (29.0, 41.0, 0.9), (32.9, 39.9, 0.6), (51.4, 35.7, 0.9), (44.4, 33.3, 0.7),
          (46.7, 24.7, 0.7), (55.3, 25.2, 0.8), (51.5, 25.3, 0.5), (48.0, 29.4, 0.5), (67.0, 24.9, 0.9), (74.3, 31.5, 0.8),
          (77.2, 28.6, 1.0), (72.9, 19.1, 1.0), (77.6, 13.0, 0.8), (80.3, 13.1, 0.7), (88.4, 22.6, 0.9), (90.4, 23.8, 0.9),
          (69.2, 41.3, 0.6), (76.9, 43.2, 0.5), (69.2, 34.5, 0.5), (31.2, 30.0, 1.0), (39.2, 21.5, 0.6), (30.5, 50.5, 0.7),
          (49.9, 40.4, 0.5), (44.5, 48.7, 0.5), (49.1, 55.8, 0.5), (60.6, 56.8, 0.5), (82.9, 55.0, 0.5), (73.4, 55.0, 0.4),
          (36.8, -1.3, 0.5), (38.7, 9.0, 0.5), (32.5, 15.6, 0.5), (28.0, -26.2, 0.7), (2.35, 48.85, 1.0), (-0.1, 51.5, 1.0),
          (13.4, 52.5, 0.8), (-3.7, 40.4, 0.8), (12.5, 41.9, 0.7), (17.1, 48.15, 0.4), (16.4, 48.2, 0.6), (21.0, 52.2, 0.6),
          (19.0, 47.5, 0.6), (9.2, 45.5, 0.7), (4.9, 52.4, 0.6), (3.4, 6.5, 0.8), (-17.4, 14.7, 0.4), (85.3, 27.7, 0.4),
          (84.0, 25.6, 0.4), (83.0, 17.7, 0.4), (78.5, 17.4, 0.7), (75.8, 26.9, 0.5), (80.9, 26.8, 0.6), (73.0, 33.7, 0.5)]


def earth_texture(w=2048, h=1024):
    """An equirectangular Earth: land and sea, its kinds of land (forest, steppe, desert, tundra, ice), clouds."""
    def px(poly):
        return [((lon + 180.0) / 360.0 * w, (90.0 - lat) / 180.0 * h) for lon, lat in poly]
    mask = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(mask)
    for p in LANDS:
        d.polygon(px(p), fill=255)
    for p in SEAS:
        d.polygon(px(p), fill=0)
    for p in ISLANDS:
        d.polygon(px(p), fill=255)
    lon = (np.arange(w, dtype=np.float32) + 0.5) / w * 360.0 - 180.0
    lat = 90.0 - (np.arange(h, dtype=np.float32) + 0.5) / h * 180.0
    LON, LAT = np.meshgrid(lon, lat)
    soft = np.asarray(mask.filter(ImageFilter.GaussianBlur(2.2)), np.float32) / 255.0
    land = smoothstep(0.42, 0.58, soft + (fbm(LON / 2.2, LAT / 2.2, 4, 3) - 0.5) * 0.55)
    coast = np.asarray(mask.filter(ImageFilter.GaussianBlur(9)), np.float32) / 255.0
    n = fbm(LON / 6.0, LAT / 6.0, 5, 7)
    n2 = fbm(LON / 1.5, LAT / 1.5, 3, 8)
    dry = np.maximum.reduce([
        bump(LAT, 15, 31, 3) * bump(LON, -17, 35, 4), bump(LAT, 13, 31, 3) * bump(LON, 35, 60, 3),
        bump(LAT, 25, 40, 4) * bump(LON, 50, 68, 5) * 0.75, bump(LAT, 38, 49, 4) * bump(LON, 50, 82, 6) * 0.6,
        bump(LAT, -30, -17, 3) * bump(LON, 12, 26, 3) * 0.8, bump(LAT, 0, 12, 3) * bump(LON, 40, 52, 3) * 0.6,
        bump(LAT, 36, 41, 2) * bump(LON, -6, 0, 2) * 0.4])
    dry = np.clip(dry + (n - 0.5) * 0.5, 0, 1)
    savanna = bump(np.abs(LAT), 6, 17, 3) * bump(LON, -20, 50, 4)
    veg = mix(C(0.17, 0.30, 0.10), C(0.07, 0.22, 0.06), np.exp(-(LAT / 8.0) ** 2))
    veg = mix(veg, C(0.11, 0.20, 0.10), smoothstep(55, 62, LAT))
    veg = mix(veg, C(0.36, 0.34, 0.27), smoothstep(66, 71, LAT))
    veg = mix(veg, C(0.44, 0.40, 0.20), savanna)
    desert = mix(C(0.83, 0.67, 0.45), C(0.70, 0.48, 0.30), n2)
    landc = mix(veg, desert, dry) * (0.85 + 0.3 * n2)[..., None]
    ice = np.maximum(bump(LON, -75, -16, 2) * smoothstep(59.5, 62, LAT) * (soft > 0.65), smoothstep(76, 79, LAT))
    landc = mix(landc, C(0.92, 0.94, 0.97), np.clip(ice, 0, 1))
    sea = mix(C(0.012, 0.050, 0.150), C(0.035, 0.17, 0.30), smoothstep(0.02, 0.5, coast))
    col = mix(sea, landc, land)
    # clouds: a warped fBm, more of them in the storm belts and the doldrums, few over the deserts
    la, lo = np.radians(LAT), np.radians(LON)
    px_, py_, pz_ = np.cos(la) * np.cos(lo) * 7.0, np.cos(la) * np.sin(lo) * 7.0, np.sin(la) * 7.0
    warp = (fbm(px_ * 0.6 + 3.1, pz_ * 0.6, 3, 91) - 0.5) * 2.2

    def sph(octaves, seed):
        return (fbm(px_ + warp, py_, octaves, seed) + fbm(py_ + 11.3, pz_ + warp, octaves, seed + 1) +
                fbm(pz_ + 5.7, px_ - warp, octaves, seed + 2)) / 3.0
    cl = sph(6, 95)
    cl = (cl - 0.5) * 1.9 + 0.5
    belt = 0.50 + 0.30 * np.exp(-((np.abs(LAT) - 55.0) / 12.0) ** 2) + 0.22 * np.exp(-((LAT - 5.0) / 6.0) ** 2) - 0.30 * dry
    cloud = smoothstep(0.58 - 0.24 * belt, 0.86 - 0.24 * belt, cl) * 0.85
    return col.astype(np.float32), cloud.astype(np.float32)


def draw_globe(img, cx, cy, R, lat0, lon0, sunv):
    """The Earth (orthographic, centred on lat0 / lon0) and its atmosphere, drawn over img (H x W x 3, linear-ish)."""
    H, W = img.shape[:2]
    tex, cloud = earth_texture()
    th, tw = cloud.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x = (xx + 0.5 - cx) / R
    y = -(yy + 0.5 - cy) / R
    rho = np.sqrt(x * x + y * y)
    L = sunv / np.linalg.norm(sunv)
    # the halo round it (sky only: the terrain covers it later)
    side = np.clip(0.25 + 0.75 * (-(x * L[0] + y * L[1]) / np.maximum(rho, 1e-3) * 0.5 + 0.5), 0.1, 1.0)
    halo = np.exp(-np.maximum(rho - 1.0, 0.0) / 0.045) * (rho > 0.995) * side
    halo2 = np.exp(-np.maximum(rho - 1.0, 0.0) / 0.25) * (rho > 0.995) * side * 0.35
    img += (halo[..., None] * C(0.35, 0.62, 1.10) + halo2[..., None] * C(0.20, 0.35, 0.80))
    inside = rho < 1.0
    xi, yi = x[inside], y[inside]
    zi = np.sqrt(np.maximum(1.0 - xi * xi - yi * yi, 0.0))
    # view space -> the globe's (lat0 tilted towards the viewer, lon0 at the centre)
    p0 = math.radians(lat0)
    ny = yi * math.cos(p0) + zi * math.sin(p0)
    nz = -yi * math.sin(p0) + zi * math.cos(p0)
    lat = np.degrees(np.arcsin(np.clip(ny, -1, 1)))
    lon = np.degrees(np.arctan2(xi, nz)) + lon0
    tr = (90.0 - lat) / 180.0 * th - 0.5
    tc = ((lon + 180.0) % 360.0) / 360.0 * tw - 0.5
    base = bilinear(tex, tr, tc)
    cl = bilinear(cloud, tr, tc)
    ndl = xi * L[0] + yi * L[1] + zi * L[2]
    day = smoothstep(-0.10, 0.25, ndl)
    lam = np.clip(ndl, 0, 1) * 0.85 + 0.15 * day
    # the sea's glint
    hv = L + C(0, 0, 1)
    hv = hv / np.linalg.norm(hv)
    spec = np.clip(xi * hv[0] + yi * hv[1] + zi * hv[2], 0, 1) ** 70 * 1.4
    seaness = np.clip(1.0 - (base[:, 1] - 0.06) * 6.0, 0, 1) * (base[:, 2] > base[:, 0])
    col = base * (lam * 1.25 + 0.02)[:, None] + (spec * seaness * (1 - cl))[:, None] * C(1.0, 0.85, 0.65)
    # city lights on the night side
    night = 1.0 - smoothstep(-0.18, 0.05, ndl)
    if night.any():
        glow = np.zeros_like(ndl)
        la, lo = np.radians(lat), np.radians(lon)
        for clon, clat, wgt in CITIES:
            a, b = math.radians(clat), math.radians(clon)
            cosd = np.sin(la) * math.sin(a) + np.cos(la) * math.cos(a) * np.cos(lo - b)
            ang = np.arccos(np.clip(cosd, -1, 1))
            glow += wgt * (np.exp(-(ang / 0.010) ** 2) + 0.35 * np.exp(-(ang / 0.035) ** 2))
        col += (np.clip(glow, 0, 1.6) * night * (1 - 0.7 * cl))[:, None] * C(1.0, 0.62, 0.25)
    clc = C(0.97, 0.97, 1.0) * (lam * 1.2 + 0.03)[:, None]
    col = mix(col, clc, cl * 0.92)
    # the atmosphere: bluer and brighter towards the rim, on the day side
    rim = (1.0 - zi) ** 2.2
    col = col * (1 - 0.45 * rim)[:, None] + (rim * (0.25 + 0.9 * day))[:, None] * C(0.30, 0.55, 1.05) * 0.8
    edge = np.clip((1.0 - rho[inside]) * R / 1.5, 0, 1)[:, None]
    img[inside] = img[inside] * (1 - edge) + col * edge
    return img


# ------------------------------------------------------------------------------------------------ the sky
def sky(W, H, h0, seed=3):
    y = (np.arange(H, dtype=np.float32) + 0.5)[:, None]
    x = (np.arange(W, dtype=np.float32) + 0.5)[None, :]
    t = np.clip(y / h0, 0, 1.2)
    warm = np.clip(1.0 - x / W * 0.95, 0, 1) ** 1.4
    top = C(0.006, 0.010, 0.032)
    mid = C(0.045, 0.070, 0.190)
    hor = mix(C(0.52, 0.42, 0.62), C(1.00, 0.62, 0.36), warm)
    c = mix(top, mid, smoothstep(0.0, 0.55, t))
    c = mix(c, hor, smoothstep(0.45, 1.0, t) ** 1.3)
    img = np.broadcast_to(c, (H, W, 3)).copy()
    # stars, fainter towards the horizon
    rng = np.random.default_rng(seed)
    n = int(W * H / 2600)
    sx = rng.integers(0, W, n)
    sy = rng.integers(0, int(h0 * 0.85), n)
    b = rng.pareto(2.2, n) * 0.25 + 0.12
    stars = np.zeros((H, W), np.float32)
    np.add.at(stars, (sy, sx), np.clip(b, 0, 2.5))
    stars = blurf(stars, 0.6 * W / W1, 100.0) * (W / W1) ** 2 * 2.2
    fade = (1.0 - smoothstep(0.25, 0.85, t))
    img += (stars * fade)[..., None] * C(0.9, 0.95, 1.0)
    return img


# ------------------------------------------------------------------------------------------------ the road
def road_line():
    """The road's centre line: (forward, right) metres from the camera, a few bends; dense (Catmull-Rom)."""
    pts = np.array([(-20, 12), (90, 16), (220, 22), (420, 4), (700, -30), (1100, -52), (1600, -22), (2300, 40),
                     (3200, 72), (4200, 30), (5200, -30), (6100, -48)], np.float64)
    out = []
    for i in range(len(pts) - 1):
        p0 = pts[max(i - 1, 0)]
        p1, p2 = pts[i], pts[i + 1]
        p3 = pts[min(i + 2, len(pts) - 1)]
        n = max(8, int(np.hypot(*(p2 - p1)) / 6.0))
        for t in np.linspace(0, 1, n, endpoint=False):
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(pts[-1])
    return np.array(out)


def draw_road(rgb, cover, depth, terr, W, H, f, h0, S):
    """The new road on the ground: asphalt near, gravel on, its bare bed last (where the dozer is at work)."""
    line = road_line()
    fwd, right = np.array(terr.fwd), np.array(terr.right)
    tang = np.gradient(line, axis=0)
    tang /= np.linalg.norm(tang, axis=1, keepdims=True)
    side = np.stack([tang[:, 1], -tang[:, 0]], 1)		# (in the (forward, right) plane: to the right)
    s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(line, axis=0).T))])

    def project(pts, lift):
        east = pts[:, 0] * fwd[0] + pts[:, 1] * right[0]
        north = pts[:, 0] * fwd[1] + pts[:, 1] * right[1]
        h = terr.ground(east, north) + lift
        fz = np.maximum(pts[:, 0], 1.0)
        return np.stack([W / 2 + pts[:, 1] / fz * f, h0 - (h - terr.cam_h) / fz * f], 1), east, north

    layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    centre, east, north = project(line, 0.0)
    dist = np.hypot(east, north)
    # the light and the haze where it runs (flat ground)
    r = terr.cr - north / terr.mpp
    c = terr.cc + east / terr.mpp
    sh = bilinear(terr.shadow, r, c)
    lit = C(0.40, 0.45, 0.60) + C(1.32, 1.04, 0.74) * (sh * terr.sun[2] * 1.25)[:, None]
    de, dn = east / np.maximum(dist, 1), north / np.maximum(dist, 1)
    sunward = np.clip(de * terr.sun_h[0] + dn * terr.sun_h[1], 0, 1) ** 2
    haze = mix(C(0.56, 0.57, 0.72), C(0.98, 0.76, 0.54), sunward)
    tz = ((1.0 - np.exp(-dist / 32000.0)) * 0.80)[:, None]

    def shade(base, i):
        v = base * lit[i] * (1 - tz[i]) + haze[i] * tz[i]
        return tuple(int(255 * min(1.0, max(0.0, q)) ** (1 / 1.0)) for q in v) + (255,)

    bed_from, gravel_from = 4500.0, 2100.0
    for width, kind in ((9.5, 'shoulder'), (6.2, 'surface')):
        L, _, _ = project(line + side * width, 0.15)
        Rr, _, _ = project(line - side * width, 0.15)
        for i in range(len(line) - 2, -1, -1):
            if line[i, 0] < 20.0:
                continue
            if kind == 'shoulder':
                base = C(0.38, 0.33, 0.25) if s[i] < bed_from else C(0.40, 0.29, 0.19)
            elif s[i] < gravel_from:
                base = C(0.15, 0.15, 0.16)
            elif s[i] < bed_from:
                base = C(0.60, 0.55, 0.46) * (0.9 + 0.2 * ((i * 7) % 5) / 4)
            else:
                base = C(0.47, 0.34, 0.22)
            d.polygon([tuple(L[i]), tuple(L[i + 1]), tuple(Rr[i + 1]), tuple(Rr[i])], fill=shade(base, i))
    # the asphalt's white edge lines
    for off in (5.6, -5.6):
        for i in range(len(line) - 2, -1, -1):
            if line[i, 0] < 20.0 or s[i] >= gravel_from - 30:
                continue
            a, _, _ = project(line[i:i + 2] + side[i:i + 2] * (off + 0.1), 0.2)
            b, _, _ = project(line[i:i + 2] + side[i:i + 2] * (off - 0.1), 0.2)
            d.polygon([tuple(a[0]), tuple(a[1]), tuple(b[1]), tuple(b[0])], fill=shade(C(0.85, 0.85, 0.82), i))
    # the asphalt's yellow dashes
    for i in range(len(line) - 2, -1, -1):
        if line[i, 0] < 20.0 or s[i] >= gravel_from - 30 or (s[i] % 12.0) > 4.5:
            continue
        a, _, _ = project(line[i:i + 2] + side[i:i + 2] * 0.12, 0.2)
        b, _, _ = project(line[i:i + 2] - side[i:i + 2] * 0.12, 0.2)
        d.polygon([tuple(a[0]), tuple(a[1]), tuple(b[1]), tuple(b[0])], fill=shade(C(0.95, 0.76, 0.12), i))
    lay = np.asarray(layer, np.float32) / 255.0
    a = lay[..., 3:4]
    # the work site: dust over the bare bed's end
    ex, ey = centre[-1]
    dust = np.zeros((H, W), np.float32)
    rng = np.random.default_rng(4)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    for k in range(9):
        cx = ex + rng.normal(0, 14 * S) + k * 3 * S
        cy = ey - k * 5 * S - rng.uniform(0, 6 * S)
        rx, ry = (16 + 5 * k) * S, (6 + 2.5 * k) * S
        dust += np.exp(-(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)) * (0.55 - 0.045 * k)
    dust = np.clip(dust, 0, 0.8)[..., None]
    # (behind a hill: hidden - the terrain nearer than the road there)
    rgb[:] = rgb * (1 - a) + lay[..., :3] * a
    rgb[:] = rgb * (1 - dust) + C(0.86, 0.70, 0.50) * dust
    return rgb


# ------------------------------------------------------------------------------------------------ type and the card
def font(names, size, variation=None):
    dirs = [os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts'), '/usr/share/fonts', '/usr/share/fonts/truetype',
            '/Library/Fonts', '/System/Library/Fonts', os.path.expanduser('~/Library/Fonts')]
    for n in names:
        for d in dirs:
            for p in glob.glob(os.path.join(d, '**', n), recursive=True):
                try:
                    ft = ImageFont.truetype(p, size)
                    if variation:
                        try:
                            ft.set_variation_by_name(variation)
                        except Exception:
                            pass
                    return ft
                except OSError:
                    continue
    return ImageFont.load_default(size)


def title(canvas, text, ft, xy, top, bottom, stroke, S, gloss=True):
    """Text filled with a gradient, a dark outline, a drop shadow. Returns its box."""
    Wc, Hc = canvas.size
    outer = Image.new('L', canvas.size, 0)
    ImageDraw.Draw(outer).text(xy, text, font=ft, fill=255, stroke_width=stroke, stroke_fill=255)
    inner = Image.new('L', canvas.size, 0)
    ImageDraw.Draw(inner).text(xy, text, font=ft, fill=255)
    box = inner.getbbox()
    sh = outer.filter(ImageFilter.GaussianBlur(7 * S))
    shadow = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    shadow.putalpha(sh.point(lambda v: int(v * 0.85)))
    canvas.alpha_composite(shadow, (int(5 * S), int(7 * S)))
    canvas.alpha_composite(Image.new('RGBA', canvas.size, (8, 8, 10, 255)), (0, 0)) if False else None
    dark = Image.new('RGBA', canvas.size, (10, 10, 12, 0))
    dark.putalpha(outer)
    canvas.alpha_composite(dark)
    y0, y1 = box[1], box[3]
    g = np.zeros((Hc, Wc, 4), np.uint8)
    t = np.clip((np.arange(Hc, dtype=np.float32) - y0) / max(1, y1 - y0), 0, 1)[:, None]
    col = np.array(top, np.float32) * (1 - t) + np.array(bottom, np.float32) * t
    if gloss:
        col = col + (t < 0.47) * 40.0 * (1 - t / 0.47)
    g[..., :3] = np.clip(col, 0, 255)[:, None, :].astype(np.uint8).repeat(Wc, 1).reshape(Hc, Wc, 3)
    g[..., 3] = np.asarray(inner)
    canvas.alpha_composite(Image.fromarray(g, 'RGBA'))
    return box


def hazard_bar(canvas, x0, y0, x1, y1, S):
    w, h = int(x1 - x0), int(y1 - y0)
    yy, xx = np.mgrid[0:h, 0:w]
    stripe = ((xx + yy) // int(26 * S)) % 2 == 0
    a = np.zeros((h, w, 4), np.uint8)
    a[..., 0] = np.where(stripe, 255, 18)
    a[..., 1] = np.where(stripe, 196, 18)
    a[..., 2] = np.where(stripe, 20, 20)
    a[..., 3] = 255
    bar = Image.fromarray(a, 'RGBA')
    border = Image.new('RGBA', (w + int(8 * S), h + int(8 * S)), (10, 10, 12, 255))
    sh = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rectangle([x0 + 4 * S, y0 + 6 * S, x1 + 8 * S, y1 + 10 * S], fill=(0, 0, 0, 170))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5 * S)))
    canvas.alpha_composite(border, (int(x0 - 4 * S), int(y0 - 4 * S)))
    canvas.alpha_composite(bar, (int(x0), int(y0)))


def unit_card(portrait, S, name='CONSTRUCTION DOZER'):
    """The dozer's portrait as a unit card: a steel frame, its name above it, a full green health bar under it."""
    pw, ph = int(342 * S), int(274 * S)
    big = portrait.resize((portrait.width * 3, portrait.height * 3), Image.LANCZOS).resize((pw, ph), Image.LANCZOS)
    big = big.filter(ImageFilter.UnsharpMask(radius=2.5 * S, percent=90, threshold=2))
    pad, head, foot = int(10 * S), int(44 * S), int(26 * S)
    cw, ch = pw + 2 * pad, ph + 2 * pad + head + foot
    card = Image.new('RGBA', (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=int(8 * S), fill=(22, 30, 40, 245), outline=(140, 160, 178, 255), width=int(3 * S))
    d.rectangle([pad, pad, cw - pad, pad + head - int(6 * S)], fill=(10, 16, 24, 255))
    ft = font(['bahnschrift.ttf', 'arialbd.ttf', 'DejaVuSans-Bold.ttf'], int(27 * S), 'Bold')
    d.text((cw / 2, pad + (head - 6 * S) / 2), name, font=ft, fill=(235, 240, 245, 255), anchor='mm')
    card.paste(big, (pad, pad + head))
    d.rectangle([pad - 1, pad + head - 1, pad + pw, pad + head + ph], outline=(255, 200, 40, 255), width=int(3 * S))
    by = pad + head + ph + int(8 * S)
    d.rectangle([pad, by, cw - pad, by + int(12 * S)], fill=(8, 12, 10, 255))
    d.rectangle([pad + int(2 * S), by + int(2 * S), cw - pad - int(2 * S), by + int(10 * S)], fill=(40, 215, 60, 255))
    return card


# ------------------------------------------------------------------------------------------------ all of it
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--title', default='ROADCRAFT')
    ap.add_argument('--top', default='ZERO:HOUR EARTH')
    ap.add_argument('--out', default=os.path.join(ROOT, 'thumbnails', 'roadcraft'))
    ap.add_argument('--zh', default=os.environ.get('CNC_GENERALS_ZH_PATH', ZH_DEFAULT))
    ap.add_argument('--preview', action='store_true')
    a = ap.parse_args()
    S = 1 if a.preview else 2
    W, H = W1 * S, H1 * S
    f = 1650.0 * S
    h0 = 548.0 * S
    print('terrain: the High Tatras from the Poprad basin ...', flush=True)
    terr = Terrain(cam_lat=49.068, cam_lon=20.262, cam_agl=14.0, yaw_deg=-33.0, sun_az=244.0, sun_el=15.0)
    rgb, cover, depth = terr.render(W, H, f, h0, K=1100 * S)
    print('the sky and the Earth ...', flush=True)
    img = sky(W, H, h0)
    img = draw_globe(img, cx=990 * S, cy=236 * S, R=300 * S, lat0=40.0, lon0=22.0, sunv=C(-0.80, 0.30, 0.52))
    img[cover] = rgb[cover]
    print('the road ...', flush=True)
    img = draw_road(img, cover, depth, terr, W, H, f, h0, S)
    # a touch of bloom, a vignette, the tone
    bright = np.clip(img - 0.85, 0, None)
    bl = np.stack([blurf(bright[..., k], 18 * S) for k in range(3)], -1)
    img = img + bl * 0.55
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    v = ((xx / W - 0.55) ** 2 * 1.1 + (yy / H - 0.5) ** 2) ** 1.0
    img = img * (1.0 - 0.55 * v)[..., None]
    img = img / (1.0 + 0.18 * img)							# (soft highlights)
    img = np.clip(img * 1.12, 0, 1) ** (1 / 1.05)
    canvas = Image.fromarray((img * 255 + 0.5).astype(np.uint8), 'RGB').convert('RGBA')
    print('the title and the card ...', flush=True)
    ft_top = font(['bahnschrift.ttf', 'ariblk.ttf', 'DejaVuSans-Bold.ttf'], int(66 * S), 'Bold')
    ft_big = font(['impact.ttf', 'Impact.ttf', 'ariblk.ttf', 'DejaVuSans-Bold.ttf'], int(176 * S))
    title(canvas, a.top, ft_top, (int(40 * S), int(26 * S)), (250, 252, 255), (170, 185, 200), int(5 * S), S)
    box = title(canvas, a.title, ft_big, (int(34 * S), int(84 * S)), (255, 226, 60), (255, 128, 0), int(9 * S), S)
    hazard_bar(canvas, box[0] + 4 * S, box[3] + 16 * S, box[2] - 2 * S, box[3] + 40 * S, S)
    card = unit_card(dozer_portrait(a.zh), S)
    sh = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    cx0, cy0 = int(30 * S), H - card.height - int(22 * S)
    ImageDraw.Draw(sh).rounded_rectangle([cx0 + 8 * S, cy0 + 12 * S, cx0 + card.width + 8 * S, cy0 + card.height + 12 * S],
                                          radius=int(10 * S), fill=(0, 0, 0, 190))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(10 * S)))
    canvas.alpha_composite(card, (cx0, cy0))
    out = canvas.convert('RGB').resize((W1, H1), Image.LANCZOS) if S > 1 else canvas.convert('RGB')
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    out.save(a.out + '.png', optimize=True)
    out.save(a.out + '.jpg', quality=93, optimize=True, subsampling=0)
    for ext in ('.png', '.jpg'):
        print('%s  %d KB' % (a.out + ext, os.path.getsize(a.out + ext) // 1024))


if __name__ == '__main__':
    main()
