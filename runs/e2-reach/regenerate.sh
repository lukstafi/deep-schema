#!/bin/sh
# Fixed record paths and restart rules are in reach.py.
set -eu
dune build bin/e2.exe
exec python3 -B runs/e2-reach/reach.py "$@"
