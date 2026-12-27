#!/bin/sh
# From the exclusive checkout root under opam exec. Only study.py writes
# records. Use --resume to finish interrupted jobs with unchanged inputs.
set -eu
dune build bin/e2.exe
exec python3 -B runs/e2/study.py "$@"
