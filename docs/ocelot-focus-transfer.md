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
