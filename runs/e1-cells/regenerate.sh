#!/bin/sh
# From the exclusive checkout root. Only table.py writes records.
# After interruption use --resume with unchanged inputs and HEAD.
set -eu
dune build bin/e1_cells.exe
exec python3 runs/e1-cells/table.py "$(git rev-parse HEAD)" "$@"
