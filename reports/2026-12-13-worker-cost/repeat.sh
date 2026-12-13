#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
for m in cpu_stat_collector softirq_collector; do
    test "$(cat "/sys/module/$m/refcnt")" = 0
done
test ! -f raw/callbacks-repeat.csv
python3 -u background.py --repeat 2>&1 | sed -uE 's/0x[[:xdigit:]]{8,}/<address>/g' | tee logs/repeat.log
