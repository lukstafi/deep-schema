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
import re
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


def passage(name, heading):
    """The text of docs/experiments.md under one heading, up to the next of its level or above."""
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "../docs/experiments.md"), encoding="utf-8") as f:
        parts = f.read().split(f"\n{heading}\n")
    if len(parts) != 2:
        raise SystemExit(f"{name}: expected one heading {heading}   MISMATCH")
    level = len(heading.split()[0])
    return re.split(rf"\n#{{1,{level}}} ", parts[1], maxsplit=1)[0]


def whole(value):
    """A number of pulls as the text prints it. A half rounds up."""
    return f"{int(float(value) + 0.5):,}"


def table_lines(names, texts, rows):
    """The lines of a table whose first columns, so many of them, are no figures. A cell may be blank."""
    rule = f"|{'---|'*texts}{'---:|'*(len(names) - texts)}"
    names, *rows = ("|" + "".join(f" {cell} |" if cell else " |" for cell in cells) for cells in (names, *rows))
    return [names, rule, *rows]


def require_tables(name, text, tables):
    """Require a text to hold these tables, line for line and in this order, and no other."""
    for line in (line for table in tables for line in table):
        require(f"{name} table: {line}", line in text.splitlines())
    # A blank line ends a table, and one that is indented or lacks its first | still adds a row.
    there = [p.strip("\n") for p in re.split(r"\n[ \t]*(?=\n)", text) if "|" in p]
    count = "one table" if len(tables) == 1 else f"{len(tables)} tables"
    require(f"{name} table: {count}, whole and with no other line", there == ["\n".join(table) for table in tables])


def finish():
    if _failures:
        print(f"\n{len(_failures)} mismatch(es): " + "; ".join(_failures))
        sys.exit(1)
    print("\nall documented values reproduced")
