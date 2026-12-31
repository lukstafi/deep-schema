## This project: deep-schema

Small worlds with exact answers, learners scored against them, and documents that quote the
figures. Read
[README.md](https://github.com/lukstafi/deep-schema/blob/master/README.md), then the pages it links
that your issue names. Two of them are rules as well as descriptions:
[reference/README.md](https://github.com/lukstafi/deep-schema/blob/master/reference/README.md) for
documented values and
[runs/README.md](https://github.com/lukstafi/deep-schema/blob/master/runs/README.md) for records.

### Toolchain

A worktree needs no setup of its own: the compiler and libraries come from the box's opam switch.
`dune` may not be on your `PATH`, so write every OCaml command as `opam exec -- <command>`. In
your startup check, run `opam install . --deps-only --with-test --show-actions`, which installs
nothing. `Nothing to do.` means the switch is ready. The switch is shared with every session on the
box: if anything is listed, or `opam exec -- ocamlformat --version` is not the version in
`.ocamlformat` (the opam file does not name it), report it and leave the switch alone.

### Checks

| Command | Cost | In CI |
|---|---|---|
| `opam exec -- dune build` | seconds | yes |
| `opam exec -- dune runtest` | about a second; silent when nothing changed since it last passed | yes |
| `python3 reference/check_all.py` | under a second | yes |
| `python3 reference/check_all.py --simulate` | about a second | no: run it when you touch `reference/workshop.py` or `reference/_check.py` |
| `opam exec -- dune fmt` | under a second | no: yours to run before every commit |
| `opam exec -- sh runs/<experiment>/regenerate.sh` | `minimal-float-reset` half a minute, `e1-given` three minutes, `e1-items` about a minute and a half | no: see *Run records* |

- Your standing reservation covers these commands as local correctness runs, the whole of
  `dune runtest` and `check_all.py` included. They take `--cpu`, and `--short` fits.
- Run one dune at a time in a worktree.
- `dune fmt` rewrites the files and exits 1 when it changed something. Run it again: exit 0 is the
  gate.
- `dune runtest` and CI hold exact checks only. No run with a learner goes there. A test of learner
  code is a hand computation, or an identity that holds for any seed, as in
  [test/test_bank.ml](https://github.com/lukstafi/deep-schema/blob/master/test/test_bank.ml).
- For negative controls, pass `--red MISMATCH` to `run-against-base.sh --mutants` so the report
  quotes the failing check's own line. Otherwise it can show a sibling test's
  "all checks passed" beside a failed run.

### Documented values

`reference/README.md` says where a value is written and how its notation sets the tolerance.
The E4 table is checked against its manifest. When you change a value, search `README.md`,
`RESEARCH.md` and `docs/` for the old figure and change each place in the same PR. Never move a
documented value or a tolerance to fit a learner's result.

### Run records

Each manifest names the commit that produced it, so the order matters:

1. Rebase, commit the code, and leave the tree clean.
2. Run the experiment's `regenerate.sh` from the worktree's root. It overwrites the records.
3. Commit the records on their own.
4. From then on do not rebase, squash or amend the code commit, or the manifests name a commit that
   `master` never gets. Where the common brief says to rebase, merge `origin/master` instead, and
   regenerate again if the merge changed code the experiment runs.

**A study that runs in pieces:** commit the records of each piece before you start the next, or run
each piece in a clean clone. Otherwise the next piece starts on a tree with uncommitted records, and
the review stops the pull request.

The records go stale when you change code an experiment runs: its file in `bin/`, its scripts
under `runs/`, or a module of `lib/` it uses, directly or through another. A rerun always changes
the commit and the machine's timings and heap. This shows what else moved: changed files, then new
ones. It prints nothing when nothing did:

```bash
git diff -I '"commit":' -I '"processor_seconds":' -I '"steps_per_second":' \
  -I '"peak_heap_bytes":' -I 'steps per second' -I 'KiB peak heap' \
  -I '^run,' -I '^commit,' --stat -- runs/
git ls-files --others --exclude-standard -- runs/
```

- **It prints nothing:** discard the rerun (`git restore runs/`), keep the committed records, and say
  so in the PR body.
- **It prints something:** commit the records, correct every sentence and table in the documents that
  quotes a figure that moved, and say in the PR body what moved and why.

A new experiment gets its own folder under `runs/`, with a `regenerate.sh` and a row in
`runs/README.md`. What to save is under
[Record for every result](https://github.com/lukstafi/deep-schema/blob/master/docs/experiments.md#record-for-every-result).
A claim about a learner in the documents cites a recorded run, not one you tried and did not keep.

### Issues and decisions

A milestone issue gives a goal, an exit test and what to report if it fails. It leaves the design
to you. When the exit test is not met, that report is the result: do not loosen the test.

- **Your plan and the choices in it:** the PR body, and the issue's closing comment.
- **What a later experiment must follow** (a protocol, a step size, a threshold):
  `docs/experiments.md`, with the figure from the run that settled it.
- **What a module promises:** the comment at the head of that module.
- **`RESEARCH.md`:** a new conclusion or a change of direction cites a number from a run. A
  correction to a figure it already quotes follows *Documented values*.

### Before the merge

- `dune runtest`, `check_all.py` and `dune fmt` exit 0 on the head, and CI's `checks` job is green.
- Every record your change reaches is regenerated, or shown unchanged as above.
- Every figure you moved agrees in the documents, `reference/` and `runs/`.
- While the repository has no `.github/ship-pr-merge-build`, `merge-build --recheck-only` passes
  without building anything. So if `master` has moved since you branched, test the merged tree
  yourself, in a throwaway clone:

  ```bash
  git clone -q "@@WT@@" "@@SCR@@/merged" && cd "@@SCR@@/merged" &&
    git pull -q --no-rebase --no-edit https://github.com/lukstafi/deep-schema.git master &&
    opam exec -- dune build && opam exec -- dune runtest && python3 reference/check_all.py
  ```
