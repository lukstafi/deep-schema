"""Build, then run every hand check under runs/: each file test_*.py here and in the folders of
the studies. A new one is found by its name. Name each one with its output and its time as it ends,
go on after one that fails, and end with status 1 and the names of those that failed.

They need the whole history of the repository, and some of them the compiler:

    opam exec -- python3 -B runs/check_all.py

Three files run side by side, or as many as --workers says. They write in temporary folders only,
so none can disturb another.

What it does not run: the check.py of a study, which makes its streams again and can take minutes,
and reference/check_all.py, which continuous integration runs.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys
import time

here = Path(__file__).resolve().parent
# The checks run the programs under _build, so build them there.
environment = {k: v for k, v in os.environ.items() if k != "DUNE_BUILD_DIR"}


def run(name):
    start = time.monotonic()
    done = subprocess.run([sys.executable, "-B", name], cwd=here.parent, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True, errors="replace")
    return done.returncode, done.stdout, time.monotonic() - start


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    workers = parser.parse_args().workers
    # A check on the program of an older checkout would say nothing about this one.
    if subprocess.run(["dune", "build"], cwd=here.parent, env=environment).returncode != 0:
        sys.exit("FAILED: dune build, so no hand check ran")
    tests = [str(p.relative_to(here.parent)) for p in sorted([*here.glob("test_*.py"), *here.glob("*/test_*.py")])]
    if not tests:
        sys.exit("FAILED: no hand check found")
    failed = []
    with ThreadPoolExecutor(workers) as pool:
        names = {pool.submit(run, name): name for name in tests}
        for future in as_completed(names):
            (status, output, seconds), name = future.result(), names[future]
            print(f"== {name}\n{output}== {'passed' if status == 0 else f'FAILED with status {status}'} in {seconds:.0f} s", flush=True)
            failed += [name] if status else []
    if failed:
        sys.exit(f"FAILED {len(failed)} of {len(tests)}: {' '.join(sorted(failed))}")
    print(f"all {len(tests)} files of hand checks passed")


if __name__ == "__main__":
    main()
