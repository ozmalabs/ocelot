# Ocelot component and coding checks

The [review](../../docs/ocelot-utilisation-review.md) explains the
findings. The following records distinguish code that could run, functions
actually entered, graph state recovered from disk, and proposals verified
against a project.

| Record | How to interpret it |
| --- | --- |
| [Inventory](inventory.json) | All tracked paths by role, Python imports and entry points, Rust sources, launch commands, declared scheduling requests and a map of files entered by test run. |
| [Measurement](measurement.json) | Nine fresh profiles at `a28298a5`. Each worker verified the loaded library, build record and Rust source inputs. Rule slots, receipts and native activity measure different things. |
| [Verification](verification.json) | Per-run Python counts, independent Rust counts, rechecked coding reports, timing observations, external input hashes and checks that still fail. |
| [Paired synthesis](synthesis.json) | Two checkouts, identical evaluator, training exemplars and task IDs. The MBPP test split excludes training cases. Only the synthetic battery executes Python here. |
| [Collection witnesses](collection_witnesses.json) | Extra signed, repeated and empty inputs for three known tasks. Native passes are counted per input. Python records whether the entire input set passed. |
| [Original transfer attempts](transfer_baseline.json) and [later results](later_changes.json) | Two tasks selected with upstream diffs visible. The SDK checks execute seven test modules. The Android check reads workflow data. |
| [Repository search](repository_search.json) | Eleven earlier subjects, instructions, answers to saved clarifications and recovery of previous proposals. This comparison uses patch identity. |
| [Status argument repair](status_repair.json) | Two injected omissions, instrumented local browser observations and the unchanged project test before and after each change. |

The [later integration review](../../docs/ocelot-integration-review.md)
uses the same two sets of tests below and reports the results separately
from the historical sample.

## Repeating the checks

Use an isolated checkout, the matching Rust toolchain and Python 3.12 or
later for tracing. Run from the repository root. Keep results outside
the checkout. The [coding guide](../../docs/ocelot-coding-ability.md#reproduce-the-measurements)
lists optional prerequisites. A current engine is required even when
only a subset of tests runs.

```bash
out="$(mktemp -d)"
export PYTHONPATH="$PWD:$PWD/runners/dsl/python:$PWD/../ozagia/src"
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
export OCELOT_TEST_LIVE_STATE=0 OZAGIA_EVAL_LIVE=0
python scripts/measure_ocelot_utilisation.py --details "$out/slots.json" > "$out/measurement.json"
python -m pytest --require-current-engine -q -rs \
  tests/test_ocelot_utilisation_audit.py tests/test_ocelot_utilisation_records.py \
  tests/test_boot_utilisation.py tests/test_seed_installation.py \
  tests/test_profile_readers.py tests/test_teacher_construction_candidate_replay.py \
  -p scripts.trace_ocelot_tests --ocelot-calls "$out/review.json"
bash evaluation/repository_coding/check.sh \
  -p scripts.trace_ocelot_tests --ocelot-calls "$out/editor.json"
python scripts/audit_ocelot_utilisation.py --details "$out/files.json" \
  --calls "$out/review.json" "$out/editor.json" > "$out/inventory.json"
```

The final command produces a **new** call sample for the two selected
runs. Without `--calls` it produces the static inventory. The path digest
covers the sorted names tracked by Git. File contents and machine-local
resources can change independently. The detailed output includes per-file
imports, consumers and matched tests. The profile details include the
provider for each slot. The samples cover Python function entry in the
pytest process, excluding collection, class and module bodies, subprocesses
and native calls. Platform branches, conditional imports and helpers shared
between scenarios all limit what a file-level trace establishes.

The published execution sample spans multiple working revisions. It retains
successful runs with case records and removes earlier runs fully covered by
a later success. Early traces record HEAD when the run finished. Later ones
also report the starting revision. A revision field is not an attestation
that the working tree remained clean. The profile measurement separately
records the tracked tree status. The suite names in `execution.successful_runs`
identify the modules used for each run. Some runs selected individual tests
or excluded cases recorded under historical checks. Per-run counts overlap.
`first_counted` assigns a passing pytest ID once, to its first run in
alphabetical order. Test ID hashes use the sorted unique IDs, each followed
by a newline, UTF-8 encoded. A skipped case is never counted as passed unless
a separate run exercised it successfully. Collection-level skips are listed
separately from individual cases.

The three runs with skips alone exercised no Python functions. They
selected `test_h264_slice_header_walk`, `test_h264_vs_ffmpeg_trace` and
`test_scale_split_provenance_migrated`. Neither their skipped cases nor
the failing historical checks increase the pass count.

## Coding trials

Place the five trusted histories next to Ocelot. The following commands
read pinned parent revisions. The SDK tests and browser probes run in
temporary directories. They require their local Python and Chromium
dependencies. The editor must be built first.
Set `OZMA_CHROMIUM` to the Chromium executable for the status repair trial.

```bash
cargo build --locked --manifest-path runners/coding/Cargo.toml
for program in agent_discovery later_changes status_repair
do
  python "evaluation/repository_coding/$program.py" --siblings .. --report "$out/$program.json"
done
```

The `coding_replays` section of [verification.json](verification.json)
records the SHA-256 digests of the three earlier reports and the clean
`a28298a5` replays. Only `revision`, `engine` and `editor_sha256` changed.
The [record test](../../tests/test_ocelot_utilisation_records.py) substitutes
just those values in the earlier JSON and checks the resulting bytes.

To repeat the synthesis pair, point `before` and `after` at disposable
checkouts of `7168d93e` and `f2ebc9d8` containing their own recorded native
builds. Run each command in its own process using the same evaluator from
the reviewed checkout. Only run emitted code from trusted fixtures.

```bash
export PYTHONHASHSEED=0
python evaluation/repository_coding/synthesis.py --root "$before" --report "$out/before.json"
python evaluation/repository_coding/synthesis.py --root "$after" \
  --before "$out/before.json" --report "$out/synthesis.json"
python evaluation/repository_coding/collection_witnesses.py --root "$before" --report "$out/old.json"
python evaluation/repository_coding/collection_witnesses.py --root "$after" --report "$out/new.json"
```

A task's prompt and revealed tests go to the agent. A separate evaluator
supplies the expected outcomes. The collection check runs after the fixed
split. Its synthetic inputs and the inspected tasks make it a regression
test for the demonstrated changes, with no independent ticket credit.

### Merged editor

The `merged_coding` entry in [verification.json](verification.json) records
the recheck at `349845c2`. The three repository trials exactly matched
the `a28298a5` reports after substituting the new revision. The following
five [pilot runs](../repository_coding/pilot/README.md) use the same
editor and the original contracts. See the pilot guide for dependencies.
The provider fixture runs `python3 -IB` with a cleared environment, so
its Python packages must be installed in the environment selected by
`PATH`. The initial run stopped on a missing `httpx` import. After
correcting the disposable environment we reran the whole second group.

```bash
pilot=evaluation.repository_coding.pilot
python -m "$pilot.replay" --check-work "$out/first" --report "$out/replay.json"
python -m "$pilot.remaining" --work "$out/second" --report "$out/remaining.json"
python -m "$pilot.goals" --report "$out/goals.json"
python -m "$pilot.reuse" --report "$out/reuse.json"
python -m "$pilot.guard_repair" --work "$out/repairs" --report "$out/guard_repair.json"
```

The first group reuses the recorded parent observations. The second runs
both parents and candidates. Both run fresh candidate checks on original
and renamed files. The goal and reuse checks compare proposals with known
patches. The repair check reruns project tests and local observations.
Each pilot entry records the original and replayed file hashes. The
`cases_sha256` digest covers the replay's `cases` field with sorted keys
and compact JSON separators, without a final newline. Only the elapsed
times in `remaining` are removed. The [record test](../../tests/test_ocelot_utilisation_records.py)
recomputes these digests from the earlier cases and checks the totals.

## Native and service checks

```bash
bash scripts/engine_cargo_test.sh --lib -- --test-threads=1 --skip enigma
suites=()
for file in runners/dsl/tests/*.rs
do
  name="${file##*/}"
  suites+=(--test "${name%.rs}")
done
bash scripts/engine_cargo_test.sh "${suites[@]}" -- --test-threads=1 --skip enigma
cargo test --locked --release --manifest-path runners/coding/Cargo.toml
cargo build --release --manifest-path runners/rust/Cargo.toml
python -m pytest -q --require-current-engine tests/test_frames_introspect_migrated.py \
  tests/test_ocelot_api_process.py
```

The separate frame recognizer is optional. The API process check uses
temporary state, a loopback endpoint, a real request, process restart and
a second request in the recovered session. The image check uses the same
process test under UID 10001 with external networking disabled. An initial
run timed out during startup under high I/O pressure. The same image passed
twice with the original 30-second health deadline, including the command
below.

```bash
podman build --jobs 1 --file deploy/podman/Containerfile --tag localhost/ocelot-review .
bash evaluation/ocelot_utilisation/check_image.sh localhost/ocelot-review
```

## WebAssembly consumers

Use a disposable checkout with the `wasm32-unknown-unknown` target installed.
The normal build is `bash scripts/engine_build_wasm.sh --target web --release`.
The manual build below reproduces the local check. The newest cached Rust
crate selected version 0.2.131, while the installed `wasm-bindgen` CLI was
0.2.118. The Rust crate and CLI versions must agree. Only the disposable
checkout's generated lockfile was adjusted.

```bash
(
  cd runners/wasm
  cargo generate-lockfile --offline
  cargo update --offline -p web-sys --precise 0.3.95
  cargo update --offline -p js-sys --precise 0.3.95
  cargo update --offline -p wasm-bindgen --precise 0.2.118
  cargo build --offline --locked --release --target wasm32-unknown-unknown
  wasm-bindgen --target web --out-dir pkg \
    target/wasm32-unknown-unknown/release/substrate_wasm.wasm
  node web/test_worker_protocol.mjs
  node web/test_experiments_wasm.mjs
  node web/test_graph_3d.mjs
)
python evaluation/ocelot_utilisation/check_browser.py
```

The Node checks used v26.13.1. They cover the message protocol, all 12
presets in four experiments and a mock 3D renderer. The separate browser
check used Python Playwright 1.58.0 and Chromium 159 on loopback. With
the same WebAssembly package the page at `a28298a5` showed zero initial
nodes instead of three. At `e7567e1f` three runs passed. Each run checked
arithmetic, graph and rule edits, exported snapshots, counters and mode
changes. Set `OZMA_CHROMIUM` if using a local Chromium installation.

For the Ozagia check use a Python environment with the local substrate
bindings, Ozagia at `bf25ddf6` and its dependencies, including Wasmtime
(51 in this run). Only supply a trusted, locally built WebAssembly file.

```bash
cargo build --locked --release --target wasm32-unknown-unknown \
  --manifest-path runners/ozma/Cargo.toml
python evaluation/ocelot_utilisation/check_ozagia.py \
  runners/ozma/target/wasm32-unknown-unknown/release/ocelot_ozma.wasm
(cd ../ozagia && python -m pytest -q tests/test_ocelot_native.py)
```

The comparison recomputes each profile-specific finding ID using the
premises and resource digests before comparing the two results. It leaves
Ozagia's packaged profile and its expected digest untouched. The two
local graph checkpoints were restored into the native engine for an
analogy check. Ozagia's own ten native tests also passed.

## Input and failure accounting

`verification.json` lists the archived inputs by file name and digest.
The full historical synthesis condition uses the 11 files in
[`archive_inputs`](../reports/ocelot_coding_regressions_20261226.json).
The tracked-chunks condition supplies ten and leaves the repository's
`results/prog_chunk_mine.json` unchanged. Only disposable historical
checkouts received these files. Different conditions can change the
chosen program. Comparing conditions requires the same inputs on each
side.

- The 19-module sweep used `85d954b5` and `f2ebc9d8`. The archived
  ledger retains every failing ID and the exact same-input outcome
  changes. Each sweep also skipped the collection of an endgame module
  because the cited commits are missing. The three extension modules
  used the latter revision. Their single failing test invokes other
  historical suites inside a subprocess.
- The worker reports compare earlier SHA-256 source records. Two native
  tests pin older binaries using MD5. All ten failing IDs also failed
  at `7168d93e`. Matching a requested hash at an older revision establishes
  only the identity of that file. No frozen hashes were refreshed.
- Local data checks used the available WordNet corpus, optional English
  lexical files, cached story data and a local sensory cache. The record
  gives digests without publishing the corpora. The story and speech
  comparisons remain outside the passing set. The [speech fixture](../../tests/test_speech_act_parity_migrated.py)
  has both an original signal comparison and an adjudicated live one.
- Bigville checks used the compatible provider at `bafc0b20` in a
  detached sibling checkout. The original Bigville checkout had local
  changes. The Ozagia bridge used `bf25ddf6` and a local WebAssembly
  runtime. Two Ozma tests and nine frame recognizer unit tests passed.
  Both WebAssembly builds succeeded. The generic WebAssembly crate had
  no unit tests. Only the independent Ozagia checks exercise the real
  local SDK consumer in that group.
- The exercise used temporary workspaces, bounded simulations and local
  service endpoints. It excluded deployments, operator-state tests,
  physical devices, live model calls and the Enigma experiment. Rollout
  stays on hold.
