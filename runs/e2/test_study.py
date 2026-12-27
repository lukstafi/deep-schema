"""Hand checks of E2 record handling. Run from the checkout root.
Only fixed, existing settings are read. No driver or file output.
"""
from contextlib import redirect_stderr
import io
import json
import runpy
import sys
from unittest.mock import Mock, patch

import study
import tables


def check(label, ok):
    if not ok:
        raise AssertionError(f"MISMATCH {label}")


def main():
    # Never let a failing interlock launch a learner.
    if not study.config["rule"]:
        with patch.object(sys, "argv", ["study.py", "--phase", "confirmation"]), \
                patch("subprocess.check_output", side_effect=AssertionError("MISMATCH rule guard")), \
                redirect_stderr(io.StringIO()) as errors:
            try:
                runpy.run_path("runs/e2/study.py", run_name="__main__")
            except SystemExit as exc:
                check("rule guard", exc.code == 2 and "confirmation blocked" in errors.getvalue())
            else:
                check("rule guard", False)

    with patch.dict(study.batch.__globals__, directory=Mock(side_effect=AssertionError("MISMATCH group path"))):
        try:
            study.batch("development", 64, "4/../other", 1, 1, [])
        except ValueError:
            pass
        else:
            check("group path", False)

    events = [[1, 18, 0, 0, None], [1043000, 3, 0, 0, 18], [1045000, 18, 1, 0, None]]
    check("surviving admission", tables.surviving_scores(
        events, [[18, 1, 4424, 0.5], [18, 1045000, 3576, 0.1]]) == {18: 0.1})
    check("newborn without a score", tables.surviving_scores(events, [[18, 1, 4424, 0.5]]) == {})

    path = Mock()
    path.is_symlink.return_value = False
    path.is_file.return_value = True
    path.stat.return_value.st_nlink = 1
    result = {"T": None, "failed": 42}
    path.read_text.return_value = json.dumps(dict(inputs="a", result=result,
                                                 checksum=study.checksum(result)))
    check("complete failure retained", study.reusable(path, "a") == result)
    check("changed job", study.reusable(path, "b") is None)
    path.stat.return_value.st_nlink = 2
    check("hard link", study.reusable(path, "a") is None)
    path.stat.return_value.st_nlink = 1
    path.read_text.return_value = '{"inputs":"a"'
    check("interrupted job", study.reusable(path, "a") is None)

    choice = dict(schedule=["visits", "pair"], item=0.3, trace=3, gru=1)
    for _, src, _, _, _, _, step in study.arms(16, 4, choice):
        if src not in ("trace", "gru", "oracle", "traces"):
            check("shared item step", step == 0.3)
    rows = [((16, 4, 1, "schedule", src, "fixed", 8, "visits", "pair", 0.3),
             dict(failed=None, selection=d))
            for src, d in (("supplied", 0.5), ("late", 0.25), ("oracle", 0))]
    check("item score", study.item_scores([0.3], rows)[0.3] == 0.375)

    for scores in ([3, 2, 1], [2, 1, 1], [None, 1, 2]):
        try:
            study.bracket([1, 2, 3], dict(enumerate(scores, 1)))
        except ValueError:
            continue
        check("unbracketed minimum", False)

    check("paired spread", tables.ratio({1: 2, 2: 8, 3: 16}, {1: 2, 2: 4})
          == [8/3, 2, 1.25, 1.5, 1.75])
    check("no arrivals", tables.ratio({}, {1: 1}) == [None, 0, None, None, None])
    # Within a parallel check, a transient cover of all causes
    # must not count if the first is displaced in the same group.
    growth = dict(events=[[1, 0, 0, 0, None], [2, 8, 1, 0, None],
                          [2, 10, 2, 0, None], [2, 12, 0, 0, 0]],
                  requests_by_host=[], refusals_by_host=[], alive=3, asked=4,
                  refused=0, deferred=0, full_checks=0, refusing_checks=0)
    _, at, first, live = tables.coverage(8, 4, growth)
    check("coverage after eviction", at is None and first[:3] == [1, 2, 2]
          and live[:3] == [set(), {8}, {10}])
    print("E2 hand checks passed")


if __name__ == "__main__":
    main()
