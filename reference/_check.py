"""Shared reporting for the reference scripts.

Each script computes a number from its definition and compares it with
the value the documents quote. A mismatch is printed and makes the
script exit with status 1. `check` takes the documented value from
expected.txt, which the OCaml tests read too. `check_with_pin` also
compares with the separate, more precise entry. `show` takes the
reference value as an argument, for the scripts whose worlds have no
OCaml counterpart yet.
"""

import os
import sys
from fractions import Fraction

_failures = []
_expected = None


def expected(key, *, pinned=False):
    """The reference value for `key`, as written in
    expected.txt, with the difference its notation allows: an integer
    or a fraction is exact, a decimal is good to half a unit in its
    last printed place."""
    global _expected
    if _expected is None:
        _expected = {}
        here = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(here, "expected.txt")) as f:
            for line in f:
                line = line.split("#")[0].strip()
                if line:
                    name, text = (part.strip() for part in line.split("="))
                    _expected[name] = text
    text = _expected[key]
    tol = 1e-12
    if "." in text:
        half_unit = 0.5 * 10.0 ** (-len(text.split(".")[1]))
        tol = half_unit if pinned else half_unit + tol
    return text, Fraction(text), tol


def check(label, value, key, *, pinned=False):
    """Print `value` and compare it with the reference value for `key`."""
    text, target, tol = expected(key, pinned=pinned)
    value = float(value)
    ok = abs(value - float(target)) <= tol
    precision, kind = (12, "pinned") if pinned else (6, "documented")
    print(f"  {label}: {value:.{precision}g}   {kind} {text}   "
          f"{'ok' if ok else 'MISMATCH'}")
    if not ok:
        _failures.append(label)
    return value


def check_with_pin(label, value, key):
    """Check the documented value and the separately pinned value."""
    check(label, value, key)
    return check(label, value, key + ".pinned", pinned=True)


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
