"""Capture a 30s subwindow of each 60s process benchmark, after warmup."""
import csv
from pathlib import Path
import sys
import time


def targets():
    found = {}
    for path in Path("/proc").glob("[0-9]*"):
        try:
            if (path/"cwd").resolve() != Path.cwd():
                continue
            args = (path/"cmdline").read_bytes().split(b"\0")
            if args[0] not in (b".work/old", b".work/reuse") or args[1] == b"0":
                continue
            env = (path/"environ").read_bytes().split(b"\0")
            mode = "proc" if b"MONITOR_PROCFS=1" in env else Path(args[0].decode()).name
            found[mode, int(args[1])] = path
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            continue
    return found


scene = sys.argv[1]
group = targets()
assert len(group) == 9, group
start = time.monotonic()
with open("raw/"+scene+"-rss.csv", "w") as f:
    w = csv.writer(f)
    w.writerow(["mode", "period_s", "elapsed_s", "rss_kib"])
    for i in range(30):
        time.sleep(max(0, start+i-time.monotonic()))
        for (mode, period), path in group.items():
            rss = next(int(line.split()[1]) for line in (path/"smaps_rollup").read_text().splitlines()
                       if line.startswith("Rss:"))
            w.writerow([mode, period, round(time.monotonic()-start, 6), rss])
        f.flush()
