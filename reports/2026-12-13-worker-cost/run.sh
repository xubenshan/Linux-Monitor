#!/usr/bin/env bash
# Use a new report directory. Run after build.sh, then enable.sh in another terminal.
set -euo pipefail
cd "$(dirname "$0")"
test ! -e raw/resources.csv && test ! -e raw/callbacks.csv || exit 1
grep -q '^ready ' .work/modules.log
trap 'touch .work/stop' EXIT
sha256sum -c logs/build.sha256
python3 memory.py | tee logs/memory.log
python3 background.py 2>&1 | sed -uE 's/0x[[:xdigit:]]{8,}/<address>/g' | tee logs/background.log
bash foreground.sh || grep -q "^inspect invalid groups" logs/worker.log
bash repeat.sh
python3 -u retry.py 2>&1 | tee logs/retry.log
python3 analyze.py | tee logs/analysis.log
find raw -type f -name "*.csv" | LC_ALL=C sort | xargs sha256sum > raw.sha256
