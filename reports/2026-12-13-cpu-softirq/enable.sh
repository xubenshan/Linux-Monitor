#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
sudo bash ./modules.sh 2>&1 | tee .work/modules.log
