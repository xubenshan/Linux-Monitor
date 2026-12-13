"""Offline verification. Run from the report directory with Python 3."""
import csv
import math
from statistics import mean


def read(name):
    with open("raw/"+name+".csv") as f:
        return list(csv.DictReader(f))


def select(rows, **fields):
    return [r for r in rows if all(r[k] == str(v) for k, v in fields.items())]


def numbers(rows, key):
    return [float(r[key]) for r in rows]


def stats(rows):
    v = sorted(numbers(rows, "latency_ns"))
    result = [mean(v)] + [v[math.ceil(len(v)*p/100)-1] for p in (50, 95, 99)]
    return " ".join(f"{x/1000:.4f}" for x in result)


boundary = read("boundary")
assert len(boundary) == 78 and all(r["monotonic"] == "1" and
                                    r["expected_ticks"] == r["got_ticks"] for r in boundary)
print("Boundary checks:", len(boundary))
timings, processes = read("timings"), read("process")
assert len(processes) == 36 and len(timings) == 27576
for scene in ("idle", "load"):
    print(scene)
    rpc = read(scene+"-rpc")
    ref = read(scene+"-mpstat")
    assert len(ref) == 36
    print("mpstat mean busy %", mean(numbers(ref, "busy")))
    for mode in ("reuse", "proc"):
        all_rows = select(rpc, mode=mode)
        assert all_rows[0]["cpu_rows"] == "0" and all_rows[0]["seq"] == "0"
        rows = [r for r in all_rows if 0 <= float(r["elapsed_s"]) <= 36]
        assert len(rows) == 36
        assert all(r["irq_names_ok"] == "1" and r["irq_rows"] == "6" and
                   r["cpu_rows"] == "7" and all(0 <= float(r[k]) <= 100 for k in
                   ["busy"]+[f"cpu{i}" for i in range(6)]) and float(r["timer"]) > 0 for r in rows)
        ts = numbers(rows, "elapsed_s")
        print(mode, "RPCs", len(all_rows), "in window", len(rows), "busy %",
              mean(numbers(rows, "busy")), "interval", (ts[-1]-ts[0])/(len(ts)-1))
    data = read(scene+"-counters")
    for counter in ("idle", "iowait"):
        key = counter+"_k"
        deltas = []
        for core in range(6):
            v = numbers(select(data, core="cpu"+str(core)), key)
            assert len(v) == 36
            deltas.extend(y-x for x, y in zip(v, v[1:]))
        drift_ms = max(abs(int(r[key])-10*int(r[counter+"_proc"])) for r in data)
        print(counter, "min tick", min(numbers(data, key)), "regressions",
              sum(x < 0 for x in deltas), "max abs diff ms", drift_ms)
        assert min(deltas) >= 0 and drift_ms < 1500
        if counter == "idle":
            assert min(numbers(data, key)) > 2**32/1000
    print("Hot: mode, run, mean p50 p95 p99 (us), CPU deltas")
    means = {}
    modes = ("old", "reuse", "proc")
    sub = select(timings, scene=scene)
    for mode in modes:
        group = select(sub, mode=mode, period_s=0)
        assert all(r["irq_rows"] == "6" for r in group)
        for i in (1, 2, 3, "all"):
            rows = group if i == "all" else select(group, run=i)
            assert len(rows) == (4500 if i == "all" else 1500)
            print(mode, i, stats(rows), sum(r["cpu_rows"] != "0" for r in rows))
        means[mode] = mean(numbers(group, "latency_ns"))
    for mode in ("old", "proc"):
        print("reduction vs", mode, 100*(1-means["reuse"]/means[mode]))
    rss = read(scene+"-rss")
    print("period mode n mean p50 p95 p99 (us) single_core_% mean_rss_kib max_rss_kib")
    for period in (1, 2, 10):
        for mode in modes:
            rows = select(sub, mode=mode, period_s=period)
            assert len(rows) == 60//period and all(r["cpu_rows"] == "7" and
                r["irq_rows"] == "6" and 0 <= float(r["busy"]) <= 100 for r in rows)
            p, = select(processes, scene=scene, mode=mode, period_s=period)
            memory = numbers(select(rss, mode=mode, period_s=period), "rss_kib")
            assert len(memory) == 30
            print(period, mode, len(rows), stats(rows),
                  "%.6f" % (int(p["cpu_ns"])*100/int(p["wall_ns"])), mean(memory), max(memory))
