# Can Ocelot add a feature across an asynchronous state change and a new module?

29 December 2026

## Scope and first observation

The Ozma fetch brought in `047f6699cbf92ab8a56fd18af05564fb5e4b0789`.
Use only the focus-history part of that change. The rest of the
controller, desktop evidence, UI and model data are outside this test.
Parent `aaf0dca126f1048fa2f7da83db914762feb8c16e` already switches and
removes active nodes. The new tests require a recent, bounded history
of completed switches, visible to one user at a time.

Before opening the published implementation, we read the commit
subject, file list and sizes, the parent state class and the submitted
test module. These are **guided development inputs**. We know the names
of the two production files. The subject alone with those two available
sources (the parent state and the new test file) led to clarification
in both discovery and repair at `c46ac99c`. Neither returned a patch.
Discovery ranked `controller/state.py` ahead of the test file, with
the first lead near `add_node`. There were only two choices.

| Supplied bytes | SHA-256 |
| --- | --- |
| Parent `controller/state.py` | `280f50f804eaa882b08a5147afb2613eced3704defd63e39e5812d56d1928e34` |
| New `tests/test_focus_history.py` | `d7a84af53c542d818b2231fadf3dbc2ffec9ab3187832621280a43bc942c8022` |

## Work order

```mermaid
flowchart TD
  A[Pin parent and test inputs] --> B[Reproduce the missing module in a disposable checkout]
  A --> C[Bind the class, field, writer and removal to source]
  A --> D[Read the public record and access pattern from test syntax]
  C --> E[Plan the new module and all affected statements]
  D --> E
  E --> F[Rebuild the patch from the starting files and check its scope]
  B --> G[Save and test the first complete proposal]
  F --> G
  G --> H[Run fresh checks and a sequence model]
  G --> I[Compare to the published implementation]
  H --> J[Record different policies and any revised instructions separately]
  I --> J
```

The [partial-trace synthesis paper](https://arxiv.org/abs/2504.14480)
uses observations of effects to constrain program construction.
The [stateful testing guide](https://hypothesis.readthedocs.io/en/latest/stateful.html)
compares a system to an independent model over sequences of actions.
Here the tests supply examples and the parent supplies the ordering
of the effects. Check the generated behavior over multiple steps. We
do not infer that every policy is specified by a few traces.

## Decisions before comparison

* Give explicit guidance about the owner, retention policy and desired
  effect. Count instruction bytes and record all other inputs. Keep
  project-specific details in the evaluation. The editor should also
  work on an independently named state class and reject ambiguous
  assignments, competing owners and an occupied output path.
* Use 32 as a first retention limit. The tests import a limit without
  specifying its value. Treat blank, padded or overlong user IDs as a
  break in the chain. Choose a 128-character ceiling for the first run.
  Keep the most recent uninterrupted suffix of visible transitions,
  newest first. Return fresh copies. An interrupted switch must not
  contribute an entry, including cancellation. These are reviewable
  choices. Record differences from the published policy.
* Test only local synthetic state in a disposable, offline guest.
  Reproduce the missing import, then apply the generated patch to
  the parent with no other production changes. Run all ten supplied
  cases twice. Check removal and reuse, repeated selection, visibility,
  user switches, bounds and interruption separately. Retain the first
  patch and outcomes before opening the published sources. Later
  changes and policy refinements are development results.
* Judge success on that scope. Passing this exercise cannot establish
  full-commit capability or independence from guidance.

## First proposal

With the [editor at 147ab1b7](../runners/coding/src/operations/history/mod.rs),
we added one 154-byte instruction to the subject and those two source files.

```text
Remember 32 completed changes to AppState.active_node_id per user_id up to 128 characters in controller/focus_history.py using tests/test_focus_history.py
```

The editor creates a local module and updates its caller. It derives
the writer, reader and dictionary fields from the examples. It looks for
a dictionary, an async lock, a membership check, two changes to the
active field and its initialization. While a change is pending it hides
the old history. A completion callback can publish a visit only if no
newer change or removal has superseded it. This leaves the existing
lock boundary intact. Storing visits lets the reader build a fresh
record for each adjacent pair without saving a second copy of each
intermediate endpoint.

[The first result](../evaluation/reports/ocelot_behaviour_20261228/focus-first.json)
was committed at `673317c9` before opening the two published files.
Git applied the patch to the parent in a disposable directory. The
editor regenerated it on replay and recognized the finished state.
All ten supplied cases passed in each of two fresh guests. The original
API still worked. All ten extra checks passed, including 384 steps
compared against a list of visits in four independent runs.

## What the tests left open

The published code uses a 255-character limit and checks that both
identifiers are printable. Selecting the same target leaves the old
owner in place. The lock covers the effects of switching, including the
queue operation. We added these choices as explicit, independent
instructions after the comparison. The two sets of tests intentionally
disagree on some behaviors.

```text
Remember 32 completed changes to AppState.active_node_id per user_id up to 255 characters in controller/focus_history.py using tests/test_focus_history.py
Require printable owners and items
Keep the owner on repeat selections
Serialize through completion
```

| Checks passed in [the comparison](../evaluation/reports/ocelot_behaviour_20261228/focus-policy.json) | First | Revised guidance | Published |
| --- | ---: | ---: | ---: |
| Supplied cases | 10/10 | 10/10 | 10/10 |
| Old API | 1/1 | 1/1 | 1/1 |
| Initial assumptions | 10/10 | 2/10 | 2/10 |
| Published policy | 3/26 | 26/26 | 26/26 |

The revised request is 254 bytes. The policy checks include 1,024
further steps under eight seeds. The supplied cases caught nine of
thirteen deliberate faults in the revised proposal. The additional
checks exposed the other four, involving event time, repeat selections
and the two identifier domains. Replay withheld all thirteen altered
installations. The original request still produced the original patch.

**Locking trade-off.** Two initial checks allow a second operation to
finish while the first is waiting. Both timed out with the serialized
implementations. In one, a queue callback tries to remove the target
itself. The lock prevents this re-entry. The comparison applies a
two-second limit to the callback case for all three implementations.
The separate policy checks require competing operations to wait and
allow the first to finish. A caller asking for serialization must
review any callback that could reacquire the lock.

This is a guided operation on a particular kind of state machine.
The subject alone yielded no patch. The mechanism requires a known
module path, one plain state class and a test demonstrating the record.
The revised proposal agrees with the reference on these observations.
It differs internally and has a different helper API. This exercise
does not cover the other files in the Ozma commit, external callers
of that helper or a running controller.

## Reproduction

Use a locally available Ozma Git repository, Linux, bubblewrap and
Python with pytest, pytest-asyncio and the parent controller's import
dependencies. The experiment used Python 3.14.10, pytest 9.0.2 and
pytest-asyncio 1.3.0. Build the editor as in the
[behavioral evaluation](../evaluation/repository_coding/behaviour/README.md).
The first command reads only the parent production files and the named
test from the child. The second reads the two published files for
comparison. Use a new output directory.

```bash
out=$(mktemp -d)
python -m evaluation.repository_coding.behaviour.focus --siblings .. \
  --folder "$out/first" --output "$out/first.json"
python -m evaluation.repository_coding.behaviour.focus_compare --siblings .. \
  --output "$out/comparison.json"
```

On another project, supply the class module and example file with
`--file` twice to `scripts/ocelot_code.py`. Use `--instruction` once
per line and `--explain` to view bindings. The module is created in the
patch only. The CLI checks the path, including omitted paths when a
commit is pinned. Raw snapshot callers must supply every occupied
output. A creation carries `before: "absent"` and a `/dev/null` diff
header. Git still checks the destination at application time. Keep
the examples in scope when replaying a saved plan. See the
[playback example](../tests/test_repository_change_history.py) for
a different class, reader, writer, lock, record and bound.
