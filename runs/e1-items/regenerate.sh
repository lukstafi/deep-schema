#!/bin/sh
# Run from the repository root. The builder creates missing directories
# and writes only its fixed record names below runs/e1-items. It creates
# absent files, replaces single-link regular files and rejects hard links, symlinks, FIFOs, devices
# and other kinds. No descriptor or user-supplied output paths. The checkout
# is trusted and exclusive. After interruption rerun the entire command.
set -eu
dune build bin/e1_items.exe
python3 runs/e1-items/table.py "$(git rev-parse HEAD)" --confirm 0.3
