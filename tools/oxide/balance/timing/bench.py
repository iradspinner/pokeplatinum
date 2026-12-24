"""Time the pieces of one scorer reading, the same work and the same dice on any machine.

    OXREPO=<checkout> python3 bench.py alone          each piece on its own, one after another
    OXREPO=<checkout> python3 bench.py load play 24   24 copies of one piece at once

It works in /tmp/ts (made if missing), one line a piece goes to /tmp/ts/bench.txt:
wall seconds, core seconds and peak memory of each process, and what the piece
printed, which must match between machines, because the dice are fixed."""
import os, sys, time, glob, shutil, platform
HERE = os.path.dirname(os.path.abspath(__file__)); TS = "/tmp/ts"
NETS = "un4a+un4b+un5a+un5b"
PIECE = {  # name: (arguments, the file its result is in)
    "prep": (["prepbox.py", "saturn_2-2"], None),
    "race": (["race2.py", "saturn_2", "2", NETS, "1", "0", "bench{i}"], "r2-saturn_2-2-bench{i}.txt"),
    "moves": (["dev3.py", "ianS", "saturn_2-2", "table", "{i}", "1", NETS], "i-ianS-table100{i}.txt"),
    "practice": (["gl.py", "ianS", "bench{i}", '{"ret":1,"seed":0}'], "x-ianS-bench{i}.txt"),
    "play": (["zz.py", NETS, "bench{i}", "16", "100", "ianS"], "zz-ianS-bench{i}.txt"),
    "today": (["base.py", "ianS", "0", "1", "64"], "base-ianS-64.jsonl"),
}
def start(name, i):
    args, out = PIECE[name]
    if out and os.path.exists(f"{TS}/{out.format(i=i)}"): os.remove(f"{TS}/{out.format(i=i)}")
    args = [a if a.startswith("{\"") else a.format(i=i) for a in args]
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONHASHSEED="0")
    fd = os.open(f"{TS}/bench-{name}-{i}.log", os.O_CREAT | os.O_WRONLY | os.O_TRUNC)
    pid = os.fork()
    if not pid:
        os.dup2(fd, 1); os.dup2(fd, 2); os.chdir(TS); os.execvpe(sys.executable, [sys.executable, *args], env)
    os.close(fd); return pid
def tail(name, i):
    out = PIECE[name][1]; p = f"{TS}/{out.format(i=i)}" if out else f"{TS}/bench-{name}-{i}.log"
    L = open(p).read().strip().splitlines() if os.path.exists(p) else ["no result"]
    return " | ".join(x.strip()[:170] for x in L[-2:])
def run(name, n):
    t = time.time(); pids = {start(name, i): i for i in range(n)}; R = []
    while pids:
        pid, code, ru = os.wait4(-1, 0); i = pids.pop(pid); R.append((ru.ru_utime + ru.ru_stime, ru.ru_maxrss / 1e6, code, i, time.time() - t))
    cpu = [r[0] for r in R]; bad = [r[3] for r in R if r[2]]
    line = (f"{platform.node()[:8]} {name} x{n}: wall {time.time()-t:.1f}s, core seconds each min {min(cpu):.1f} mean {sum(cpu)/n:.1f} max {max(cpu):.1f}, "
            f"peak memory each {max(r[1] for r in R):.2f} GB{', FAILED ' + str(bad) if bad else ''} || {tail(name, 0)}")
    print(line, flush=True); open(f"{TS}/bench.txt", "a").write(line + "\n")
os.makedirs(TS, exist_ok=True)
for f in glob.glob(HERE + "/*"):
    if os.path.isfile(f) and not os.path.exists(f"{TS}/{os.path.basename(f)}") or f.endswith(".py"): shutil.copy(f, TS)
if sys.argv[1] == "alone":
    for name in (sys.argv[2].split(",") if len(sys.argv) > 2 else PIECE): run(name, 1)
else: run(sys.argv[2], int(sys.argv[3]))
