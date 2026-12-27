# Replaying the repository coding pilot

Read the [decision and results](../../../docs/ocelot-coding-pilot.md) and
[selection rules](../../../docs/ocelot-coding-pilot-dag.md) before comparing
numbers. The [ticket contracts](contracts.json) pin two parent commits in
each of `ozmaos`, `ozma-sdk`, `ozma`, `ozmastudio` and `ozagia`. Supply local
repositories with those objects under a common directory. For the historical
transfer screen also retain the first-parent history of the tips in
[screen.py](screen.py).

## Current editor

Run from the Ocelot root. The first command builds the editor. The second
compares the 11 earlier instructed cases, ten ticket responses, five linked
plans, changed-name and negative cases and the eight assisted site trials.
It reads committed objects and does not run the sibling applications.

```bash
cargo build --locked --manifest-path runners/coding/Cargo.toml
out=$(mktemp -d)
siblings=$(cd .. && pwd)
python -m evaluation.repository_coding.pilot.replay --siblings "$siblings" \
  --report "$out/replay.json"
```

To exercise the generated code as well, use the command below with trusted
repositories and the offline dependencies installed. It reuses the recorded
parent observations, checks candidate source hashes and runs the corresponding
named checks in fresh temporary archives. The evaluator never writes to the
siblings. Tests run as the invoking user. A temporary home and an offline
Cargo setting do not provide process isolation.

For the Ozagia console test use a temporary filesystem where `stat`
and `/proc/locks` agree on a held file's device and inode. On this
machine the upstream reference passed 17/17 under `TMPDIR=/tmp` on
tmpfs and 16/17 in the Btrfs home directory. The device numbers differed
there. The [validation record](../../reports/ocelot_repair_validation_20261227.json)
includes both runs. The separate Rust builds for the remaining five
tasks can use several GiB. Set their `--work` directory to a volume
with enough free space.

```bash
python -m evaluation.repository_coding.pilot.replay --siblings "$siblings" \
  --report "$out/checked.json" --check-work "$out/execution" --jobs 2
```

To inspect one actual proposal, use the appropriate parent and JSON plan.
The [initial plans](plans) predate identifier references. The [linked
plans](linked) keep all demonstrated code and add the necessary dependencies.
[Example commands](../../../docs/ocelot-coding-ability.md#teach-a-sequence-of-statements)
include an entirely local two-lesson example.

```bash
python scripts/ocelot_code.py --root "$siblings/ozma-sdk" --revision 36e4bd0e8 \
  --ticket "Support plain paged resources in mixed workspaces" \
  --plan evaluation/repository_coding/pilot/linked/mixed-layouts.json
```

## Checkpoint cost and reuse

The [retention test](retention.py) runs two trusted local builds with
one host adapter and the same five selected source files. It requires
the Python substrate library. Build the current editor as above and
use the following commands from the same shell. The supplied baseline
executable must come from the indicated checkout. The report records
both executable hashes and the declared baseline revision.

```bash
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$out/before" 97a65483
cargo build --locked --manifest-path "$out/before/runners/coding/Cargo.toml"
PYTHONPATH="$PWD:$PWD/runners/dsl/python" OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1 \
  python -m evaluation.repository_coding.pilot.retention --siblings "$siblings" \
    --baseline-engine "$out/before/runners/coding/target/debug/ocelot-code" \
    --report "$out/retention.json"
git worktree remove "$out/before"
```

Each trial saves an empty world, runs the original plans and checks
patch bytes. It measures growth after saving again, including all
requests, proposals and rechecks. The current build reloads both
checkpoints and uses the saved lessons on the renamed files. The test
requires identical patches to the archived renamed trials and checks
that the number of lessons has stayed the same.

For the [ten-request comparison](reuse.py), use the current editor and
the Python substrate library. This reads local Git objects, saves one
world and loads it twice. It compares the renamed proposals with the
checked patches, verifies that prior assessments did not transfer and
tests ten changed anchors. It attaches recorded observations for
identical outputs without running sibling programs.

```bash
PYTHONPATH="$PWD:$PWD/runners/dsl/python" OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1 \
  python -m evaluation.repository_coding.pilot.reuse --siblings "$siblings" \
    --report "$out/reuse.json"
```

Use the [interactive example](../../../docs/ocelot-coding-ability.md#review-reuse-and-test)
to repeat a request or select individual lessons. Checkpoints predating
whole-request replay still support their original lesson IDs.

## Planning from required results

Run the same five cases with the [shorter requests](goals.json) and
unchanged [lessons](linked). The command compares the original and
renamed patches with the checked bytes, repeats the successful edits,
reverses the lesson declarations and removes prerequisites. It executes
no sibling programs. Use the checked replay above for fresh behavior
observations on the same source hashes.

```bash
python -m evaluation.repository_coding.pilot.goals --siblings "$siblings" \
  --report "$out/goals.json"
```

To inspect an individual schedule, substitute the corresponding array
from `goals.json` for `steps` in a copy of a linked plan. Pass the copy
to the CLI with `--plan` and `--explain`. The [guide](../../../docs/ocelot-coding-ability.md#teach-a-sequence-of-statements)
includes a self-contained example.

## Subsequent subjects and condition repair

The [second window](../../../docs/ocelot-coding-pilot.md#what-happened-on-the-next-19-commits)
uses the SDK and Ozma commits in [arrivals.py](arrivals.py). Use the
variables `out` and `siblings` set above. Only `arrivals` and its scoring
pass are read-only searches. The remaining commands execute local code
from the pinned archives. They require the Python dependencies below.

Use the original editor in the checkout containing its sealed reports.
The current editor removes whitespace on a blank line in the SDK case,
which changes the original patch digest. Scoring and comparison read the
committed responses to detect changes in the proposed patches.

```bash
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$out/window" fdb551cd
(
  set -e
  cd "$out/window"
  unset PYTHONPATH
  cargo build --locked --manifest-path runners/coding/Cargo.toml
  python -m evaluation.repository_coding.pilot.arrivals --siblings "$siblings" \
    --report "$out/arrivals.json"
  python -m evaluation.repository_coding.pilot.arrivals --score --siblings "$siblings" \
    --report "$out/locations.json"
  for phase in parent propose check reference; do
    python -m evaluation.repository_coding.pilot.arrival_checks "$phase" \
      --siblings "$siblings" --work "$out/window-logs" --report "$out/$phase.json"
  done
  python -m evaluation.repository_coding.pilot.arrival_probes --siblings "$siblings" \
    --report "$out/probes.json"
)
git worktree remove "$out/window"
```

Back in the current checkout, use the editor built at the start of this
guide. The [development replay](guard_repair.py) first regenerates both
original plans on the parent snapshots. It checks the question produced
by removing an example and the refusal produced by reversing one check.
It also compares the first patch, amended patch and historical program
on the same full playback transcripts. It runs the cache readings and
both selected test suites again. No Android device is involved.

```bash
python -m evaluation.repository_coding.pilot.guard_repair --siblings "$siblings" \
  --work "$out/repair-logs" --report "$out/repair.json"
```

Compare with the [saved result](../../reports/ocelot_coding_guard_repair_20261226.json).
The local executable hash can differ across build directories. Compare
the recorded input hashes, observations, patches and verdicts independently.
The [report tests](../../../tests/test_repository_coding_reports.py)
recompute the counts without access to the sibling repositories.

## The other five known contracts

The [additional plans](remaining) use the existing contracts, including
the AppImage cases, desktop edition picker and provider fixture. The
Studio proposal creates an element at runtime. The HTML source stays at
the parent revision. The [first attempts](../../reports/ocelot_coding_remaining_first_20261226.json)
use the examples committed at `3972863b`.

Use the current editor and the variables set at the start. Omitting
`--work` only generates proposals. The command with `--work` also runs
the trusted sibling tests and can use several GiB of Cargo build space.

```bash
python -m evaluation.repository_coding.pilot.remaining --siblings "$siblings" \
  --work "$out/remaining" --report "$out/remaining.json"
```

To reproduce the [comparison](../../reports/ocelot_coding_remaining_matrix_20261226.json),
retain both `3972863b` and `4b226a66` in this repository. The matrix
reads each version of the instructions from Git. It runs no sibling
applications. Each patch is compared to the exact bytes checked in
[the supervised trial](../../reports/ocelot_coding_remaining_20261226.json).

```bash
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$out/initial" 3972863b
(
  set -e
  cd "$out/initial"
  unset PYTHONPATH
  cargo build --locked --manifest-path runners/coding/Cargo.toml
  python -m evaluation.repository_coding.pilot.remaining --siblings "$siblings" \
    --report "$out/initial.json"
)
python -m evaluation.repository_coding.pilot.remaining_matrix --siblings "$siblings" \
  --baseline-engine "$out/initial/runners/coding/target/debug/ocelot-code" \
  --report "$out/matrix.json"
git worktree remove "$out/initial"
```

## Historical versions

For the archived first responses, build the frozen code at a revision
that also contains its evaluation scripts. The [direct patches](direct.json)
are saved inputs to the control trials. Their authoring times and the
author’s prior exposure cannot be replayed.

```bash
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$out/frozen" b4596632
(
  cd "$out/frozen"
  unset PYTHONPATH
  cargo build --locked --manifest-path runners/coding/Cargo.toml
  python -m evaluation.repository_coding.pilot.attempts --siblings "$siblings" \
    --report "$out/first.json"
)
```

The remaining commands in this section execute sibling tests. In the same
frozen checkout, `verify` applies each direct patch and compares it with its
parent and the historical change. `guide` supplies progressively more help.
`withdraw` omits one direct patch hunk per run. `supplement` checks two
AppImage behaviors missed by the initial suite. Allow space for Rust build
artifacts. Use `--case` with `verify` or `withdraw` to run one contract.

```bash
(
  set -e
  cd "$out/frozen"
  unset PYTHONPATH
  python -m evaluation.repository_coding.pilot.verify --siblings "$siblings" \
    --work "$out/controls" --report "$out/checks.json"
  python -m evaluation.repository_coding.pilot.guide --siblings "$siblings" \
    --work "$out/guidance" --checks "$out/checks.json" --report "$out/hints.json"
  python -m evaluation.repository_coding.pilot.withdraw --siblings "$siblings" \
    --work "$out/withdrawal" --checks "$out/checks.json" --report "$out/removed.json"
  python -m evaluation.repository_coding.pilot.supplement --siblings "$siblings" \
    --report "$out/supplement.json"
)
```

For later trials repeat the worktree and build steps at the indicated
revision. Run `python -m evaluation.repository_coding.pilot.MODULE` with
the module name from the table, `--report "$out/MODULE.json"` and
`--siblings "$siblings"`. Subcommands that run the behavioral suites
also need `--work "$out/MODULE"` as indicated. Use separate output files
so an earlier result remains available.

| Checkout | Module | Needs `--work` | Observation |
| --- | --- | --- | --- |
| `9722dae7` | `development` | Yes | Original demonstrations, renamed sources and step withdrawals |
| `3d2f30e7` | `dependencies` | Yes | Same suite after supplying explicit links |
| `3d2f30e7` | `continuity` | No | Shift a projection and inject a sequence gap |
| `f852f638` | `transfer` | No | Select teaching pairs and save third-site output hashes |
| `f852f638` | `score_transfer` | No | Read the committed sealed predictions and score the hidden edit |
| `cae8b245` | `choices` | No | Measure help after inspecting the transfer failures |
| `d02e6bd0` | `goals` | No | First dependency schedules including two refused proposals |
| `af5dd81d` | `goals` | No | One repair for a changed carried body within the same goal |

The current report tests use the checked-in evidence only. Run
`bash evaluation/repository_coding/check.sh -k repository_coding` for those
and the integration tests. The [full coding checks](../check.sh) run a
larger set when invoked without a filter. Compare deterministic fields
such as corpus, patch and suite hashes, source revisions and named outcomes.
Run times, local executable hashes and logs vary by build and environment.

## Offline environment

The recorded runs used Linux, Python 3.14.10 with pytest 9.0.2, Node
26.13.1, TypeScript 5.9.3 and the Rust toolchain with cached dependencies.
The browser runs used Node Playwright 1.65.1 and Python Playwright 1.58.0.
Expose the Node installation on `PATH` and `NODE_PATH` and install the
corresponding Chromium and Firefox builds. Set `OZMA_CHROMIUM` to a
compatible Chromium executable. The Studio and SDK checks run locally.
The desktop control also needs Tk and `xvfb-run`. The AppImage controls
need SquashFS tools and the offline Rust dependencies for their pinned
commits. They use an inert runtime header, never a booted guest.
The provider test launches `python3 -IB` with only `PATH` in its
environment. Put the virtual environment's `bin` directory first on
`PATH` and verify `python3 -IB -c 'import httpx, yarl'` there.

The disposable Python environment also provided `wasmtime`, `httpx`,
`yarl`, `pynacl`, `cryptography`, `pydantic`, `blake3` and `fastapi`,
alongside normal project dependencies. Missing programs, packages and
skipped tests must be resolved before interpreting a trial. Inspect
[checks.py](checks.py) for the selected commands and [verify.py](verify.py)
for the exact archive support paths and source checks. Remove a disposable
worktree with `git worktree remove "$out/frozen"` after its runs finish.
