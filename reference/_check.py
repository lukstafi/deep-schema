"""Shared reporting for the reference scripts.

Each script computes a number from its definition and passes it to
`show` with the value the documents quote. A mismatch is printed and
makes the script exit with status 1.
"""

import sys

_failures = []


def show(label, value, documented=None, places=None, tol=None,
         ref="documented"):
    """Print `value`; compare it with `documented` when one is given.

    `places` is the number of decimals the documents print, so the
    allowed difference is half a unit in that place. `tol` overrides it
    for estimates from a simulation. `ref` names what the value is
    compared with when that is not a figure from the documents.
    """
    value = float(value)
    if documented is None:
        print(f"  {label}: {value:.6g}")
        return value
    if tol is None:
        tol = 0.5 * 10.0 ** (-places) + 1e-12
    ok = abs(value - float(documented)) <= tol
    mark = "ok" if ok else "MISMATCH"
    shown = documented if ref == "documented" else f"{float(documented):.6g}"
    print(f"  {label}: {value:.6g}   {ref} {shown}   {mark}")
    if not ok:
        _failures.append(label)
    return value


def require(label, condition):
    """Record a yes/no fact the documents state."""
    print(f"  {label}: {'ok' if condition else 'MISMATCH'}")
    if not condition:
        _failures.append(label)


def finish():
    if _failures:
        print(f"\n{len(_failures)} mismatch(es): " + "; ".join(_failures))
        sys.exit(1)
    print("\nall documented values reproduced")
