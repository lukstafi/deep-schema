#!/bin/sh
# Rerun the ten seeds of the minimal run and rebuild table.txt.
# Run from the repository root: sh runs/minimal-float-reset/regenerate.sh
set -e
here=runs/minimal-float-reset
commit=$(git rev-parse HEAD)
dune build bin/minimal_run.exe
for seed in 1 2 3 4 5 6 7 8 9 10; do
  dune exec bin/minimal_run.exe -- --steps 100000 --block 10000 --seed "$seed" \
    --alpha 0.01 --commit "$commit" --out "$here/seed-$seed" > /dev/null
done
python3 "$here/table.py" > "$here/table.txt"
cat "$here/table.txt"
