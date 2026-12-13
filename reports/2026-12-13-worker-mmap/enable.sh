#!/usr/bin/env bash
# Run from the VM console. The caller owns the log, not root.
set -euo pipefail
cd "$(dirname "$0")"
if [[ $EUID != 0 ]]; then
  sudo bash ./enable.sh 2>&1 | tee .work/modules.log
  exit
fi
[[ -n ${SUDO_USER:-} && $SUDO_USER != root && ! -e .work/stop ]]
for m in cpu_stat_collector softirq_collector; do
  [[ ! -d /sys/module/$m && -f .work/kmod/$m.ko ]] || exit 1
done
loaded=()
cleanup() {
  set +e
  for ((i=${#loaded[@]}-1;i>=0;i--)); do
    for n in {1..15}; do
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
  echo "loaded $m version $(cat "/sys/module/$m/version")"
done
udevadm settle --timeout=5
for d in /dev/cpu_stat_monitor /dev/cpu_softirq_monitor; do
  [[ -c $d && ! -L $d ]]
  setfacl -m "u:$SUDO_USER:r" "$d"
done
echo "ready $(date -Is); auto unload on .work/stop or in 25 minutes"
while ((SECONDS<1500)) && [[ ! -f .work/stop ]]; do sleep 1; done
