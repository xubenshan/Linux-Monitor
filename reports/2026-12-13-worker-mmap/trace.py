"""Capture only the two device lifetimes. Do not publish raw process traces."""
from concurrent import futures
from pathlib import Path
import os
import re
import subprocess as sp

import live

devices = ["/dev/cpu_stat_monitor", "/dev/cpu_softirq_monitor"]


def trace(mode, args, expected):
    path = ".work/"+mode+".trace"
    cmd = ["strace", "-f", "-yy", "-e", "trace=openat,mmap,munmap,close", "-o", path]
    env = dict(os.environ)
    env.pop("MONITOR_PROCFS", None)
    if mode == "proc":
        env["MONITOR_PROCFS"] = "1"
    with open(".work/"+mode+".out", "w") as f:
        result = sp.run(cmd+args, env=env, stdout=f, stderr=sp.STDOUT, timeout=15)
    assert result.returncode == 0, (mode, result.returncode)
    active = {}
    events = {d: [] for d in devices}
    for line in Path(path).read_text().splitlines():
        device = next((d for d in devices if d in line), None)
        if device:
            call = re.search(r"(openat|mmap|close)\(", line)[1]
            if call == "mmap":
                address = re.search(r" = (0x[0-9a-f]+)$", line)[1]
                active[address] = device
                assert "PROT_READ, MAP_SHARED" in line
            else:
                assert " = -1" not in line
        else:
            unmap = re.search(r"munmap\((0x[0-9a-f]+), \d+\)\s+= 0", line)
            if not unmap or unmap[1] not in active:
                continue
            device = active.pop(unmap[1])
            call = "munmap"
        events[device].append(call)
        print(mode, device, re.sub(r"0x[0-9a-f]+", "<addr>", line.split(maxsplit=1)[1].replace(os.getcwd(), "test-dir")))
    for device, calls in events.items():
        print(mode, device, len(calls), "calls")
        assert calls == ["openat", "mmap", "munmap", "close"] * expected, calls
    assert not active


for mode, count in [("old", 6), ("reuse", 1), ("proc", 0)]:
    trace(mode, [".work/"+("reuse" if mode == "proc" else mode), "0", "6", "0"], count)
server = live.grpc.server(futures.ThreadPoolExecutor(max_workers=1))
sink = live.Sink("worker")
live.rpc.add_GrpcManagerServicer_to_server(sink, server)
port = server.add_insecure_port("127.0.0.1:0")
server.start()
try:
    trace("worker", ["timeout", "--preserve-status", "5", ".work/build/worker/worker",
                     f"127.0.0.1:{port}", "1"], 1)
    print("Worker RPCs:", sink.seq)
    assert sink.seq >= 4
finally:
    server.stop(0).wait()
