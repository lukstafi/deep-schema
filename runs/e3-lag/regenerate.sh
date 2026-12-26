#!/bin/sh
# Run from a clean checkout root. See table.py for outputs and recovery.
set -eu
dune build bin/e3_lag.exe
python3 runs/e3-lag/table.py "$(git rev-parse HEAD)" "$@"
