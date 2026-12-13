"""Paired full Worker runs against a local gRPC endpoint per process."""
import concurrent.futures
import csv
import os
from pathlib import Path
import subprocess as sp
import sys
import time

import grpc
from google.protobuf.empty_pb2 import Empty
from background import load
sys.path.insert(0, ".work/py")
import monitor_info_pb2_grpc as rpc

NS = 10**9
clock = time.monotonic_ns
devices = ("/dev/cpu_stat_monitor", "/dev/cpu_softirq_monitor")
cores = {f"cpu{i}" for i in range(6)}
seconds = 60


def wait_until(target):
    time.sleep(max(0, (target-clock())/NS))


class TestWorker(rpc.GrpcManagerServicer):
    def __init__(self, scene, run, period, mode, index, folder):
        self.key = [scene, run, period, mode, index]
        self.period, self.mode = period, mode
        self.frames = []
        self.samples = []
        self.maps = []
        self.output = Path(".work") / (Path(folder).name+"-"+"-".join(map(str, self.key))+".txt")
        self.server = grpc.server(concurrent.futures.ThreadPoolExecutor(max_workers=1))
        rpc.add_GrpcManagerServicer_to_server(self, self.server)
        port = self.server.add_insecure_port("127.0.0.1:0")
        self.server.start()
        env = dict(os.environ)
        env.pop("MONITOR_VALIDATION_FILE", None)
        env.pop("MONITOR_PROCFS", None)
        if mode == "A":
            env["MONITOR_PROCFS"] = "1"
        with self.output.open("w") as log:
            self.p = sp.Popen([".work/build/worker/worker", f"127.0.0.1:{port}", str(period)],
                              env=env, stdout=log, stderr=sp.STDOUT)
        self.base = Path(f"/proc/{self.p.pid}")
        # Linux MAKE_PROCESS_CPUCLOCK(pid, CPUCLOCK_SCHED), all threads.
        self.cpu_clock = (~self.p.pid << 3) | 2

    def SetMonitorInfo(self, req, context):
        t = clock()
        cpu = {c.cpu_name: c.cpu_percent for c in req.cpu_stat}
        irq = req.soft_irq
        good = (len(req.cpu_stat) == 7 and set(cpu) == cores | {"cpu"} and
                all(0 <= x <= 100 for x in cpu.values()) and len(irq) == 6 and
                {i.cpu.lower() for i in irq} == cores)
        self.frames.append([t, len(req.cpu_stat), len(irq), cpu.get("cpu", ""),
                            sum(i.timer for i in irq), sum(i.sched for i in irq), int(good)])
        return Empty()

    def mapped(self, phase):
        stats = (self.base/"smaps").read_text().splitlines()
        for device in devices:
            hits = [i for i, line in enumerate(stats) if line.endswith(device)]
            size = rss = 0
            for i in hits:
                for line in stats[i+1:]:
                    if line.startswith("Size:"):
                        size += int(line.split()[1])
                    if line.startswith("Rss:"):
                        rss += int(line.split()[1])
                        break
            self.maps.append([phase, device, len(hits), size, rss])

    def sample(self, seq):
        t = clock()
        cpu = time.clock_gettime_ns(self.cpu_clock)
        memory = {}
        for line in (self.base/"smaps_rollup").read_text().splitlines()[1:]:
            key, value, *_ = line.split()
            memory[key[:-1]] = int(value)
        private = memory["Private_Clean"]+memory["Private_Dirty"]
        self.samples.append([seq, t, cpu, memory["Rss"], memory["Pss"], private])

    def save(self, writers):
        self.server.stop(0).wait()
        bench = [line.split(",")[1:] for line in self.output.read_text().splitlines()
                 if line.startswith("BENCH,")]
        for row in self.samples:
            writers["resources"].writerow(self.key+row)
        for row in self.maps:
            writers["mappings"].writerow(self.key+row)
        n = valid = 0
        for seq, row in enumerate(self.frames):
            in_window = self.samples[0][1] < row[0] <= self.samples[-1][1]
            fields = bench[seq] if seq < len(bench) else [""]*5
            writers["rpc"].writerow(self.key+[seq, int(in_window)]+row+fields)
            if in_window:
                n += 1
                valid += int(row[-1] and fields[-1] == "1")
        ok = (self.p.returncode == 0 and len(bench) == len(self.frames) and
              all(x[-1] == "1" for x in bench) and n == valid == seconds//self.period and
              all(row[2] == (self.mode == "C") for row in self.maps))
        print(self.key, "exit", self.p.returncode, "sent/received", len(bench), len(self.frames),
              "window/valid", n, valid, "ok", ok, flush=True)
        return ok


def measure(scene, run, writers, folder, smoke):
    group = []
    order = "AC" if run % 2 else "CA"
    periods = [1, 2, 10] if run <= 2 else [10, 2, 1]
    try:
        for period in periods:
            for mode in order:
                group.append(TestWorker(scene, run, period, mode, len(group), folder))
                time.sleep(0.14)
        time.sleep(2)
        for w in group:
            w.mapped("warm")
            if not w.frames:
                raise RuntimeError(f"no RPCs: {w.key}")
            w.start = w.frames[0][0]+int((3.55 if smoke else 10.55)*NS)
        # Offset samples from the actual first RPC of each process.
        for seq in range(seconds+1):
            for w in sorted(group, key=lambda w: w.start):
                wait_until(w.start+seq*NS)
                w.sample(seq)
        for w in group:
            w.mapped("end")
    finally:
        for w in group:
            w.p.terminate()
        for w in group:
            w.p.wait(timeout=12)
    return all([w.save(writers) for w in group])


def main(smoke):
    global seconds
    folder = ".work/smoke" if smoke else "raw"
    if smoke:
        seconds = 10
        Path(folder).mkdir(exist_ok=True)
    assert not Path(".work/trace").exists()
    assert all(os.access(d, os.R_OK) for d in devices)
    assert len(os.sched_getaffinity(0)) == 6
    headers = {
        "resources": "seq,t_ns,cpu_ns,rss_kib,pss_kib,private_kib",
        "rpc": "seq,measured,t_ns,cpu_rows,irq_rows,busy,timer,sched,valid,collect_us,serial_us,bytes,rpc_us,ok",
        "mappings": "phase,device,count,virtual_kib,rss_kib",
    }
    files = {k: open(f"{folder}/{k}.csv", "x") for k in headers}
    writers = {k: csv.writer(f) for k, f in files.items()}
    for k, header in headers.items():
        writers[k].writerow(("scene,run,period,mode,order,"+header).split(","))
    bad = []
    for run in range(1, 2 if smoke else 5):
        scenes = ["idle"] if smoke else (["idle", "load"] if run % 2 else ["load", "idle"])
        for scene in scenes:
            print(time.strftime("%FT%T%z"), scene, run, "start", flush=True)
            with load(scene, 100):
                if not measure(scene, run, writers, folder, smoke):
                    bad.append((scene, run))
            for f in files.values():
                f.flush()
    for f in files.values():
        f.close()
    if bad:
        raise SystemExit(f"inspect invalid groups {bad}")


if __name__ == "__main__":
    main("--smoke" in sys.argv)
