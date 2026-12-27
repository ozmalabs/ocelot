# Repeating the transfer comparison

Read the [plan and limitations](../../../docs/ocelot-coding-transfer.md)
before comparing counts. These are local, historical trials. They use
[More Itertools](https://github.com/more-itertools/more-itertools) and
[QuixBugs](https://github.com/jkoppel/QuixBugs) as separate sources of
tasks. No checkout, test text or upstream answer is distributed here.

## Prepare

The saved protocol is at `9a02d033`. Use Linux with Bubblewrap,
`/usr/bin/python3` (3.14.10 here), six 1.17.0, Git and the dependencies
of the [coding editor](../../../runners/coding/Cargo.toml). Keep old SDK
and Studio Git objects under a common sibling directory. Compilation and
the first two clones may need network access. Scoring needs only local
files. Run only with trusted test code. Keep the output directory private.
It will include code, tickets, tests and raw responses.

Start in the Ocelot checkout. Use full history for the two public
repositories. Existing full local clones can replace the clone commands.

```bash
set -eu
project="$PWD"
out=$(mktemp -d)
siblings=$(cd .. && pwd)
six=$(python -c 'import six; print(six.__file__)')
git clone --bare https://github.com/more-itertools/more-itertools.git "$out/library.git"
git clone --bare https://github.com/jkoppel/QuixBugs.git "$out/exercises.git"
git worktree add --detach "$out/base" 705a0960
git worktree add --detach "$out/trial" 9a02d033
for name in base trial
do
    cargo build --locked --manifest-path "$out/$name/runners/coding/Cargo.toml"
done
```

The trial checkout includes the editor at `031edfe7`. The subsequent
freeze commit only added the harness, tests and protocol. Check the
selection before running any editor. The pinned digest in [seal.py](seal.py)
refuses a changed selection. Do not swap cases after submission.

```bash
cd "$out/trial"
protocol=(python -m evaluation.repository_coding.transfer)
repos=(--repo "$out/library.git" --exercises "$out/exercises.git" --six "$six")
run=("--siblings" "$siblings" --selection "$out/selection.json" --jobs 3)
"${protocol[@]}" prepare "${repos[@]}" --output "$out/selection.json"
sha256sum "$out/selection.json"
```

The expected digest is
`49050d1cd3f5db96cf6f759de0ec635584fc20a287252c9292cd41ddfc2b324e`.
[inputs.py](inputs.py) prints no solutions. For the library we keep
the target test module and execute its named methods on the parent and
the changed implementation. Discovery uses the concrete classes on the
parent. The module hook for collecting doctests is omitted since a patch
can change the documentation being tested. The implementation consists
of the three library Python files. The tests, package marker where
needed and six.py belong to the fixture.

For exercises we adapt JSON lines to one `unittest` method per distinct
input. A non-list input is one positional argument. A JSON list
represents the positional argument list. The adapter materializes
generators, converts tuples to JSON arrays and preserves order. It
does not sort the output of an algorithm. The separate example mode
only supports plain JSON values. An incompatible contract stays in
the denominator.

## Submit, then grade

```bash
"${protocol[@]}" seal "${repos[@]}" "${run[@]}" \
    --baseline "$out/base/runners/coding/target/debug/ocelot-code" \
    --editor "$out/trial/runners/coding/target/debug/ocelot-code" \
    --revision "$(git rev-parse 031edfe7)" --output "$out/submissions.json"
"${protocol[@]}" grade "${repos[@]}" "${run[@]}" \
    --submissions "$out/submissions.json" --output "$out/grade.json"
```

The first command seals separate files in `submissions.private/`.
The grader needs that directory next to the submission manifest. It
checks the bytes before reading each answer. It never calls the editor.
It applies the emitted diff to a temporary file, verifies the measured
bytes, reruns parent and reference controls and measures each distinct
candidate against that inventory. Stale controls fail the run.

Check the per-case entries before reading the totals. A first proposal
has at most 300 seconds and 128 revision runs. A screen and a repeat each
cost one run. The separate baseline check is outside that count.
`labelled_calls` includes the baseline. `regressed` counts lost passing
methods on an individual answer and affected proposals in the totals.
A proposal with different syntax may be useful. Its passing tests alone
do not meet the automatic credit rule. A repeated patch in different
conditions is still one assessed file. No group is a denominator for
another. Results from a repeat on known work are development evidence.

Execution times, per-run tokens, binary digests across build paths and
the hashes of raw answers can vary. Compare the inputs, editor source,
public checks, decisions, patch digests, counts and final outcomes.
Preserve all original submissions. For a development comparison use a
fresh directory and a separate pair of executable and source revision.

Return to the original Ocelot checkout for the remaining commands. Keep
both temporary builds until the comparisons are complete.

```bash
cd "$project"
```

## Additional review

After grading, run the separately recorded checks on the same private
submissions. They compare the parent, each distinct proposal and the
reference on 36 additional methods. A separate syntax comparison ignores
one trailing standalone string in an exercise. Neither changes a grade.
Run from Ocelot with the same arguments and use a fresh output path.

```bash
"${protocol[@]}" review "${repos[@]}" "${run[@]}" \
    --submissions "$out/submissions.json" --output "$out/probes.json"
```

## Supervised SDK test

With a local SDK history containing `83fbca94`, the following command
checks the [scenario](sdk-test.json). The scenario supplies expected
values after the real change was inspected. This exercise receives no
first-answer credit.

```bash
python -m evaluation.repository_coding.transfer.sdk_test \
    --repo ../ozma-sdk --output "$out/sdk-test.json"
```

The adapter supplies the parent tree. The native planner resolves the
class and generates a new test. The adapter checks the patch, AST,
second run, six negative controls, existing and upstream tests, and an
intentional counting error confined to a disposable copy. Inspect the
[record](../../reports/ocelot_transfer_20261227/sdk-test.json) to see
which tests reject the incorrect byte total.

## Supervised SDK routing change

Use a local SDK history containing `683c76ad` and its first parent.
The [two plans](overhead.py) change only the production Python module.
They use the same committed source with no access to the later tests
during editing. Each review runs 16 upstream routing methods and three
additional methods on the original and proposed snapshots. Peer
transport and signed discovery are outside this local routing check.

```bash
python -m evaluation.repository_coding.transfer.overhead \
    --sdk "$siblings/ozma-sdk" --output "$out/overhead.json"
```

Compare the [recorded results](../../reports/ocelot_transfer_20261227/overhead.json)
for the [statement examples](sdk-overhead-blocks.json) and
[insertions](sdk-overhead.json). Each uses fresh discovery and a saved
plan after a restart on two variations. The first renames two bindings.
The second also rewrites an unrelated ceiling calculation. Both are
in-memory controls on one exposed change. The final three runs remove
one addition at a time from the reviewed production file.

## Supervised Studio change

Use a trusted local Studio history containing `805e3949`. Install TypeScript
5.9.3 and Playwright for Node, with its matching Firefox binary. Make
`tsc` available on PATH and the package available through NODE_PATH.
The [plan](studio-scenes.json) provides the wording. The browser test
comes from the target commit and stays outside the editor's instructions.

```bash
python -m evaluation.repository_coding.transfer.studio \
    --repo ../ozmastudio --output "$out/studio.json"
```

The replay requires two identical production files after applying the
emitted patch to a temporary parent, an unchanged browser test, a failure
on the parent, successful browser checks on both implementations and
passing Studio unit tests. See the [record](../../reports/ocelot_transfer_20261227/studio.json).

### Withdraw individual effects

Use the same two local histories and browser dependencies. This probe
measures the response to six false SDK expectations and six incomplete
Studio changes, one difference at a time. It runs a separate Firefox
check on a disposable copy of the Studio parent. The generated SDK
tests also run on disposable copies.

```bash
python -m evaluation.repository_coding.transfer.effects \
    --siblings "$siblings" --output "$out/effects.json"
```

The [individual outcomes](../../reports/ocelot_transfer_20261227/effects.json)
are bound to the plans and proposed patches. They test execution of
the supplied intent. They cannot decide whether that intent is correct.

## Replay the revised editor

Return to the checkout containing this guide. Keep the `out`, `siblings`,
`six`, `repos` and `protocol` variables from above. Use a fresh directory
for each comparison because private responses are created exclusively.
For the **development** run use the same initial selection, groups and
conditions as the first study. The editor has already seen this sample.

```bash
git worktree add --detach "$out/revised" a3572c9c
cargo build --locked --manifest-path "$out/revised/runners/coding/Cargo.toml"
revised="$out/revised/runners/coding/target/debug/ocelot-code"
dev="$out/development"
mkdir "$dev"
"${protocol[@]}" seal "${repos[@]}" "${run[@]}" \
    --baseline "$out/base/runners/coding/target/debug/ocelot-code" \
    --editor "$revised" --revision "$(git rev-parse a3572c9c)" \
    --output "$dev/submissions.json"
"${protocol[@]}" grade "${repos[@]}" "${run[@]}" \
    --submissions "$dev/submissions.json" --output "$dev/grade.json"
"${protocol[@]}" review "${repos[@]}" "${run[@]}" \
    --submissions "$dev/submissions.json" --output "$dev/probes.json"
```

The [development records](../../reports/ocelot_transfer_20261227/development)
are separate from the first submissions. Keep the original, revised and
following comparisons distinct.

## Repeat the final library comparison

The [next ten](../../reports/ocelot_transfer_20261227/holdout)
use the original library editor as their baseline. Use the current
checkout to run [the protocol](followup.py). It reads the original
published inventory to exclude every previously preflighted candidate.
The first and third preparations agreed byte for byte. The second also
selected the same cases, checks and exclusions, but one excluded
reference raised a setup exception that time. The seal accepts only
the exact pinned file. Investigate any discrepancy before continuing.

```bash
final="$out/holdout"
mkdir "$final"
next=(python -m evaluation.repository_coding.transfer.followup)
local_inputs=(--repo "$out/library.git" --six "$six")
selection=(--selection "$final/selection.json")
"${next[@]}" prepare "${local_inputs[@]}" --output "$final/selection.json"
cmp "$final/selection.json" evaluation/reports/ocelot_transfer_20261227/holdout/selection.json
"${next[@]}" seal "${local_inputs[@]}" "${selection[@]}" --jobs 3 \
    --baseline "$out/trial/runners/coding/target/debug/ocelot-code" \
    --baseline-revision "$(git rev-parse 031edfe7)" \
    --editor "$revised" --revision "$(git rev-parse a3572c9c)" \
    --output "$final/submissions.json"
"${next[@]}" grade "${local_inputs[@]}" "${selection[@]}" --jobs 3 \
    --submissions "$final/submissions.json" --output "$final/grade.json"
python -m evaluation.repository_coding.transfer.followup_review \
    "${local_inputs[@]}" "${selection[@]}" --submissions "$final/submissions.json" \
    --grade "$final/grade.json" --output "$final/probes.json"
```

The final command reviews the one library patch proposed by both
editors. It requires the corresponding graded submissions and tests
ordinary inputs separately from a malformed iterator. These new checks
were written after the submissions. They do not affect the grade.

## Reuse a verified expression across two local histories

The [alignment experiment](alignment.py) expects all five sibling histories
at the commits listed in `TIPS`. It scans Python syntax on the selected paths
and runs only the SDK and Ozagia disk modules with a controlled rounding
error. It needs the built coding editor and a current native Python extension.
The lesson contains the full intended correction. The target tests compare
ordinary search with explicit use of a separately verified saved request.

```bash
python -m evaluation.repository_coding.transfer.alignment \
    --siblings "$siblings" --output "$out/alignment.json"
```

The [observations](../../reports/ocelot_transfer_20261227/alignment.json)
include checkpoint size, trial counts, independent checks, the file
inventory and the source of each task. The original files already work.

### Repeat with the normal package imports

Run the [package replay](packages.py) with the current editor and the
same two Git histories. Both committed helpers are checked before the
in-memory rounding error is introduced. Import from `python` in the SDK
and `src` in Ozagia. No installed sibling package is needed.

```bash
python -m evaluation.repository_coding.transfer.packages \
    --siblings "$siblings" --output "$out/packages.json"
```

Compare the [recorded outcomes](../../reports/ocelot_transfer_20261227/packages.json).
The SDK demonstration supplies the whole expression. The target tests
the same known repair with three labels or three named methods. Each
search starts from the same saved session. Verification uses separate
boundary cases. The two forms of evidence count as one task.

### Compare documented and typed definitions

The [additional probe](documented.py) extracts a single top-level
definition from the SDK and Ozma. Both originals are correct. The
probe changes one expression in each, measures which checks expose
the error, then tries ordinary search and explicitly selected reuse.
Each selected example supplies the formula in advance. Use the first
binary from the revised replay above and the current local build.

```bash
cargo build --locked --manifest-path runners/coding/Cargo.toml
python -m evaluation.repository_coding.transfer.documented \
    --siblings "$siblings" --editor "$revised" --output "$out/documented-before.json"
python -m evaluation.repository_coding.transfer.documented \
    --siblings "$siblings" --output "$out/documented-after.json"
```

The [first](../../reports/ocelot_transfer_20261227/documented-before.json)
and [later](../../reports/ocelot_transfer_20261227/documented-after.json)
records include the source, demonstration and test digests. Check the
ordinary attempts separately. The earlier editor already fixed the
multiplication error.

## Ozagia cycle question

Use a trusted local Ozagia checkout with `65b8a906`. The [replay](portfolio.py)
starts at that commit's parent, sends two labelled examples and two
permitted inputs, then reloads the session and supplies the result of a
positive dependency cycle. If the editor asks no question the driver
still supplies the same third label, as a separate clarification.

```bash
python -m evaluation.repository_coding.transfer.portfolio \
    --ozagia "$siblings/ozagia" --output "$out/portfolio.json"
```

The [starting result](../../reports/ocelot_transfer_20261227/portfolio-before.json)
used `127e3b9c` and the
[later result](../../reports/ocelot_transfer_20261227/portfolio-after.json)
used `663dffc9`. To repeat the first run without changing your checkout,
build the old editor with Cargo in a separate worktree and pass its
trusted binary with `--editor "$old/target/debug/ocelot-code"` where
`old` is that worktree's `runners/coding` directory. Keep local
histories, inputs, method selectors and budgets
fixed. The [CLI guide](../../../docs/ocelot-coding-ability.md#answer-the-ozagia-cycle-question)
shows how a developer supplies the third label. A disposable test
module contains the upstream test file followed by the local unittest
adapter and extra graph checks. It runs after search.

To [compare input permissions](../../reports/ocelot_transfer_20261227/portfolio-inputs.json),
use the current editor. Each run starts with a new session and the same
two labelled examples. Only the `supplied` condition includes any explicit
questions. The `complete_pairs` condition permits the editor to use the
field swap in the first example on the second one. The other two
conditions permit nearby variations or no new calls.

```bash
python -m evaluation.repository_coding.transfer.portfolio \
    --ozagia "$siblings/ozagia" --compare-inputs --output "$out/portfolio-inputs.json"
```

`input_counts` lists the number of unlabelled calls in each prediction
trial. The two candidates run separately. A question requires each
candidate to repeat its prediction on the selected call in isolation.
The pattern indices in the JSON are zero-based. The CLI counts from one.
All four runs receive the same third label after restart, including the
two runs that did not ask for it.

## Compare an exposed rerun

Use the [comparison tool](compare.py) to check a local result against
one of the twelve [archived comparisons](../../reports/ocelot_transfer_20261227/validation.json).
The first argument names a record. The second is the output of a new
run, such as one of the supervised examples above.

```bash
python -m evaluation.repository_coding.transfer.compare sdk-test "$out/sdk-test.json"
python -m evaluation.repository_coding.transfer.compare studio "$out/studio.json"
python -m evaluation.repository_coding.transfer.compare effects "$out/effects.json"
python -m evaluation.repository_coding.transfer.compare alignment "$out/alignment.json"
```

The tool checks the full hash of the archived file before comparing
outcomes. Inspect the separately recorded differences in candidate
counts, snapshot size and checkpoint growth when reporting a comparison.
These checks cover development data. The sealed first answers have
their own grading protocol.

## Remove the temporary builds

After the comparisons, release the temporary worktrees. The private
submissions stay under `$out`.

```bash
git worktree remove "$out/base"
git worktree remove "$out/trial"
git worktree remove "$out/revised"
```

## Next 51 SDK and Studio subjects

The [second survey](../../../docs/ocelot-fresh-siblings.md) has separate
inputs, responses and supervision. Use a local build at `11e3489a` for
the old editor and a new private output directory. Run the two commands
in order. The first command collects parent-only responses. The second
uses the private files next to the manifest and opens the diffs. A local
rebuild can have a different binary hash.

```bash
out=$(mktemp -d)
siblings=$(cd .. && pwd)
python -m evaluation.repository_coding.transfer.updates \
  --siblings "$siblings" --editor "$old_editor" --output "$out/answers.json"
python -m evaluation.repository_coding.transfer.update_review \
  --siblings "$siblings" --answers "$out/answers.json" --output "$out/review.json"
```

The supervised replay uses the selected parent snapshots, the three
SDK test methods and the [Studio plan](studio-drag.json). It needs
the SDK histories and the Studio browser prerequisites above. Supply
Xvfb, xauth, GLX and a working Mesa software WebGL2 driver as well.
The measured run used Node 26.13.1, TypeScript 5.9.3 and Playwright
1.65.1 with its Firefox build. The browser launches a temporary local
server and runs trusted project code. Keep these inputs local.

```bash
cargo build --locked --manifest-path runners/coding/Cargo.toml
python -m evaluation.repository_coding.transfer.supervision \
  --siblings "$siblings" --editor "$old_editor" --output "$out/first.json"
python -m evaluation.repository_coding.transfer.supervision \
  --siblings "$siblings" --editor runners/coding/target/debug/ocelot-code \
  --output "$out/after.json"
python -m evaluation.repository_coding.transfer.update_checks \
  --siblings "$siblings" --answers "$out/after.json" --output "$out/checks.json"
```

`update_checks` requires the same request hashes, suites, parents and
budgets as [the archived first run](../../reports/ocelot_transfer_20261227/update-first.json).
It reads the new responses in `after.private` and checks the current
executable digest. Compare the `results` objects of the check reports
and the supervised rows apart from `answer_sha256`. Per-execution trial
IDs change the raw Python graph digest. The production and patch hashes,
behavior and number of trials should agree. The second request has zero
search trials because JavaScript execution happens during review.

## Whole unittest modules

The [module experiment](../../../docs/ocelot-suite-observation.md)
needs a built editor, the Python substrate extension for saved sessions,
Linux, Bubblewrap and the pinned SDK history. Run on trusted sources.
CPython 3.12 and newer provide the monitoring interface used here.
The fallback on older versions has the original tracing overhead.

```bash
out=$(mktemp -d)
cargo build --locked --manifest-path runners/coding/Cargo.toml
PYTHONPATH="$PWD:$PWD/runners/dsl/python" \
  python -m evaluation.repository_coding.transfer.modules \
    --sdk ../ozma-sdk --output "$out/modules.json"
```

The [driver](modules.py) times the four conditions three times in
rotating order. It then calls the CLI twice, first to save a proposal
and again in a new process to verify the reviewed bytes. It checks the
applied diff and reference bytes in temporary storage. Compare the
`result`, input and suite hashes with the [record](../../reports/ocelot_transfer_20261227/modules.json).
The timing rows, interpreter and executable digest depend on the build
and machine. The named trace may finish on other hardware.

## Original Ozagia pytest file

The [portfolio replay](pytest_portfolio.py) uses the same extension,
trusted inputs and local history as the earlier Ozagia comparison. It
also needs pytest and its standard Python dependencies. Use the CLI
environment described in the [guide](../../../docs/ocelot-coding-ability.md#run-a-pytest-file).

```bash
out=$(mktemp -d)
PYTHONPATH="$PWD:$PWD/runners/dsl/python" \
  python -m evaluation.repository_coding.transfer.pytest_portfolio \
    --ozagia ../ozagia --output "$out/pytest-portfolio.json"
```

The driver starts a new process for each review, using the same
checkpoint. Compare the [archived result](../../reports/ocelot_transfer_20261227/pytest-portfolio.json)
on production and patch digests, executed trials and verification
outcomes. Changing pytest or the installed support files changes the
suite digest. No sibling code is stored in the report.

## Five sibling histories

See the [selection rules](../../../docs/ocelot-sibling-repairs.md).
The sampling program is frozen at `8ba8b288`. The submission program
and [case inventory](../../reports/ocelot_transfer_20261227/history/selection.json)
are at `ab7a6182`. Use that checkout to rebuild the original editor
from `5c54029b`. Run with full local Git histories at the five pinned
tips. Use only trusted code. Each new directory for private answers
will contain original and replacement source text.

```bash
set -eu
out=$(mktemp -d)
cargo build --locked --manifest-path runners/coding/Cargo.toml
driver=evaluation.repository_coding.transfer
inputs=(--siblings "$(cd .. && pwd)")
python -m "$driver.sibling_history" "${inputs[@]}" --output "$out/selection.json"
selection=evaluation/reports/ocelot_transfer_20261227/history/selection.json
cmp "$selection" "$out/selection.json"
python -m "$driver.sibling_runs" "${inputs[@]}" --selection "$selection" \
  --editor runners/coding/target/debug/ocelot-code --output "$out/answers.json"
python -m "$driver.sibling_runs" "${inputs[@]}" --selection "$selection" \
  --submission "$out/answers.json" --output "$out/grade.json"
```

The [selection tool](sibling_history.py) uses only local Git objects,
including a scan of earlier Ocelot material at `be41d9c7`. The direct
test directories and implementation roots are listed in `PROJECTS`.
For flat script layouts, tests importing the directory itself use
the repository root. The other tests import from the implementation
directory. For packages the import root is `src` or `python`. Files
that directly declare unittest classes and use neither top-level
test functions nor pytest imports run with unittest. Other sets
use pytest. Failed setup, a failed reference and a lack of passing
controls have separate counts.

Package or interpreter differences can change a suite or its ability
to run. Keep a different local selection separate. The [submission and
assessment tool](sibling_runs.py) checks the selected input and observer
hashes, preserves the first answers, and rejects mismatched private
files. The grader reads stored responses before opening the references.
It never asks the editor for a replacement answer.

### Recheck record edits

The three inspected OzmaOS cases use the pinned original test files.
Build the current native editor and substrate first. Run from Ocelot
with trusted OzmaOS history, CPython and bubblewrap available. Use the
same observer version as the [selection](../../reports/ocelot_transfer_20261227/history/selection.json).
The program checks input identities and compares candidate bytes after
applying each diff. It adds fresh report variations only at review.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.record_checks \
  --siblings .. \
  --selection evaluation/reports/ocelot_transfer_20261227/history/selection.json \
  --output "$out/records.json"
```

The [development report](../../reports/ocelot_transfer_20261227/history/records.json)
keeps the previous-value check separate from five extra variations.
The editor hash can change on rebuild. Keep these replays separate
from the initial [assessment](../../reports/ocelot_transfer_20261227/history/grade.json).

### Recheck a clarification

The unassisted record attempt on `66e24f1a` still returns no patch.
The reason now contains a specific question. Use the same prerequisites
to measure a separate [clarified attempt](../../../docs/ocelot-linked-fields.md).

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.linked_checks \
  --siblings .. \
  --selection evaluation/reports/ocelot_transfer_20261227/history/selection.json \
  --output "$out/links.json"
```

Compare against the [saved result](../../reports/ocelot_transfer_20261227/history/links.json).
The program verifies the first refusal, the supplied answer, the
applied production file, all 58 original methods and 31 additional
checks that use the upstream report builder.

### Recheck an extraction and a new method

With the same five histories and the original
[selection](../../reports/ocelot_transfer_20261227/history/selection.json),
compare [three demonstrations](sdk-history.json) to a
[shorter request](sdk-history-compact.json). This uses the SDK only.
Keep `method-before.json` in the selection directory.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.method_checks \
  --siblings .. \
  --selection evaluation/reports/ocelot_transfer_20261227/history/selection.json \
  --output "$out/methods.json"
```

Compare [the recorded measurements](../../reports/ocelot_transfer_20261227/history/methods.json).
The engine hash identifies the particular build. The program checks
the applied patches, the earlier suite on extraction alone, each
saved proposal with the two updated tests and nine extra cases, and a
second request on the edited files. Four partial plans show whether
the editor or the tests catch each omission. See [the operation
guide](../../../docs/ocelot-method-extraction.md) for assumptions.

## Continue the two nonempty histories

The [continuation](../../../docs/ocelot-other-files.md) uses the earlier
selection to identify familiar paths. Use revision `9d7d7e52` to rebuild
the original editor and the comparison driver. The editor code
is the same as `b8b6038f`. Keep each invocation in its own directory
and keep the private answers local. Use the same prerequisites as for
the [first study](#five-sibling-histories).

```bash
set -eu
out=$(mktemp -d)
cargo build --locked --manifest-path runners/coding/Cargo.toml
driver=evaluation.repository_coding.transfer.next_files
selection=evaluation/reports/ocelot_transfer_20261227/other-files/selection.json
python -m "$driver" select --siblings .. --output "$out/selection.json"
cmp "$selection" "$out/selection.json"
python -m "$driver" submit --siblings .. --selection "$selection" \
  --editor runners/coding/target/debug/ocelot-code --output "$out/first.json"
python -m "$driver" grade --siblings .. --selection "$selection" \
  --submission "$out/first.json" --output "$out/grade.json"
```

The [first answers](../../reports/ocelot_transfer_20261227/other-files/first.json)
were sealed in `891400ef`. A new build can have a different hash.
Compare statuses, trials, ranks and patch hashes with the
[original scores](../../reports/ocelot_transfer_20261227/other-files/grade.json).

### Recheck scoped edits

Use the current build, the pinned selection and a trusted local
Ozagia history. This runs two previously inspected tasks.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.boundary_checks \
  --siblings .. \
  --selection evaluation/reports/ocelot_transfer_20261227/other-files/selection.json \
  --output "$out/boundaries.json"
```

The [driver](boundary_checks.py) checks the subject-only answer, runs
the CLI with the complete named test file and verifies the saved
proposal after a restart. It then adds tests outside the search and
checks two wrong alignments and four missing substitutions. Compare
the [recorded observations](../../reports/ocelot_transfer_20261227/other-files/boundaries.json).

### Recheck a sequence of record edits

Use the same setup with local OzmaOS and Ozagia histories. Keep the
sealed `grade.json` next to the selection.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.step_checks \
  --siblings .. \
  --selection evaluation/reports/ocelot_transfer_20261227/other-files/selection.json \
  --output "$out/steps.json"
```

The [driver](step_checks.py) checks all eight subjects in record
mode. For the selected OzmaOS task it also tries an insufficient
budget, verifies after a restart, adds nine cases and checks all
eight subsets of the three changed lines. Compare [the development
results](../../reports/ocelot_transfer_20261227/other-files/steps.json).
The record-only rerun and [two ordinary repairs](#recheck-scoped-edits)
use different inputs. Keep the first attempts separate.

### Recheck supplied help text

Use the [frozen plan](outcome-help.json) with local Ozagia history.
The [driver](wording_checks.py) requests a proposal from the parent
alone, applies its diff, checks the reference bytes and repeats the
request on the edited files. It then reviews the saved proposal with
the updated tests, adds five checks and omits each requested value
in turn. The extra tests ask for help output only.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.wording_checks \
  --siblings .. \
  --selection evaluation/reports/ocelot_transfer_20261227/other-files/selection.json \
  --output "$out/wording.json"
```

Compare the [observations](../../reports/ocelot_transfer_20261227/other-files/wording.json)
and [instruction cost](../../../docs/ocelot-other-files.md#results-across-three-help-surfaces).
The binary digest depends on the build.

## Recheck the next 41 subjects and two guided edits

See [the plan and results](../../../docs/ocelot-instruction-cost.md).
Use the same trusted browser and Python environment as for the
[second survey](#next-51-sdk-and-studio-subjects). The older editor
for this sample is `1bf45bf5`. Run collection before review. Keep the
private directory next to each answers file. Review uses Git object
IDs, so newer working trees are fine.

```bash
out=$(mktemp -d)
siblings=$(cd .. && pwd)
suite=evaluation.repository_coding.transfer
python -m "$suite.updates" --third --siblings "$siblings" \
  --editor "$old_editor" --output "$out/answers.json"
python -m "$suite.update_review" --third --siblings "$siblings" \
  --answers "$out/answers.json" --output "$out/review.json"
python -m "$suite.guidance" --siblings "$siblings" \
  --editor "$old_editor" --output "$out/first.json"
```

The guided requests use the committed selection and the two original
instruction files. To reproduce the first proposals, use the same
driver with a trusted local build at `f3d9a1d1` installed in the debug
location for collection and checks. For normal regression testing
use the current build throughout. The SDK output changed after the
first review. The Studio output should still match.

```bash
cargo build --locked --manifest-path runners/coding/Cargo.toml
python -m "$suite.guidance" --siblings "$siblings" \
  --editor runners/coding/target/debug/ocelot-code --output "$out/guided.json"
python -m "$suite.guidance_checks" --siblings "$siblings" \
  --answers "$out/guided.json" --output "$out/checks.json"
python -m "$suite.guidance_review" --siblings "$siblings" \
  --answers "$out/guided.json" --checks "$out/checks.json" --output "$out/reference.json"
python -m "$suite.guidance_followup" --siblings "$siblings" --output "$out/followup.json"
```

`guidance_checks` verifies the engine digest, applies the proposals,
runs upstream and additional tests and checks idempotence.
`guidance_review` opens the two reference implementations and compares
them on the same inputs. Keep enough memory and I/O capacity for the
browser. A timeout is an incomplete run. `guidance_followup` uses the
current editor and checks both requests against the original SDK
observations and the five later diagnostics. Compare `results` with
[the saved follow-up](../../reports/ocelot_transfer_20261227/latest/followup.json).

## Repeat the worked line comparison

Read [the selection rules and results](../../../docs/ocelot-worked-edit.md).
Use Ocelot with full history and local Git histories for all five
siblings. Only Git objects are read from those repositories. Keep
the output private. Use the same Python and Rust environment as in
the [coding guide](../../../docs/ocelot-coding-ability.md#try-a-change).

```bash
out=$(mktemp -d)
siblings=$(cd .. && pwd)
suite=evaluation.repository_coding.transfer
python -m "$suite.worked_inputs" --siblings "$siblings" --output "$out/selection.json"
cmp "$out/selection.json" evaluation/reports/ocelot_transfer_20261227/worked/selection.json
```

For the original experiment build the editor from `a908f3c0`.
Retain the private input and answer directories beside each file.
On a different build compare the individual grades. The executable
digest can change with the toolchain or build location.

```bash
git worktree add --detach "$out/frozen" a908f3c0
cargo build --locked --manifest-path "$out/frozen/runners/coding/Cargo.toml"
editor="$out/frozen/runners/coding/target/debug/ocelot-code"
for part in development review; do
  python -m "$suite.worked" --selection "$out/selection.json" --part "$part" \
    --editor "$editor" --output "$out/$part.json"
  python -m "$suite.worked_grade" --siblings "$siblings" --editor "$editor" \
    --selection "$out/selection.json" --answers "$out/$part.json" \
    --output "$out/$part-grade.json"
done
git worktree remove "$out/frozen"
```

For the historical recheck use the selection from the first step.
This replay verifies each earlier edit or withdrawal, answers two saved
questions in fresh CLI processes, checks the diffs and repeats the
requests on their results. Compare `replay` and `after_inspection`
with the [recorded report](../../reports/ocelot_transfer_20261227/worked/followup.json).
Both questions were answered with knowledge of the references. The
original check requires every previously correct proposal to stay
automatic. The current editor asks about one of them and the historical
check fails on purpose if you use it there. Revision `e606d1f2` has the
evaluation commands and still has the editor from `547c588e`.

```bash
git worktree add --detach "$out/released" e606d1f2
(
  cd "$out/released"
  export PYTHONPATH="$PWD:$PWD/runners/dsl/python:$siblings/ozagia/src"
  cargo build --locked --manifest-path runners/coding/Cargo.toml
  python -m "$suite.worked_followup" --siblings "$siblings" \
    --selection "$out/selection.json" --output "$out/followup.json"
)
```

### Recheck working files and controls

Use the same `out`, `siblings`, `suite`, released editor and
`selection.json` from the previous section. The working-file command
uses temporary local Git copies with no checkout. It creates
the working file directly from each pinned input and invokes
`--repeat-edit`. It never writes to the original repositories.

```bash
python -m "$suite.worked_inputs" --controls --siblings "$siblings" --output "$out/controls.json"
(
  cd "$out/released"
  export PYTHONPATH="$PWD:$PWD/runners/dsl/python:$siblings/ozagia/src"
  python -m "$suite.working" --selection "$out/selection.json" --controls "$out/controls.json" \
    --siblings "$siblings" --output "$out/working.json"
  for stage in select submit compare
  do
    python -m "$suite.working_check" "$stage" --siblings "$siblings" --folder "$out/first"
  done
)
git worktree remove "$out/released"
```

Compare `results` and `confirmed` to the
[recheck](../../reports/ocelot_transfer_20261227/worked/working-guard.json).
For the [first run](../../reports/ocelot_transfer_20261227/worked/working.json)
run the same commands at `89eeaf48` with its local debug editor.
Compare `first/seal.json` and `first/grades.json` to the
[62 first responses](../../reports/ocelot_transfer_20261227/worked/release-seal.json)
and [grades](../../reports/ocelot_transfer_20261227/worked/release-grade.json).
The executable digest may differ. Check the selection, response digests
and outcomes separately.

### Check the revised scope questions

Use the same selection and controls in the current Ocelot checkout.
The following checks all 192 examples and controls, then answers
two additional questions on known files. Keep the original proposals
and the [replay](../../reports/ocelot_transfer_20261227/worked/release-followup.json)
separate. See [the scope comparison](../../../docs/ocelot-working-check.md).

```bash
export PYTHONPATH="$PWD:$PWD/runners/dsl/python:$siblings/ozagia/src"
cargo build --locked --manifest-path runners/coding/Cargo.toml
for stage in select submit compare
do
  python -m "$suite.working_check" "$stage" --siblings "$siblings" --folder "$out/current"
done
python -m "$suite.working" --selection "$out/selection.json" --controls "$out/controls.json" \
  --siblings "$siblings" --output "$out/current/working.json"
python -m "$suite.working_check" confirm --siblings "$siblings" \
  --folder "$out/current" --original "$out/selection.json"
```

For the [seven later subjects](../../../docs/ocelot-working-example.md#a-later-sdk-sample),
use the editor built at `0c18978b` and pin the range. Use
a fresh directory with the five histories alongside Ocelot.

```python
from pathlib import Path
from tempfile import mkdtemp
from evaluation.repository_coding.transfer import updates, update_review
out = Path(mkdtemp())
span = {"ozma-sdk": (updates.THIRD["ozma-sdk"][1], "0c106d4bae5d78e3dcef2502084b82179c706d9d", 7)}
editor = Path("runners/coding/target/debug/ocelot-code").resolve()
updates.collect(Path(".."), editor, out / "seven.json", span)
report = update_review.review(Path(".."), out / "seven.json", span)
print(out, report["totals"])
```

## Recheck the loop summary

Use the same SDK history, trusted checks and local test environment
as above. The [study](../../../docs/ocelot-loop-summary.md) describes
the order of the original comparisons. Run from the Ocelot checkout.
The commands write new reports and stage disposable guests.

```bash
suite=evaluation.repository_coding.transfer
out=$(mktemp -d)
python -m "$suite.leaf_summary" --siblings .. --output "$out/summary.json"
python -m "$suite.leaf_summary" --siblings .. --reference "$out/summary.json" \
    --output "$out/reference.json"
python -m "$suite.leaf_cost" --siblings .. --output "$out/cost.json"
python -m "$suite.leaf_repair" --siblings .. --output "$out/repair.json"
```

The last command uses the subject and two public modules. It runs a
control with test text withheld, verifies the saved repair in a new
process and checks the same source against 46 methods. It compares
the patch, instruction and production bytes to the recorded interval
result. To repeat the older-editor control in the
[archived report](../../reports/ocelot_transfer_20261227/worked/leaf-repair.json),
add `--previous-editor` with the path to a trusted local
`runners/coding/target/debug/ocelot-code` built at `8517b663`.
Binary hashes and peak allocations are machine dependent.

## Recheck the rollback test

Run the [guided test](../../../docs/ocelot-rollback-test.md) with the SDK
history and the same test environment. This applies only to trusted local
code. The program runs three sets of checks on five implementations in
disposable guests. It leaves the SDK working files unchanged.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.transfer.rollback --siblings .. \
    --output "$out/rollback.json"
```

Compare [the recorded outcome](../../reports/ocelot_transfer_20261227/worked/rollback.json).
The four deliberate errors are changes to in-memory copies of the
parent module. The plan was written after inspecting the upstream test.

To repeat the nine subject-only attempts and subsequent rank check,
build the editor at `c10f2b9c` separately and set `OCELOT_PREVIOUS` to
that local binary. Run the following in the current Ocelot checkout.

```python
import os
from pathlib import Path
from tempfile import mkdtemp
from evaluation.repository_coding.transfer import rollback, updates, update_review

out = Path(mkdtemp())
editor = Path(os.environ["OCELOT_PREVIOUS"]).resolve(strict=True)
span = {"ozma-sdk": (rollback.START, rollback.END, 9)}
updates.collect(Path(".."), editor, out / "nine.json", span)
report = update_review.review(Path(".."), out / "nine.json", span)
print(out, report["totals"])
```

The [archived answers](../../reports/ocelot_transfer_20261227/worked/nine.json)
pin the subject and parent identities. Run the two public-test conditions
against the selected parent with the layout module followed by the changed
test module, once with `--repair-records` and once without. Both use the
same subject, `--repair`, `--python-root python`, `--trial-budget 2` and
the later commit for `--tests-at`. The [saved controls](../../reports/ocelot_transfer_20261227/worked/nine-tests.json)
include the test paths, commit IDs and both outcomes. Trial identifiers
can differ across runs.

### Replay each plan on two files

Run this from Ocelot with the merged editor. It saves each proposal from
the full repository, starts another process and gives it just the two
original files. Each replay must reproduce the recorded diff. The test
plan reads both files but changes only the test.

```python
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from domains.repository_checks import sha
from evaluation.repository_coding.transfer import rollback, updates

repo = Path("../ozma-sdk")
row, _ = rollback.selection()
ticket = updates.subject(repo, row["id"])
plan = json.loads(rollback.PLAN.read_bytes())
expected = json.loads(Path("evaluation/reports/ocelot_transfer_20261227/worked/rollback.json").read_bytes())

def preview(*args):
    command = [sys.executable, "-m", "scripts.ocelot_code", "--json", *args]
    return json.loads(subprocess.check_output(command))

with TemporaryDirectory() as tmp:
    root = Path(tmp) / "parent"
    paths = row["tests"] + row["source"]
    for path in paths:
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(subprocess.check_output(["git", "-C", repo, "show", row["parent"] + ":" + path]))
    files = [arg for path in paths for arg in ("--file", path)]
    test = Path(tmp) / "test.json"
    test.write_text(json.dumps({**plan, "steps": plan["steps"][-1:]}))
    for spec, report, changed in [(rollback.PLAN, expected, paths), (test, expected["test_only"], row["tests"])]:
        saved = Path(tmp) / (spec.name + ".session")
        first = preview("--root", repo, "--revision", row["parent"], "--ticket", ticket,
                        "--plan", spec, "--save-session", saved)
        second = preview("--root", root, *files, "--load-session", saved,
                         "--replay", str(first["request_id"]))
        assert first["patch"] == second["patch"]
        assert sha(second["patch"].encode()) == report["patch_sha256"]
        assert sorted(r["path"] for r in second["revisions"] if "updated" in r) == sorted(changed)
        print(spec.name, changed)
```
