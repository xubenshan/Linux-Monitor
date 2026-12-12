import json
import re
import struct
from pathlib import Path
from statistics import mean

BASE = Path(__file__).resolve().parent
ROOT = BASE / "results"
ENV = json.loads((ROOT / "environment.json").read_text())
HZ = ENV["hz"]

def latency_ms(metric, wrk):
    number, unit = re.search(metric + r"\s+([\d.]+)(us|ms|s)", wrk).groups()
    return float(number) * {"us": .001, "ms": 1, "s": 1000}[unit]

def ip_totals(path):
    import csv
    with path.open() as file:
        lengths = [int(row["ipv4_bytes"]) for row in csv.DictReader(file)]
    return sum(lengths), len(lengths)

def delta(samples, field):
    return samples[-1][field] - samples[0][field]

runs = []
for folder in sorted(ROOT.glob("r[1-3]-*")):
    source = json.loads((folder / "samples.json").read_text())
    samples = source["samples"]
    elapsed = samples[-1]["monotonic"] - samples[0]["monotonic"]
    assert 39.9 <= elapsed < 40.2
    wrk = (folder / "wrk.txt").read_text()
    assert "Socket errors:" not in wrk and "Non-2xx or 3xx" not in wrk, wrk
    nbytes, packets = ip_totals(folder / "packet-lengths.csv")
    assert "0 packets dropped by kernel" in (folder / "tcpdump.txt").read_text()
    cpu = [b - a for a, b in zip(samples[0]["cpu"], samples[-1]["cpu"])]
    result = {
        "round": int(folder.name[1]),
        "mode": folder.name[3:],
        "elapsed_s": elapsed,
        "qps": float(re.search(r"Requests/sec:\s+([\d.]+)", wrk).group(1)),
        "average_latency_ms": latency_ms("Latency", wrk),
        "p99_ms": latency_ms("99%", wrk),
        "p90_ms": latency_ms("90%", wrk),
        "whole_vm_busy_pct": (sum(cpu) - cpu[3] - cpu[4]) / sum(cpu) * 100,
        "whole_vm_softirq_pct": cpu[6] / sum(cpu) * 100,
        "grpc_ipv4_bytes": nbytes,
        "grpc_packets": packets,
        "grpc_ipv4_Bps": nbytes / elapsed,
        "db_rows": source["db_rows_in_period"],
        "processes": {},
    }
    for name in source["pids"]:
        seq = [row["processes"][name] for row in samples]
        result["processes"][name] = {
            "cpu_pct_one_core": delta(seq, "ticks") / HZ / elapsed * 100,
            "cpu_peak_one_second_pct": max(
                (b["ticks"] - a["ticks"]) / HZ / (stb["monotonic"] - sta["monotonic"]) * 100
                for a, b, sta, stb in zip(seq, seq[1:], samples, samples[1:])
            ),
            "rss_mib": mean(row["rss_bytes"] for row in seq) / 2**20,
            "rss_peak_mib": max(row["rss_bytes"] for row in seq) / 2**20,
            "read_kibps": delta(seq, "disk_read_bytes") / elapsed / 1024,
            "write_kibps": delta(seq, "disk_write_bytes") / elapsed / 1024,
        }
    if result["mode"] == "on":
        logs = (folder / "monitor-journal.txt").read_text()
        bench = [[float(v) for v in row.split(",")]
                 for row in re.findall(r": BENCH,([\d.,eE+-]+)", logs)]
        assert bench and all(v[-1] == 1 for v in bench), bench
        result["pushes"] = len(bench)
        result["collection_ms"] = mean(v[0] for v in bench) / 1000
        result["protobuf_bytes"] = mean(v[2] for v in bench)
        result["rpc_ms"] = mean(v[3] for v in bench) / 1000
        db = re.findall(r": BENCH_DB_US,([\d.eE+-]+)", logs)
        if db:
            result["db_ms"] = mean(float(v) for v in db) / 1000
        assert nbytes > 0
    else:
        assert not nbytes
    runs.append(result)

assert len(runs) == 6
assert all(json.loads((ROOT / "service-restoration.json").read_text()).values())
summary = {}
for mode in ("off", "on"):
    group = [row for row in runs if row["mode"] == mode]
    summary[mode] = {}
    for field, value in group[0].items():
        if field != "round" and isinstance(value, (int, float)) and all(field in r for r in group):
            vals = [r[field] for r in group]
            summary[mode][field] = {"mean": mean(vals), "min": min(vals), "max": max(vals)}
    summary[mode]["processes"] = {
        label: {
            field: {"mean": mean(row["processes"][label][field] for row in group),
                    "peak": max(row["processes"][label][field] for row in group)}
            for field in group[0]["processes"][label]
        } for label in group[0]["processes"]
    }

for field in ["qps", "average_latency_ms", "p99_ms", "whole_vm_busy_pct"]:
    off, on = (summary[mode][field]["mean"] for mode in ("off", "on"))
    summary[field + "_difference"] = on - off
    summary[field + "_relative_change_pct"] = (on / off - 1) * 100
(ROOT / "analysis.json").write_text(json.dumps({"runs": runs, "summary": summary}, indent=2))
print(json.dumps(summary, indent=2))
