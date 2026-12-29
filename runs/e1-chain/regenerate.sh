#!/bin/sh
# Run from the exclusive checkout root. Dune builds the learner and table.py
# writes its fixed records to absent paths or single-link regular files in
# real directories. Other record destination kinds are rejected.
# Add --cache DIR, a scratch directory outside the checkout, to keep each
# finished seed. After an interruption the same command runs only the rest.
set -eu
dune build bin/e1_chain.exe
python3 runs/e1-chain/table.py "$(git rev-parse HEAD)" --confirm "$@"
