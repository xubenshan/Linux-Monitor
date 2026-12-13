"""Serial hot loops; concurrent fixed-rate processes in a separate window."""
import csv
import os
import subprocess as sp
import time
from contextlib import contextmanager

modes = ["old", "reuse", "proc"]


@contextmanager
def scenario(name, seconds):
    load = None
    if name == "load":
        load = sp.Popen(["taskset", "-c", "3-5", "stress", "--cpu", "3",
                         "--timeout", f"{seconds}s"], start_new_session=True)
    try:
        time.sleep(2)
        yield
        if load:
            assert load.poll() is None
    finally:
        if load and load.poll() is None:
            os.killpg(load.pid, 15)
            load.wait()


def launch(mode, period):
    env = dict(os.environ)
    env.pop("MONITOR_PROCFS", None)
    exe = mode
    if mode == "proc":
        env["MONITOR_PROCFS"] = "1"
        exe = "reuse"
    cmd = ["taskset", "-c", "1", ".work/"+exe, str(period),
           str(60//period if period else 1500), "3" if period else "100"]
    return sp.Popen(cmd, env=env, stdout=sp.PIPE, stderr=sp.PIPE, text=True)


def save(p, scene, mode, period, run):
    out, err = p.communicate(timeout=70)
    key = [scene, mode, period, run]
    for i, row in enumerate(out.splitlines(), 1):
        samples.writerow(key+[i]+row.split(","))
    print(key, "exit", p.returncode, err.strip(), flush=True)
    if p.returncode == 0:
        resources.writerow(key+err.strip().split(","))
    else:
        failures.append(key)
    f.flush()
    g.flush()


failures = []
with open("raw/timings.csv", "w") as f, open("raw/process.csv", "w") as g:
    samples, resources = csv.writer(f), csv.writer(g)
    header = ["scene", "mode", "period_s", "run"]
    samples.writerow(header+["seq", "elapsed_ns", "latency_ns", "cpu_rows", "irq_rows", "busy"])
    resources.writerow(header+["setup_ns", "cpu_ns", "wall_ns", "peak_rss_kib"])
    for scene in ("idle", "load"):
        with scenario(scene, 20):
            for i in range(3):
                for mode in modes[i:]+modes[:i]:
                    save(launch(mode, 0), scene, mode, 0, i+1)
    for scene in ("idle", "load"):
        with scenario(scene, 75):
            children = [(launch(m, t), m, t) for t in (1, 2, 10) for m in modes]
            for p, mode, period in children:
                save(p, scene, mode, period, 1)
if failures:
    raise SystemExit(f"failed groups: {failures}")
