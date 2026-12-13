#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test ! -e /dev/cpu_stat_monitor && test ! -e /dev/cpu_softirq_monitor
rc=0
env -u MONITOR_PROCFS .work/reuse 0 3 1 || rc=$?
echo "without devices: rc=$rc (expected 3)"
test "$rc" = 3
MONITOR_PROCFS=1 .work/reuse 1 3 1
echo "procfs after unload: PASS"
