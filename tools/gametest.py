"""Test runs of the staged game with nobody at the mouse (12/12/2026): a place or a skirmish opened by itself, the wheel turned
by the game (ZHE_AUTOZOOM), every frame's eye written (ZHE_ZOOMLOG), pictures of the game's window, and the smoothness of the
zoom worked out. Starts the world server when none runs, and stops only what it started.

    python tools/gametest.py --place "Letisko Sliač" --skirmish --window 17 --zoom 8,60,300,2 --seconds 70 --out logs/zoom1
    python tools/gametest.py --earth --window 25 --players 12 --seconds 300 --out logs/twelve      EARTH SKIRMISH by its own menu
    python tools/gametest.py --check logs/zoom1/zoom.csv            the numbers of an earlier run again
    python tools/gametest.py --earth --window 13 --players 4 --pack --out logs/packed      SAVE ARENA, and the match from its file
    python tools/gametest.py --earth --place saved --keep --no-server --out logs/packed    that arena again, no world server
    python tools/gametest.py --sums logs/served logs/packed         the two worlds' sums: the same arena from the server and the file

Pictures (--shots "20 30"): Windows only (PrintWindow); the rest is plain Python.
"""
import argparse
import math
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
GAME = ROOT / 'game'
STEAM = r'C:\Program Files (x86)\Steam\steamapps\common\Command & Conquer Generals - Zero Hour' + '\\'


def server_up():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(('127.0.0.1', 47800)) == 0


def check(path, log=print):
    """The zoom's smoothness from ZHE_ZOOMLOG's rows: the eye's pace is that of ln(height)."""
    rows = [tuple(float(v) for v in line.split(',')) for line in open(path) if line.count(',') == 4]
    if len(rows) < 10:
        log('zoom: no rows')
        return
    ms = [r[0] for r in rows]
    h = [max(r[4], 1.0) for r in rows]
    runs = []                                              # the runs out and in: from one turning point to the next
    low, high, way, turn = 0, 0, 0, 0
    for i in range(1, len(h)):
        if way >= 0 and h[i] > h[high]:
            high = i
        if way <= 0 and h[i] < h[low]:
            low = i
        if way >= 0 and h[high] > h[i] * 1.5:
            runs.append((turn, high))
            way, turn, low = -1, high, i
        elif way <= 0 and h[i] > h[low] * 1.5:
            runs.append((turn, low))
            way, turn, high = 1, low, i
    runs.append((turn, high if way > 0 else low))
    trimmed = []
    for a, b in runs:                                      # without the rests at both ends
        if b - a < 10 or abs(math.log(h[b] / h[a])) < 1.0:
            continue
        s = a
        while a < b and abs(math.log(h[a] / h[s])) < 0.01:
            a += 1
        e = b
        while e > a and abs(math.log(h[b] / h[e])) < 0.01:
            e -= 1
        trimmed.append((a, e))
    runs = trimmed
    for a, b in runs:
        dt = [max(ms[i] - ms[i - 1], 0.01) for i in range(a + 1, b + 1)]
        step = [math.log(h[i] / h[i - 1]) for i in range(a + 1, b + 1)]
        way = 1 if h[b] > h[a] else -1
        pace = [way * s / d * 1000.0 for s, d in zip(step, dt)]
        # a jump: one frame's step far more than its neighbours'
        jumps = []
        for k in range(2, len(step) - 2):
            near = max(abs(step[k - 2]), abs(step[k - 1]), abs(step[k + 1]), abs(step[k + 2]))
            if abs(step[k]) > 0.05 and abs(step[k]) > 2.5 * near:
                jumps.append((h[a + k] / 4.0, math.exp(abs(step[k]))))
        # a stall: inside the run, the pace under a quarter of the run's own for 0.1 s and more
        inner = range(int(len(pace) * 0.04), int(len(pace) * 0.96))
        usual = sorted(pace)[len(pace) // 2]
        slow = [(ms[a + 1 + k], h[a + 1 + k] / 4.0, dt[k]) for k in inner if pace[k] < 0.25 * usual]
        stalled = sum(v[2] for v in slow)
        back = sum(1 for p in pace if p < -0.02)
        dt2 = sorted(dt)
        log(f'zoom {"out" if way > 0 else "in "}: {h[a] / 4:8.0f} -> {h[b] / 4:8.0f} m in {(ms[b] - ms[a]) / 1000:5.1f} s | '
            f'pace usual {usual:.2f}, most {max(pace):.2f} /s | jumps {len(jumps)}'
            + ''.join(f' (x{x:.2f} at {m:.0f} m)' for m, x in jumps[:4])
            + f' | stalled {stalled:.0f} ms' + (f' at {min(v[1] for v in slow):.0f}-{max(v[1] for v in slow):.0f} m' if slow else '')
            + f' | frames going back {back} | ms a frame: usual {dt2[len(dt2) // 2]:.1f}, 95 % {dt2[int(len(dt2) * .95)]:.1f}, most {dt2[-1]:.0f}')
        # the frame's time by height
        bands = ((0, 500), (500, 1500), (1500, 3000), (3000, 4500), (4500, 12000), (12000, 1e9))
        parts = []
        for lo, hi in bands:
            t = sorted(d for k, d in enumerate(dt) if lo <= h[a + 1 + k] / 4.0 < hi)
            if t:
                parts.append(f'{lo}-{hi if hi < 1e9 else "..."} m: {t[len(t) // 2]:.1f} / {t[int(len(t) * .95)]:.1f}')
        log('     ms a frame (usual / 95 %) at ' + ', '.join(parts))


def pace(path, log=print):
    """The frames' time through the run, half a minute each."""
    rows = [float(line.split(',')[0]) for line in open(path) if line.count(',') == 4]
    part = {}
    for a, b in zip(rows[:-1], rows[1:]):
        part.setdefault(int((b - rows[0]) / 30000.0), []).append(b - a)
    for k, v in sorted(part.items()):
        v.sort()
        log(f'     {k * 30:4d} s: ms a frame usual {v[len(v) // 2]:.1f}, 95 % {v[int(len(v) * .95)]:.1f}, most {v[-1]:.0f}, '
            f'{len(v) / max(sum(v), 1.0) * 1000.0:.0f} frames a second')


def shot(pid, path, count=1):
    """A picture of the game's window, also when others are over it. More than one: as fast as it goes, path's %d counts them."""
    code = r'''
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public static class W { [StructLayout(LayoutKind.Sequential)] public struct R { public int L,T,Rr,B; }
[DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, out R r);
[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
[DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr d, uint f); }
"@
[void][W]::SetProcessDPIAware()
$h = (Get-Process -Id PID_).MainWindowHandle; $r = New-Object W+R; [void][W]::GetClientRect($h, [ref]$r)
$all = @(for ($i = 0; $i -lt COUNT_; $i++) {
$b = New-Object System.Drawing.Bitmap $r.Rr, $r.B; $g = [System.Drawing.Graphics]::FromImage($b); $d = $g.GetHdc()
[void][W]::PrintWindow($h, $d, 3); $g.ReleaseHdc($d); $g.Dispose(); $b })
$i = 0; foreach ($b in $all) { $b.Save('PATH_'.Replace('%d', "$i"), [System.Drawing.Imaging.ImageFormat]::Png); $i++ }
'''.replace('PID_', str(pid)).replace('PATH_', str(path)).replace('COUNT_', str(count))
    subprocess.run(['powershell', '-NoProfile', '-Command', code], capture_output=True)


def played(pid):
    """Somebody plays in the test's game: its window is in front and a key or the mouse was used in the last half a minute
    (Windows; elsewhere unknown: no). The test leaves the game to them then."""
    if os.name != 'nt':
        return False
    import ctypes

    class Last(ctypes.Structure):
        _fields_ = [('size', ctypes.c_uint), ('tick', ctypes.c_uint)]
    last, front = Last(ctypes.sizeof(Last), 0), ctypes.c_ulong(0)
    u = ctypes.windll.user32
    u.GetLastInputInfo(ctypes.byref(last))
    u.GetWindowThreadProcessId(u.GetForegroundWindow(), ctypes.byref(front))
    return front.value == pid and (ctypes.windll.kernel32.GetTickCount() - last.tick) % (1 << 32) < 30000


SUM = "the world's sum: "


def sums(outs, log=print):
    """The worlds of these runs by their sums (GXWorldStream::logWorldSum): True when they are all one."""
    found = []
    for o in outs:
        line = ''
        for f in ('game.txt', 'stderr.log', 'userdata/generals-stderr.log'):
            try:
                text = (ROOT / o / f).read_text(encoding='utf-8', errors='replace')
            except OSError:
                continue
            if SUM in text:
                line = text[text.rindex(SUM) + len(SUM):].splitlines()[0].rsplit(' - ', 1)[0]
                break
        log(f'{o}: {line or "no sum in its log"}')
        found.append(line)
    same = all(found) and len(set(found)) == 1
    if all(found) and not same:
        parts = [dict(p.strip().replace('in the game: ', '').split(' ', 1) for p in f.replace(';', ',').split(',')) for f in found]
        log('differ: ' + ', '.join(k for k in parts[0] if len({p.get(k) for p in parts}) > 1))
    log('THE SAME WORLD' if same else 'NOT THE SAME')
    return same


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--place', default='', help='the game starts only with this, --earth or --skirmish')
    ap.add_argument('--skirmish', action='store_true')
    ap.add_argument('--earth', action='store_true', help='the main menu\'s EARTH SKIRMISH, all of its way (ZHE_EARTHSKIRMISH)')
    ap.add_argument('--players', type=int, default=2)
    ap.add_argument('--menu', default='', help='pictures so many seconds after the start, before the world is in')
    ap.add_argument('--hold', default='', help='picker or lobby: stay in that menu')
    ap.add_argument('--window', type=int, default=17)
    ap.add_argument('--zoom', default='', help='ZHE_AUTOZOOM: notches a second, top km, lowest units, times')
    ap.add_argument('--seconds', type=int, default=70, help='after the world is in')
    ap.add_argument('--wait', type=int, default=240, help='at most this long for the world to come in')
    ap.add_argument('--args', default='', help='of the game, e.g. "-win -xres 1600 -yres 900" (default: the options\' own)')
    ap.add_argument('--env', action='append', default=[], help='NAME=value, more of them')
    ap.add_argument('--own-settings', action='store_true', help='the player\'s own settings folder, not a copy')
    ap.add_argument('--keep', action='store_true', help='the settings an earlier run left in --out')
    ap.add_argument('--option', action='append', default=[], help='Name=value of Options.ini for this run')
    ap.add_argument('--shots', default='', help='seconds after the world is in')
    ap.add_argument('--burst', default='', help='"20 40": from 20 s after the world is in, 40 pictures as fast as they go')
    ap.add_argument('--leave', action='store_true', help='the game and the world server run on after the test: somebody plays on')
    ap.add_argument('--out', default='logs/gametest')
    ap.add_argument('--check', default='')
    ap.add_argument('--pack', action='store_true', help='with --earth: SAVE ARENA first, the match is played from the file')
    ap.add_argument('--no-server', action='store_true', help='no world server is started')
    ap.add_argument('--sums', nargs='+', default=[], help='folders of earlier runs: are their worlds the same?')
    a = ap.parse_args()
    if a.check:
        return check(a.check)
    if a.sums:
        sys.exit(0 if sums(a.sums) else 1)
    if not (a.place or a.earth or a.skirmish):             # (never the game by mistake: it may be somebody else's evening)
        ap.error('nothing to start: --place, --earth or --skirmish')
    a.place = a.place or 'Letisko Sliač'
    out = (ROOT / a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, CNC_GENERALS_ZH_PATH=STEAM, GX_USERDATA_DIR=str(GAME / 'userdata'), ZHE_WORLD_ROOT=str(ROOT),
               ZHE_AUTOSTART=a.place, ZHE_WINDOW=str(a.window), ZHE_SPAWN='free')
    if a.keep:
        env['GX_USERDATA_DIR'] = str(out / 'userdata')
    elif not a.own_settings:                               # a copy of the settings: the owner's stay, and the mouse scrolls nothing
        data = out / 'userdata'
        shutil.copytree(GAME / 'userdata', data, dirs_exist_ok=True, ignore=shutil.ignore_patterns('*.log', 'Replays', 'Save', 'CrashDumps', 'CrashLogs', 'Screenshots'))
        options = (data / 'Options.ini').read_text(encoding='utf-8', errors='replace').splitlines()
        options = [v for v in options if not v.startswith(('ScreenEdgeScrollEnabled', 'CursorCapture'))]
        options += [f'ScreenEdgeScrollEnabledIn{k}App = no' for k in ('Fullscreen', 'Windowed')]
        for e in a.option:
            k, _, v = e.partition('=')
            options = [o for o in options if o.split('=')[0].strip() != k] + [f'{k} = {v}']
        (data / 'Options.ini').write_text('\n'.join(options) + '\n', encoding='utf-8')
        env['GX_USERDATA_DIR'] = str(data)
    csv = out / 'zoom.csv'
    if a.zoom:
        csv.unlink(missing_ok=True)
        env.update(ZHE_AUTOZOOM=a.zoom, ZHE_ZOOMLOG=str(csv))
    if a.skirmish:
        env.update(ZHE_SKIRMISH='1')
    if a.earth:
        env.pop('ZHE_AUTOSTART')
        env.update(ZHE_EARTHSKIRMISH=a.place, ZHE_SKIRMISH_PLAYERS=str(a.players), ZHE_ZOOMLOG=str(csv))
        csv.unlink(missing_ok=True)
        if a.hold:
            env['ZHE_MENUHOLD'] = a.hold
        if a.pack:
            env['ZHE_PACKARENA'] = '1'
    for e in a.env:
        k, _, v = e.partition('=')
        env[k] = v
    own = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS) if a.leave and os.name == 'nt' else \
        dict(start_new_session=a.leave)
    server = None
    if a.no_server:
        if server_up():
            sys.exit('a world server runs: close it first')
    elif not server_up():
        py = ROOT / 'worldserver/.venv/Scripts/python.exe'
        server = subprocess.Popen([str(py if py.exists() else sys.executable), '-X', 'utf8', str(ROOT / 'worldserver/server.py')],
                                  cwd=ROOT / 'worldserver', stdout=open(out / 'server.txt', 'wb'), stderr=subprocess.STDOUT, **own)
        for _ in range(60):
            if server_up():
                break
            time.sleep(0.5)
    err = out / 'game.txt'

    def start():
        return subprocess.Popen([str(GAME / 'generalszh.exe'), *a.args.split()], cwd=GAME, env=env, stdout=subprocess.DEVNULL,
                                stderr=open(err, 'wb'), **own)
    game = start()
    time.sleep(5)
    if game.poll() is not None:                            # (a newly built exe's first start ends by itself)
        game = start()
    own_log = pathlib.Path(env['GX_USERDATA_DIR']) / 'generals-stderr.log'

    def said(what):
        for f in (err, own_log):
            try:
                if what in f.read_text(encoding='utf-8', errors='replace'):
                    return True
            except OSError:
                pass
        return False
    t0 = time.time()
    try:
        menu = sorted(float(v) for v in a.menu.split())
        while time.time() - t0 < a.wait and game.poll() is None and not (time.time() - t0 > 8 and said('world applied')):
            if menu and time.time() - t0 >= menu[0]:
                shot(game.pid, out / f'menu-{menu.pop(0):g}.png')
            time.sleep(0.5)
            if a.hold and not menu:
                break
        came = time.time()
        print(f'the world was in after {came - t0:.0f} s' if game.poll() is None and said('world applied') else 'the world never came')
        shots = sorted(float(v) for v in a.shots.split())
        burst = [float(v) for v in a.burst.split()]
        while time.time() - came < a.seconds and game.poll() is None:
            if shots and time.time() - came >= shots[0]:
                shot(game.pid, out / f'shot-{shots.pop(0):g}.png')
            if burst and time.time() - came >= burst[0]:
                shot(game.pid, out / 'burst-%d.png', int(burst[1]))
                burst = []
            if a.zoom and said('autozoom: done'):
                time.sleep(2)
                break
            time.sleep(0.2)
        print('the game runs' if game.poll() is None else f'the game ENDED by itself: {game.returncode}')
    finally:
        if game.poll() is None and (a.leave or played(game.pid)):
            print('the game and the world server were left running:', game.pid, server.pid if server else '')
        else:
            if game.poll() is None:
                game.terminate()
                game.wait(20)
            if server is not None:
                server.terminate()
        try:
            (out / 'stderr.log').write_bytes(own_log.read_bytes())
        except OSError:
            pass
    if a.zoom and csv.exists():
        check(csv)
    elif a.earth and csv.exists():
        pace(csv)


if __name__ == '__main__':
    main()
