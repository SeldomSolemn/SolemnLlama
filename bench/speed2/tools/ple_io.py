#!/usr/bin/env python3
"""ple_io.py <per_layer_token_embd gguf> [rows per batch=64] [batches=200]
How long the n-gram table rows of one decode pass take to come off the disk, read the way llama.cpp reads them
(mmap, madvise(WILLNEED) on every row, then touch every row), against other ways of issuing the same reads.
Rows are picked at random, so they are not in the page cache. Row = 136 bytes (Q8_0, 128 values)."""
import mmap, os, random, sys, time, statistics, concurrent.futures as cf
path = sys.argv[1]; nrow = int(sys.argv[2]) if len(sys.argv) > 2 else 64; nb = int(sys.argv[3]) if len(sys.argv) > 3 else 200
size = os.path.getsize(path); ROW = 136; PAGE = 4096; base = 1 << 20   # skip the header
rnd = random.Random(int(time.time()))
def offs(): return [base + rnd.randrange((size - base - ROW) // ROW) * ROW for _ in range(nrow)]
def stat(name, ts):
    ts.sort(); print(f"{name:44s} median {statistics.median(ts)*1e3:6.2f} ms  p10 {ts[len(ts)//10]*1e3:6.2f}  p90 {ts[len(ts)*9//10]*1e3:6.2f}  per {nrow} rows", flush=True)
fd = os.open(path, os.O_RDONLY); mm = mmap.mmap(fd, 0, prot=mmap.PROT_READ)
ts = []
for _ in range(nb):
    o = offs(); t = time.perf_counter()
    for x in o: mm.madvise(mmap.MADV_WILLNEED, x & ~(PAGE - 1), PAGE if (x % PAGE) + ROW <= PAGE else 2 * PAGE)
    for x in o: mm[x:x + ROW]
    ts.append(time.perf_counter() - t)
stat("mmap, WILLNEED all rows, then touch (now)", ts)
ts = []
for _ in range(nb):
    o = offs(); t = time.perf_counter()
    for x in o: mm[x:x + ROW]
    ts.append(time.perf_counter() - t)
stat("mmap, touch one by one (no prefetch)", ts)
ex = cf.ThreadPoolExecutor(16)
ts = []
for _ in range(nb):
    o = offs(); t = time.perf_counter()
    list(ex.map(lambda x: os.pread(fd, ROW, x), o))
    ts.append(time.perf_counter() - t)
stat("pread, 16 threads, page cache", ts)
try:
    fdd = os.open(path, os.O_RDONLY | os.O_DIRECT)
    bufs = [mmap.mmap(-1, 2 * PAGE) for _ in range(16)]
    import threading; tl = threading.local(); it = iter(bufs); lk = threading.Lock()
    def rd(x):
        if not hasattr(tl, 'b'):
            with lk: tl.b = next(it)
        a = x & ~(PAGE - 1); os.preadv(fdd, [tl.b], a)
    ts = []
    for _ in range(nb):
        o = offs(); t = time.perf_counter(); list(ex.map(rd, o)); ts.append(time.perf_counter() - t)
    stat("pread O_DIRECT, 16 threads", ts)
    ts = []
    for _ in range(nb * 4):
        x = offs()[0]; t = time.perf_counter(); rd(x); ts.append(time.perf_counter() - t)
    ts.sort(); print(f"{'single O_DIRECT 4K read':44s} median {statistics.median(ts)*1e6:6.0f} us  p90 {ts[len(ts)*9//10]*1e6:6.0f} us")
except OSError as e: print("O_DIRECT not usable:", e)
