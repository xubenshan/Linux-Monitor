#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
obj=.work/build/worker/CMakeFiles/worker.dir/src/monitor
g++ -std=c++17 -I../../worker/include -I.work/build/proto restart.cpp \
  "$obj"/cpu_{stat,softirq}_monitor.cpp.o .work/build/proto/libmonitor_proto.a \
  $(pkg-config --libs grpc++ protobuf) -o .work/restart
env -u MONITOR_PROCFS .work/restart
