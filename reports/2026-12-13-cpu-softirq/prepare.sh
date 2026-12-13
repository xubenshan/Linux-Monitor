#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .work/kmod logs raw
src=../../worker/src/kmod
{
date -Is
git rev-parse HEAD
grep '^PRETTY_NAME=' /etc/os-release
uname -smr
for f in online possible; do echo "$f $(cat /sys/devices/system/cpu/$f)"; done
echo nproc=$(nproc) CLK_TCK=$(getconf CLK_TCK) pagesize=$(getconf PAGESIZE)
grep MemTotal /proc/meminfo
grep '^CONFIG_HZ=' /boot/config-$(uname -r)
g++ --version | head -1
mpstat -V
stress --version
command -v stress-ng || echo "stress-ng absent"
bpftrace --version
for mod in cpu_stat_collector softirq_collector; do
  if test -d "/sys/module/$mod"; then echo "$mod loaded"; else echo "$mod absent"; fi
  if [[ -e "$src/$mod.ko" ]]; then echo "previous $mod $(modinfo -F vermagic "$src/$mod.ko")"; fi
done
echo "tainted=$(cat /proc/sys/kernel/tainted)"
sha256sum "$src"/*collector.c ../../worker/src/monitor/cpu_{stat,softirq}_monitor.cpp ../../worker/include/monitor/monitor_structs.h
} >logs/environment.txt 2>&1
cp "$src"/{Makefile,cpu_stat_collector.c,softirq_collector.c} .work/kmod/
make -C .work/kmod -j2 2>&1 | sed "s|$PWD|REPORT|g" >logs/kbuild.log
for f in .work/kmod/*.ko; do
 v=$(modinfo -F vermagic "$f")
 echo "$f $v" >>logs/kbuild.log
 test "${v%% *}" = "$(uname -r)"
done
sha256sum .work/kmod/*.ko >>logs/kbuild.log
