# Independent repair experiment

Read the [selection and acceptance rules](../../../docs/ocelot-independent-repair.md)
before using this directory. The experiment uses a narrow, local subset of
SWE-bench Verified. It is separate from official scores and from the
[ten taught tasks](../pilot/README.md). The raw inputs, original patches,
issue text, test names and native graphs stay in a private scratch directory.

## Reproduce the two conditions

The [first ten](../../reports/ocelot_repair_20261227) and
[second ten](../../reports/ocelot_repair_followup_20261227) are exposed.
Repeating them is a reproducibility check. Neither set can measure a
new editor's independent performance. To check the published totals
without downloading the dataset or running third-party code, use
`python -m pytest -q tests/test_repository_repair_records.py`.

Run the following Bash blocks in order from this repository root. Use
Linux, Git, Cargo, uv, bubblewrap with unprivileged user namespaces,
Python 3.14 with `pyarrow==23.0.1` and a sibling clone of the SDK with
the recorded history. Use a private scratch volume with enough space
for several builds, Git snapshots and test logs. Only preparation
requires network access. The trusted checks run in disposable offline
guests. Inspect third-party source before deciding to execute it.

### Pin the inputs

Use the original observer for the first public run. A later observer
corrected subtest ownership, trace records from empty modules and the
meaning of duplicate descriptions for grading. Switching observers before
the first measurement changes the experiment.

```bash
set -eu
work=$(mktemp -d)
project=$PWD
sdk=$(cd ../ozma-sdk && pwd)
export PYTHONDONTWRITEBYTECODE=1
export PYTHONPATH="$project:$project/runners/dsl/python"
build_editor() {
  local key=$1 ref=$2 dir="$work/$1-source"
  git worktree add --detach "$dir" "$ref"
  git -C "$dir" rev-parse HEAD > "$work/$key.rev"
  cargo build --locked --manifest-path "$dir/runners/coding/Cargo.toml" \
    --target-dir "$work/build-$key"
  cp "$work/build-$key/debug/ocelot-code" "$work/$key"
}
build_editor original 77eb426b
build_editor initial 906b3c0f
build_editor followup e11d199f
build_editor development 2bef591b
base=https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified/resolve
curl -fLsS "$base/78f471bf655a3137b2e8a75af1501690ec009ec3/data/test-00000-of-00001.parquet" -o "$work/data"
uv python install 3.10.20 --no-bin -i "$work/python"
py="$work/python/cpython-3.10.20-linux-x86_64-gnu"
uv pip install --python "$py/bin/python3.10" --target "$work/deps" \
  -r evaluation/repository_coding/repair/requirements.txt
study() { python -m evaluation.repository_coding.repair "$@"; }
first_study() (
  cd "$work/initial-source"
  PYTHONPATH="$PWD:$PWD/runners/dsl/python" python -m evaluation.repository_coding.repair "$@"
)
runtime=(--parquet "$work/data" --python "$py" --deps "$work/deps")
```

All binaries use the debug profile. Compiler and build paths can affect
binary digests. A fresh run also changes timings and trial identifiers.
Compare the proposed patch digests, decisions, named outcomes, trial
counts and control identities across runs. A seal digest is local to a
particular run.

### Initial comparison

```bash
first_study select --parquet "$work/data" --public "$work/public"
first_study fetch --public "$work/public" --repo "$work/django.git"
sources=(--repo "$work/django.git" --public "$work/public")
initial=(--editor "$work/initial" --revision "$(cat "$work/initial.rev")")
first_study ticket "${sources[@]}" "${initial[@]}" --jobs 2 \
  --original "$work/original" --output "$work/first"
first_study sdk --repo "$sdk" "${initial[@]}" --original "$work/original" --output "$work/sdk"
first_study assisted "${sources[@]}" "${initial[@]}" "${runtime[@]}" --first "$work/first" \
  --jobs 2 --output "$work/second"
answers=(--first "$work/first" --assisted "$work/second")
first_study grade "${sources[@]}" "${runtime[@]}" "${answers[@]}" --jobs 2 --output "$work/grade.json"
first_study sdk-grade --repo "$sdk" --first "$work/sdk" --output "$work/sdk-grade.json"
study grade "${sources[@]}" "${runtime[@]}" "${answers[@]}" --jobs 2 --output "$work/regrade.json"
python -m evaluation.repository_coding.repair.countercheck "${sources[@]}" "${runtime[@]}" \
  --assisted "$work/second" --output "$work/counterexample.json"
```

`regrade.json` uses exactly the first submitted answers. The two extra
tests distinguish the first proposal from both controls. The parent
fails one, the proposal fails the other and the reference passes both.
Preserve the initial grade and any setup errors. Public summary files
are called `seal.json` in each answer directory.

### Disjoint follow-up

```bash
next="$work/next"
study select --offset 10 --parquet "$work/data" --public "$next/public"
study fetch --public "$next/public" --repo "$next/django.git"
later=(--repo "$next/django.git" --public "$next/public")
followup=(--editor "$work/followup" --revision "$(cat "$work/followup.rev")")
study ticket "${later[@]}" "${followup[@]}" --original "$work/original" --previous "$work/initial" \
  --jobs 2 --output "$next/first"
study assisted "${later[@]}" "${followup[@]}" "${runtime[@]}" --first "$next/first" \
  --jobs 2 --output "$next/second"
study grade "${later[@]}" "${runtime[@]}" --first "$next/first" --assisted "$next/second" \
  --jobs 2 --output "$next/grade.json"
python -m evaluation.repository_coding.repair.countercheck "${later[@]}" "${runtime[@]}" \
  --assisted "$next/second" --output "$next/counterexample.json"
```

### Exposed cases and supervised SDK change

```bash
development=(--editor "$work/development" --revision "$(cat "$work/development.rev")")
study development "${sources[@]}" "${runtime[@]}" "${followup[@]}" \
  --jobs 2 --output "$work/development.json"
study development "${sources[@]}" "${runtime[@]}" "${development[@]}" \
  --jobs 2 --output "$work/replay.json"
study development "${later[@]}" "${runtime[@]}" "${development[@]}" \
  --jobs 2 --output "$next/replay.json"
cargo build --locked --manifest-path runners/coding/Cargo.toml
python -m evaluation.repository_coding.repair.sdk_replay --repo "$sdk" --output "$work/sdk-guided.json"
for key in original initial followup development; do
  git worktree remove "$work/$key-source"
done
```

The development command requires the same ordered sample, private test
inventory, parent and reference outcomes as the published controls.
It repeats the independent counterexample on each applicable proposal.
For a newer revision, pass the corresponding binary and full commit ID
and choose a fresh output path. The supervised SDK run uses the local
editor and the [published lessons](sdk-cache.json). It includes renamed
inputs, four refusals, an idempotence check and the selected SDK tests.

### Verify the SDK proposal after review

For the additional [CLI comparison](../../reports/ocelot_repair_validation_20261227.json),
start from the current checkout, with the editor built as above. The
third-party files are read from pinned Git objects. The extra layout
method checks behavior in the helper module that the batch tests import.

```bash
sdk=$(cd ../ozma-sdk && pwd)
review=$(mktemp -d)
python scripts/ocelot_code.py --root "$sdk" --revision 4d487926d7bf1ed1b6d592a0b8ef56e27b6c07d8 \
  --ticket 'Compare cache contexts with shared work' \
  --plan evaluation/repository_coding/repair/sdk-cache.json \
  --save-session "$review/original" --json > "$review/proposal.json"
python - "$sdk" "$review" <<'PY'
import json, sys
from pathlib import Path
from evaluation.repository_coding.repair.sdk_replay import contract
repo, out = map(Path, sys.argv[1:])
answer = json.loads((out / "proposal.json").read_bytes())
print(answer["patch"])
(out / "request").write_text(str(answer["request_id"]))
modules, methods = contract(repo)
for name, source in modules.items():
    (out / name).write_text(source)
methods.append("test_ozmapack_layouts.Layouts.test_empty_ranges_do_not_load_blocks")
(out / "methods").write_text("\n".join(methods) + "\n")
PY
```

Inspect the proposed code and test modules before running them. The
comparison should report one fixed method, ten preserved and no losses.

```bash
flags=()
for module in "$review"/test_*.py; do
  flags+=(--verify-test-file "$module")
done
while read -r method; do
  flags+=(--verify-test "$method")
done < "$review/methods"
python scripts/ocelot_code.py --root "$sdk" --load-session "$review/original" \
  --record-checks "$(cat "$review/request")" --proposal-json "$review/proposal.json" \
  --python-root python "${flags[@]}" --save-session "$review/checked" > "$review/observed.json"
python - "$review/observed.json" <<'PY'
import json, sys
with open(sys.argv[1]) as stream:
    report = json.load(stream)
print(report["status"], report["fixed"], report["preserved"], report["regressed"])
PY
```

### Optional compatibility comparison

The two invalid follow-up controls were also checked on older interpreters
without a new call to either editor. These results do not amend the score.
Use dedicated interpreter prefixes. For the older environment we used
a local build from the [Python 3.7.17 source release](https://www.python.org/downloads/release/python-3717/)
and no system site packages. Use this retired interpreter only to recreate
the historical offline environment. Set `py37` to its installation prefix.

```bash
uv python install 3.9.25 --no-bin -i "$work/python39"
py39="$work/python39/cpython-3.9.25-linux-x86_64-gnu"
uv pip install --python "$py39/bin/python3.9" --target "$work/deps39" \
  -r evaluation/repository_coding/repair/requirements.txt
uv pip install --python-version 3.7 --only-binary :all: --target "$work/deps37" \
  pytz==2025.2 sqlparse==0.4.4 pyyaml==6.0.1
python -m evaluation.repository_coding.repair.compatibility "${later[@]}" \
  --parquet "$work/data" --first "$next/first" --assisted "$next/second" \
  --python "$py39" --deps "$work/deps39" --older-python "$py37" --older-deps "$work/deps37" \
  --output "$next/compatibility.json"
```

## What counts

* The selector verifies the raw dataset digest. It uses hunk counts, scope
  and the existence of controls to sample. Only the issue, ID, base and
  selection metadata leave that stage. Do not look at any solution or new
  test until every first ticket answer is sealed.
* The input for both Django conditions is the literal issue and all eligible
  `django/**/*.py` files at the pinned Git parent, including top-level
  modules. Existing test infrastructure under `test/` is ineligible for edits.
  For the SDK the editor gets the commit subject and the normal eligible
  files on its first parent. Excluded subjects remain in the denominator.
  The comparison baseline receives the same bytes and its original input
  limits. Report a size refusal separately.
* An answer includes a source digest, a patch or a refusal, wall time and
  the native record. Write each answer once and verify its digest before
  grading. Only the digest and summary are public. Timings exclude Git and
  environment preparation. At most 600 seconds per answer and 256 candidate
  runs are allowed. The parent is extra. Confirmation and testing competing
  edits spend the same budget. If setup is interrupted, resume using the
  same directory and inputs. Do not rerun a submitted answer.
* The assisted observer applies the test patch only to the guest's test
  directory. It enumerates a Django suite to identify the requested test
  unambiguously by ID, historical unittest spelling or short description.
  Only the first failing check executes. The editor sees coverage and a
  short failure diagnostic on the parent and named results thereafter.
  It never receives test bodies, grading labels, reference code or a path
  on the host. Every trial overlays one source and uses a fresh Python
  process with read-only inputs and no network. This is for trusted local
  checks. It does not establish that arbitrary code is safe to run.
* Grade the original parent, every submission and the upstream repair on
  the same failure and preservation lists. The corrected observer attributes
  subtests to their owning method. A shared short description in grading
  requires every matching method to pass. Public execution still requires
  one unambiguous method. Missing, skipped or unavailable checks prevent
  credit. Keep the score on all
  selected tickets. Verify a proposed patch applies to the returned bytes.
  Track source equality, syntax equality, differing behavior and manual
  review separately. A matching AST or passing public result alone is
  insufficient. The SDK screen concerns edit scope and exact file recovery.
  It does not establish passing tests on SDK changes.
* Time savings require a separate prospective human comparison. The
  machine durations in these records cannot answer that question.

## Measuring developer time

Use [the paired timing script](timing.py) with two consenting developers
of comparable familiarity and ten **new** tasks neither has seen. Use
each task once per developer. Keep both arms on the same parent and issue
with the same allowed tools, reproducible checks, time limit, review
requirements and acceptance criteria. In `assisted` mode make the public
reproducer available to both developers. The treatment arm additionally
gets the frozen editor. Separate ticket-only and assisted studies require
separate tasks. Set the rules, stopping time, editor, manifest and seed
before revealing any tickets.

1. Keep a private manifest with one entry per task. Include its ticket,
   parent, public inputs, grading criteria, time allowance and available
   tools. Put its ten individual SHA-256 fingerprints in a JSON array.
   Pick a random seed once and record it. Generate the assignment and
   a working sheet. Keep the original plan and give each developer only
   their own assigned tasks in order.

```bash
python -m evaluation.repository_coding.repair.timing allocate \
  --tasks "$work/tasks.json" --seed "$seed" --mode ticket \
  --editor "$work/editor" --plan "$work/plan.json" --sheet "$work/sheet.json"
```

2. Within each two-task block each developer works once with the editor
   and once manually. Do not exchange answers, work on another ticket
   during waits or choose a condition after seeing a task. Start the
   clock at first reading. Include the work to obtain the first proposal
   and finish independently if the tool declines. Stop after verification,
   review, any corrections and cleanup or at the common limit. Have a
   reviewer unaware of assignment grade the frozen first proposal and the
   final outcome separately. Keep identity and source private.
3. In `sheet.json` record `start` and `finish` as integer seconds on a
   continuous clock for each developer. Assign each elapsed second to
   one of `reading`, `clarifying`, `editing`, `waiting`, `checking`,
   `reviewing`, `correcting` or `cleanup`. Use `0` for unused phases.
   Leave the manual `first` field intact. For the tool use `accepted`,
   `wrong`, `regression`, `withheld` or `unavailable`. Set `final` to
   `accepted`, `unresolved` or `regression` in both arms. Include time
   spent on every refusal, setup failure and abandoned solution.

```bash
python -m evaluation.repository_coding.repair.timing score \
  --plan "$work/plan.json" --sheet "$work/sheet.json" --output "$work/times.json"
```

4. Report all outcomes and totals. The script computes a paired time
   difference only when both arms finish all ten tasks to the same
   standard. A positive difference means fewer elapsed seconds with
   Ocelot on these tasks. Treat this as a small descriptive pilot. The
   assignment balances order and developer effects within blocks but
   cannot remove differences in experience or learning between tasks.
   No participant data ships here. Synthetic tests of the accounting
   are separate from any estimate of developer effort.
