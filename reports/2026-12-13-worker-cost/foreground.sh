#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test ! -e .work/trace
grep -q '^trace stopped' .work/modules.log
test ! -e raw/resources.csv
python3 -u worker.py --smoke 2>&1 | tee logs/smoke.log
python3 -u worker.py 2>&1 | tee logs/worker.log
