#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
"${PYTHON:-python3}" -m venv .venv
pip_options=()
if [[ -d wheelhouse ]]; then
    sha256sum --check --quiet scripts/wheels.sha256
    pip_options+=(--no-index --find-links wheelhouse)
fi
.venv/bin/python -m pip install --disable-pip-version-check "${pip_options[@]}" -r requirements.lock
.venv/bin/python scripts/assets.py
mkdir -p build
libdir=$(.venv/bin/python -c 'import pathlib,onnxruntime; print(pathlib.Path(onnxruntime.__file__).parent/"capi")')
ln -sfn "$libdir/libonnxruntime.so.1.22.1" build/libonnxruntime.so.1
g++ -std=c++17 -O2 -g -Wall -Wextra -Wpedantic -pthread -Iassets/include native/worker.cpp build/libonnxruntime.so.1 -Wl,-rpath,'$ORIGIN' -o build/worker
