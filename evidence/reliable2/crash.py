"""Loaded into the tested program: ends it hard at the n-th step that touches the disk (KILL_AT), or counts the steps (KILL_COUNT)."""
SRC = r'''
import atexit, builtins, io, os, sys, shutil, sqlite3
sys.modules["tzdata"] = None
AT, OUT = int(os.environ.get("KILL_AT", 0)), os.environ.get("KILL_COUNT"); N = [0]
def step(half=None):
    N[0] += 1
    if N[0] == AT:
        if half: half()
        os._exit(9)
_open, _write, _copy2, _copyfile, _connect = io.open, os.write, shutil.copy2, shutil.copyfile, sqlite3.connect
if OUT: atexit.register(lambda: _open(OUT, "w").write(str(N[0])))
class W:
    def __init__(s, f): object.__setattr__(s, "f", f)
    def write(s, d):
        step(lambda: (s.f.write(d[:max(1, len(d) * 2 // 5 + 1)]), s.f.flush())); return s.f.write(d)
    def writelines(s, ls):
        for l in ls: s.write(l)
    def __getattr__(s, n): return getattr(s.f, n)
    def __setattr__(s, n, v): setattr(s.f, n, v)
    def __enter__(s): s.f.__enter__(); return s
    def __exit__(s, *a): return s.f.__exit__(*a)
    def __iter__(s): return iter(s.f)
def opened(file, mode="r", *a, **k):
    if not any(c in mode for c in "wax+") or file == OUT: return _open(file, mode, *a, **k)
    step(); return W(_open(file, mode, *a, **k))
builtins.open = io.open = opened
def wrap(name):
    f = getattr(os, name)
    def g(*a, **k): step(); return f(*a, **k)
    setattr(os, name, g)
for n in ("replace", "rename", "remove", "unlink", "link"): wrap(n)
def w(fd, d):
    if fd > 2: step(lambda: _write(fd, d[:max(1, len(d) * 2 // 5 + 1)]))
    return _write(fd, d)
os.write = w
def halfcopy(src, dst):
    if os.path.isdir(dst): dst = os.path.join(dst, os.path.basename(src))
    b = _open(src, "rb").read(); f = _open(dst, "wb"); f.write(b[:len(b) // 2]); f.close()
def cp(real):
    def g(src, dst, *a, **k):
        step(lambda: halfcopy(src, dst)); builtins.open = io.open = _open
        try: return real(src, dst, *a, **k)
        finally: builtins.open = io.open = opened
    return g
shutil.copy2, shutil.copyfile, shutil.copy = cp(_copy2), cp(_copyfile), cp(shutil.copy)
def connect(*a, **k): c = _connect(*a, **k); c.set_trace_callback(lambda s: step()); return c
sqlite3.connect = connect
'''
