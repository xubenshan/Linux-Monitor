#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
touch .work/stop
for i in {1..45}; do
    if grep -q '^finish ' .work/modules.log; then break; fi
    sleep 1
done
grep -E '^(loaded |module_bytes,|ready |trace stopped|taint=|unloaded |finish )' .work/modules.log > logs/modules.log
grep '^unloaded ' logs/modules.log
{
    date -Is
    for m in cpu_stat_collector softirq_collector; do
        test ! -e "/sys/module/$m"
        echo "$m absent"
    done
    for d in /dev/cpu_{stat,softirq}_monitor; do
        test ! -e "$d"
        echo "$d absent"
    done
    echo "taint=$(cat /proc/sys/kernel/tainted)"
} | tee logs/after.log
