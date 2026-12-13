#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .work/py
protoc -I ../../proto -I /usr/include --python_out=.work/py --grpc_out=.work/py \
  --plugin=protoc-gen-grpc=/usr/bin/grpc_python_plugin ../../proto/*.proto
python3 live.py idle
taskset -c 3-5 stress --cpu 3 --timeout 45s &
load=$!
sleep 2
python3 live.py load
kill -0 "$load"
wait "$load"
