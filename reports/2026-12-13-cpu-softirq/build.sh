#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p .work
g++ -std=c++17 -O3 -DNDEBUG -Wall -Wextra -Wpedantic -I../../worker/include collect.cpp -o .work/collect
