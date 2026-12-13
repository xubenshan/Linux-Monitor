#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
base=28ff65d8be9ed65f0bdf0e92e67ea08bc9b3184b
git -C ../.. archive "$base" worker/include worker/src/monitor | tar -x -C .work
for mode in old reuse; do
  src=../..
  if [[ $mode == old ]]; then src=.work; fi
  g++ -std=gnu++17 -pthread -O3 -DNDEBUG -I"$src/worker/include" -I.work/build/proto \
    bench.cpp "$src"/worker/src/monitor/cpu_{stat,softirq}_monitor.cpp \
    .work/build/proto/libmonitor_proto.a $(pkg-config --libs grpc++ protobuf) -o .work/"$mode"
done
