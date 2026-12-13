"""Where the running game's main thread spends its time (Windows, a test aid): stops it some hundred times, reads the call
stack with dbghelp and the build's PDB, prints the tree of the calls.

    python tools/sampleprof.py [--seconds 8] [--least 2.0] [--depth 40] [--thread N]   (N: the N-th busiest thread instead)

It only reads: the game runs on, a little slower while it is sampled."""
import argparse
import ctypes as C
import ctypes.wintypes as W
import pathlib
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
PDB = ROOT / 'engine' / 'build' / 'win64' / 'GeneralsMD' / 'RelWithDebInfo'
k32, dbg, u32 = C.WinDLL('kernel32', use_last_error=True), C.WinDLL('dbghelp', use_last_error=True), C.WinDLL('user32')
H, U64, P = C.c_void_p, C.c_uint64, C.c_void_p
for f, res, args in (
        (k32.OpenProcess, H, (W.DWORD, W.BOOL, W.DWORD)), (k32.OpenThread, H, (W.DWORD, W.BOOL, W.DWORD)),
        (k32.SuspendThread, W.DWORD, (H,)), (k32.ResumeThread, W.DWORD, (H,)), (k32.GetThreadContext, W.BOOL, (H, P)),
        (k32.CreateToolhelp32Snapshot, H, (W.DWORD, W.DWORD)), (k32.Thread32First, W.BOOL, (H, P)), (k32.Thread32Next, W.BOOL, (H, P)),
        (k32.GetThreadTimes, W.BOOL, (H, P, P, P, P)), (dbg.SymInitialize, W.BOOL, (H, C.c_char_p, W.BOOL)),
        (dbg.SymSetOptions, W.DWORD, (W.DWORD,)), (dbg.SymFromAddr, W.BOOL, (H, U64, P, P)),
        (dbg.StackWalk64, W.BOOL, (W.DWORD, H, H, P, P, P, P, P, P))):
    f.restype, f.argtypes = res, args


class Entry(C.Structure):
    _fields_ = [('size', W.DWORD), ('use', W.DWORD), ('tid', W.DWORD), ('pid', W.DWORD), ('pri', W.LONG), ('dpri', W.LONG), ('flags', W.DWORD)]


def threads(pid):
    snap, e, out = k32.CreateToolhelp32Snapshot(4, 0), Entry(C.sizeof(Entry)), []
    ok = k32.Thread32First(snap, C.byref(e))
    while ok:
        if e.pid == pid:
            out.append(e.tid)
        ok = k32.Thread32Next(snap, C.byref(e))
    return out


def busy(h):
    t = (U64 * 4)()
    k32.GetThreadTimes(h, C.byref(t, 0), C.byref(t, 8), C.byref(t, 16), C.byref(t, 24))
    return (t[2] + t[3]) / 1e4


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--seconds', type=float, default=8.0)
    ap.add_argument('--least', type=float, default=2.0, help='per cent')
    ap.add_argument('--depth', type=int, default=40)
    ap.add_argument('--thread', type=int, default=-1)
    a = ap.parse_args()
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq generalszh.exe', '/FO', 'CSV', '/NH'], capture_output=True, text=True, errors='replace').stdout
    if 'generalszh' not in out:
        sys.exit('the game does not run')
    pid = int(out.split('","')[1])
    proc = k32.OpenProcess(0x0410, False, pid)
    dbg.SymSetOptions(0x2 | 0x4 | 0x10000)      # undecorated, deferred, exact or none
    dbg.SymInitialize(proc, str(PDB).encode(), True)
    th = {t: k32.OpenThread(0x004A, False, t) for t in threads(pid)}
    before = {t: busy(h) for t, h in th.items()}
    time.sleep(1.0)
    load = sorted(((busy(h) - before[t], t) for t, h in th.items()), reverse=True)
    print('the busiest threads, ms of a second:', ', '.join(f'{t}: {ms:.0f}' for ms, t in load[:8]))
    tid = load[a.thread if a.thread >= 0 else 0][1]
    if a.thread < 0:
        found = []
        cb = C.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)

        def each(hw, _):
            p = W.DWORD()
            t = u32.GetWindowThreadProcessId(hw, C.byref(p))
            if p.value == pid and u32.IsWindowVisible(hw):
                found.append(t)
            return True
        u32.EnumWindows(cb(each), 0)
        tid = found[0] if found else tid
    h = th[tid]
    raw = C.create_string_buffer(1232 + 16)
    ctx = (C.addressof(raw) + 15) & ~15
    names, root, taken = {}, {}, 0
    sym = C.create_string_buffer(88 + 512)

    def name(pc):
        if pc in names:
            return names[pc]
        C.memset(sym, 0, 600)
        C.c_uint32.from_buffer(sym, 0).value = 88
        C.c_uint32.from_buffer(sym, 80).value = 500
        off = U64()
        ok = dbg.SymFromAddr(proc, pc, C.byref(off), sym)
        names[pc] = sym.raw[84:84 + 500].split(b'\0')[0].decode(errors='replace') if ok else '?'
        return names[pc]

    access, base = C.cast(dbg.SymFunctionTableAccess64, P), C.cast(dbg.SymGetModuleBase64, P)
    end = time.time() + a.seconds
    while time.time() < end:
        k32.SuspendThread(h)
        C.c_uint32.from_address(ctx + 0x30).value = 0x10000B
        pcs = []
        if k32.GetThreadContext(h, ctx):
            fr = C.create_string_buffer(512)
            for at, reg in ((0, 0xF8), (32, 0xA0), (48, 0x98)):
                U64.from_buffer(fr, at).value = U64.from_address(ctx + reg).value
                C.c_uint32.from_buffer(fr, at + 12).value = 3
            while len(pcs) < 90 and dbg.StackWalk64(0x8664, proc, h, fr, ctx, None, access, base, None):
                pc = U64.from_buffer(fr, 0).value
                if pc == 0:
                    break
                pcs.append(pc)
        k32.ResumeThread(h)
        taken += 1
        node, last = root, None
        for pc in reversed(pcs):
            n = name(pc)
            if n == '?' or n == last:
                continue
            last = n
            sub = node.setdefault(n, [0, {}])
            sub[0] += 1
            node = sub[1]
        time.sleep(0.004)
    print(taken, 'samples')

    def show(node, depth):
        for n, (count, sub) in sorted(node.items(), key=lambda v: -v[1][0]):
            share = 100.0 * count / taken
            if share >= a.least and depth < a.depth:
                print(f'{"  " * depth}{share:5.1f} {n[:90]}')
                show(sub, depth + 1)
    show(root, 0)


main()
