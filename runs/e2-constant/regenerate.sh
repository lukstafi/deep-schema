#!/bin/sh
# Only study.py and tables.py write in this experiment's folder. tables.py runs no learner.
set -eu
# The study runs the program under _build, so build it there.
unset DUNE_BUILD_DIR
dune build bin/e2.exe
exec python3 -B runs/e2-constant/study.py "$@"
