#!/usr/bin/env bash
# Start in a fresh copy of the report directory, after build.sh and enable.sh.
set -euo pipefail
cd "$(dirname "$0")"
test -r /dev/cpu_stat_monitor && test -r /dev/cpu_softirq_monitor
test "$(cat /sys/module/cpu_stat_collector/version)" = 1.1
test ! -e raw/timings.csv || { echo "Use a fresh output directory" >&2; exit 1; }
trap 'touch .work/stop' EXIT
bash boundary.sh 2>&1 | tee logs/boundary.log
bash live.sh 2>&1 | tee logs/live.log
bash compile.sh
python3 bench.py 2>&1 | tee logs/bench.log &
runner=$!
for scene in idle load; do
  if [[ $scene == idle ]]; then marker="'load', 'reuse', 0, 3"; else marker="'idle', 'proc', 10, 1"; fi
  until grep -q "$marker" logs/bench.log 2>/dev/null; do
    kill -0 "$runner"
    sleep 1
  done
  sleep 12
  python3 rss.py "$scene"
done
wait "$runner"
python3 trace.py 2>&1 | tee logs/trace.log
bash restart.sh 2>&1 | tee logs/restart.log
g++ -std=c++17 -Wall -Wextra -I../../worker/include mapping_test.cpp -o .work/mapping_test
.work/mapping_test 2>&1 | tee logs/mapping.log
python3 analyze.py | tee logs/analysis.log
