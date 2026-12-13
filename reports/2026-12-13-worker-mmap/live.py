"""Run real Workers against two loopback-only gRPC sinks, without a database."""
import csv
import json
import mmap
import os
from concurrent import futures
from pathlib import Path
import struct
import subprocess as sp
import sys
import time

import grpc
from google.protobuf.empty_pb2 import Empty
sys.path.insert(0, ".work/py")
import monitor_info_pb2_grpc as rpc

cores = sorted(os.sched_getaffinity(0))
assert cores == list(range(6))
names = [f"cpu{i}" for i in cores]
frames = []
start = time.monotonic() + 3.5


class Sink(rpc.GrpcManagerServicer):
    def __init__(self, mode):
        self.mode = mode
        self.seq = 0

    def SetMonitorInfo(self, req, context):
        busy = {c.cpu_name: c.cpu_percent for c in req.cpu_stat}
        irq = req.soft_irq
        frames.append([self.mode, self.seq, round(time.monotonic()-start, 6),
                       len(req.cpu_stat), len(irq),
                       int(sorted(x.cpu.lower() for x in irq) == names),
                       *(busy.get(key) for key in ["cpu", *names]),
                       *(sum(getattr(x, key) for x in irq)
                         for key in ("timer", "net_rx", "sched", "rcu"))])
        self.seq += 1
        return Empty()


def run(scene):
    seconds = 36
    servers, children, samples = [], [], []
    device = "/dev/cpu_stat_monitor"
    with open(device, "rb") as fd, mmap.mmap(fd.fileno(), 128*96, prot=mmap.PROT_READ) as data:
        try:
            for mode in ("reuse", "proc"):
                server = grpc.server(futures.ThreadPoolExecutor(max_workers=1))
                rpc.add_GrpcManagerServicer_to_server(Sink(mode), server)
                port = server.add_insecure_port("127.0.0.1:0")
                server.start()
                servers.append(server)
                env = dict(os.environ)
                env.pop("MONITOR_PROCFS", None)
                if mode == "proc":
                    env["MONITOR_PROCFS"] = "1"
                with open(f".work/{scene}-{mode}.log", "w") as log:
                    children.append(sp.Popen([".work/build/worker/worker",
                                              f"127.0.0.1:{port}", "1"],
                                             env=env, stdout=log, stderr=sp.STDOUT))
            # First 3.5 seconds of RPCs are warmup.
            time.sleep(max(0, start-time.monotonic()))
            mp = sp.Popen(["mpstat", "-o", "JSON", "1", str(seconds)], stdout=sp.PIPE)
            for i in range(1, seconds+1):
                time.sleep(max(0, start+i-time.monotonic()))
                proc = Path("/proc/stat").read_text().splitlines()[1:7]
                for j, line in enumerate(proc):
                    label, *nums = line.split()
                    row = struct.unpack_from("=16s10Q", data, 96*j)
                    assert label == row[0].rstrip(b"\0").decode() == names[j]
                    samples.append([i, label, row[4], int(nums[3]), row[5], int(nums[4])])
            stats = json.loads(mp.communicate(timeout=5)[0])["sysstat"]["hosts"][0]
            assert mp.returncode == 0
        finally:
            for p in children:
                p.terminate()
            for p in children:
                print(scene, "Worker exit", p.wait(timeout=10))
            for server in servers:
                server.stop(0).wait()
    with open(f"raw/{scene}-rpc.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["mode", "seq", "elapsed_s", "cpu_rows", "irq_rows", "irq_names_ok",
                    "busy", *names, "timer", "net_rx", "sched", "rcu"])
        w.writerows(frames)
    with open(f"raw/{scene}-counters.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["seq", "core", "idle_k", "idle_proc", "iowait_k", "iowait_proc"])
        w.writerows(samples)
    with open(f"raw/{scene}-mpstat.csv", "w") as f:
        w = csv.writer(f)
        w.writerow(["seq", "idle", "iowait", "busy"])
        for i, stat in enumerate(stats["statistics"], 1):
            cpu = stat["cpu-load"][0]
            w.writerow([i, cpu["idle"], cpu["iowait"], round(100-cpu["idle"]-cpu["iowait"], 2)])
    print(scene, len(frames), "RPCs", len(samples), "core samples")
    assert all(p.returncode == 0 for p in children)


if __name__ == "__main__":
    run(sys.argv[1])
