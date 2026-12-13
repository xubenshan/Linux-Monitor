#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
d="$PWD/.work/boundary"
mkdir -p "$d"
cat > "$d/Makefile" <<'EOF'
obj-m += boundary.o
CFLAGS_REMOVE_boundary.o += $(CC_FLAGS_FTRACE)
EOF
{
  printf '#include <linux/kernel.h>\n#include <linux/math64.h>\n#include <linux/jiffies.h>\n'
  sed -n '/^static inline u64 nsec_to_jiffies(/,/^}/p; /^static inline u64 cpu_usec_to_ticks(/,/^}/p' \
    ../../worker/src/kmod/cpu_stat_collector.c
  echo 'u64 calc_us(u64 us); u64 calc_us(u64 us){return cpu_usec_to_ticks(us);}'
  echo 'u64 calc_ns(u64 ns); u64 calc_ns(u64 ns){return nsec_to_jiffies(ns);}'
} > "$d/boundary.c"
make -C "/lib/modules/$(uname -r)/build" M="$d" boundary.o
test -z "$(nm -u "$d/boundary.o")"
hz=$(sed -n 's/^CONFIG_HZ=//p' "/boot/config-$(uname -r)")
g++ -std=c++17 -no-pie boundary.cpp "$d/boundary.o" -o "$d/test"
"$d/test" "$hz" > raw/boundary.csv
