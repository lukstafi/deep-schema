#!/bin/sh
# From a trusted checkout root. Only the two pinned UCI members are read.
# In the existing runs/e4 directory create absent records or replace regular
# files. Refuse links, FIFOs, devices and all other kinds. No caller paths,
# descriptor destinations, concurrent writers or atomic group replacement.
# After interruption rerun the whole script before using any record.
set -eu
dune build bin/e4.exe
python3 - <<'PY'
import hashlib
import pathlib
import subprocess
import tempfile
import zipfile

# Kudo, Toyama & Shimbo (1999), Japanese Vowels, UCI, CC BY 4.0.
# https://doi.org/10.24432/C5NS47
expected = {
    "ae.train": "a5976f6ae14ffed6ae996b528ad5c0c1e1a7984585feb43ebcbd1b8a09d38ab2",
    "ae.test": "c4c61d2fcd3fa6054978bb4e7a3ff38e96d7af41912101b75fde875a5b2432a6",
}
with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp)
    archive = root / "vowels.zip"
    subprocess.run(["curl", "-fsSL", "-o", archive,
                    "https://archive.ics.uci.edu/static/public/128/japanese+vowels.zip"],
                   check=True)
    with zipfile.ZipFile(archive) as data:
        for name, digest in expected.items():
            raw = data.read(name)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise SystemExit(f"Unexpected SHA-256 for {name}")
            (root / name).write_bytes(raw)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    subprocess.run(["_build/default/bin/e4.exe", commit, root, *expected.values()], check=True)
PY
