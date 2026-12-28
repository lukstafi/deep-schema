#!/bin/sh
# Only study.py writes records. Run under opam exec from the checkout root.
set -eu
dune build bin/e2.exe
exec python3 -B runs/e2-supplied/study.py "$@"
