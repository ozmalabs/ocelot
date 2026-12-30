# Passing an option through a nested function

31 December 2026. Start at `4902eb2a`. The
[first library study](ocelot-learning-argument-placement.md#results-at-08f6feb9)
yielded zero exact changes in 78 functions. Of the six cases whose
bodies needed only argument additions, two in Boltons and one in
Cachetools pass a value from a factory to a call inside the function
it returns. These are exposed development cases.

The earlier rule deliberately required a single parameter list and
refused all nested definitions. Two equal-length examples of a
factory can teach an ordinary layout. That says little about a
nested function with another parameter, a docstring, a different
receiver or more statements. A new use of the same spelling might
refer to a different local variable entirely.

## Plan

```mermaid
flowchart TD
 A[Record first attempts on the 78 functions] --> B[Teach distinct factory examples]
 B --> C[Read parent parameters and child free variables from the compiler]
 C --> D[Require one unchanged binding and the same nesting in every example]
 D --> E[Account for both edits and reparse the inner and outer definitions]
 E --> F[Reject a local, reassignment, second child or changed evidence]
 E --> G[Repeat on the same library cases, then on separate code]
 G --> H[Check real caller behavior and distinguish an incomplete file]
 F --> I[Repeat the earlier direct lessons, worker and SDK]
 H --> I
```

Preserve direct-only lessons. A lesson with an extra lexical scope
must demonstrate that scope. Keep the original names, label positions,
defaults and other evidence constraints. Teach different lengths and
different names. Test a changed receiver and both possible calling
conventions. A comparison based on a rejected keyword can try a
candidate only in the observed declaration and must measure the effect
twice. A permanently failing check must never authorize a patch.

Score the same frozen files with the original budget. A proposed
function, an accepted isolated edit and a working file are three
different outcomes. Do not award a decorator credit for an unmade
change to the constructor it calls. Keep missing inputs, failed tests
and omitted changes in the account.

## Baseline

The [three additional lessons](../evaluation/repository_coding/transfer/keyword_history.py)
show a parameter with a `None` default forwarded through a
nested function. Two lessons place a named argument after a
Boolean option. The third places a positional argument after
another optional input. Each lesson uses two short examples with
different variable names, receivers and numbers of parameters.

All three gave `inconsistent_layout` on the starting graph.
Adding these six demonstrations to the five earlier lessons
reproduced the earlier [answers](../evaluation/reports/ocelot_native_20261229/argument-placement/16-after.json)
and [grades](../evaluation/reports/ocelot_native_20261229/argument-placement/16-after-grade.json)
byte for byte. Eight attempts in 78 cases. No exact functions.
No attempt on the three nested functions.

## What the graph learns

A parameter on the outer definition must already reach exactly one
argument inside its one nested definition. The compiler records the
earlier parameter as free in the child. The graph requires a common
position and calling convention across both demonstrations, two
different earlier parameters and two different receivers. It replays
both trees, including the change to the compiler's list of free names.
That observation travels with the saved lesson and the proposed
change. A new local, import, second scope, second argument use or
inconsistent reading blocks the experiment.

Two demonstrations of the same width originally let the graph choose
a flat template. It could not justify editing the child. The verifier
stopped the edit with a boundary error. The graph now tries a full
explanation of the capture whenever the compiler observed a child,
even with equal widths. A test reloads the session and checks explicit
instructions and call feedback on both a short and a longer function.

The [rule generator](../scripts/practice_forwarding.py) describes
the graph. The [compiler adapter](../domains/code_practice.py)
reads Python symbol tables and compares the reparsed child with the
parent's record and the predicted changes. Neither supplies a
particular spelling, default, library or project to the learner.

## Results

| Teaching | Functions | Readings | Tried | Exact function | Exact module |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct only, libraries | 78 | 188 | 8 | 0 | 0 |
| [With factories](../evaluation/reports/ocelot_native_20261229/argument-placement/16-factories-grade.json) | 78 | 208 | 13 | 3 | 1 |
| [With factories, five projects](../evaluation/reports/ocelot_native_20261229/argument-placement/5-factories-grade.json) | 52 | 140 | 9 | 5 | 0 |

Omitting the factory lessons returned the original library answer
file byte for byte. The extra demonstrations reached five additional
cases. Boltons `573387ad` yielded the two exact functions `cached`
and `cachedmethod`. Cachetools `da5819a8` yielded the exact module
with `cachedmethod`. Cachetools `bb72c21a` and Lark `3abf16bf`
both yielded different proposals. The earlier eight attempts stayed
the same. The five projects retained the earlier scores and proposal
hashes. All comparisons used a permanently failing check and **none**
released a patch.

The [joint worker comparison](ocelot-sharing-a-keyword.md#result)
reproduced its earlier answer, and the 214 original Ozagia outcome
tests passed before and after the proposed edit. The
[SDK exercise](ocelot-learning-argument-placement.md) also reproduced
its saved readings byte for byte.

## Does a proposed change work?

The [executable check](../evaluation/repository_coding/transfer/keyword_factory.py)
replays Cachetools `da5819a8`. A normal call already passes. A second
call supplies `condition` and fails. The learner gets the source and
two checks. It gets no lesson name, line, or new keyword from the
instructor at application time. Both runs start from the same eight
lessons. Each observes the failure twice, then checks the original
and proposed file in two rounds.

With the original helper, the proposed module broke the normal call
too. Both trials failed both tests and Ocelot withheld the patch.
Then the instructor supplied the changed `_cachedmethod.py` from the
target revision. The same two checks still started at one failure.
This time `carry condition` fixed it without breaking the other call.
The returned `__init__.py` matched the entire upstream file. All
20 tests from upstream `test_cachedmethod.py` passed in a separate
run. See [the readings](../evaluation/reports/ocelot_native_20261229/argument-placement/cachetools.json).

This was a supervised edit of **one module** of an inspected change.
It does not show that the graph could write the helper, discover the
behavioral contract, or complete the commit alone.

```sh
study=evaluation.repository_coding.transfer
here=evaluation/reports/ocelot_native_20261229/argument-placement
scratch=$(mktemp -d)
python -m "$study.keyword_history" "$libraries" "$here/16-first.json" \
  "$scratch/answers.json" --expanded --factories
python -m "$study.keyword_history" "$libraries" "$here/16-first.json" \
  "$scratch/answers.json" "$scratch/grades.json"
python -m "$study.keyword_factory" "$libraries/cachetools.git" "$scratch/real.json"
```

Use the [pinned histories](../evaluation/repository_coding/transfer/keyword_libraries.py)
in `$libraries`. Run the last command only with the trusted upstream
source and tests in an isolated environment. The first two commands
read source as text.
