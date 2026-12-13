"""Isolate timer callbacks from Worker CPU measurements."""
import csv
import os
from pathlib import Path
import signal
import subprocess
import time
from contextlib import contextmanager

log = Path(".work/modules.log")
flag = Path(".work/trace")


@contextmanager
def load(scene, limit):
    child = None
    try:
        if scene == "load":
            child = subprocess.Popen(["taskset", "-c", "3-5", "stress", "--cpu",
                                      "3", "--timeout", str(limit)], start_new_session=True)
        time.sleep(3)
        yield
        if child is not None and child.poll() is not None:
            raise RuntimeError("load generator exited early")
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            child.wait()


def capture(recheck=False):
    assert log.exists() and "ready " in log.read_text()
    assert not flag.exists()
    offset = log.stat().st_size
    windows = []
    try:
        flag.touch()
        for _ in range(30):
            if log.read_text()[offset:].count("callback,") >= 6:
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("timer trace unavailable")
        scenes = ["load", "idle", "idle", "load"] if recheck else ["idle", "load"]
        for scene in scenes:
            with load(scene, 110):
                begin = time.monotonic_ns()
                print(scene, "begin", begin, flush=True)
                time.sleep(60 if recheck else 90)
                windows.append((scene, begin, time.monotonic_ns()))
                print(scene, "end", windows[-1][2], flush=True)
        time.sleep(1.1)
    finally:
        flag.unlink(missing_ok=True)
    for _ in range(20):
        if "trace stopped" in log.read_text()[offset:]:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError("trace still active")
    suffix = "-repeat" if recheck else ""
    with open("raw/windows"+suffix+".csv", "x") as f:
        w = csv.writer(f)
        w.writerow(["scene", "begin_ns", "end_ns"])
        w.writerows(windows)
    with open("raw/callbacks"+suffix+".csv", "x") as f:
        w = csv.writer(f)
        w.writerow(["scene", "start_ns", "core", "kind", "duration_ns"])
        for line in log.read_text()[offset:].splitlines():
            if not line.startswith("callback,"):
                print(line)
                continue
            t, core, kind, ns = map(int, line.split(",")[1:])
            for scene, start, end in windows:
                if start <= t < end:
                    w.writerow([scene, t, core, {1: "cpu", 2: "softirq"}[kind], ns])


if __name__ == "__main__":
    import sys
    capture("--repeat" in sys.argv)
