#!/bin/sh
# Only study.py writes records in this experiment's folder.
set -eu
dune build bin/e1_chain.exe
exec python3 -B runs/e1-clock/study.py "$@"
