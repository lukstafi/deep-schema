#!/bin/sh
# Run from the exclusive checkout root. Only table.py's fixed record
# files are written. Rerun from the beginning after interruption.
set -eu
dune build bin/e1_chain.exe
python3 runs/e1-chain/table.py "$(git rev-parse HEAD)" --confirm
