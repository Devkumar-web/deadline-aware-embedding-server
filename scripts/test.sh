#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
g++ -std=c++17 -Wall -Wextra -fsanitize=address,undefined -fno-omit-frame-pointer tests/scheduler.cpp -o build/test-scheduler
build/test-scheduler
.venv/bin/python tests/integration.py
.venv/bin/python tests/lifecycle.py
