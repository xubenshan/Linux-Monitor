#!/usr/bin/env bash
# Run in the foreground via sudo. Load only the two project modules built from the recorded revision.
set -euo pipefail
cd "$(dirname "$0")"
[[ $EUID = 0 && -n ${SUDO_USER:-} && $SUDO_USER != root ]]
for m in cpu_stat_collector softirq_collector; do
  [[ ! -d /sys/module/$m && -f .work/kmod/$m.ko ]] || { echo "refuse: $m already loaded or file missing"; exit 1; }
done
[[ ! -e .work/stop && ! -e .work/trace ]]
loaded=()
tracer=
stoptrace(){
 if [[ -n $tracer ]]; then
   kill -INT "$tracer" 2>/dev/null || :
   wait "$tracer" || :
   tracer=
   echo "trace stopped"
 fi
}
cleanup(){
 set +e
 stoptrace
 for ((i=${#loaded[@]}-1;i>=0;i--)); do
   for try in {1..15}; do
     if rmmod "${loaded[i]}"; then echo "unloaded ${loaded[i]}"; break; fi
     sleep 1
   done
 done
 echo "finish $(date -Is)"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP
for m in cpu_stat_collector softirq_collector; do
  insmod ".work/kmod/$m.ko"
  loaded+=("$m")
  echo "loaded $m version $(cat /sys/module/$m/version)"
  awk -v m="$m" '$1==m {print "module_bytes,"$1","$2}' /proc/modules
done
udevadm settle --timeout=5 || true
for d in /dev/cpu_stat_monitor /dev/cpu_softirq_monitor; do
  [[ -c $d && ! -L $d ]]
  setfacl -m "u:$SUDO_USER:r" "$d"
done
cat /proc/sys/kernel/tainted | sed "s/^/taint=/"
echo "ready $(date -Is); automatic shutdown on .work/stop or after 30 minutes"
trace(){
 local a b
 a=$(awk '$3=="timer_callback" && $4=="[cpu_stat_collector]" {print $1}' /proc/kallsyms)
 b=$(awk '$3=="timer_callback" && $4=="[softirq_collector]" {print $1}' /proc/kallsyms)
 [[ $a =~ ^[0-9a-f]{16}$ && $b =~ ^[0-9a-f]{16}$ && $a != "$b" ]] || { echo 'timer symbols unavailable'; return; }
 bpftrace -q -B line -e "
 tracepoint:timer:hrtimer_expire_entry
 / (uint64)args->function == 0x$a || (uint64)args->function == 0x$b /
 { @kind[cpu] = (uint64)args->function == 0x$a ? 1 : 2;
   @timer[cpu] = (uint64)args->hrtimer; @start[cpu] = nsecs; }
 tracepoint:timer:hrtimer_expire_exit
 / @start[cpu] && (uint64)args->hrtimer == @timer[cpu] /
 { \$end = nsecs; printf(\"callback,%llu,%d,%lld,%llu\\n\", @start[cpu],cpu,@kind[cpu],\$end-@start[cpu]);
   delete(@start[cpu]); delete(@kind[cpu]); delete(@timer[cpu]); }
 END {clear(@start);clear(@kind);clear(@timer);}" &
 tracer=$!
}
while ((SECONDS<1800)) && [[ ! -f .work/stop ]]; do
 if [[ -f .work/trace ]]; then
    if [[ -z $tracer ]]; then trace; fi
 else stoptrace
 fi
 sleep 0.5
done
