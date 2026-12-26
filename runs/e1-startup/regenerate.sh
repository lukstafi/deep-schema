#!/bin/sh
# Fixed outputs and restart boundary are described in table.py.
set -eu
dune build bin/e1_chain.exe
nice -n 15 python3 runs/e1-startup/table.py "$@"
