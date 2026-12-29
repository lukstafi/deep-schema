"""Keep finished seeds of a long study, so that a restart runs only the rest.

A cache belongs to one study at one commit, on one host and with one
choice of settings. The study says what identifies a record, and a
record that says otherwise is refused, never served. An interrupted seed
leaves no record, at most a stray temporary directory.

The cache is a dedicated scratch directory outside the checkout, absent
or a real directory. Each seed destination must be absent or a regular
file. Symbolic links and all other kinds are refused. A regular file with
several hard links is read like any other, since a run killed just after
publishing a record leaves one. No record is overwritten.
"""

import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile


def prepare(cache, outputs=()):
    """Accept a cache directory for a checkout whose only changes are to outputs."""
    changes = subprocess.check_output(
        ["git", "status", "--porcelain", "--", ".", *(f":(exclude){path}" for path in outputs)])
    if changes:
        raise ValueError("run the study from a clean checkout")
    cache.mkdir(exist_ok=True)
    if not stat.S_ISDIR(cache.lstat().st_mode):
        raise ValueError(f"expected a real directory at {cache}")


def cached(path, belongs, produce):
    """Return the record saved at path if it belongs to this run, else produce and save it."""
    try:
        kind = path.lstat().st_mode
    except FileNotFoundError:
        kind = None
    if kind is not None:
        if not stat.S_ISREG(kind):
            raise ValueError(f"expected a regular cache file at {path}")
        record = json.loads(path.read_text())
        if not belongs(record):
            raise ValueError(f"cache record at {path} belongs to another run")
        return record
    record = produce()
    with tempfile.TemporaryDirectory(dir=path.parent) as scratch:
        ready = Path(scratch) / "seed.json"
        ready.write_text(json.dumps(record, separators=(",", ":")) + "\n")
        os.link(ready, path)
    return record
