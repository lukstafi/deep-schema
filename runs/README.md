# Run records

[Experiment protocols](../docs/experiments.md) · [Research plan](../RESEARCH.md)

Each folder holds what one experiment saved, as the protocols ask
under [Record for every result](../docs/experiments.md#record-for-every-result).
A run here is an experiment. None of it is part of `dune runtest` or of
continuous integration.

**Hand checks.** `opam exec -- python3 -B runs/check_all.py` builds and then runs every
`test_*.py` in this folder and in those of the studies. It names each one and fails if any
did. It takes about three minutes. The sections below say what each one checks. A study's
`check.py` is not among them, since it makes the streams of the study again.

**Start from a clean tree.** Before a batch of learners starts, commit everything or move it
away: `git status --porcelain` must print nothing. A study's `study.py` looks only at its own
inputs. It does not see an unfinished script beside them. The record then names a commit that
does not have all the files that were there, and the batch may have to run again. A batch that
runs in pieces commits the records of each piece before the next one starts.

| Folder | Experiment | Regenerate |
|---|---|---|
| [minimal-float-reset](minimal-float-reset/table-100-seeds.txt) | The [minimal run](../docs/experiments.md#minimal-run-to-schedule-first): tabular one-step heads on float/reset, 100,000 steps a seed | `sh runs/minimal-float-reset/regenerate.sh` |
| [e0-td-net](e0-td-net/table.txt) | [E0 item 4](../docs/experiments.md#e0--numbers-to-reproduce-first), two sigmoid predictions on Float-Reset | `nice -n 15 sh runs/e0-td-net/regenerate.sh` |
| [e0-td-net retention](e0-td-net/retention.txt) | [E0 item 4](../docs/experiments.md#e0--numbers-to-reproduce-first), online updates from the hand-set weights | `nice -n 15 sh runs/e0-td-net/regenerate.sh --retention` |
| [e1-given](e1-given/float-reset/table.txt) | [E1 with the questions given](../docs/experiments.md#e1--two-benchmarks-with-published-answers): GQ(λ) heads on [flip](e1-given/flip/table.txt) and [float/reset](e1-given/float-reset/table.txt), one-step and two-step questions, with paired two-step arms that omit the GQ correction, 100,000 steps on each of 30 seeds | `sh runs/e1-given/regenerate.sh` |
| [e1-given/settling](e1-given/settling/table.txt) | [Settling with a visit-count step](../docs/experiments.md#settling-with-a-visit-count-step) on the paired two-step heads | [Record and table commands](#regenerate-the-e1-settling-series) |
| [e1-items](e1-items/float-reset/table.txt) | [E1 with one item](../docs/experiments.md#e1-with-one-item) on [flip](e1-items/flip/table.txt) and [float/reset](e1-items/float-reset/table.txt), 100,000 steps on each of 30 seeds | `sh runs/e1-items/regenerate.sh` |
| [e1-chain](e1-chain/long.txt) | [E1 with chains](../docs/experiments.md#e1-with-chains), [flip](e1-chain/flip.txt), [float/reset](e1-chain/float-reset.txt) and [pilot](e1-chain/pilot-summary.txt) | `sh runs/e1-chain/regenerate.sh` |
| [e1-startup](e1-startup/settings.json) | [Creation after warm-up](../docs/experiments.md#how-much-of-creation-is-start-up) on [flip](e1-startup/flip-confirmation.txt) and [float/reset](e1-startup/float-reset-confirmation.txt) | `sh runs/e1-startup/regenerate.sh` |
| [e1-clock](e1-clock/settings.json) | [The same step on E1's streams](../docs/experiments.md#how-much-of-creation-is-start-up), [flip](e1-clock/flip-fresh.txt) and [float/reset](e1-clock/float-reset-fresh.txt) | `nice -n 15 sh runs/e1-clock/regenerate.sh --resume` |
| [e1-cells](e1-cells/table.txt) | [E1 with bracketed cell steps](../docs/experiments.md#e1-with-bracketed-cell-steps), six development streams and 30 fresh float/reset streams | `sh runs/e1-cells/regenerate.sh` |
| [e2-supplied](e2-supplied/) | [Supplied item diagnosis](../docs/experiments.md#why-do-supplied-items-miss), development only | `nice -n 15 sh runs/e2-supplied/regenerate.sh --resume` |
| [e2-recovery](e2-recovery/table.csv) | [Learning recovery](../docs/experiments.md#can-an-item-learn-the-recovery) at 64 drawers | `nice -n 15 sh runs/e2-recovery/regenerate.sh --phase report --resume` |
| [e2-climb](e2-climb/table.csv) | [The late climb](../docs/experiments.md#can-an-item-learn-the-late-climb) at 64 and 16 drawers | `nice -n 15 sh runs/e2-climb/regenerate.sh --phase report --resume` |
| [e2-grouping](e2-grouping/table.csv) | [Which pulls matter](../docs/experiments.md#can-one-test-find-the-pulls-that-matter-at-every-size) at 16 and 64 drawers, with a count at 256 | `nice -n 15 sh runs/e2-grouping/regenerate.sh --phase report --resume` |
| [e2-found](e2-found/table.csv) | [Items the learner finds](../docs/experiments.md#do-items-the-learner-finds-reach-the-target) beside supplied ones at 16 and 64 drawers | `nice -n 15 sh runs/e2-found/regenerate.sh --phase report` |
| [e2-heads](e2-heads/table.csv) | [How the heads learn when an item comes late](../docs/experiments.md#how-should-the-heads-learn-when-an-item-comes-late) at 16 and 64 drawers | `nice -n 15 sh runs/e2-heads/regenerate.sh --phase report --resume` |
| [e2-clock](e2-clock/table.csv) | [The step of a waiting candidate](../docs/experiments.md#should-a-waiting-candidates-step-start-again), kept or started again, at 16 and 64 drawers | `nice -n 15 sh runs/e2-clock/regenerate.sh --phase report --resume` |
| [e2-fresh](e2-fresh/table.csv) | [The fresh series](../docs/experiments.md#do-the-verdicts-change-on-fresh-streams), 30 seeds at 16 and 64 drawers with the learner of `e2-clock` and the rule of `e2` | `nice -n 15 sh runs/e2-fresh/regenerate.sh --phase series` |
| [e2-change](e2-change/table.csv) | [A change of structure](../docs/experiments.md#q3--a-change-of-structure) at 16 and 64 drawers | `nice -n 15 sh runs/e2-change/regenerate.sh --phase series` |
| [e2-copies](e2-copies/table.csv) | [Removing copies](../docs/experiments.md#can-a-learner-manage-with-n2-items), ten seeds at 16 and 64 drawers with the learner of `e2-fresh`, today's and one that drops items it has already | `nice -n 15 sh runs/e2-copies/regenerate.sh --phase series`, then `python3 -B runs/e2-copies/tables.py` |
| [e2-look](e2-look/lengths.csv) | [A first look at 256 drawers](../docs/experiments.md#does-the-learner-reach-the-target-at-256-drawers), exact beliefs and handed items on three development seeds, four times the usual length | `nice -n 15 sh runs/e2-look/regenerate.sh --phase first --workers 3` |
| [e2-centre](e2-centre/lengths.csv) | [Why accurate items miss at 256 drawers](../docs/experiments.md#why-do-accurate-items-miss-at-256-drawers), heads that learn on their inputs less their means, at 16, 64 and 256 drawers on three development seeds, and [the two trained cells](../docs/experiments.md#do-the-trained-cells-gain-from-centred-heads-too) with them at [16 and 64](e2-centre/cells.csv) | [Phases](#centred-heads) of `sh runs/e2-centre/regenerate.sh` |
| [e2-pair](e2-pair/table.csv) | [Centred heads and removal together](../docs/experiments.md#do-centred-heads-and-the-removal-of-stale-items-work-together), in a world that changes and one that does not, at 16 and 64 drawers on three development seeds | `nice -n 15 sh runs/e2-pair/regenerate.sh` |
| [e2-256](e2-256/table.csv) | [The series at 256 drawers](../docs/experiments.md#does-finding-hold-at-256-drawers), which judges finding on ten fresh seeds with the learners of `e2-centre` | [Commands](#the-series-at-256-drawers) |
| [e2-lean](e2-lean/table.csv) | [The smallest learner across a change](../docs/experiments.md#does-the-smallest-learner-recover-at-64-drawers) at 64 drawers, 30 fresh seeds with the learners of `e2-pair` and the rule of `e2-change` | [Commands](#the-smallest-learner-across-a-change) |
| [e2-search](e2-search/table.csv) | [Searching for several items at once](../docs/experiments.md#can-the-learner-search-for-several-items-at-once), three forms of the search at 16 and 64 drawers and two of them at 256, on three development seeds | [Phases](#searching-for-several-items-at-once) of `sh runs/e2-search/regenerate.sh` |
| [e2-wait](e2-wait/seeds.csv) | [What a waiting handle lacks](../docs/experiments.md#what-does-a-waiting-handle-of-a-sticking-drawer-lack), the creation test with other inputs at 64 and 256 drawers on three development seeds | [Phases](#what-a-waiting-handle-lacks) of `sh runs/e2-wait/regenerate.sh` |
| [e2-constant](e2-constant/seeds.csv) | [The learner with a constant](../docs/experiments.md#does-the-learner-end-up-better-with-that-constant) in its creation test, two forms at 16, 64 and 256 drawers on three development seeds | [Phases](#the-learner-with-a-constant) of `sh runs/e2-constant/regenerate.sh` |
| [e2-shrink](e2-shrink/seeds.csv) | [The step of the heads when items come early](../docs/experiments.md#how-should-the-heads-keep-learning-when-the-items-come-early), changed alone at 256 drawers and then by two rules at 16, 64 and 256, on three development seeds | [Phases](#the-step-of-the-heads-when-items-come-early) of `sh runs/e2-shrink/regenerate.sh` |
| [e2-again](e2-again/table.csv) | [The faster search in a world that changes](../docs/experiments.md#does-the-faster-search-work-in-a-world-that-changes), handles that look again and again beside the search of `e2-pair`, at 16 and 64 drawers on three development seeds | [Commands](#the-faster-search-across-a-change) |
| [e2](e2/confirmation/table.csv) | [Workshop growth](#workshop-growth), [development](e2/development/table.csv) and 30 confirmation seeds at 16 and 64 drawers | `nice -n 15 sh runs/e2/regenerate.sh --phase confirmation --workers 4 --resume` |
| [e2-reach](e2-reach/table.csv) | [Longer histories](../docs/experiments.md#does-the-creation-test-look-back-far-enough) for parallel workshop growth on three development seeds | `nice -n 15 sh runs/e2-reach/regenerate.sh` |
| [e2-wrong](e2-wrong/table.csv) | [Can dropping spare copies lose a cause?](../docs/experiments.md#can-dropping-spare-copies-lose-a-cause) One item chooses one wrong pull, at 16 and 64 drawers, with and without the removal of items by their own look | `nice -n 15 opam exec -- sh runs/e2-wrong/regenerate.sh` |
| [e4](e4/table.txt) | [Speech frames](../docs/experiments.md#e4--speech-frames), one pass with twelve arms | `sh runs/e4/regenerate.sh` |
| [e3](e3/confirmation/table.txt) | [Drawer decisions](../docs/experiments.md#e3--the-drawer-game), five logs of 10,000 episodes per seed | `sh runs/e3/regenerate.sh` |
| [e3-lag](e3-lag/table.txt) | [Rare right pulls](../docs/experiments.md#which-step-is-slow), four matched logs per seed | `nice -n 15 sh runs/e3-lag/regenerate.sh` |

## Do recorded runs still count?

A run of a workshop study counts for a later commit if three things hold there. The
program built there is byte for byte the one that made the run. The stream still has the
recorded digest. The study's script still asks for the same command. Text and other files
may change. If the program did change through the study's own work, everything it ran is
repeated. If only a neighbour's merge changed it, the two programs are compared on short
streams instead. This was decided in
[#83](https://github.com/lukstafi/deep-schema/issues/83#issuecomment-8177490732),
[#95](https://github.com/lukstafi/deep-schema/issues/95#issuecomment-8215718364) and
[#114](https://github.com/lukstafi/deep-schema/issues/114#issuecomment-8241415467).

[recheck.py](recheck.py) reads these facts off, under `opam exec --`. It builds the
program first, and prints the commit, whether the tree is clean and the program's
checksum. It decides nothing.

| Question | Command | What it does not replace |
|---|---|---|
| What did a replay run? | `python3 -B runs/e2-grouping/check.py --replay e2-heads` prints it first | A clean tree. It says that a tree has uncommitted files and runs all the same |
| Did every record come from the program built here? | `python3 -B runs/recheck.py records e2-256` | The study's own `check.py`, which holds commands, streams, tables and verdict against the records |
| Do a study's choices, verdicts and tables survive a replay? | `python3 -B runs/e2-grouping/check.py --replay e2-climb --keep DIR`, then `python3 -B runs/recheck.py conclusions e2-climb --from DIR` | The replay's own exact comparison, and a reading of what moved. It says that a figure changed, not whether that matters |
| Do two builds differ on any recorded kind of command? | `python3 -B runs/recheck.py builds origin/master` compares that commit with this checkout | A whole replay. Two programs can agree on every short stream and part on a long one |

* **Status.** 0 says that nothing differs, 1 that something does, and 2 that there is no
  answer. A failed build, a command that neither program takes and an output that is no
  result give 2, never 0.
* **Where records come from.** `records`, `builds` and a replay read the records of the last
  commit from Git, never from the disk. So nothing on the disk can hide or change one. A
  record that is not committed is not read. Programs are built from the files on the disk.
  A commit that lands before the program is built gives 2. Do not edit or commit in a checkout
  while the tool runs in it, since it does not promise to notice other changes.
* **A replay starts from the arms.** An arm whose folder has no committed stream gives 2. A
  `count.json` is not an arm. Without `--replay`, `runs/e2-grouping/check.py` checks all of
  those, of the seeds that made the choice and of those that report.
* **What a record is.** `records` and `builds` read each JSON file in a study's folders. It
  must be a whole JSON object with a command, at the top or
  in its `result`. The top one counts if there are both. If it names its `program`, it also
  has `command`, `inputs`, `sha256`, `checksum` and `result`. If not, it has `checksum`,
  `inputs` and `result`, but for the old `stream.json` files of `e2` and `e2-reach`. A file
  that breaks a rule gives 2.
* **Limits.** A record that was committed in this form with a wrong content is not found by
  the form. The saved checksums find it where a record has them, and otherwise only a replay
  does. No tool here knows of an arm that was never committed. The study's own `check.py` does.
* **Conclusions.** `conclusions` lets a study's own functions write its summaries again in a
  temporary clone, first from its records. They must give the committed ones, and the script
  must ask for the recorded commands. This alone answers without `--from`. Then the results
  of the replay stand in the records. A number that moves by at most 1e-8 of its size is a
  last digit, as in a replay, and gives 0. Any other difference gives 1, and the output
  tells a flipped choice or verdict from other numbers in them and from entries of tables.
  If nothing flips, it says that every choice and verdict stands, and names their files. A
  verdict that stands only in this README is not read: look for its figures in the tables.
  `e2-reach` and the confirmation of `e2` saved no choice or verdict, only tables.
  A last digit can break a tie, and then a count in a table changes though each verdict
  stands. Times and memory stay as recorded. A replay in pieces needs one folder for each,
  all of them after `--from`, and the same programs for all. If an arm has no result there,
  the status is never 0: it is 1 if something differs all the same, and otherwise 2. A
  result that the study's own runner refuses stops the study, as any error does. A replay whose programs changed meanwhile is not taken.
  [rebuild.py](rebuild.py) knows how to run the twelve studies that a replay takes. Its list
  `left_out` has every other study of the workshop with the reason, and `conclusions` prints
  that reason when it is asked about one. A new study goes into one of the two lists, or
  `test_recheck.py` fails. `e2-change/looks.csv` reads no arm and is not compared.
* **Digests of streams.** `recheck.py` does not compare them. `check.py --replay` and the
  studies' own `check.py` do.
* **Records without a program.** Studies older than `e2-clock` did not save the checksum
  of their program. For these `records` has no answer, and only a replay can tell.
* **Kinds of command.** Two commands are of one kind if they differ only in the seed, the
  length, the step size and the pulls that a schedule, a change, a wrong choice or a list of restarts names. Items
  that are there from the start make a kind of their own. There are 364 kinds, and all of them take about
  four minutes with `--workers 3`. At 16 drawers items arrive, look and go within a short
  stream. At 64 and 256 drawers none arrives. The arms of `--supplied` alone run on a stream
  as long as a recorded one, since they accept only the usual length or 4 or 16 times it. A build is a commit or a program file.
  `builds` leaves out the times, the memory and the compiler's name, and it
  covers `bin/e2.exe` only: it counts the records of `e2_recovery.exe` and `e2_grouping.exe`
  that it did not compare.
* **What an output is.** `builds` reads what a program prints before it compares it. A stream
  must have the length and the pairs that its command asks for. A learner must print one whole
  JSON object that has its blocks in order, or the step at which it failed, and the digest of
  the stream it was given. The head of `recheck.py` has the exact forms. Anything else gives no answer,
  even if both programs print it. Two programs that print the same wrong figure still count
  as equal.
* **Files that another study froze.** Do not edit `runs/e2-change/tables.py` or
  `runs/e2-change/settings.json`, not even to add a column. `runs/e2-lean` took its rule from
  them, and its check and tables refuse all 90 of its records if either file is no longer what
  it was when they ran. The files do not say so, since a note in them would be such an edit.
  `python3 -B runs/e2-change/test_study.py` fails after one. A new study that borrows a rule
  should freeze a small file with the rule alone, as `runs/e2-256/rule.py` is.
* **Tests.** `python3 -B runs/test_recheck.py` plants a difference for each question.

## Two predictions on Float-Reset

The [settings](e0-td-net/settings.json) separate three development seeds
from 30 confirmation seeds. Each [seed file](e0-td-net/55001.json) holds
all three starts on one stream. Pairs are in float, reset order. Read
the 16 weights by preceding action, then predicted action, then bit,
complement, previous F and previous R. Snapshots give the pair used
on that step and the weights after its update.

`block_columns` names the means in each block and the float count.
`chosen` scores the action taken. `D` scores both actions. At 1.4 million
steps, `history` groups the last block by floats since reset, up to six.
`probes` holds the frozen pairs after either reset bit and zero to six
floats. The two terms give the contributions of F and R to the change
in the next reset sigmoid's input after two floats versus one.
Use `--resume` after interruption at the same commit with unchanged
inputs. The script reruns incomplete seeds and rebuilds the table.

The retention series uses pilot seed 69001 to choose whether to add
the late-step arm and seeds 69002–69031 for confirmation. Use
`--retention-pilot` for just the pilot. The
[seed records](e0-td-net/69002.json) add `retention_probes` at the
start, 10,000, 800,000, 1,400,000 and 1,500,000 steps. Each probe
starts with both incoming predictions at ½ and applies a reset with
either bit followed by successive floats. The weight snapshots and
block scores use the same format as the earlier series, with one
difference. The block scores start with the first prediction made after
a reset, so the first block can hold fewer than 10,000 of them.
`before_first_reset` counts the predictions made earlier and gives their
mean chosen error. The trained arms learn from the first step either way.

In the [retention table](e0-td-net/retention.txt), R(3) and R(6) are the
probe's predictions for a reset after three and six floats. The exact
values are 0.375 and 0.3125. The F term is the contribution of F to the
change in the next reset sigmoid's input after two floats versus one.

Both tables can be rebuilt from the committed seed files alone. From the
checkout root, with Python and nothing else:

```bash
python3 runs/e0-td-net/table.py --offline              # table.txt
python3 runs/e0-td-net/table.py --retention --offline  # retention.txt
```

This runs no learner and needs neither Dune nor the commit that made the
records. It stops if a seed file is missing or incomplete, or if the
files come from more than one commit.

## Workshop growth

Run from the checkout root under `opam exec --`, with Python 3.10
or newer. Run `python3 -B runs/e2/test_study.py` for the runner hand checks.
The default command runs schedule selection, item and cell brackets
and the full development series. Use `--phase pilot` separately for
the 65,536-step timing pilot. For confirmation use the command in
the [frozen protocol](../docs/experiments.md#stage-1--frozen-comparison-at-16-and-64-drawers).
The [settings](e2/settings.json) record the rule for judging each size.

All 30 confirmation seeds finished on macbook-pro at `6b339e5`.
The coordinator stopped the first attempt after seed 20101 for
scheduling only. Four single-worker copies then took every fourth
seed through 20130 starting at 20102, 20103, 20104 and 20105.
The full command above resumed over all seeds to write the tables.
No code, seed, setting or rule changed. The 150 streams and 1,920
arm records account for 52.88 processor hours. This sum excludes
discarded work and time spent checking the cache.

To run all 30 seeds faster on four cores, give each core its own
quarter of the seeds:

```sh
opam exec -- nice -n 15 sh -c '
  dune build bin/e2.exe || exit 1
  pids=
  for first in 20101 20102 20103 20104; do
    python3 -B runs/e2/study.py --phase confirmation --workers 1 --resume \
      --seeds $(seq $first 4 20130) &
    pids="$pids $!"
  done
  rc=0
  for pid in $pids; do wait $pid || rc=1; done
  exit $rc' &&
opam exec -- nice -n 15 sh runs/e2/regenerate.sh --phase confirmation --workers 4 --resume
```

With `--workers 4`, the script finishes every arm of one seed and
layout before it starts the next. In these records, at 64 drawers in
groups of four, the GRU took about 52 minutes a seed and the other 16
arms about 29 in total. So three cores wait for most of the GRU's run.
With one worker per quarter, each core goes on to its next arm at once. The
quarters share no seed, so no two copies write the same file. The
driver is built once, before the copies start. A run with `--seeds`
writes no tables. The last command reuses the finished arms and writes
the tables over all 30 seeds.

The [confirmation tables](e2/confirmation/) cover
[arrivals and growth](e2/confirmation/table.csv),
[paired times](e2/confirmation/ratios.csv),
[causes](e2/confirmation/causes.csv) and
[costs](e2/confirmation/resources.csv). Their columns match the
development tables below.

Add `--resume` after interruption. The runner regenerates the stream
and reuses complete matching jobs. Its key includes the command,
stream digest, host ID, compiler version, library tree, driver and runner.
The host ID is a digest of the node name. Each arm records it.
Even an unrelated addition under `lib/` invalidates this cache.
Keep the inputs and records unedited during a series. Use
`--seeds 20031` to request a subset of full development runs.
A subset skips the summary. Resume without a subset for complete
tables. Read the tables only after a successful run.

Each folder names drawers, group size and seed. `stream.pairs`
stores one byte per pull, twice the handle index plus the outcome.
At 256 drawers the driver uses two bytes per pull, low byte first.
The first pull supplies history. `stream.json` gives the generator
command, digest and processor time. Each arm's JSON gives the code
commit, command, input hash and result. The development runs used
macbook-pro. Scores use float64.

- Each block gives the checkpoint, D, outside share, wrong calls,
  clipped log loss, constant baseline D, D by part and rows giving
  host, admission step, steps present and item D. The last two call scores use the
  handle pulled. The constant uses stationary reliability by kind.
  A failure gives the first failed step from zero and no T.
- Each event gives step, host, slot, score and displaced host if
  any. Step zero marks supply. Remaining residual candidates give
  host, window support and share when full. Use the layout in
  [causes.csv](e2/development/causes.csv) to follow each item.
  Parts start at zero with the convention groups in order, followed
  by sticking drawers and coins. Each drawer has two consecutive
  handles. Final item errors refer to surviving admissions in the
  last block, even when a host was evicted and readmitted.
- [table.csv](e2/development/table.csv) averages counts and final D
  over completed seeds. Full and refusing seeds are totals. The
  supplied arm counts initial placements as admissions with no
  requests. [ratios.csv](e2/development/ratios.csv) pairs by seed.
  Quartiles are inclusive. [resources.csv](e2/development/resources.csv)
  separates active prediction weights from capacity and auxiliary
  weights. Test weights include each candidate's readout and history
  fit at the start and end. Test fits count labelled matches, each
  updating both rows. Arm times include scoring and exclude generating
  the shared stream.

### Longer histories

Run under `opam exec --` as above. The float64 runs used one worker
on macbook-pro. Add `--seed 20031` to run just the first pair.
Resume on the same commit with `--resume` and no seed to finish
all pairs and write the table. The two separate changes run only
if the combined history finds more sticking drawers in total.
Only the arms listed in a successful full run's table belong to
that comparison. Ignore any older arm files outside that list.
An interrupted job can resume. A recorded numerical failure stops
the comparison and stays in the cache. To repeat it from scratch
omit `--resume`.

Each seed keeps the generator command and SHA-256 in `stream.json`.
The arms share those bytes in memory. Arm records follow the E2
format above. In the table, parts are the indices of the groups or
drawers with at least one live item. They start at zero as in the
main [E2 layout](#workshop-growth): 0 to 7 are the convention
groups, 8 to 23 the sticking drawers and 24 to 39 the coins. A
duplicate is each further item on that part. D by kind averages
the final block over parts of that kind. Overall D, doubling T,
fits and test weights refer to the whole arm. A blank T means no
arrival.

The table leaves out admission steps and shares. From the checkout
root, `python3 reference/e2_reach.py` summarizes them from the saved
arm records and compares them with the text. It changes no record.

## Supplied workshop items

Run the table command above under `opam exec --` at the checkout
root. Use `--phase pilot` for seed 20031 alone and `--phase choose`
to stop after step selection. The default runs selection and the
five fresh seeds, two jobs at a time. Keep the checkout exclusive
and the records unedited. With `--resume` the runner regenerates
the stream and reuses complete records with matching inputs and
checksums. Its code key includes all of lib, so even unrelated
changes there can cause a rerun. Read tables only after success.

The [selection at 16](e2-supplied/selection-16.json) and
[at 64](e2-supplied/selection-64.json) give sampled mean D by
step. A missing score means a non-finite run before that budget
ended. The run records give the first failed step from zero.
Each folder gives the generator command and digest. Use the
requested prefix including the initial pair for each arm.
[Per-seed results](e2-supplied/seeds.csv) and
[means](e2-supplied/table.csv) come from those prefix blocks.
Rebuild just the tables with `python3 -B runs/e2-supplied/tables.py`.

* A pair is an action and outcome. Offered labels count pulls of
  the item's host by previous pair. Used labels exclude those
  skipped or assigned to fixed maps. Per-map counts divide by
  learned maps only. Variance measures the previous item value
  within each map, weighted by used labels. In particular,
  `sticking_idle_variance` covers all used recovery labels from
  the start through the prefix. Gap errors cover only the last
  10,000 steps of that prefix. Blanks mean undefined.
* The source and head columns count learned prediction weights.
  Fixed weights count supplied coefficients. No unused slots are
  reserved. Each learned weight also has one auxiliary weight.
  Update counts in the JSON cover the full run. For a prefix use
  its step count for the heads and sum its used labels for items.
* Sticking gaps count steps since either handle was pulled.
  First, quarter, one and later cover step 1, steps 2 through N/4,
  the rest through N and longer gaps. JSON also counts draws
  before the first pull. Each gap gives a count and mean item error.

Use `--phase replay` with OCaml 5.5.1 to check seed 20101
on the saved streams, all arms at 16 and item arms at 64. Use
`--phase items` for just the item arms at both sizes. The runner
checks every command against the frozen settings and verifies the
compiler version before running the first job. It compares result
checksums without the host change, time or heap.
Run the hand checks with `python3 -B runs/e2-supplied/test_study.py`.

## Learning recovery

Under `opam exec --` at the checkout root use the command above
with `--phase choose` first. The pilot runs the first seed's fit
and constant grids. Keep the checkout exclusive and records
unedited. Commit [selection](e2-recovery/selection.json) before
reporting. The key of a run covers all of lib and the compiler version.
Resume regenerates streams from each seed's command and checks
the digest and completed jobs. Use tables only after success.
Run hand checks with `python3 -B runs/e2-recovery/test_study.py`.

To check the switch from watching to learning, build and run
`python3 -B runs/e2-recovery/check.py`. It regenerates the five
reporting streams and trains nothing. It rebuilds each action's
examples from the 16 pulls before each label, then compares the
selected actions and the update counts with the records. Its
hand checks are in `test_check.py` beside it.

The saved choice belongs to the code at commit `d247d18`. The runner
refuses it once a module that `bin/e2.ml` or `bin/e2_recovery.ml` uses
has changed, through other modules too, or a script or setting of the
study. It names the files, and a commit that has the code of the choice.
The rest of `lib/` may change, and the choice and its records may be
committed apart. Today's code is refused. Regenerate the report from a
checkout of `d247d18`. Test the records on later code with
`python3 -B runs/e2-grouping/check.py --replay e2-recovery`.
[On another machine](#the-last-two-studies-on-another-machine) says
how far the figures hold.

* **File names** give the settings of a choosing run.

  | Name | Parts |
  |---|---|
  | `fit-0-1` | Least squares with the grouping given: `c` = 0, then `project` (1 yes, 0 no) |
  | `group-32-0.2` | The chosen fit with the grouping learned: wait of 1/32 of the budget, then rate threshold 0.2 |
  | `constant-0.01` | Gradient step held at 0.01 |
  | `plain`, `pair` | The recorded Shared and Pair arms, repeated as anchors |

* The [grid](e2-recovery/settings.json) uses zero for no forgetting.
  Otherwise at label n the previous information gets weight
  1 − 1/(c + n/2). Start the inverse covariance at ten times the
  identity. All lines start at one half with zero slope.
  `project` limits the line used to advance the item. The
  coefficients saved per host are the raw fit.
* `key` gets the action grouping immediately and `delayed` gets it
  after the same prefix as `learned`. Only the last learns it.
  `support` counts prefix examples by action then bit. In these
  records touch means selected. Hits, misses, extras and gap ages
  use the true layout. Variance covers all used pooled inputs.
  Source weights count line coefficients. Auxiliary counts include
  two gradient weights per separate line and three covariance
  entries per least-squares line. Grouping counters include the
  shared history. Head weights count prediction coefficients.
* [Seed rows](e2-recovery/seeds.csv) report paired differences from
  immediate keyed least squares. Gap columns give sticking item
  errors in the four intervals above. `gap_closed` compares sticking
  head error with the constant predictor (0.0820) and that seed's
  Idle. The arm labelled `constant` learns with a constant step
  of 0.01. The summary
  averages indicators and counts except that arrivals and failures
  are totals. Existing Pair, Shared and Idle lack a doubling grid.
  Blank arrival times on a measured grid mean no sustained pass.
  A non-finite run records its first failed step from zero and
  leaves the arm's means blank.

## The late climb

Run `--phase choose`, commit [selection](e2-climb/selection.json),
then run `--phase report`, all under `opam exec --`. The rules above
for a clean checkout, resuming and unedited records hold here too.
Run hand checks with `python3 -B runs/e2-climb/test_study.py`.

The saved choice belongs to the code at commit `1e4c495`. The runner
refuses it by the rule of [the recovery study](#learning-recovery), and
today's code is refused. Regenerate the report from a checkout of that
commit. Test the records on later code with
`python3 -B runs/e2-grouping/check.py --replay e2-climb`. Hand checks of
the refusal, here and in [the grouping study](#which-pulls-matter), are
in `opam exec -- python3 -B runs/test_saved.py`.

* **Choosing files** are named `fit-c-limit`. The first part is the
  forgetting setting `c` of the section above. The second is how the
  fitted line is limited.

  | Limit | Line used to predict | Line kept by the fit |
  |---|---|---|
  | `false` | As fitted | As fitted |
  | `true` | Slope cut to ±0.9999, then the offset | As fitted |
  | `value` | As fitted, with the item's value kept from 0 to 1 | As fitted |
  | `slope-store` | Slope cut only, with the value kept from 0 to 1 | The cut line |
  | `store` | As `true` | The cut line |
  | `best` | Best fit among lines that stay from 0 to 1 | As fitted |
  | `best-store` | As `best` | That line |

* **Reporting arms.** `idle` gets its climb from the answer key. It has
  no learned line to diagnose, so its rows give errors only. `old` is the
  rule of the section above, `free` has no limit and `new` is the
  chosen rule. `-given` has the true grouping from the start and
  `-wait` has it after the wait. `-input` adds the exact previous
  value. `old` and `new` alone use no answer key.
* **Climb.** `climbed` counts sticking items whose line in use, started
  at 1/N, stays within 0.1 of the truth for 4N steps. It follows the
  bare line, without the bound on the value. `climbed_bounded` keeps
  the value from 0 to 1 at each step, as `value` and `slope-store` do.
  `accurate` counts items with final error below 0.005.
* **Running away.** `largest` is the largest absolute value an item
  took. `variance` is the largest variance of one item's fit inputs.
* **Gap columns** give sticking item error in the four intervals above.
  Those ending in `_bias` give the item's answer minus the truth.
* **Totals.** In [table.csv](e2-climb/table.csv) and
  [choose.csv](e2-climb/choose.csv) counts are totals over seeds,
  `largest` and `variance` are maxima and the rest are means.
  [verdict.json](e2-climb/verdict.json) applies the decision rule in
  [settings.json](e2-climb/settings.json).

### The last two studies on another machine

[Learning recovery](#learning-recovery) and
[the late climb](#the-late-climb) were recorded on a Mac with Apple
silicon. All 329 arms of the two were rerun on rog-nv-linux, an x86 Linux
machine with an Intel processor, with the code of commit `277ff40`. The
choices, verdicts and tables were then built again from those runs with
each study's own functions. The records here did not change.

**The conclusions hold.** Every choice is the same: the fit, the constant
step and the grouping test of the first study, and the limit of the
second. So are both verdicts. Every arrival comes at the same step, every
failure too, and every item selects the same pulls.

**The counts hold, except one.** In [choose.csv](e2-climb/choose.csv) the
choosing arm `fit-200-true` has 12 items that find the climb, not 13. No
document quotes that count, and the arm was not chosen.

**Six quoted means differ in their last digits.** None of them belongs to
the rule chosen for the late climb. Its rows are the same to every printed
digit.

| Quoted figure | Mac | rog-nv-linux |
|---|---:|---:|
| Recovery, grouping given: sticking item | 0.07221 | 0.07220 |
| Climb, choosing, earlier rule: sticking item | 0.05442 | 0.05423 |
| Climb, choosing, earlier rule: overall D | 0.00625 | 0.00621 |
| Climb, reporting, earlier rule, grouping learned: sticking | 0.02207 | 0.02208 |
| The same, item error 17 to 64 steps after a pull | 0.04877 | 0.04882 |
| The same, over 64 steps after a pull | 0.11268 | 0.11276 |

**Single runs move more.** The final error of one choosing run,
`e2-recovery/choose/20031/fit-800-1`, falls from 0.00815 to 0.00784. No
reporting run moves by more than 0.2%, and none crosses the target.
No arm repeats exactly. In 205 of the 329 only rounding differs, by the
rule [below](#which-pulls-matter). In 34 more only rounded numbers differ,
but by more than that rule allows. In the last 90 a count changes too: how
often an item's value left the unit interval, or its line was cut.

**Where the larger moves come from.** Every arm that moved by more than
rounding fits an item's line by least squares to the item's own earlier
values. With exact values in their place, all 25 least-squares arms moved by
rounding only. So a last digit seems to grow by passing through the item's
own fit again and again. The five other arms with exact values, `step-input`,
use the gradient step. They diverge on both machines at the same steps, and
what they saved until then moved by rounding only. The rule
chosen for the late climb, which later studies use, moved by rounding only
in 85 of its 86 arms, and by 2 · 10⁻⁸ in the other. That may be why later
studies move less.

The first seeds had been rerun before on minix-amd-linux, another x86
machine. On those seeds rog-nv-linux gives the same number of arms of each
kind, and the same figures where both were written down.

## Which pulls matter

Run `--phase choose`, commit [selection](e2-grouping/selection.json),
then run `--phase report`, all under `opam exec --`. The rules of the two
sections above for a clean checkout, resuming and unedited records hold
here too. Run hand checks with `python3 -B runs/e2-grouping/test_study.py`.

The saved choice belongs to the code at commit `e35c57e`. The runner
refuses it by the rule of [the recovery study](#learning-recovery), and
today's code is refused. The climb study's code, settings and choice count
too. Regenerate the report from a checkout of that commit. The checker of
later code can still test the records, with
`python3 -B runs/e2-grouping/check.py --replay e2-grouping`.

* **A rule's name** is its test, level and window. `change:0.2:16` is the
  earlier test: a change above 0.2 in the opening rate within 16 pulls.
  `evidence:0.001:A/8` asks the evidence to pass log(A/0.001) within A/8
  pulls, where A is the number of actions.
* **Counts.** Each `count.json` comes from the test alone, with nothing
  trained. Resuming counts again and keeps a record that agrees. It lists the pulls missed and added as host then action.
  `short` counts missed pulls with fewer than 24 examples of either
  outcome. `weakest` is the least evidence for a pull that matters and
  `strongest` the most for one that does not, in nats.
  [choose-counts.csv](e2-grouping/choose-counts.csv) and
  [counts.csv](e2-grouping/counts.csv) add them up over the seeds, but
  keep the extremes of `weakest` and `strongest`. The prefix digest
  covers two bytes per pull, low byte first.
* **Reporting arms.** `old` has the earlier test and window. `window` and
  `evidence` each take one part of the chosen rule and `new` takes both.
  `wait` is given the true grouping after the same wait. The columns are
  those of the late climb. The runner refuses a learner whose selections
  differ from the count's.
* **Verdict.** [verdict.json](e2-grouping/verdict.json) applies the
  conditions in [settings.json](e2-grouping/settings.json) to `new` at
  each size. `both` is true only if both sizes pass.
* **Checks.** Under `opam exec --`, after a build, `python3 -B runs/e2-grouping/check.py`
  makes the stream behind each `count.json` again, compares its digest and
  rebuilds the selections from it, independently of the OCaml code. It does so for the
  choosing seeds at all three waits and for the reporting seeds, in under a minute.
  With `--replay` and the name of a study it reruns every
  recorded arm of that study instead and compares the results. A replay builds its
  programs, and first says [what it runs](#do-recorded-runs-still-count). It knows
  `e2-recovery`, `e2-climb`, `e2-grouping`, `e2-reach`, `e2-found`,
  `e2-heads`, `e2-clock`, `e2/confirmation`, `e2-supplied`, `e2-fresh`,
  `e2-copies`, `e2-change` and `e1-startup`.
* **The slow cells.** In `e2/confirmation` and `e2-fresh` the trace cell and
  the GRU at 64 drawers take up to 52 minutes a seed. A replay leaves them out and says how
  many, unless `--cells` asks for them. The other arms of `e2/confirmation` take about 38
  core-minutes a seed, and 19 core-hours for all 30 seeds.
* **Replays in pieces.** `--quick` reruns only the first seed of each phase
  and size, or of each phase and world in `e1-startup`. `--seeds 20031 20081`
  reruns only the seeds given. A piece ends by counting the arms it skipped
  and naming their seeds, which `--seeds` takes for the next piece. Records
  repeat only when every seed has run, in one replay or in pieces, all with
  the same build, and the slow cells too. The comparison is exact, and these
  records were made on a Mac with Apple silicon. An x86 Linux machine rounds
  differently, and nearly every arm differs there.
* **An arm that differs.** The lines under it count the rounded numbers
  that moved, give the largest move as a share of the recorded number, and
  count every other change: a step, a count, an event, its place in a list
  or a missing value. The arrival that a study reads off the grid of errors
  is worked out for both runs and counts too. Other limits that a study
  puts on an error, such as that on the final one, are not checked. The
  last line says `ROUNDING ONLY` if nothing else changed and no number
  moved by more than 10⁻⁸ of its size. The arm still counts as different.

  As in [the E1 chain](e1-chain/compare.py), the share of a candidate that
  was not chosen is set apart if it is below −1 in both runs. It divides by
  an error close to zero. The report lists each one, and the limit leaves
  them out. A list of records is compared up to the first pair about
  different things.

  `ROUNDING ONLY` clears an arm, but its absence does not convict one. On
  x86 Linux the first seeds of `e2-grouping` and `e2-heads` moved by
  rounding only. In `e2-climb` and `e2-recovery`
  [124 of 329 arms](#the-last-two-studies-on-another-machine) moved
  further, 90 of them in a count, although the same records repeat on a
  Mac. Settle such an arm on the kind of machine that made the records.
  In `e1-startup` no step, count or creation differed on x86 in any of the
  1,848 arms. There 566 moved further. In each the number that moved most
  was the `head_error` of a candidate, always below 10⁻¹⁷. On the first seed
  of `e2/confirmation` 61 of 62 arms moved by rounding only. The GRU at 16
  drawers drifted apart by up to a sixth of an error, with the same arrivals
  and counts. On a Mac with Apple silicon all these arms repeat exactly, and
  so do the 12 arms that `--quick` runs of `e2-clock`.

## Items the learner finds

Run `--phase pilot` or `--phase report` under `opam exec --`, two
learners at a time. A full report takes about 1.1 core-hours. The rules
above for a clean checkout, resuming and unedited records hold here too.
To run it in pieces, give `--drawers` or `--seeds`. A piece writes
records and no table, so finish with a full run and `--resume`. Nothing
was chosen on the pilot seeds, so there is no selection file.

* **Settings.** The arms are those of the [growth study](#workshop-growth)
  with settings after the usual arguments, each written key=value.
  `bin/e2.ml` lists them. `update` names an item's update, `group` and
  `look` its grouping rule and the labels it watches, `schedule` the
  hosts to add and when, and `heads=restart` starts every head's step
  again when items arrive. The [next study](#the-heads-when-an-item-comes-late)
  has other rules for `heads`. To repeat the study with one more setting, add
  an entry to `arms` in `study.py`.
* **Arms.** `supplied` has one item per cause from the start and `found`
  creates them. `-old` is the recorded update and `-new` the later one.
  `restart` is `found-new` with the heads restarted. `frozen-new` counts
  age to 16 steps, at 64 drawers only. `early` replays every host of
  `found-new` from the start. `first` replays the first host of each cause
  at the step it was found. In the pilot `again` replays them all at their
  own steps and must repeat `found-new` exactly.
* **Items.** [items.csv](e2-found/items.csv) has a row for each item. A
  `copy` came after another item for the same cause. `watched` counts
  labels up to the look and `trained` those after it. An old item does not
  watch, so all its labels train. `missed` and `extra` compare the chosen
  pulls with those that touch the cause. `climbed` is `climbed_bounded` of
  [the late climb](#the-late-climb). `error` covers the last 10,000 pulls.
* **Causes.** [causes.csv](e2-found/causes.csv) has a row for each cause,
  also when it has no item. Admission, look and labels are those of its
  first item, `item` is the error of its best one and `head` that of the
  heads on its pulls. `state` is the first thing that stands in the way,
  as defined in [settings.json](e2-found/settings.json).
  `known_at_last_check` says whether an item had looked by the last
  doubling check. For an old item, whether it was admitted by then.
* **Seeds and totals.** Per seed, `last_cause` is the step at which the
  last cause got its first item. `least_trained` is the fewest labels any
  first item had left. `batches` counts the steps with an admission. In
  [table.csv](e2-found/table.csv) counts are totals over seeds, these two
  are the extremes and the rest are means.
* **Checks.** After a build, `python3 -B runs/e2-found/check.py` rebuilds
  every item's look from the streams, independently of the OCaml code.
  Run hand checks with `python3 -B runs/e2-found/test_study.py`.

## The heads when an item comes late

Run `--phase choose`, commit the choice, then run `--phase report`, both
under `opam exec --`, two learners at a time. They take about 0.45 and 0.9
core-hours. The rules above for a clean checkout, resuming, pieces and
unedited records hold here too. The report refuses a choice that is not
committed or that other code made, by the rule of
[the recovery study](#learning-recovery).

The saved choice belongs to the code at commit `c6de72b`, and today's code is
refused. Regenerate the report from a checkout of that commit. Test the
records on later code with
`python3 -B runs/e2-grouping/check.py --replay e2-heads`, whole or
[in pieces](#which-pulls-matter).

* **Arms.** `found` creates its items and `supplied` has one per cause from
  the start, as in [the study before](#items-the-learner-finds). After the
  dash comes the rule for the heads, described in
  [settings.json](e2-heads/settings.json). For `bin/e2.ml` it is the value
  of `heads`, and `today` leaves that setting out.
* **Choice.** [selection.json](e2-heads/selection.json) has the comparisons,
  the eligible rules, the winner and the rules to report. Files that start
  with `choose-` come from the choosing seeds. On those the arms that the
  study before had run must repeat its pilot records.
* **After a change.** [after.csv](e2-heads/after.csv) has a row for each
  10,000 pulls that follow an admission or a look, read at one pull in ten.
  `after=10` asks `bin/e2.ml` for them. `admitted` and `looked` count what
  happened at that step. `others` counts further such steps inside the
  block. A change too close to the end has no row.
* **Seeds and totals.** The columns are those of the study before, with
  these added. `second_half` is the error over the second half of the
  stream, read at every 100th pull. `admitted_D` and `admitted_coin` average
  the blocks after admissions, first within a seed. `looked_` does the same
  for looks. `median_arrival` and `median_fine` are over arriving seeds.
* **Times.** [ratios.csv](e2-heads/ratios.csv) divides the arrival of found
  items by that of supplied ones under the same rule. `joint` counts the
  seeds where both arrive and `within_twice` those where found items take
  at most twice as long. `low`, `median` and `high` are quartiles.
* **Items and causes.** The items are the same under every rule, so
  [items.csv](e2-heads/items.csv) lists them once, under `today`.
* **Checks.** After a build, `python3 -B runs/e2-heads/check.py` rebuilds
  every look from the streams and computes the arrivals and verdicts again
  from the saved blocks. It refuses an arm that differs from `today` in any
  block that ends before its rule can act, the final block and those after a
  change included. Where a rule never acts, `second_half` must agree too. With `--phase choose` it does the same for the
  choice. Hand checks are in `python3 -B runs/e2-heads/test_study.py`.

## The step of a waiting candidate

Run the commands above under `opam exec --`, two learners at a time. In the
workshop `--phase choose` and `--phase report` take about 0.17 and 0.55
core-hours, and E1 takes about 0.16. The rules above for a clean checkout,
pieces and unedited records hold here too.

* **Which program.** Each record names the SHA-256 of the program that made
  it as `program`. With `--resume` a record is kept if the program, its
  command and the stream are the same, whatever commit built the program. So
  a run counts for any commit whose program has that checksum.
* **Arms in the workshop.** `keep` and `restart` find their items and differ
  in `fits=restart` alone. `supplied` has one item per cause from the start.
  The [settings](e2-clock/settings.json) hold the test and its one
  correction. Files that start with `choose-` come from the choosing seeds. On
  those `keep` and `supplied` must repeat the records of `e2-heads`.
* **Seeds and totals.** The columns are those of the two studies before, with
  these added. `all_found` is the step by which every cause has an item and
  `all_looked` the step by which every cause has one that has looked. Both are
  blank if a cause has none. `looked_by_half` counts the causes that have one
  at the last but one doubling check. `steps`, `first_step`, `last_step` and
  `gap` describe the steps at which items arrive, `gap` being the median
  between them. `matches` counts the labels of all candidates and `since`
  averages a winner's labels since the step before. `split` is the first step
  at which the two clocks admit different items.
* **Pairs.** [differences.csv](e2-clock/differences.csv) gives restart less
  keep on the same streams, the standard error of that mean and the streams
  where it is lower, equal and higher.
* **Checks.** The runner refuses two clocks that differ at the first admission
  or in any block that ends before the split. After a build,
  `python3 -B runs/e2-clock/check.py` does so again without the study's code.
  It also rebuilds every look, the matches, the arrivals and the verdict from
  the streams and saved blocks. Hand checks are in
  `python3 -B runs/e2-clock/test_study.py`.
* **E1.** `discard128`, `carry128` and `restart128` run on seeds 31 to 33, on
  101 to 130, where the question came from, and on the fresh 131 to 160. On
  the first two sets the older rules must repeat `e1-startup`. The columns
  have the meaning they have there. Hand checks are in
  `python3 -B runs/e1-clock/test_study.py`.

## The fresh series

The first series, `e2`, and this one stand side by side under one rule. The
first gave no larger limit to judge. [E2](../docs/experiments.md#do-the-verdicts-change-on-fresh-streams)
says what the verdicts mean.

| Drawers | Series | Keeping | Finding with at most N/2 items | Finding with at most 2N items |
|---|---|---|---|---|
| 16 | First | Fails | Undecided | Not judged |
| 16 | Fresh | Fails | Fails | Holds |
| 64 | First | No verdict | Undecided | Not judged |
| 64 | Fresh | Holds | Fails | Holds |

Run the command above under `opam exec --`, then
`python3 -B runs/e2-fresh/tables.py` to write the tables from the records.
The whole series takes about 36 core-hours. The two cells at 64 drawers are
34 of them. `--phase trial` takes about 0.35 core-hours.

* **Pieces.** `--drawers`, `--arms` and `--seeds` choose the runs of a piece
  and `--workers` the number of processes, from one to four. None of these
  enters a record. All runs of a piece wait in one queue, the longest first.
  A run that is already recorded is kept, so a piece that was interrupted can
  simply start again.
* **Which program.** Each record names the checksum of the program, its command
  and its stream, as in the section above. A series has to come from one
  program. The runner refuses to replace a whole record made by another one.
  To repeat the series with another compiler, delete `e2-fresh/series` first.
* **Settings.** [settings.json](e2-fresh/settings.json) holds the seeds, every
  command and the rule. The runner refuses commands that differ from what
  the settings of the earlier studies would give. The tables refuse a series
  whose settings were not the same at each record's commit.
* **Arms.** `supplied` has one item per cause from the start. `found-half`
  makes its own, at most N/2, and `found-wide` at most 2N. `trace` and `gru`
  are the trained cells and `oracle` has the exact beliefs.
* **Totals.** In [table.csv](e2-fresh/table.csv) `T` is the doubling grid and
  `fine` the finer one. `low` and `high` are the quartiles. A failed run counts
  in `seeds` and `failed`, and leaves the means of its arm blank. Other figures
  are means per seed, except `below` and those that start with `seeds_`,
  which count seeds. `asked` counts requests for an item and `refused` those
  turned away by the limit. The same handle asks again at every check, so
  `asking_hosts` and `refused_hosts` count each handle once.
* **Seeds, items and causes.** [seeds.csv](e2-fresh/seeds.csv) has a row for
  each run with its weights, updates and cost. `source_weights` are those in
  use at the end and `source_reserved` those a full limit would need.
  `test_initial` and `test_weights` belong to the creation test, at the start
  and at the end. `all_covered_at` is the step by which every cause has an item,
  blank if one never has. [items.csv](e2-fresh/items.csv) and
  [causes.csv](e2-fresh/causes.csv) have the columns of `e2-found`.
* **Times.** [ratios.csv](e2-fresh/ratios.csv) divides the arrival of `arm` by
  that of `against`. `ratio_of_medians` takes each arm's own arrivals. `low`,
  `median` and `high` are quartiles over the `joint` seeds where both arrive.
* **Verdict.** [verdict.json](e2-fresh/verdict.json) applies the rule at each
  size, with the arrivals and medians it rests on.
* **Trial.** Files that start with `trial-` come from seeds 20031 to 20033 and
  decide nothing. There every arm but `found-half` must repeat an older
  record. The cells at 64 drawers do so on the first 524,288 pulls of one seed.
* **Checks.** After a build, `python3 -B runs/e2-fresh/check.py` makes every
  stream again. Without the study's code it computes the tables and verdicts
  anew and compares every column, with weights, updates and test fits counted
  from the items and the stream. The errors in each block, the requests and
  refusals of each handle and the machine's time, speed and memory exist only
  in what the learner printed, so there it compares the tables with that.
  `refusing_checks` is such a figure too, and has to fit the refusals. The
  check also refuses found arms that differ in any item or scored block
  before the smaller limit first turns an item away. Hand checks are in
  `python3 -B runs/e2-fresh/test_study.py`.

## A change of structure

The workshop changes once, after the usual stream, and learners that go on
are set beside new ones that start at the change.
[E2](../docs/experiments.md#q3--a-change-of-structure) has the protocol and the
rule, and [the results](../docs/experiments.md#what-came-out-when-the-world-changed).

Run the command above under `opam exec --`, then
`python3 -B runs/e2-change/tables.py` to write the tables and the verdicts from
the records. With `--phase trial` both do the same for the trial on seeds 20031 to
20033, which concludes nothing. Its tables begin with `trial-` and it has no
verdict.

* **Frozen.** The arms, settings, rule and seeds were pushed as commit
  `b2540916e4cd4c1f431f5f77f29f00405cc537d0` before the first stream of the
  series, 20241 to 20270. Every record names that commit. The tables refuse
  records made with other settings. `tables.py` and `settings.json` must also stay as they are
  for [another study](#do-recorded-runs-still-count).
* **Making the series again.** The runner never replaces a record of another
  program, and the program has changed since. So use a checkout of the frozen
  commit, which has no series yet:
  `git worktree add --detach ../series b2540916e4cd4c1f431f5f77f29f00405cc537d0`.
  Run the command there. Apart from the machine's time, speed and memory, the
  `result` of each file must equal the one here.
* **Two programs.** The series ran on the program with SHA-256 `c4e70088…`. Centred
  heads came to `bin/e2.ml` later, and with them the program is `cb402614…`. It
  repeats 27 of the 810 runs, every arm at both sizes on one stream, 16-20241 and
  64-20247. The others were not run again, by a
  [scope decision](https://github.com/lukstafi/deep-schema/issues/95#issuecomment-8225942233).
* **Cost.** The series takes 13.4 core-hours, or 3.5 hours with four workers, and
  the trial 1.8. A seed takes about 11 processor minutes at 16 drawers, most of it
  for the GRU, and 16 at 64, most of it for the found items.
* **Pieces, programs and settings** work as in the section above. The commands
  must be those of `e2-fresh` with room for the items handed over later, and
  without its blocks after each admission.
* **Streams.** `e2.exe --generate-change N 4 SEED BEFORE AFTER` writes the
  usual stream of BEFORE pulls after the first one, then the change, then again
  a first pull and AFTER more. The first pull after the change is never scored.
  A learner that goes on trains on it. A new one takes it as its history.
* **Places.** `places` gives for each drawer the drawer whose place it takes. A
  place fixes the kind, the group and the mark. Drawers 0 to 3 were the first
  group, with marks 0, 1, 0 and 1. `e2.exe --places N 4 SEED` prints it.
* **Records.** Blocks count from the change. Steps of admissions and looks, and
  counts of updates and fits, run from the learner's own start. `before` is the
  whole record of a learner that goes on as it stood at the change. A new
  learner has none.
* **Arms.** Each has an entry under `arms` in
  [settings.json](e2-change/settings.json). `source` names the learner, `start`
  is what `change=` does in `bin/e2.ml`, and `words` holds further settings of
  that program. `trial_sizes` takes the place of `sizes` in the trial. The
  tables and the rule set an arm beside the fresh start of its source. The
  arms that remove items use `change=BEFORE:deleted` and `stale=remove`. The
  source `lean` adds `copies=first` to the one that finds its items.
* **Removals.** `removals` in a record lists each item that went: the step, its
  handle, the step it was made at, and the handle of the item that spoke for
  it. The last is empty for a stale item and for the deletion. The list runs
  from the learner's own start, as `events` does.
* **Tables.** [seeds](e2-change/seeds.csv) has a row for each run,
  [table](e2-change/table.csv) one for each arm, and
  [pairs](e2-change/pairs.csv) sets each arm beside its fresh start.
  [verdict.json](e2-change/verdict.json) applies the rule. `enough` says there
  whether a rule that removes items suffices.
  `fine` is the grid that decides and `T` the doubling one. With `before_`
  they speak of the time before the change. `D` is the error over the last
  10,000 pulls and `first_D` that over the 10,000 from the first check on. The
  names of the five kinds of drawer end in `stayed` or `new`. With `missed_`
  they are means over the streams that do not recover. `mates` is how many of
  its three group mates a convention drawer keeps. `items_since` counts items
  made after the change. `stale` counts older ones on a handle whose drawer
  changed. `new_covered` counts the `new_causes` that have an item made after
  the change. `fewest_free` is the least number of handles without an item in
  any new group at the change, and `fewest_open` the least that no item speaks
  for either. `removed_before` and `removed` count the items that went before
  and after the change. Of the latter, `copies_removed` had a speaker, and
  `stale_removed` went by their own look after the change moved their cause.
  `unchanged_removed` counts, over the whole run, those that went by their own
  look though their cause was the same. `last_stale_gone` is when the last
  stale one went, in steps after the change.
* **New groups.** [groups.csv](e2-change/groups.csv) has, for each arm that finds its items, on
  how many streams a new group never got one, and when the last new group got its first.
  `python3 -B runs/e2-change/groups.py` writes it from the records in a few seconds.
* **Length of a look.** [looks.csv](e2-change/looks.csv) counts, for looks of
  1,024 and 512 labels on the trial's streams, how many lost a pull that matters
  while the cause was the same, and how soon the handles whose cause changed lost
  one. After a build, `python3 -B runs/e2-change/looks.py` writes it in a few
  seconds. The [counter](../test/looks/looks.ml) says which looks it takes.
* **Checks.** After a build, `python3 -B runs/e2-change/check.py` makes every
  stream of the series again, and with `--phase trial` those of the trial. This
  takes about 9 minutes and 1 minute. It works out the exact filter from the recorded
  places and the closed form alone. It then compares the outcomes with it, and
  so does it with the constant answer's error in every block. It rebuilds the
  items' looks and computes the tables again. It replays the life of every item
  and refuses a removal that the rules do not ask for, or one that is missing.
  `python3 -B runs/e2-change/test_study.py` compares learners across a change
  with usual ones on short streams.

## Removing copies

[E2](../docs/experiments.md#can-a-learner-manage-with-n2-items) says what came
out. Run the command in the table above under `opam exec --`, then `tables.py`.
The series takes about 0.9 core-hours and `--phase trial` about 0.4. Pieces,
programs and kept records work as in [the fresh series](#the-fresh-series),
whose runner this is.

* **Arms.** `supplied`, `found-half` and `found-wide` have the commands of
  `e2-fresh`. In `first-half` and `first-wide` a handle that a looked item chose
  gets no item, and an item that watches there goes at that look. In `both-half`
  and `both-wide` it goes at its own look, if both items chose the other's
  handle. `half` allows N/2 items and `wide` 2N. An item that goes at its own
  look starts no head again, whatever `heads` says. Every arm here has
  `heads=restart`, which goes by admissions alone.
* **Seeds.** The trial, 20031 to 20033, chooses between the two rules and writes
  [selection.json](e2-copies/selection.json). There the first three arms must
  repeat their records in `e2-fresh/trial`. The series, 20231 to 20240, runs
  the chosen rule. The tables refuse it if the settings or the choice differ
  from those at a record's commit.
* **Items left.** [items.csv](e2-copies/items.csv) and
  [causes.csv](e2-copies/causes.csv) list the items at the end, with the columns
  of `e2-found`. In [seeds.csv](e2-copies/seeds.csv) `items`, `copies`, `covered`
  and `all_covered_at` count these alone.
* **Items made and removed.** `made`, `copies_made` and `removed` count every
  item there was. `wrongly_removed` are those with another cause than the item
  that spoke for them, and `firsts_removed` those that were the first for their
  cause. `most_alive` is the most at one time. `silenced` counts the checks at
  which a handle passed its test while an item spoke for it, and
  `silenced_hosts` counts such handles. `all_looked_at` is the step by which every
  cause has an item that has looked, blank if one never has.
  [removals.csv](e2-copies/removals.csv) has a row for each removed item, and
  `speaker` is the handle of the item that spoke for it.
* **Times.** [times.csv](e2-copies/times.csv) follows the cause whose item looks
  last: its first item, the item that looked (`item`), the look and the arrival.
  `limit` is twice the handed items' time on that stream and `error_at_limit`
  the error at that check.
* **Test.** [verdict.json](e2-copies/verdict.json) puts every found arm to the
  test in [settings.json](e2-copies/settings.json).
* **Checks.** After a build, `python3 -B runs/e2-copies/check.py` makes the
  streams again and compares every column of every table, as for `e2-fresh`. It
  replays each item's life, rebuilds every look from the stream and refuses a
  removal that the rule does not ask for, one that is missing, and an item for a
  handle that was spoken for. Hand checks are in
  `python3 -B runs/e2-copies/test_study.py`.

## A wrong pull on purpose

[E2](../docs/experiments.md#can-dropping-spare-copies-lose-a-cause) says what came
out. All runs are from mac-studio.

* **To make the tables again** from the records, run
  `opam exec -- dune build bin/e2.exe`, then `python3 -B runs/e2-wrong/tables.py`. It
  runs no learner, but it makes some streams again.
* **To run the study again**, run the command in the table above, then `tables.py`. It
  takes about 1.8 core-hours. `--drawers` and `--seeds` run a piece of it, and `--workers`
  up to four processes. Whole records of the same program are kept. After a change to the
  program the study refuses them (`MISMATCH`), as in [the fresh series](#the-fresh-series),
  whose runner this is. Then remove the stream folders (`16-*`, `64-*`) in a separate
  checkout first.

* **The setting.** `wrong=HOST@BORN:PULL` in `bin/e2.ml` makes the item admitted at
  the handle HOST at the step BORN choose PULL too at its first look. It is off by
  default. The output then has `wrong`, with the step of that look.
* **Arms.** `kept` is `first-half-centred` of `e2-centre`, at most N/2 items with copies
  removed. `weeded` adds `stale=remove`. Both leave out `after=10`, which adds one
  field to the output and cannot go with `stale=remove`.
* **Runs without a mistake.** `kept-plain` and `weeded-plain` come first, because the
  cases are drawn from them. On the development seeds `kept-plain` must repeat the
  record in `e2-centre`. All others must have the items of the record in `e2-centre`
  or `e2-copies`.
* **Runs with one.** `kept-13x20` is the run in which the item of handle 13 chooses
  pull 20. Two such pairs in a name are two mistakes. [settings.json](e2-wrong/settings.json)
  says how the cases are drawn.
* **What a record keeps.** The items, admissions and removals, and of each scored block
  the overall error and those of the causes concerned. `whole` is the checksum of the
  whole output without the machine's times. It also keeps what the run took:
  updates, weights, test fits, throughput and peak heap. [costs.csv](e2-wrong/costs.csv) has the
  means by size and arm over all 638 runs, and the highest peak heap.
* **Cases.** [cases.csv](e2-wrong/cases.csv) has a row for each run with a mistake.
  `erring` is the handle of the item that errs, `at` its look and `pull` what it names.
  `lost` says whether the cause named has no item that has looked at the end, and
  `others_lost` counts other such causes. `wait` is how much later the cause gets its
  first looked item than without the mistake. `by` says whose item that is: that of the
  handle `named`, of the `same` handle as without the mistake, or of `another`.
  `removed_there` is 1 if an item that watched at the handle went at once. `went_after`
  is how long the item that erred stayed, and `gap` how long its own cause then had no
  looked item. `mean_ratio` and `end_ratio` compare the overall error with the run
  without the mistake, as a mean over the stream and over the last 10,000 pulls. The mean
  over the stream is estimated from the scored blocks.
  `named_error` and `erring_error` are the differences in the mean error of the two
  causes.
* **Groups.** [table.csv](e2-wrong/table.csv) sums them up. `possible` counts the
  mistakes of a group that can matter on these streams, and `planted` those that ran.
* **Natural mistakes.** [natural.csv](e2-wrong/natural.csv) lists every wrong pull that
  an item chose by itself, by today's rule, in seven studies without a change. Runs that
  share a look count once. [rates.json](e2-wrong/rates.json) has their number for each
  look and foreign pull, and `two`, the chance that a stream loses both handles of a
  sticking drawer.
* **Checks.** After a build, `python3 -B runs/e2-wrong/check.py` makes the streams again,
  replays each item's life, rebuilds every look from the stream and works out the tables
  again. In `weeded` the item that errs must go at its next look, by the planted pull
  alone. Hand checks are in `python3 -B runs/e2-wrong/test_study.py`.

## A first look at 256 drawers

Run the command above under `opam exec --`, then
`python3 -B runs/e2-look/tables.py`. The runs take about 0.9 core-hours, and up
to 400 MB for each process and as much again in the script that feeds it. With
the records there and the same program, the command checks them and runs nothing.
It refuses records of another program. To make them again after a change to the
learner, or on another machine, first remove the folders `20031`, `20032` and
`20033` in `runs/e2-look`. `--seeds` runs some of them alone.

* **What ran.** [settings.json](e2-look/settings.json) holds the seeds, the length,
  the commands and the rule for stopping. `--phase found` has the two arms that
  find their items. The runner refuses it, because the handed items miss.
* **Records.** They follow the rules of `e2-fresh`. Each names the program, its
  command and its stream, and a whole one is never replaced. A stream takes two
  bytes a pull and 134 MB, so only its command and digest are kept.
* **Lengths.** [lengths.csv](e2-look/lengths.csv) has a row for each length at which
  a run could have stopped. `check` is the last check on the doubling grid that
  fits, and the errors are from there. The rows at 16 and 64 drawers come from
  `e2-fresh/trial` on the same seeds. [seeds.csv](e2-look/seeds.csv) has the full
  runs with their weights and cost.
* **Items.** [items.csv](e2-look/items.csv) and [causes.csv](e2-look/causes.csv) have
  the columns of `e2-found` and these. `waited` counts a handle's labels until
  its item came. `watched_fewest` is the smallest number of examples that the
  look had for an outcome of a pull that matters. `own_fewest` is the smallest
  number of labels among the item's own lines, and `own_fewest_usual` the same
  at the usual length. `window_error` is the item's error over the last 512 × N
  pulls.
* **Time since the last pull.** [gaps.csv](e2-look/gaps.csv) sorts the items' error,
  mean answer and exact belief by it, over the last 512 × N pulls of each length.
  The learner does not print this. `replay.py` learns every item again from the
  stream. It compares the error in every scored block after an item's look with
  the learner's record. Its head says why rounding needs some room at 256
  drawers.
* **Heads.** [heads.csv](e2-look/heads.csv) has the heads' error on each kind of
  cause at the last five checks of the doubling grid, with exact beliefs and with
  handed items. `step_alone` is what the heads' step would leave with exact
  beliefs and no noise. `labels` counts the pulls of one handle.
* **Checks.** After a build, `python3 -B runs/e2-look/check.py` makes every stream
  again and works out the tables anew without the study's code, in about three
  minutes on three processes. It learns every item again in its own way. It holds
  that against a plain pass, pull by pull, for all items at 16 drawers and the
  first of each arm at 64. At 256 drawers rounding can move an item's error, so
  there the errors and answers in `gaps.csv` are held to 1% and `window_error`
  to 10%. Hand checks are in `python3 -B runs/e2-look/test_study.py`.

## Centred heads

Run the phases below under `opam exec --`, each with `nice -n 15 sh
runs/e2-centre/regenerate.sh --phase`, then `python3 -B runs/e2-centre/tables.py`.
With the records there and the same program, a phase checks them and runs nothing. It
refuses records of another program and never replaces a whole one, so remove the
record folders to make them again. `--drawers`, `--sources` and `--seeds` run a part.

| Phase | What runs, with centred heads | Core-hours |
|---|---|---:|
| `exact` | Exact beliefs at 256 drawers | 0.3 |
| `handed` | Handed items at 256, if exact beliefs met their rule | 0.5 |
| `small` | All sources at 16 and 64 | 0.1 |
| `replay` | Today's step again, which must repeat its records | 0.2 |
| `found` | Found items at 256, if the handed items arrive | 6.9 |
| `cells` | The trace cell and the GRU at 16 and 64 | 3.5 |
| `cells-today` | Both with today's step at 64, on the two seeds that had no whole record | 2.2 |
| `cells-replay` | Both with today's step again, which must repeat its records | 0.4 |

* **Settings.** [settings.json](e2-centre/settings.json) holds the seeds, the lengths, the
  rules and what each phase needs before it may run. A centred run has the command of
  the recorded one and the words `step=centred`.
* **Records.** They follow the rules of `e2-fresh`. The runs with today's step are not
  copied. They stay in `e2-look`, `e2-fresh/trial` and `e2-copies/trial`, and `replay` has a
  receipt for each one that ran again. At 256 drawers a replay covers the first
  4,194,304 pulls of one stream and must repeat every block that ends there, those after an
  admission or a look included. Its receipt has the digest of these pulls alone.
* **Errors.** [lengths.csv](e2-centre/lengths.csv) has a row for each length at which a run
  could have stopped, with the errors of the last check on the doubling grid that fits.
  [seeds.csv](e2-centre/seeds.csv) has the last 10,000 pulls, the items' own errors and the
  cost. `made` and `copies_made` count items that went again too. `gap` is the median number
  of pulls between two steps at which items arrive.
* **Trained cells.** Another build of the program ran them, so their records have a
  [folder](e2-centre/cells) of their own. Those with today's step are in `e2-fresh/trial`
  at 16 drawers. At 64 the first seed's are in `e2/development` and the other two seeds' in
  this folder. The replay at 64 covers the trace cell's whole stream and the GRU's first
  524,288 pulls. [cells.csv](e2-centre/cells.csv) has the last 10,000 pulls, where
  `over_target` is the error over the target and `sticking_learned` the number of sticking
  drawers with an error below 0.04, half that of a constant answer. [cells-climb.csv](e2-centre/cells-climb.csv)
  has every check of the doubling grid, and [cells.json](e2-centre/cells.json) what the
  rule says.
* **Prediction.** [predicted.csv](e2-centre/predicted.csv) has what the step alone leaves at 256
  drawers. `wait` is the number of pulls for which the heads were taken to learn nothing.
  [window.csv](e2-centre/window.csv) has the share of an item's weight that a waiting
  candidate would take up over 512 labels, if the item already knew its cause.
* **Hours.** [hours.csv](e2-centre/hours.csv) scales the time per pull of the whole runs to ten
  seeds. Its columns are pulls per drawer.
* **Checks.** After a build, `python3 -B runs/e2-centre/check.py` makes every stream again,
  works out the tables and the verdict anew, holds the items of both steps against each
  other and learns the heads again at 16 drawers with exact beliefs. It works out the cells'
  tables and what their rule says from their records, and learns no cell again. Hand checks are in
  `python3 -B runs/e2-centre/test_study.py`.

## The series at 256 drawers

Run these under `opam exec --`, in this order.

```sh
nice -n 15 sh runs/e2-256/regenerate.sh --phase replay --workers 3
nice -n 15 sh runs/e2-256/regenerate.sh --phase series --workers 8
python3 -B runs/e2-256/tables.py
python3 -B runs/e2-256/check.py
```

Finding holds at both limits. All 40 runs arrive. Times and items are medians over the ten
streams, in brackets what was predicted for them. Errors are means.
[E2](../docs/experiments.md#does-finding-hold-at-256-drawers) has the details.

| | Exact beliefs | Handed items | Found, at most N/2 | Found, at most 2N |
|---|---:|---:|---:|---:|
| Arrive | 10 (10) | 10 (10) | 10 (10) | 10 (10) |
| Million pulls, `finest` | 1.88 (1.9) | 16.38 (15.0 to 17.9) | 26.39 (25 to 29) | 31.38 (31 to 36) |
| Over handed items, `finest` | | | 1.61 (1.65) | 1.92 (1.85 to 2.2) |
| Million pulls, `T` | 2.05 | 16.38 (16.38) | 32.77 (32.77) | 32.77 (32.77) |
| Error, conventions | 0.00004 | 0.00061 | 0.00055 | 0.00051 |
| Error, sticking drawers | 0.00033 | 0.00382 | 0.00142 | 0.00087 |
| Error, coins | 0.00021 | 0.00020 | 0.00032 | 0.00045 |
| Error, overall | 0.00015 | 0.0013 (0.0013) | 0.0007 (0.0008) | 0.0006 (0.0006) |
| Items at the end | | 96 | 96 (96) | 142 (139 to 153) |
| Copies among them | | 0 | 0 (0) | 46 (43 to 57) |
| Copies removed | | 0 | 10.5 (9 to 12) | 0 |
| Last cause gets its first item, million pulls | | At the start | 22.6 (22 to 24) | 29.4 (29 to 32) |

* **Settings.** [settings.json](e2-256/settings.json) holds the commands, the seeds, the rule and
  the predictions. All of it was fixed before the first stream of the series was made, and
  [rule.py](e2-256/rule.py) applies the rule.
* **Replay.** The program must first repeat the records of `e2-centre` on the development seeds:
  whole at 16 and 64 drawers and on one seed at 256, and the first 4,194,304 pulls on the other
  two. Another build has another checksum, so remove `replay` and `series` before it runs them.
  Each receipt keeps the checks of the finer grid. The series refuses a program without them.
* **Resuming.** A run that is there with the same program is kept. `--sources` and `--seeds` run a
  part. `--workers-file` names a file with the number of processes, read before each run starts.
* **Records.** They follow the rules of `e2-fresh`. `checks` has a row for each of 16 checks per
  doubling: the pulls before it, the error, and that of conventions, sticking drawers and coins.
  `finest` is the arrival on them.
* **Tables.** [seeds.csv](e2-256/seeds.csv) has a row for each run. `T` is the arrival on the
  doubling grid, `fine` on 4 checks per doubling and `finest` on 16. `made` and `copies_made` count
  items that went again too, `items` and `copies` those at the end. `all_made_at` is the step
  at which the last cause got its first item, `all_ready_at` that at which the last cause had one
  that had looked, and `waited` the pulls from there to `finest`. `gap` is the median number of
  pulls between two steps at which items arrive. [table.csv](e2-256/table.csv) sums each of these
  up over the streams.
* **Ratios.** [ratios.csv](e2-256/ratios.csv) sets found items beside handed ones on each grid.
  `steps` is the distance of the ratio of medians from two, in steps of the finest grid.
  [deadline.csv](e2-256/deadline.csv) has each found run at twice the handed items' median.
* **Verdict.** [verdict.json](e2-256/verdict.json) has the grid that decides and the one beside it.
  `changed_since` names the tables or the check if they are no longer what they were when the
  runs were made.
* **Cost.** The series took 24.3 core-hours at eight processes, streams included, and the replay 2.7
  at three.
* **Checks.** `check.py` makes every stream again, finds every arrival from the saved errors,
  rebuilds each item's look, and works out the tables and the verdict anew. It takes about
  seven minutes. Hand checks are in `python3 -B runs/e2-256/test_study.py`.

## Searching for several items at once

Run the phases below under `opam exec --`, each with `nice -n 15 sh
runs/e2-search/regenerate.sh --phase`, then `python3 -B runs/e2-search/tables.py`. The tables
write the verdict that `large` reads, so make and commit them after `small`. With the records
there and the same program, a phase checks them and runs nothing. `--drawers`, `--sources`,
`--forms` and `--seeds` run a part.

| Phase | What runs | Core-hours |
|---|---|---:|
| `small` | Three forms of the search with both sources, at 16 and 64 drawers | 0.3 |
| `replay` | The recorded arms again, which must repeat their records | 0.2 |
| `large` | At 256, twice the usual length, a form with a source that passed at 16 and 64 | 3.0 |
| `diagnosis` | At 256, one run, only if nothing passed. It was not needed | |
| `long` | At 256, four times the usual length, for what is still open. Nothing was, so it was not needed | |

* **Settings.** [settings.json](e2-search/settings.json) holds the forms, the lengths, the rule and
  the predictions, all fixed before the first run. [rule.py](e2-search/rule.py) applies the rule.
  A form has the recorded command and its own words. `chosen` keeps the evidence of a waiting
  handle until an item that chose it has looked. With `waiting` a handle also watches before it
  asks. With `window` the step of its fits also starts again after every 512 labels.
* **Records.** They follow the rules of `e2-fresh`. The recorded arms stay in `e2-centre`. A run at
  256 drawers reads the first half of the recorded stream.
* **Tables.** [seeds.csv](e2-search/seeds.csv) has a row for each run and for the recorded run beside
  it. At 256 the recorded run is cut at the same pull, so the figures of its end are blank.
  `copies_before_look` came before an item of the same cause had looked and `copies_after_look`
  after it. `most_items` is the most there were at once. `convention_last` is the step at which
  the last convention got its first item. `waiting_counters` are the counters that all handles
  start with when they watch, beside the `test_initial` weights of their fits.
  [table.csv](e2-search/table.csv) sums each figure up over the three streams.
* **Verdict.** [verdict.json](e2-search/verdict.json) has each figure of the rule, a form's before the
  record's, and which conditions fail.
* **Checks.** With the same program, `study.py` makes each stream once a phase to check the records.
  After a build, `python3 -B runs/e2-search/check.py` makes every stream again,
  rebuilds each item's look from it, and works out the tables and the verdict anew. Hand checks
  are in `python3 -B runs/e2-search/test_study.py`, and those of the learner in
  [test_growth.ml](../test/test_growth.ml).

## What a waiting handle lacks

Run `nice -n 15 sh runs/e2-wait/regenerate.sh --phase streams`, then the same with `--phase runs`,
under `opam exec --`. Then run `python3 -B runs/e2-wait/tables.py`. `--drawers`, `--arms` and `--seeds`
run a part. The runs take 1.2 core-hours.

* **Settings.** [settings.json](e2-wait/settings.json) holds the arms, their lengths, the rule and the
  predictions, fixed before the first run at these sizes. An arm has the command of
  `first-half-waiting` in `e2-search`, a shorter length and its own `test=`. The length is past the last
  recorded sticking item for all but the two arms with a constant, which were expected to be early.
* **Records.** They follow the rules of `e2-fresh`. `streams` makes each recorded stream whole, compares
  it with `e2-centre` and keeps the digests of the parts that are read. `waiting` is refused unless
  it repeats the items and blocks of its record. `followed` in a record has a row for a handle at
  every 512th label, if its drawer sticks and has no item yet. `test=` and `follow=` are explained
  at the head of [bin/e2.ml](../bin/e2.ml).
* **Tables.** [seeds.csv](e2-wait/seeds.csv) has a row for each run. A time is blank if too few drawers
  got an item. [shares.csv](e2-wait/shares.csv) has the means of `followed` at every 1,024th label.
  `passing` counts the shares of at least 0.1, `before_mean` and `after_mean` are the squared errors
  without and with the fit. [limits.csv](e2-wait/limits.csv) is the calculation of the best line.
  [verdict.json](e2-wait/verdict.json) applies the rule. A ratio is `null` if a drawer got no item.
* **Checks.** After a build, `python3 -B runs/e2-wait/check.py` makes every stream again, rebuilds
  which handles waited and works out the tables and the verdict anew.

## The learner with a constant

Run `nice -n 15 sh runs/e2-constant/regenerate.sh --phase replay` and then `--phase runs`, under
`opam exec --`. Then run `python3 -B runs/e2-constant/tables.py`. `--drawers`, `--forms` and `--seeds` run
a part. Each piece starts only in a clean checkout, so commit the records of the last one first. The
whole takes 1.2 core-hours. It ran on another machine than the records it is compared with.

* **Settings.** [settings.json](e2-constant/settings.json) holds the forms, the rule and the predictions,
  fixed before the first run. [rule.py](e2-constant/rule.py) applies the rule. A form has the command
  of `first-half-waiting` in `e2-search` at the usual length and its own `test=`.
* **Records.** They follow the rules of `e2-fresh`. `replay` repeats the learner without a constant at 16
  and 64 drawers and keeps a receipt for each run. All six repeat their records.
* **Tables.** [seeds.csv](e2-constant/seeds.csv) has the columns of the table in `e2-search` and a row for
  each run and for the recorded one, `waiting`. At 256 drawers that one is cut at the usual length.
  [curves.csv](e2-constant/curves.csv) has the mean errors at every check of the finer grid, with those of
  the handed items of `e2-centre`. `rates` estimates the learning rate scheduled for a head,
  summed since a sticking drawer's item could be read. It is not the step taken: the head of
  [tables.py](e2-constant/tables.py) defines it.
* **Verdict.** [verdict.json](e2-constant/verdict.json) has each figure of the rule, a form's before the
  record's, which conditions fail, and the choice. It is `null` if the learner stays as it is.
* **Checks.** After a build, `python3 -B runs/e2-constant/check.py` makes every stream again, rebuilds each
  item's look, and works out the tables and the verdict anew. It also holds the runs against the
  shorter ones in `e2-wait`. Hand checks are in `python3 -B runs/e2-constant/test_study.py`.

## The step of the heads when items come early

Run the phases below under `opam exec --`, each with `nice -n 15 sh runs/e2-shrink/regenerate.sh --phase`.
Then run `python3 -B runs/e2-shrink/tables.py`. `--drawers`, `--arms` and `--seeds` run a part. Each piece
starts only in a clean checkout, so commit the records of the last one first. A phase after the first runs
only if the runs of `cause` say that the explanation holds, and `rules` only with the numbers that the trial chose.

| Phase | What runs | Core-hours |
|---|---|---:|
| `cause` | `own-constant` of `e2-constant` at 256, whose heads also start again when `waiting` got items | 0.3 |
| `trial` | Handed items at all sizes, with two numbers for each rule and without one | 0.6 |
| `rules` | `constant` of `e2-constant` at all sizes with each rule | 1.6 |

* **Settings.** [settings.json](e2-shrink/settings.json) holds the rule for the step alone, the trial, the
  rule for a learner and the first predictions, fixed before the first run.
  [rules.json](e2-shrink/rules.json) has the two numbers and the predictions for them. It was written after
  the trial and before the runs of `rules`. [rule.py](e2-shrink/rule.py) applies the rules and borrows the
  one for a learner from `e2-constant`. `restarts=` and `shrink=` are explained at the head of
  [bin/e2.ml](../bin/e2.ml). `shrink=length` needs room for at least one item. A learner without room has heads
  without inputs, and they keep the plain step whatever `shrink=` says. No study has such a run.
* **Records.** They follow the rules of `e2-fresh`. `restarted.json` is the step alone, a name with `trial-` is of
  the trial, and `hold.json` and `length.json` are the rules. A run is refused unless its items are those of
  its record in `e2-constant` to the last digit. All ran on the machine that made those.
* **Tables.** [seeds.csv](e2-shrink/seeds.csv) has the columns of the table in `e2-search` and a row for each run
  and the recorded ones beside it. [trial.csv](e2-shrink/trial.csv) has a row for each run of the trial.
  [curves.csv](e2-shrink/curves.csv) is like the one in `e2-constant`. Its `rates` are blank for `length`,
  whose step depends on the length of the input. [starts.csv](e2-shrink/starts.csv) counts the starts in the
  runs of the step alone.
* **Verdict.** [verdict.json](e2-shrink/verdict.json) has the figure of the step alone, the choice of the numbers,
  each figure of the rule for a learner and the winner.
* **Checks.** After a build, `python3 -B runs/e2-shrink/check.py` makes every stream again, rebuilds each item's
  look, and works out the tables and the verdict anew. Hand checks are in
  `python3 -B runs/e2-shrink/test_study.py`, and those of the two rules in
  [test_growth.ml](../test/test_growth.ml).

## Centred heads and removal together

Run the command in the table above under `opam exec --`, then
`python3 -B runs/e2-pair/tables.py`. `--drawers`, `--sources`, `--worlds` and `--seeds`
run a part. The whole takes 3.6 core-hours.

* **Settings.** [settings.json](e2-pair/settings.json) holds the arms, the rule and what
  was expected. They were committed before the first run. The commands are those of
  `e2-change` with the words of the arm. `change=BEFORE:means` in `bin/e2.ml` starts the
  running means again at the change.
* **Records.** They follow the rules of `e2-fresh`. An arm with today's step is not
  copied. It stays in `e2-change/trial`, and a file whose name ends in `-repeats` is the
  receipt of the run that repeated it. A run with centred heads must make, watch and
  remove the same items as the one with today's step, or it is refused. In a record
  `means` has the running mean of each item alive, and `folds` a row for each item that
  went by its own look: the step, its handle, its mean, and by how much the answers of the
  heads would differ, as a root mean square, had its weight gone to the bias at that mean.
* **Worlds.** `changed` is the time after the change and `ordinary` the usual stream before
  it. `steady` is a stream of the same length in all without a change.
* **Tables.** [seeds](e2-pair/seeds.csv) has a row for each run and world and
  [table](e2-pair/table.csv) one for each arm. `mean_off` is the furthest that the
  mean of an item alive at the end is from one half, `fold_off` that of an item that
  went by its own look, and `fold_apart` the largest of the differences in `folds`. No
  single answer could differ by more than `fold_bound`. `moved` is the furthest that an
  input's mean after the change is from its mean before, over the inputs alive at both
  ends. `moved_gone` is that for items that went by their own look, up to their going. In
  `table` these are the largest over the streams, and `folds` is a sum. `stale_removed` and
  `unchanged_removed` mean what they do in `e2-change`. The processor time of an arm with
  today's step is that of its repeat.
  [verdict.json](e2-pair/verdict.json) applies the rule.
* **Checks.** After a build, `python3 -B runs/e2-pair/check.py` makes every stream again
  and works out the arrivals, the ratios and the verdict anew. It has no second learner.
  `python3 -B runs/e2-pair/test_study.py` has hand checks and compares commands on a
  short stream.

## The smallest learner across a change

Run these under `opam exec --`, in this order. Commit what each one wrote before the next, since
the runner refuses a tree with anything uncommitted. The last two also want a pushed commit.

```sh
nice -n 15 sh runs/e2-lean/regenerate.sh --phase replay --workers 3
nice -n 15 sh runs/e2-lean/regenerate.sh --phase streams
nice -n 15 sh runs/e2-lean/regenerate.sh --phase series
python3 -B runs/e2-lean/tables.py
python3 -B runs/e2-lean/check.py
```

The learner that drops stale items recovers on all 30 streams and is faster than its fresh start. The
one that keeps them recovers on none. Errors are means over the last 10,000 pulls. In brackets is
what was predicted. [E2](../docs/experiments.md#does-the-smallest-learner-recover-at-64-drawers) has
the details.

| | Kept | Weeded | Fresh start |
|---|---:|---:|---:|
| Arrive before the change | 30 of 30 (30) | 30 of 30 (30) | |
| Recover | 0 of 30 (0 or 1) | 30 of 30 (30) | 30 of 30 (30) |
| Median pulls to recover | | 1,722,156 (1,448,155) | 2,048,000 (1,722,156) |
| Error left overall | 0.05077 (0.055) | 0.00044 (0.0005) | 0.00046 (0.0005) |
| Error on conventions | 0.10088 (0.11) | 0.00048 | 0.00049 |
| Error on sticking drawers, stayed | 0.00062 | 0.00051 | 0.00059 |
| Error on sticking drawers, new | 0.00082 | 0.00060 | 0.00062 |
| Error on coins, stayed | 0.00043 | 0.00026 | 0.00028 |
| Error on coins, new | 0.00077 | 0.00025 | 0.00026 |

* **Frozen.** The arms, command, seeds, rule, wording, predictions, tables and check were pushed as
  commit `07a48df748d83a3f7fcd46d1c393d81e6aa95166` before the first of these streams was made. The
  streams' records name it. Those of the runs name the next commit, which only adds the streams. The
  tables and the check refuse records made under other settings, another rule or another runner.
  Two of the files they hold fixed are those of `e2-change`, `tables.py` and `settings.json`.
* **Two programs.** The series ran on the program with SHA-256 `c09a7aad…`, on an Apple machine that
  repeats the records of `e2-pair` made on another. A wider search came to `bin/e2.ml` later, and with
  it the program is `8657d1ad…`. `recheck.py builds` finds that both answer alike on each recorded
  kind of command that both accept, and the later one repeats the three arms on seed 20031 whole.
* **Cost.** The series took 3.9 core-hours, 62 minutes with four processes.
* **Settings.** [settings.json](e2-lean/settings.json) holds the arms, the command, the seeds, how
  the rule gives the two answers, their wording and the predictions. [rule.py](e2-lean/rule.py)
  turns the verdicts of the rule for Q3 into the answers.
* **Replay.** The program must first repeat the records of `e2-pair` for the three arms on seed
  20031. Each leaves a receipt with the digest of all it printed but for the machine's figures.
  The series refuses a program without them. Another build has another checksum, so to make the
  series again remove `replay` and `series` first.
* **Pieces.** `--seeds` runs a part and a run that is there is kept. `--workers-file` names a file
  with the number of processes, read before each run starts.
* **Records** and the columns of the tables are those of [e2-change](#a-change-of-structure), with
  the `means` and `folds` of [e2-pair](#centred-heads-and-removal-together). `verdict.json` has
  the verdicts of the rule for each arm, then `first` and `second`, the two answers. The tables are
  [seeds](e2-lean/seeds.csv), [table](e2-lean/table.csv) and [pairs](e2-lean/pairs.csv).
* **Checks.** `check.py` reads each stream with the check of `e2-change`, then works out the tables
  and the verdict anew, in about three minutes. Hand checks of the rule, and both scripts on the development streams, are
  in `python3 -B runs/e2-lean/test_study.py`. It takes under a minute.

## The faster search across a change

Run these under `opam exec --`, in this order. Commit what each one wrote before the next.

```sh
nice -n 15 sh runs/e2-again/regenerate.sh --replay --workers 4
nice -n 15 sh runs/e2-again/regenerate.sh --worlds usual long --workers 4
nice -n 15 sh runs/e2-again/regenerate.sh --worlds changed --workers 4
nice -n 15 sh runs/e2-again/regenerate.sh --worlds shifted --workers 4
python3 -B runs/e2-again/tables.py
python3 -B runs/e2-again/check.py
```

`--drawers`, `--worlds`, `--arms` and `--seeds` run a part, and a run that is there is kept. The whole
takes 1.3 core-hours.

* **Settings.** [settings.json](e2-again/settings.json) holds the arms, the worlds, the rule and the
  predictions, all fixed before the first run. [rule.py](e2-again/rule.py) applies the rule. A third
  form was described there in case the first was no yes. It was not needed and never built.
* **Arms.** `again` has the words `evidence=chosen watch=again stale=remove`, and `narrow` has
  `watch=waiting` in the place of `watch=again`. `slower` is the learner of `e2-pair` and `waiting` that of
  `e2-search`. Both must repeat their records there in all but the finer grid. The records of this
  study come from another machine than those, and every figure was the same.
* **Worlds.** `usual` and `long` have no change. In `changed` it comes where it does in `e2-pair`, and in
  `shifted` 1,024 × N pulls later.
* **Tables.** [seeds.csv](e2-again/seeds.csv) has a row for each run and part. `finest` is the arrival on 16
  checks per doubling. The part `after` counts its steps from the change. `ready` is the step from which every
  cause has an item that has looked, without a gap until the end. `wrong_choices` counts items that
  came with a pull outside their cause and `short_choices` those that came without one of its pulls.
  `wrong_left` and `short_left` are those of the items alive at the end. `stale_removed` were there at the
  change, and `corrected` came later and went by their own look with a wrong pull. A blank means
  that a run has no such figure. A miss is blank too, and the column `finest_streams` of
  [table.csv](e2-again/table.csv) counts the arrivals. There times are medians, errors means and counts
  sums. The recorded learner of `e2-pair` on the long stream stands beside `again`, without the finer grid.
* **Records.** They follow the rules of `e2-fresh`. `choices` has the pulls with which each item came.
* **Checks.** `check.py` makes every stream again and rebuilds each choice and each removal from it,
  then the tables and the verdict, in about a minute. Hand checks are in
  `python3 -B runs/e2-again/test_study.py`, and those of the learner in
  [test_growth.ml](../test/test_growth.ml).

## Drawer decisions

Run under `opam exec --` with Python 3.10 or newer. The
[development](e3/development/manifest.json) and
[confirmation](e3/confirmation/manifest.json) folders keep every
seed. Each manifest gives the settings and counts. Speed counts
the transitions generated once across all five logs, with all
learning and replay included in the processor time.

- `logs.csv` keeps one symbol per episode in the alphabet A to Z,
  then 2 to 7. Read its index from zero. From low bit to high the
  flags are blue, skip, right, success and noise. The calibration is
  constant. Inspect and left each have probability p, their alternatives
  1 − p. The digest covers the string of symbols.
- `support.csv` scores each mark before the update. The continuation
  names the trained head. The informed column marks which head
  supplies that policy’s answer here. The table gives means over
  trained heads and over the three policy questions. The last half
  uses episode numbers from 5,000 on, counting from zero. The
  missing column names the first action if short, otherwise the
  required pulls with too few pairs. The spread is the population
  standard deviation of target probability divided by behaviour
  probability at the pull, divided by its mean. Include zero weights
  and leave it blank without visits or a positive mean.
- `table.txt` splits last-half D by support at the end of the log.
  The pair counts refer to the required pull after the given first
  action at the given mark. For a coin use the smaller count.
  Each group pools the four behaviour settings. The row count
  includes both outcomes. The spread column averages the rows
  where it is defined. A dash means the group has no such value.
- `coverage.csv` gives the choice at each cost. Regret is the best
  oracle value less the chosen policy’s value. A refusal has no regret
  entry.
- `blocks.csv` gives scores at the switch and every 1,000 episodes
  after it, in order of inspect, left, right and, for the control,
  remember. The first maximum wins a predicted tie. The original
  log establishes support for all arms before replay.
- `decisions.csv` records the first hit and the start of the final
  unbroken run of hits. A blank means no such hit. Time counts
  episodes after the cost change and transitions for noise.
  Head updates count the two heads trained per replayed transition
  through sustained recovery. Mean regret covers the 10,000 choices
  after updates. The table reports medians of observed times.

### Rare right pulls

Run under `opam exec --` with Python 3.10 or newer. The
[settings](e3-lag/settings.json) give inclusive seed ranges. Add
`--resume` after an interruption at the same code commit to reuse
completed seeds. Each seed file ends with a `commit` row that names
the code revision. The script writes it last, so a file without it is
incomplete. `--resume` reruns every seed whose last row does not name
the current commit. Use the table only after the script succeeds.

The [manifest](e3-lag/manifest.json) names the fields after each
row tag in the seed files. A log row gives p, calibration and digest.
For seeds 1 to 33 the packed episodes are in E3 above. The runner
compares the streams and the global GQ first answers with those
records. For fresh seeds the last field holds the same encoding.
The `run` row gives what the seed cost: the OCaml version, processor
seconds, scored transitions per second and peak heap in bytes. The
time covers drawing the logs and training every arm.

A score row gives one mark and first action. The right count is
the number of matched pairs. Both readings use that same support.
D spans the log. The last four scores cover its second half and
include wrong calls and clipped log loss. The table separates
supported and refused answers. It gives means and population standard
deviations over seed means. The last two columns subtract the visit
first answer's D and the global pull's D, respectively, from the
global first answer's D within each seed.

## Speech frames

The script downloads [Japanese Vowels](https://doi.org/10.24432/C5NS47)
by Mineichi Kudo, Jun Toyama and Masaru Shimbo (1999), UCI Machine
Learning Repository, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
It needs curl and Python 3. It checks the SHA-256 of each uncompressed
file before use. Only this command downloads the data. The records
keep the cuts fitted to training frames and scores on the resulting
bins. The original coefficients stay out of the repository.

[edges.csv](e4/edges.csv) numbers sensors from one.
[blocks.csv](e4/blocks.csv) counts transitions from zero on each
split, in blocks of 100 with a shorter final block.
[reference/e4.py](../reference/e4.py) reads these blocks and the manifest. The
[manifest](e4/manifest.json) counts one update per training transition
for each learned arm. The current heads start at zero in `current`
and at exact repeat in `current-copy`. For each arm, `stay` and
`change` count calls and mistakes per sensor and average binary log
loss over the five indicators per call. Speed counts a transition
through all twelve arms as one step, including the time for frozen
comparisons. The manifest names the host of the float64 OCaml run. Different
math libraries can change the cell results slightly.

The six extra arms start at repeat. In `growth`, each check
counts full windows among questions still competing, then those
with eligible reliability and their highest share. Local consistency
and exhausted context count all hosts with 512 or more activations.
Recency lasts one transition. The context is the current bit.
Requests count passes at every check, including repeats at capacity.

The parameter total includes reserved readout columns, all initial
residual fits and the graded weights including auxiliaries. Updates
for residuals and items count individual fits. Each live item lists
its admission step, action and bin from zero, sensor from one, and
mean over training predictions since admission. Extra mistakes and
extra loss subtract the ordinary frozen score from the score with
that input held at its mean. Positive extra mistakes count toward
useful. The all-held fields apply the same comparison jointly.
For `stress-120`, `all_test_means_mistakes` gives the absolute frozen
mistake count with each input held at its mean over scored test
transitions within the target action. The live score and the all-held
difference give the two other counts on the same transitions.

## What a seed's folder holds for the small worlds

- `manifest.json`: the world, the seed, the settings, the command, the
  commit of the code, the OCaml version, processor time, steps per
  second and peak heap. For each arm it gives the parameters, the
  updates, and D over the whole run and over its last half beside the
  exact figure. It also holds a digest of the stream, one line
  "action observation" for each step taken, so a rerun can show that it
  saw the same stream.
- `blocks.csv`: for each block of steps and each arm, D on each
  question, the share of wrong most-likely predictions, the log loss
  with answers clipped to between 0.001 and 0.999, and the share of
  answers outside the unit interval.
- `summary.txt`: what the run printed, with the exact figures from the
  kernel beside what it reached.

`table.txt` in the experiment's folder summarises the seeds kept there,
and `table.py` rebuilds it from the manifests. The last half of a run
is its steps from the midpoint on, whatever the block size.

The minimal run keeps seeds 1 to 10 in full. `table-100-seeds.txt` is
the same table over seeds 1 to 100. The records of seeds 11 to 100 are
not kept: `regenerate.sh` runs them again to rebuild that table.

E1 with the questions given keeps seed 1 of each world in full. For
seeds 1 to 30 it keeps `seeds.csv`, one line for each seed and head
with the stream's digest and the figures over the last half of the
run, and `table.txt`, which summarises them. Its manifest gives each
head's weights beside the weights it should settle at. Its
`blocks.csv` has D as the mean over first actions and for each first
action, the share of answers outside the unit interval, and their mean
distance outside it. The share of wrong calls and the log loss are
filled for one-step heads only.

For the two-step question on cells at λ = 0, `1/n (TD)` marks the
paired head that uses the same visit-count step and stream as GQ, with
the correction to the prediction weights disabled. The manifest marks
that arm with `"correction": false`.

For the paired per-action summary of an earlier run, pass its
`seeds.csv` and `seed-1/manifest.json` to
`python3 runs/e1-given/paired.py`. In the action column, flip uses
`l` for move left, `r` for move right and `u` for stay. Float/reset
uses `f` for float and `r` for reset.

E1 with one item keeps the same seeds. Its [development runs](e1-items/development.json)
compare three cell steps before confirmation. In each world, `wrong.csv`
gives the share of wrong calls over all seeds in blocks of 100 steps.
The remaining blocks cover 10,000 steps. The row marked `item` scores
the scalar itself on the host. The heads share that scalar. Their
one-step rows at λ = 0 and 1 refer to one set of weights and updates.
Here `summary.txt` gives only the measured D of each head.
For the two baselines, `table.txt` and the manifest also give
the one-step D from the kernel by first action.

The [creation study](e1-startup/settings.json) keeps one JSON manifest
per world and seed on macbook-pro. Seed numbers 31–33 are development,
101–130 confirmation. Each file records the common stream digest,
command, settings hash, code commit and resources. Each arm includes
whole and last-half scores, host and mean D by 1,000-step block, and
the E1 chain counts. The frozen arm is labelled `share`. A null T
means no arrival. A non-null failure step marks a nonfinite score.

For a winner or remaining candidate, matches count from the last
fit restart and since_change counts from the last change of features.
Fits count training examples, evidence counts eligible examples since
the change and support counts those still in the window. Head error
is the window mean squared error before the residual correction.
Remaining candidates are classified against the final items.

In each table, useful means independent by rank. Long and multi
count redundant wins of at least three actions and redundant wins
with multiple requests, respectively. Short and failing count
remaining redundant questions with incomplete windows and full
windows that fail at the end. Lost and gained compare redundant
paths within seed against frozen. T quartiles use arrivals, joint
counts arrivals in both arms and ΔR compares redundant totals per
seed. Winner matches average since_change across admissions. Matches
and fits average totals over seeds. D averages last-half host scores
over the same seeds. At each share the table lists failures and
uses only seeds that completed all protocols for that share.

Run the script from the checkout root under `opam exec --`. After
an interruption, add `--resume` at the same code commit. It reuses
completed seeds and rebuilds the tables. A run without this option
regenerates the entire series.

E1 with chains keeps the [settings](e1-chain/settings.json) and
[development scores](e1-chain/development.json) beside three sets of
records. The two short runs use E1 streams. The long run extends
float/reset to 1,500,000 steps for the supplied questions alone.
Each manifest lists the command per seed. Direct updates set the
decay clock. Inherited updates count additional trace contributions.
The parameter count includes auxiliary weights. Reserved counts give
the capacity including inactive slots. The test counts refer to
the current candidates and all completed matches across restarts.

The seeds files give last-half scores and the step of any failure.
An empty T means the run never arrived or failed. The blocks files
number blocks from one, with 1,000 steps each or 50,000 in the long
run. They keep host and mean D and the first item's D where scored,
plus every metric on seed 1. Wrong calls are averaged across seeds
in blocks of 100 and left blank where a score is missing. The verdict
files give first firing steps, with blanks for silence. Each event
records a new item. Support and successes refer to the rolling window,
matches to all examples since the candidate started. Requests count
passing candidates at each check including ties and repeated requests
at the cap. The fr and fffr columns apply only to float/reset.

The [Python pilot](e1-chain/pilot.txt) starts in the reset state.
Its [30-seed runs](e1-chain/pilot.csv) score the first item from
the first reset on. They use the original Python generator. The
[manifest](e1-chain/pilot-manifest.json) gives its digest convention.
The E1 chain records were made on minix-amd-linux.

E1 with bracketed steps uses [these settings](e1-cells/settings.json).
Run under `opam exec --` from a clean checkout. Add `--develop` to
stop after the [development table](e1-cells/development.txt).
After interruption, add `--resume` on the same commit with unchanged
inputs to reuse completed seeds. Otherwise regenerate in full.
The float64 runs used one process on macbook-pro.

Each world and seed has one JSON manifest with all arms. New records
include the producing machine's hostname in `host`. Each table lists
seed counts by host, separately for the two development worlds.
Older seeds without the field appear as `archived (no host)`. Blocks
run from the first through the hundredth, each with 1,000 steps.
The item predicts the host outcome. Host and mean D score the
head on the host action and over all actions. Wrong calls and log
loss score the action taken. Outside counts the fraction of answers
outside the unit interval. A nonfinite score records the first failed
step from zero. A missing T means failure or no arrival. The table
uses inclusive quartiles and counts joint arrivals in the pairs column.

The OCaml experiments use [lib/tally.ml](../lib/tally.ml) for the
windows and [lib/record.ml](../lib/record.ml) for the files.
The drawer game runs in pairs of steps. The other small worlds
use [lib/run.ml](../lib/run.ml) for the loop.

With the same inputs and software on one machine, a rerun reproduces
the experiment figures apart from processor time, steps per second and
peak heap. Across machines, math library differences can also change
cell scores. Manifests name the host where noted above. The stream
depends on OCaml's random number generator. The digest will show if a
different major version of OCaml changes the stream.

## Compare an E1 chain rerun

From a clean checkout, run the study to completion. Then compare its
files with the records in `HEAD` on the same machine that ran it.
Pass `--workers N` to set the worker count for both the learner runs
and Python pilot. The default is two on macOS and five elsewhere.

```bash
opam exec -- sh runs/e1-chain/regenerate.sh
python3 runs/e1-chain/compare.py
```

For one worker, run `opam exec -- nice -n 15 sh runs/e1-chain/regenerate.sh --workers 1`.

With one worker the study takes about 21 minutes. To be able to
interrupt it, add `--cache` with a dedicated scratch directory outside the
checkout. After an interruption repeat the same command:

```bash
opam exec -- nice -n 15 sh runs/e1-chain/regenerate.sh --workers 1 --cache /absolute/path/to/scratch/chain
```

Each finished seed is kept there. The restart runs the missing seeds and
then rebuilds every record and table. The cache belongs to one commit,
one version of the settings, one host and one Python version. A record
from any other is refused with an error, so use a new directory after a
change. Apart from the study's own output files the checkout must be clean.

The comparison reads the minix-amd-linux archive (record commit
`df2e801`) and prints the local hostname. It assumes that the local run
finished, in one go or from its cache. The records have no machine field, so
the command cannot identify a rerun copied from elsewhere.

Missing or extra records, changed streams, creation decisions, verdicts,
arrival and failure steps all fail. The command checks settings and the
standalone pilot output exactly. It ignores resource usage and checks
each manifest against its own commit. On minix-amd-linux all scores and
printed tables must match exactly.

Across hosts the build directory may differ. The executable target and
arguments must agree. For the four derived summaries the command checks
line counts and reports changes in print. It judges results from the
JSON and CSV records, including which chains beat 0.0012.

The report counts exact mismatches first and score mismatches separately.
It shows up to eight examples of each. A change in row count fails the
comparison and still leaves the other files in the report.
An event CSV stops pairing scores at the first different seed, source,
step or path and still checks for extra or missing rows.
Each manifest stops pairing events at the first different step or path
and stops pairing remaining candidates at the first different path.
The other scores and arms are still checked.

On another computer the command shows the pilot Python versions and
reports the largest absolute change in each of three groups. A score
can occur in both a manifest and a CSV file. Each copy counts.

* Ordinary scores, including winning shares, may move by at most
  10⁻¹². This leaves room for rounding in sums while staying well
  below the last decimal place of the eight-place D means.
* An unselected candidate is counted as unstable if its share is below
  −1 in both runs. Its unexplained error then exceeds twice the head
  error. Dividing by a nearly zero head error can magnify small changes.
* Scores from an arm that already failed on that seed are listed apart.
  The last two groups have no numerical limit across computers. Each
  also shows the largest relative change. For each score, divide the
  absolute change by the magnitude of the archived value. A change
  from zero gives an infinite ratio.

To discard just the rerun after inspection, use
`git restore -- runs/e1-chain` if you have no other edits there.

## Regenerate the E1 settling series

The [settling series](e1-given/settling/settings.json) uses Python 3.10
or newer and two processes at nice 15. Run from a clean checkout.
Set `scratch` to a dedicated directory outside the checkout. Keep
the cache and both redirected outputs in that directory, then copy
the completed records and table into their tracked regular files.

```sh
scratch=/absolute/path/to/existing/scratch
python3 runs/e1-given/settling.py run "$scratch/cache" > "$scratch/records.jsonl" &&
  python3 runs/e1-given/settling.py table "$scratch/records.jsonl" > "$scratch/table.txt" &&
  cp "$scratch/records.jsonl" "$scratch/table.txt" runs/e1-given/settling/
```

On the same commit and host, rerunning with that cache reuses each
seed whose three lengths finished. The records have one JSON line
per world and seed. Each line names the host and holds three
manifests with stream digests, scoring blocks in `blocks_csv`,
endpoint weights and reachable indices.
