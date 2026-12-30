# Coding and component checks

30 December 2026. **Start by [teaching Ocelot an edit](ocelot-coding-ability.md#learn-from-a-working-edit)**.
The agent can infer a transformation from examples, ask which
interpretation you intended and reuse the answer in a fresh session.
It previews a patch. You still decide whether the requirement is
right, whether the tests establish it and whether to apply the change.

## Five supervised changes

We repeated the following exercises with the separate editor hidden.
All five use the existing substrate and [graph rules](ocelot-native-learning.md#plan).
The instructor had already seen the changes. Each row measures a
specific part of a commit. These exercises give no new estimate of
unaided ticket completion or time saved.

| History | What the instructor supplied | What the graph did |
| --- | --- | --- |
| [Ozma `9480e11d`](ocelot-instructed-values.md) | Two ranking examples, four table examples, the syntax units and four new labels with their keys and placements | Reproduced a JavaScript ranking change and four Python table updates. All four ranking tests passed. |
| [OzmaOS `79a23f6c`](ocelot-contained-edits.md#guided-ozmaos-replay) | Six examples including the new algorithm, three lessons in order and one confirmation | Restored the full script. Removing any of the three edits broke the upstream regression. |
| [Ozagia `1b954697`](ocelot-surrounding-edits.md#guided-result) | Two short demonstrations, an enclosing block confirmation and the new module missing just two observer calls | Restored both calls around the planner. All nine tests passed. A separate observation checked the order, which the tests missed. |
| [SDK `f2a1d561`](ocelot-in-context.md#sdk-results) | Six demonstrations, two confirmations, a marked expression, the schema, two examples of outputs and an answer about equality | Produced the same Python syntax tree with different line wrapping. All twelve tests passed even without the new loop. |
| [Studio `ad76155c`](ocelot-learned-sequences.md#studio) | Five learned edits, two demonstrations of the whole sequence and a suite of event checks | Recalled the sequence from one phrase. It used 79 runs to locate and check the edits. Three defensive checks differ from upstream. Browser tests passed. |

In [another SDK exercise](ocelot-combining-partial-edits.md#results-after-combining-the-placements),
two examples of each change, the syntax kinds and two checked
requirements recovered one entire module in both orders. A new
parameter and two uses of it were needed. Both partial changes
passed when one requirement was omitted. The full change passed
all 22 project and five extra checks. Other files in the commit
were supplied for the project checks.

For five individual steps in four projects we [removed the syntax
names](ocelot-choose-a-unit.md#results-with-the-extra-context)
from the lessons. We held the ten demonstrations and seven
confirmations fixed. The graph recovered the same five patches.
This comparison includes the Studio fixture change below.

In a separate [comparison across the five histories](ocelot-keep-layout.md#five-withheld-sites)
the teacher showed two edits and gave no grammar name. Ocelot
finished one of six historical files with work remaining. On 60
constructed tasks in real files it finished 38. Answering ten
questions about the intended scope raised that to 45. Answering
eleven more about values to carry raised it to 55. On two of the
remaining files, [an extra demonstration](ocelot-keep-layout.md#add-an-example-later)
recovered all five missing calls. Withdrawing those examples
restored both partial previews. These counts compare patches
with expected files.

In [a separate Ozagia exercise](ocelot-repeated-groups.md#ozagia-result)
the teacher gave two extra examples and two confirmations on one
of the five missed historical files. The graph recovered the
exact Python module. [Repeating the exercise with one answer](ocelot-moving-a-value.md#result)
recovered both edits without either additional example. The teacher
still selected two sites. Five upstream tests passed even on the
parent. Six new checks for nested packages distinguished the
complete repair from either partial change.

Using [three trusted checks](ocelot-check-a-group.md#result)
on the same input, Ocelot selected both sites without confirmation
and the preview passed all eleven grading cases. With one check
omitted it selected just one site and failed two grading cases.

In [a three-file OzmaOS replay](ocelot-select-by-checks.md#what-the-checks-missed)
we supplied everything except the two version changes. Sixteen
upstream tests accepted one. The graph flagged the two sites
whose tests did not distinguish the versions. Adding one check
on the VM version recovered both changes while preserving the
appliance version. On the original parent the same version lesson
still left eleven other failures. We [repeated just the version work](ocelot-select-by-checks.md#checking-a-proposed-second-example)
from one real example and a confirmed second example. The VM
check prevented the extra edit in the appliance file.
[Six saved lessons](ocelot-insertion-context.md#from-six-lessons-to-one-instruction)
then produced one patch on the original VM module. Two checked
previews taught a phrase for the procedure. A separate dry-run
recorder needed an extra example and the original step list.

The same commit changes several launch scripts. After seeing
[two actual edits](ocelot-command-arguments.md#result) Ocelot
asked about ten sites across ten more scripts. A single approval
produced all ten additions, preserving the original indentation
on one line where the commit changed it. All ten passed `bash -n`.
[Expanding the scope](ocelot-locating-edits.md#result-on-all-23-scripts)
to all 23 tracked scripts added two plausible but wrong expressions.
After inspecting those proposals the reviewer omitted them, recovering
the ten additions. This measures argument placement. We never started
a VM.

One exception required three shell changes and three changes in
[an embedded Python report](ocelot-embedded-source.md#sequence-results).
Twelve small examples, two rehearsals, one taught phrase, the name
and language of the section and seven structural checks gave the
exact file. The graph chose the grammar and location for each
step. The first six checks accepted a change with missing quotes.

## Check the runtime in isolation

On Linux with Bubblewrap and the local practice dependencies,
run this from the Ocelot checkout.

```bash
bash evaluation/repository_coding/check_runtime.sh
```

The [check](../evaluation/repository_coding/check_runtime.sh) overlays the checkout
with the substrate, its existing native module, the CLI, five
domain modules, the package markers and the `binding_transfer`
and `function_practice` seeds. The repository editor and its
Python bridge, rule authors, tests, Git history and evaluation
drivers are absent from that checkout. The host Python packages
and tools are still available. The private network and temporary
home match the history replays below.

The first trial found an unconditional import of the bridge.
The CLI now imports it in the commands that use it. A new process
learns two changes, another restores the graph and asks about the
method, and a third previews the confirmed change. The check
compares the original bytes before applying the patch in a
temporary project, checks the whole result and asks again to
catch a repeat. The first attempt to report a regression in this
environment also imported the bridge. The adapter now loads it only
for a legacy code change request. In a separate session the check
[reports one fix and one regression](ocelot-check-feedback.md),
restarts, and verifies that the same patch is withheld with the
original comparison ID. An unknown request leaves no new session.
The same saved agent also learns a second edit from
two lists. A new process moves and repeats a field in another file
without a syntax name. The test checks both unchanged lists and
a second application. In a separate pair of processes we
[answered a scope question](ocelot-scope-question.md#try-the-question)
both ways and checked the resulting patches. A further example
[kept both roles on the lesson](ocelot-agree-on-scope.md#try-a-separate-operation)
when there was no distinguishing occurrence. A restored lesson
also [kept the target’s original layout](ocelot-keep-layout.md#try-two-layouts)
and left the commented call alone. A further CLI check teaches
a method change from two files. A new process restores the question
and [confirms which argument to retain](ocelot-paired-changes.md#keep-the-arguments).
After another restart, the patch adds a keyword parameter to `emit`
and leaves `close` alone. Git applies both patches to temporary copies.
The check compares each entire file against the expected bytes.

In a JavaScript file with a palette and a series of calls, the
check [adds a colour](ocelot-corresponding-rows.md#try-a-lookup-table).
The graph infers the second insertion from the two earlier pairs.
A new CLI process loads the question, confirms the use of the new
name as both an identifier and text, and prints the patch. The
check applies it and compares the entire file.

The last example starts twice from the same saved state.
It shows two different options in the same
[argument positions](ocelot-command-arguments.md#result) and
restores the pending question. The same target gets two different
patches. The only difference comes from the teaching examples.
The graph also leaves an unrelated command alone.

A second isolated run adds the Python syntax reader, return
expression adapters, sequence adapters and the trusted unittest
runner. It still
hides the code-writing stack, separate editor and offline rule
authors. Two short examples teach an edit. After a restart the
graph selects one change in each of two files. It finds a
[distinguishing input](ocelot-question-a-test.md#try-the-question)
for the third site where a test at zero passes on both versions.
The reader and the older code-writing path now share
[the parameter translation](../domains/ast_to_term.py).

The same isolated run [teaches two checked steps](ocelot-learned-sequences.md#one-request-for-a-learned-change).
A fresh process gets new values and one phrase through `--ask-edit`.
It recovers both edits and uses a test that passes on their
combined result. The test compares the complete proposed file
and verifies that the original still has both old values.
On a further input the same phrase requires three changes. The
graph repeats the first step and leaves a fourth match alone.

Older repository commands still use the editor.

## Repeat the five checks

Use a Linux checkout with the [native module and parsers](ocelot-native-learning.md#environment-for-the-history-exercises).
Keep the trusted sibling histories beside Ocelot. These checks run
archived code. Install the projects’ dependencies, Git, Bubblewrap
with user namespaces, Node, TypeScript, Xvfb, and Node Playwright
with Firefox. Put `tsc` on `PATH`, set `NODE_PATH` to the directory
containing Playwright and use the browser cache for that installation.
Keep the checkout and dependencies outside `/tmp` and `/run`, which
the [script](../evaluation/repository_coding/replay_native.sh) replaces
with temporary filesystems. It also gives each run a fresh home, a
private network namespace and an empty read-only `runners/coding`.
It mounts a file that raises on import over `domains/repository_coding.py`.
Earlier drivers could import this bridge through shared evaluation
helpers even when no code used it. Those imports are now local to
the older exercises. The rest of the host filesystem remains readable.

```bash
out="$(mktemp -d)"
bash evaluation/repository_coding/replay_native.sh "$out/reports"
```

The script also checks the [writer and reader](ocelot-concurrent-update.md),
[three report versions](ocelot-select-by-checks.md#historical-comparison),
[all six changes to one VM script](ocelot-insertion-context.md#vm-result),
[a repeated argument in ten scripts](ocelot-command-arguments.md#result),
[the two scripts with Python sections](ocelot-embedded-source.md#sequence-results)
and three guided versions of the [nested package exercise](ocelot-check-a-group.md#result).
It also covers the [SDK limit message and pricing comparisons](ocelot-combining-partial-edits.md).
It compares fourteen reports byte for byte with the
[recorded results](../evaluation/reports/ocelot_native_20261229).
For Studio’s pointer exercise it requires the same report apart from the optional
unit test counts. It requires the same total and at least as many
passes. The recorded run with software rendering had
145 passes and one skip. The ordinary, WebGL and second pointer
browser checks all passed. In a separate run, tracing process launches
through the descendants of all five exercises found no attempt to run
`ocelot-code`, `cargo`, `rustc` or a program in `runners/coding`.

**One Studio browser run failed** at `graph/tests/browser.mjs:533`
with an empty trend after revision two. We kept the assertion and
ran the unchanged browser suite twice with each implementation.
All four passed. In a separate copy of the 256-worker fixture,
keeping the second file empty for 220 ms during an update reproduced
the failure on both versions. Writing normally or renaming a complete
file into place passed on both. The dashboard polls every 100 ms
and clears selection on invalid input. The first failure had no
file timing trace. This experiment shows one possible cause.

In the [follow-up](ocelot-surrounding-edits.md#studio-result), Ocelot
learned to write a temporary file and rename it. The teacher chose
which three writes to change. With a 220 ms delay, the original test
and a partial proposal both failed. The full proposal passed in
that run. A [later failure and timing study](ocelot-concurrent-update.md)
showed that the reader could still drop the selection. A second
lesson and one confirmation produced a reader change that passed
all three controlled timings.

At `203ead90`, 1,437 practice tests passed with the separate editor
hidden. The next project replay passed the five history exercises
and the delayed-write checks. The ordinary Studio fixture run
timed out after five seconds at `browser.mjs:510` while waiting for
the first pixels on an independent display. This precedes the
file updates. We paused new batches of other tests and repeated
the same revision with the original timeouts. All six exercises
passed. The cause of the timeout is unknown.

## Earlier editor checks

27 December 2026. **Use Ocelot with review.** The merged editor can
[derive two fields from failing checks](ocelot-loop-summary.md#recovery-results)
and [write a regression test from a sibling fixture](ocelot-rollback-test.md#results).
Both are development examples. On the [independent library tasks](ocelot-coding-transfer.md#results-on-the-next-ten),
neither frozen editor earned credit on any of the ten tickets, even
with public checks. We have no measurements of time saved by developers.

## Recheck after explicit line selection

The [scope comparison](ocelot-working-check.md) led to a new question
about text changes across functions. The merge at `285d587d` passed
1,060 Python coding tests, 153 Python component tests and 283 Rust
editor tests in each of debug and release. All 72 changed Rust files
passed formatting checks. A fresh Clippy build passed with warnings
denied for the editor. The engine dependency still emitted 53 warnings.

We repeated the [two traces and profile checks](../evaluation/ocelot_utilisation/README.md#repeating-the-checks).
The inventory at this merge covered 22,563 tracked files and 8,826
parsed Python files. The added Python module runs the new comparison.
Both sets of called modules matched the earlier traces exactly.
The nine profiles, engine hashes, Rust paths and service counts below
also matched. The migration selection still had the same 11,853 IDs
and the provenance module repeated all 1,564 passes.

After correcting the explanation of a single pending edit, `631908ab`
passed the full coding check again with 1,060 Python and 283 debug
Rust passes. Counts overlap across runs. The [earlier migration
failures](#wider-migration-run) remain open.

## What passed at `66f25444`

The [integration record](../evaluation/reports/ocelot_transfer_20261227/integration.json)
pins the merged code, native engine and test selections. Later edits to
this review and the reports are outside that inventory.

| Check | Outcome |
| --- | --- |
| Rust editor | 280 tests passed in debug and the same 280 passed in release |
| Coding, synthesis, replay and adapters | 1,058 Python tests passed |
| Boot, readers, installation and audit | 153 Python tests passed with two warnings |
| Fresh profiles | Nine passed, including installation after loading the readers |
| Changed Rust files | All 72 passed formatting checks |
| Clippy | Passed on `ocelot-code` with warnings denied. The `substrate-rs` dependency emitted 53 warnings. |

The [component commands](../evaluation/ocelot_utilisation/README.md#repeating-the-checks)
reproduce the two Python runs and profile checks. For release and Clippy,
run the following from the same clean checkout.

```bash
cargo test --locked --manifest-path runners/coding/Cargo.toml --release
cargo clippy --locked --manifest-path runners/coding/Cargo.toml --all-targets -- -D warnings
```

The [working edit](ocelot-working-example.md), [loop summary](ocelot-loop-summary.md)
and [rollback](ocelot-rollback-test.md) comparisons reproduced the recorded
outcomes on the merged editor. In the last case we also saved each plan,
restarted the command, then supplied just the original production and
test files. Both the full and test-only patch matched their respective
[recorded hashes](../evaluation/reports/ocelot_transfer_20261227/worked/rollback.json).
With the upstream tests as evidence for repair, all 15 methods already
passed on the parent. The editor tried zero changes with either observer.

## What ran

A fresh inventory covered 22,554 tracked files. The scanner parsed 8,825
Python files, set aside 113 fixtures, archives and drafts, and identified
two superseded scripts with syntax errors. It found a declaration path for
all 106 Rust editor sources and 143 of 144 engine sources. All 18 service
commands and ten timers resolved. We did not start those services.

| Python paths from | Runtime modules reachable | Also entered during either test run |
| --- | ---: | ---: |
| Agent and API | 336 | 148 |
| Coding command | 308 | 142 |
| Service launchers | 341 | 148 |
| All runtime libraries | 932 | 169 |

Counts overlap. The trace measures a Python function call inside pytest.
It misses subprocesses and native execution and cannot say which entry
point caused a particular call. Use the [earlier 141 runs](ocelot-utilisation-review.md#how-much-was-exercised)
for broader historical coverage. Sixty libraries still have only a test
path. One library has no static path and the second copy of the arena
probe remains outside the engine crate. The record lists the files.

All nine loads attributed every rule slot to a provider. Eight profiles
also ran an activity probe. The bulk load checked installation only.
The coding probe processed 113 slots, made progress in 12 and verified
three held-out inputs, both before and after loading readers. The installation
sets agreed for each of the coding and conversation pairs. A matching
rule and a resolved service command alone cannot demonstrate useful
behavior in production.

## Wider migration run

The [migration record](../evaluation/reports/ocelot_transfer_20261227/migration.json)
covers an earlier integration point after the [tied-choice fix](ocelot-utilisation-review.md#does-a-tied-choice-settle).
The wider suite **still fails**. We selected `tests/ -k migrated` with
`--require-current-engine` at `11e3489a` and verified that all selected
IDs ran at `3c6f9ee6`. That run had 11,842 cases in 786 modules.

| Outcome | Count | Repeated on the starting revision `705a0960` |
| --- | ---: | --- |
| Passed | 10,834 | Outside the recheck |
| Skipped | 343 | Outside the recheck |
| Failed | 366 | All 366 failed |
| Error | 299 | All 299 errored |

We compared every failure and error by pytest ID. Exact status agreement
does not establish a common cause. After normalizing temporary paths,
addresses, whitespace and displayed set order, 655 messages matched.
Ten differed. They include timings, nested test summaries, truncated
assertions and dictionary order. One lexical test saw different imports
depending on the preceding tests. In isolation both checkouts reported
792 extra entries in that assertion.

Messages mentioned missing files in 84 failures and 262 errors. Three
errors mentioned network access. These are counts of text matches.
The report preserves the remaining assertions and other outcomes by
category and gives counts for all 140 affected modules.

We collected again at `66f25444`. All prior IDs were present. The 11
additions were checks on new test files in the
[provenance module](../tests/test_provenance_endpoint_guard_migrated.py).
All 1,564 cases in that module passed. We reran the coding and component
groups above. **We did not repeat all 11,853 migration cases at this
revision.** The totals in the table belong to the earlier run.

### How to repeat the comparison

Use disposable Git worktrees, local dependencies and a matching native
build. Give each group a fresh home and temporary storage. Disable
network access, seed persistence, live state and language model calls.
Use the environment from the [component commands](../evaluation/ocelot_utilisation/README.md#repeating-the-checks)
and append `$PWD/scripts` to `PYTHONPATH`. Collect once in file order.

```bash
python -m pytest --require-current-engine --collect-only -q tests/ -k migrated
```

Group successive whole modules, starting another group before a tenth
module or when adding one would exceed 145 cases. Keep larger modules
intact. Give `test_no_assistance_gate_migrated.py` and
`test_comprehension_self_optimisation_migrated.py` their own groups.
Run pytest with the same filter, `--continue-on-collection-errors`,
`--tb=short` and separate JUnit output.
Check the IDs against the selection before comparing counts. This gave
104 groups and 76 groups with failures or errors. Repeat only those
failing and error IDs on the starting revision in the same groups.

For the report digests, remove checkout prefixes in parameter paths.
Hash a sorted list of IDs for each selection and a mapping from ID to
`.`, `s`, `F` or `E` for each outcome set. Use SHA-256 on UTF-8 JSON
with sorted keys, literal Unicode, no whitespace between tokens and
no trailing newline. The baseline mapping contains just the 665 rechecks.
