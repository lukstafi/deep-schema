"""Exact fixtures only. Learners run on one short stream to compare one command with another, never
to judge an error. Nothing is written. Three learners run side by side at most."""
from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import unittest

import check
import study as s
import tables as t

BEFORE, AFTER = 80000, 120000
MACHINE = ("processor_seconds", "steps_per_second", "peak_heap_bytes")


def rows(D, T, fine):
    return [dict(D=d, second_half=d, T=a, fine=b) for d, a, b in zip(D, T, fine)]


class Rule(unittest.TestCase):
    def test_both_scripts(self):
        base = rows([1., 2., 4.], [8, 8, 8], [8, 8, 8])
        for own, yes in (([1.1, 2.1, 4.4], [8, 8, 8], [8, 7, 8]), True), (([1.2, 2.2, 4.4], [8, 8, 8], [7, 7, 7]), False), (
                ([1., 2., 4.], [8, None, 8], [8, None, 8]), True), (([1., 2., 4.], [8, 8, 8], [8, None, None]), False), (
                ([1., 2., 4.], [16, 16, 8], [8, 8, 8]), False):
            for compare in (t.no_worse, check.compare):
                self.assertEqual(compare(rows(*own), base)["yes"], yes, f"MISMATCH {compare.__module__} {own}")

    def test_misses(self):
        for middle in (t.middle, check.middle):
            self.assertEqual((middle([None, 3, 1]), middle([None, None, 1])), (3, None), "MISMATCH a miss is later than any time")


class Program(unittest.TestCase):
    def test_short(self):
        n, seed = 16, s.seeds[0]
        data = subprocess.check_output([s.exe, "--generate-change", str(n), "4", str(seed), str(BEFORE), str(AFTER)])
        words = s.change.settings["commands"][str(n)]["found"].split()

        def go(own):
            command = [s.exe, str(n), "4", str(seed), str(AFTER), *words, *own.split()]
            done = subprocess.run(command, input=data, capture_output=True)
            return json.loads(done.stdout) if done.returncode == 0 else None

        with ThreadPoolExecutor(3) as pool:
            weeded, pair, means, refused = pool.map(go, (
                f"stale=remove change={BEFORE}:kept", f"step=centred stale=remove change={BEFORE}:kept",
                f"step=centred stale=remove change={BEFORE}:means", f"stale=remove change={BEFORE}:means"))
        self.assertIsNone(refused, "MISMATCH new means without centred heads")
        self.assertTrue(s.made(weeded) == s.made(pair) == s.made(means), "MISMATCH items under two steps")
        self.assertTrue(pair["folds"], "MISMATCH no stale item went")
        self.assertEqual([f[:2] for f in pair["folds"]], [r[:2] for r in pair["removals"] if r[3] is None], "MISMATCH folds")
        self.assertFalse(weeded.keys() & {"means", "folds"}, "MISMATCH the record of a head that is not centred")
        old, new = ({k: v for k, v in r["before"].items() if k not in MACHINE} for r in (pair, means))
        self.assertEqual(old, new, "MISMATCH new means before the change")
        self.assertNotEqual(pair["blocks"], means["blocks"], "MISMATCH new means change nothing")


if __name__ == "__main__":
    unittest.main()
