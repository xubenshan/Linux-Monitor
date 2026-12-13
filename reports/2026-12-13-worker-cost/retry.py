"""Repeat the complete six-process batch of any incomplete matched pair once."""
import csv
from pathlib import Path
import time
from worker import load, measure, seconds
from analyze import read, where

assert not Path(".work/trace").exists()
assert "trace stopped" in Path(".work/modules.log").read_text()
records = read("rpc")
repeat = set()
for scene in ("idle", "load"):
    for run in range(1, 5):
        for period in (1, 2, 10):
            for mode in "AC":
                rows = where(records, scene=scene, run=run, period=period, mode=mode, measured=1)
                if (len(rows) != seconds//period or
                        any(r["valid"] != "1" or r["ok"] != "1" or float(r["timer"]) <= 0
                            for r in rows)):
                    repeat.add((scene, run))
if not repeat:
    print("All primary pairs complete")
    raise SystemExit(0)
folder = "raw/retry"
Path(folder).mkdir()
files = {k: open(f"{folder}/{k}.csv", "x") for k in ["rpc", "resources", "mappings"]}
writers = {k: csv.writer(f) for k, f in files.items()}
for k in writers:
    with open(f"raw/{k}.csv") as src:
        writers[k].writerow(next(csv.reader(src)))
for scene, run in sorted(repeat):
    print(time.strftime("%FT%T%z"), "retry", scene, run, flush=True)
    with load(scene, 100):
        ok = measure(scene, run, writers, folder, False)
        print("complete batch", ok, flush=True)
    for f in files.values():
        f.flush()
for f in files.values():
    f.close()
