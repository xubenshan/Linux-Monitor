"""Recompute from CSV only. No tracing permissions or running Worker needed."""
import csv
import math
from pathlib import Path
from statistics import mean, median

outdir = Path("results")
outdir.mkdir(exist_ok=True)


def read(name):
    with open("raw/"+name+".csv") as f:
        return list(csv.DictReader(f))


def write(name, rows):
    with open(outdir/(name+".csv"), "w") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def where(rows, **keys):
    return [r for r in rows if all(r[k] == str(v) for k, v in keys.items())]


def values(rows, field):
    return [float(r[field]) for r in rows]


def percentile(v, p):
    return sorted(v)[math.ceil(len(v)*p/100)-1]


def timer_cost():
    # No removal of slow callbacks. Preserve interval excursions as diagnostics.
    detail, totals = [], []
    for suffix in ("", "-repeat"):
        callbacks = read("callbacks"+suffix)
        selected = 0
        for win in read("windows"+suffix):
            scene = win["scene"]
            run = 1 + len([r for r in totals if r["scene"] == scene])
            start, end = int(win["begin_ns"]), int(win["end_ns"])
            seconds = (end-start)/1e9
            target = 60 if suffix else 90
            assert abs(seconds-target) < 1
            cost = 0
            for kind in ("cpu", "softirq"):
                rows = [r for r in where(callbacks, scene=scene, kind=kind)
                        if start <= int(r["start_ns"]) < end]
                selected += len(rows)
                times = sorted(int(r["start_ns"]) for r in rows)
                delta = [(b-a)/1e9 for a, b in zip(times, times[1:])]
                us = [int(r["duration_ns"])/1000 for r in rows]
                assert min(us) > 0 and abs(len(rows)-target) <= 1
                assert min(delta) > 0
                cost += sum(us)/seconds
                detail.append(dict(scene=scene, run=run, kind=kind, n=len(rows), seconds=seconds,
                                   mean_interval_s=mean(delta), min_interval_s=min(delta),
                                   max_interval_s=max(delta),
                                   jitter_over_100ms=sum(abs(x-1) > .1 for x in delta),
                                   mean_us=mean(us), median_us=median(us),
                                   p95_us=percentile(us, 95), max_us=max(us),
                                   cost_us_s=sum(us)/seconds))
                print(scene, run, kind, len(rows), "interval %.6f mean %.3f median %.3f p95 %.3f max %.3f"
                      % (mean(delta), mean(us), median(us), percentile(us, 95), max(us)))
            totals.append(dict(scene=scene, run=run, us_s=cost, seconds=seconds))
        assert selected == len(callbacks)
    write("timers", detail)
    write("windows", totals)
    costs = {}
    for scene in ("idle", "load"):
        rows = [r for r in totals if r["scene"] == scene]
        assert len(rows) == 3
        full = sum(r["us_s"]*r["seconds"] for r in rows)/sum(values(rows, "seconds"))
        typical = median(values(rows, "us_s"))
        costs[scene] = (full, typical)
        print(scene, "all %.4f median window %.4f us/s" % (full, typical))
    return costs


def worker_stats(prefix=""):
    samples, rpc, maps = [read(prefix+name) for name in ("resources", "rpc", "mappings")]
    runs = []
    for scene in ("idle", "load"):
        for period in (1, 2, 10):
            for run in range(1, 5):
                for mode in "AC":
                    key = dict(scene=scene, period=period, run=run, mode=mode)
                    group = where(samples, **key)
                    if prefix and not group:
                        continue
                    assert [int(r["seq"]) for r in group] == list(range(61)), key
                    cpu = [int(r["cpu_ns"]) for r in group]
                    ts = [int(r["t_ns"]) for r in group]
                    assert all(b >= a for a, b in zip(cpu, cpu[1:]))
                    seconds = (ts[-1]-ts[0])/1e9
                    assert 59.9 < seconds < 60.1
                    rate = (cpu[-1]-cpu[0])/1000/seconds
                    frames = where(rpc, **key)
                    selected = where(frames, measured=1)
                    assert len(selected) == 60//period, key
                    assert all(r["ok"] == "1" for r in frames)
                    assert all(ts[0] < int(r["t_ns"]) <= ts[-1] for r in selected)
                    valid = [r for r in selected if r["valid"] == "1" and float(r["timer"]) > 0]
                    if len(valid) != len(selected):
                        print("incomplete", prefix, key, "valid", len(valid), "of", len(selected))
                    times = [int(r["t_ns"]) for r in selected]
                    interval = (times[-1]-times[0])/1e9/(len(times)-1)
                    mappings = where(maps, **key)
                    assert len(mappings) == 4 and all(int(r["count"]) == (mode == "C")
                                                     and int(r["rss_kib"]) == 0 for r in mappings)
                    assert sum(values(mappings, "virtual_kib")) == (72 if mode == "C" else 0)
                    runs.append(dict(**key, batch="retry" if prefix else "initial", seconds=seconds,
                                     n=len(selected), valid=len(valid), interval=interval,
                                     cpu_us_s=rate, single_core_pct=rate/1e4,
                                     rss_kib=mean(values(group[1:], "rss_kib")),
                                     max_rss_kib=max(values(group[1:], "rss_kib")),
                                     pss_kib=mean(values(group[1:], "pss_kib")),
                                     private_kib=mean(values(group[1:], "private_kib")),
                                     busy=mean(values(valid, "busy")),
                                     collect_us=mean(values(selected, "collect_us")),
                                     rpc_us=mean(values(selected, "rpc_us"))))
    write("retry" if prefix else "runs", runs)
    print("observed", len(runs), "Worker runs", len(samples), "timepoints",
          len(rpc), "RPCs,", sum(r["n"] for r in runs), "measured")
    return runs


def complete_pairs(initial, extra):
    paired = []
    for scene in ("idle", "load"):
        for period in (1, 2, 10):
            for run in range(1, 5):
                def matches(row):
                    return (row["scene"], row["period"], row["run"]) == (scene, period, run)
                for source in (initial, extra):
                    pair = [r for r in source if matches(r)]
                    if len(pair) == 2 and all(r["n"] == r["valid"] for r in pair):
                        paired.extend(pair)
                        break
                else:
                    raise RuntimeError(f"no complete pair: {scene} {period} {run}")
    write("matched", paired)
    return paired


def budget(runs, costs, suffix=""):
    kernel_kib = sum(int(r["core_bytes"])+int(r["allocated_bytes"])
                     for r in read("modules"))/1024
    print("accounted kernel KiB", kernel_kib)
    detail, totals = [], []
    for scene, (bg, typical) in costs.items():
        for period in (1, 2, 10):
            key = dict(scene=scene, period=period)
            group = [r for r in runs if r["scene"] == scene and r["period"] == period]
            a, c = [[r for r in group if r["mode"] == m] for m in "AC"]
            for left, right in zip(a, c):
                assert left["run"] == right["run"]
                delta = left["cpu_us_s"]-right["cpu_us_s"]
                detail.append(dict(**key, run=left["run"], batch=left["batch"], foreground_saved_us_s=delta,
                                   callback_us_s=bg, net_saved_us_s=delta-bg,
                                   typical_saved_us_s=delta-typical,
                                   added_pss_kib=right["pss_kib"]+kernel_kib-left["pss_kib"]))
            paired = [r["net_saved_us_s"] for r in detail if r["scene"] == scene and
                      r["period"] == period]
            aa, cc = [mean(values(rows, "cpu_us_s")) for rows in [a, c]]
            row = dict(**key, a_us_s=aa, c_us_s=cc, background_us_s=bg, c_total_us_s=cc+bg,
                       a_pct=aa/1e4, c_pct=cc/1e4, c_total_pct=(cc+bg)/1e4,
                       net_saved_us_s=mean(paired), net_saved_pct=100*mean(paired)/aa,
                       min_saved=min(paired), max_saved=max(paired), median_saved=median(paired),
                       c_wins=sum(v > 0 for v in paired), kernel_kib=kernel_kib,
                       typical_background_us_s=typical, c_typical_us_s=cc+typical,
                       typical_saved_us_s=aa-cc-typical,
                       typical_wins=sum(x+bg-typical > 0 for x in paired))
            for m, rows in zip(["a", "c"], [a, c]):
                for field in ("rss_kib", "pss_kib", "private_kib", "interval", "busy",
                              "collect_us", "rpc_us"):
                    row[m+"_"+field] = mean(values(rows, field))
                row[m+"_max_rss_kib"] = max(values(rows, "max_rss_kib"))
            row["added_pss_kib"] = row["c_pss_kib"]+kernel_kib-row["a_pss_kib"]
            totals.append(row)
            print(scene, period, "A %.2f C %.2f + %.2f = %.2f saved %.2f us/s, %.2f%%" %
                  (aa, cc, bg, cc+bg, mean(paired), row["net_saved_pct"]),
                  "paired", [round(x, 2) for x in paired])
    write("paired"+suffix, detail)
    write("budget"+suffix, totals)


if __name__ == "__main__":
    costs = timer_cost()
    initial = worker_stats()
    extra = worker_stats("retry/") if Path("raw/retry").exists() else []
    print("Initial resource observations (including incomplete windows)")
    budget(initial, costs, "-initial")
    print("Complete pairs, retry only where required")
    budget(complete_pairs(initial, extra), costs)
