#!/bin/sh
# Run at the repository root. The development and confirmation sets share
# settings. Regenerate both by default, or only the named set.
set -eu
dune build bin/e3.exe
python3 runs/e3/table.py "$(git rev-parse HEAD)" "${1:-all}"
