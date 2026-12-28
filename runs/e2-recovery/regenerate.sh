#!/bin/sh
# Only study.py writes records in this experiment's folder.
set -eu
dune build bin/e2.exe bin/e2_recovery.exe
exec python3 -B runs/e2-recovery/study.py "$@"
