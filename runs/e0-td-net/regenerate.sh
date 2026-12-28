#!/bin/sh
# Run from the exclusive checkout root. Only table.py writes records.
set -eu
dune build -j 1 td_net/e0_td_net.exe
exec python3 runs/e0-td-net/table.py "$@"
