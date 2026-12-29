#!/bin/sh
# Only study.py writes records in this experiment's folder.
set -eu
dune build bin/e2.exe bin/e2_recovery.exe bin/e2_grouping.exe
exec python3 -B runs/e2-grouping/study.py "$@"
