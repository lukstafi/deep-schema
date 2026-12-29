#!/bin/sh
# Only study.py writes records in this experiment's folder.
set -eu
# The study runs the program under _build, so build it there.
unset DUNE_BUILD_DIR
dune build bin/e2.exe
exec python3 -B runs/e2-clock/study.py "$@"
