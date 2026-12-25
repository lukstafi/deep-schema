#!/bin/sh
# Rerun the minimal run and rebuild its tables.
# Run from the repository root: sh runs/minimal-float-reset/regenerate.sh
#
# Seeds 1 to 10 are kept in full, one folder each. Seeds 1 to 100 are run
# again into a temporary folder for table-100-seeds.txt alone: their
# records are not kept, and this script is how to get them back.
set -e
here=runs/minimal-float-reset
commit=$(git rev-parse HEAD)
dune build bin/minimal_run.exe
run() {
  dune exec bin/minimal_run.exe -- --steps 100000 --block 10000 --seed "$1" \
    --alpha 0.01 --commit "$commit" --out "$2/seed-$1" > /dev/null
}
for seed in 1 2 3 4 5 6 7 8 9 10; do
  run "$seed" "$here"
done
python3 "$here/table.py" > "$here/table.txt"
scratch=$(mktemp -d)
seed=1
while [ "$seed" -le 100 ]; do
  run "$seed" "$scratch"
  seed=$((seed + 1))
done
python3 "$here/table.py" "$scratch" > "$here/table-100-seeds.txt"
rm -r "$scratch"
cat "$here/table.txt" "$here/table-100-seeds.txt"
