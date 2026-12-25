#!/bin/sh
# Rerun E1 with the questions given, on both benchmarks, and rebuild its
# tables. Run from the repository root: sh runs/e1-given/regenerate.sh
#
# Seed 1 of each world is kept in full. Seeds 1 to 30 are run into a
# temporary folder: seeds.csv keeps one line for each seed and head, and
# table.txt summarises them. This script is how to get the rest back.
set -e
here=runs/e1-given
commit=$(git rev-parse HEAD)
dune build bin/e1_given.exe
run() {
  dune exec bin/e1_given.exe -- --world "$1" --steps 100000 --block 10000 \
    --seed "$2" --alpha 0.01 --commit "$commit" --out "$3/seed-$2" > /dev/null
}
for pair in flip:flip float/reset:float-reset; do
  world=${pair%%:*}
  folder=$here/${pair##*:}
  mkdir -p "$folder"
  run "$world" 1 "$folder"
  scratch=$(mktemp -d)
  seed=1
  while [ "$seed" -le 30 ]; do
    run "$world" "$seed" "$scratch"
    seed=$((seed + 1))
  done
  python3 "$here/table.py" "$scratch" "$folder/seeds.csv" > "$folder/table.txt"
  rm -r "$scratch"
  cat "$folder/table.txt"
done
