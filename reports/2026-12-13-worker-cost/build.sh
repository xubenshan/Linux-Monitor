#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
b="$PWD/.work"
mkdir -p "$b/kmod" logs raw
cp ../../worker/src/kmod/{Makefile,cpu_stat_collector.c,softirq_collector.c} "$b/kmod/"
make -C "$b/kmod" -j2
for f in "$b"/kmod/*.ko; do
  v=$(modinfo -F vermagic "$f")
  echo "$(basename "$f"): $v"
  test "${v%% *}" = "$(uname -r)"
done
cmake -S ../.. -B "$b/build" -DCMAKE_BUILD_TYPE=Release -DENABLE_EBPF=OFF -DBUILD_MANAGER=OFF
cmake --build "$b/build" --parallel "$(nproc)"
mkdir -p .work/py
protoc -I ../../proto -I /usr/include --python_out=.work/py --grpc_out=.work/py \
    --plugin=protoc-gen-grpc=/usr/bin/grpc_python_plugin ../../proto/*.proto
sha256sum .work/kmod/*.ko .work/build/worker/worker > logs/build.sha256
