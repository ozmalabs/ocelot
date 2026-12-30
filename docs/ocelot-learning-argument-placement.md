# Can Ocelot learn where to put an argument?

31 December 2026. The [first forwarding exercise](ocelot-forward-a-keyword.md)
showed that one existing parameter and its same-name keyword use can
locate an edit. It also supplied a strong assumption. The graph
duplicated those groups and replaced their names. That cannot teach
a positional use, a different labeling convention or a new default.

## What would count as learning?

Look at the **same original function** after teaching different
changes. The instruction name, old option, new word, receiver and
default may all be unfamiliar. A learner should move from one
placement to another when the examples change. It should also
refuse to pick between two placements if both pass. Use the existing
native operations for observing syntax groups, finding a common
shape and testing placements. Do not add new runtime primitives.

```mermaid
flowchart TD
 A[Freeze the teaching and eligibility tests] --> B[Measure all five lessons on the 52 exposed cases]
 B --> C[Find the existing parameter and its one use as an argument]
 C --> D[Read the two additions and name positions from examples]
 D --> E[Replay every original before allowing transfer]
 E --> F[Try the fragments with a new name and new surroundings]
 F --> G[Change the demonstrations and repeat on the same code]
 G --> H[Repeat the five project probes and real worker tests]
 G --> I[Remove just one SDK function change and use the real callers]
 G --> J[Freeze the rule then collect a separate library sample]
```

## Exposed development cases

Keep the [same 52 pairs](../evaluation/reports/ocelot_native_20261229/keyword-history/forward.json)
from the five projects. Keep `send` and `relay`. Add three lessons with
two synthetic demonstrations apiece.

| Word | Old parameter and call | What the instructor demonstrates |
| --- | --- | --- |
| `attach` | Required positional parameter, passed by position | Append an optional positional parameter and forward by position |
| `adapt` | Required positional parameter, passed under a different label | Introduce the keyword-only marker, a default of `None` and a keyword use |
| `limit` | Optional positional parameter, passed by position | Introduce the marker, a default of `128` and a keyword use |

Ozagia `aeaedf76` and SDK `5e89dc8c` and `02be9ca1` motivated these
lessons, including the value 128. None is independent. The new
parameter's name comes from one simulated failed call per eligible
function as before. Freeze the requested candidate digests, always
report failure to the learner and grade the isolated function and
whole file separately. Changes to an unobserved helper, new imports
and validation remain out of scope for this hypothesis. A tempting
case in Ozagia `293b8ea8` also needs a newly imported type.

For a separate executable check, isolate the SDK `export` function
in `5e89dc8c`. Supply the rest of the upstream change, including
the option on the destination class. Restore just the old function
and see whether real calls expose the missing keyword. Report
exactly what is given, what changes and whether the real new
conformance tests distinguish the versions.

## Additional library check

Use [sixteen pinned local histories](../evaluation/repository_coding/transfer/keyword_libraries.py)
outside the five development projects. Use the same history walk,
size and content limits, module-function eligibility and
one-parameter test. Exclude test paths and revisions already
cited by Ocelot at `eacf9f76`. Keep every remaining case, including
those requiring other work. Count the projects without a match too.
Collect and grade only after committing the five lessons and rule.
Use the original graph and the new one with the same teaching.
Keep the first results even if both are zero. Store metadata and
digests only, without running third-party code.

The library exercise measures **whether a matching function ever
reaches the examiner given a function name and keyword**. It cannot
demonstrate bug finding, behavior or the ability to decide which
proposal to submit. It leaves the [zero out of ten independent
repairs](ocelot-native-library-transfer.md) unchanged.

## Results at `08f6feb9`

The [teaching](../evaluation/repository_coding/transfer/keyword_history.py)
was the same on `5c48de82` and `08f6feb9`. Each exercise reloads
a saved session. The examiner supplies the name and a simulated
rejection, hashes each candidate and always reports a failing
check. Consequently every comparison correctly withheld its patch.
A match below means that replacing just the historical function in
the original module yielded a byte string the graph asked to check.

| Sample | Graph | Functions | Readings | Tried | Exact function | Exact file |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Five projects | [Earlier](../evaluation/reports/ocelot_native_20261229/argument-placement/five-before-grade.json) | 52 | 124 | 5 | 3 | 0 |
| Five projects | [Learn the fragments](../evaluation/reports/ocelot_native_20261229/argument-placement/five-trial-grade.json) | 52 | 140 | 9 | 5 | 0 |
| Libraries | [Earlier](../evaluation/reports/ocelot_native_20261229/argument-placement/16-before-grade.json) | 78 | 156 | 0 | 0 | 0 |
| Libraries | [Learn the fragments](../evaluation/reports/ocelot_native_20261229/argument-placement/16-after-grade.json) | 78 | 188 | 8 | 0 | 0 |

The extra lessons by themselves left the first three matches intact.
After the graph change the additional exact functions were SDK
`export` and `_large_inventory`. The four misses were the two
`binding_pin` changes and two versions of `resolve`. The latter both
need a new operation before a path is interpreted. An existing call
that happens to receive the same name is weak evidence. In `_read`
several such calls compete, so no change reached the examiner.

**Zero matches on the additional library exercise.** The
[16 histories](../evaluation/reports/ocelot_native_20261229/argument-placement/16-first.json)
yielded 12,835 file pairs before reading both versions. Fourteen
projects contributed changes meeting the parameter test.
Sorted Containers and Toolz contributed none. Six changes needed
only a new argument passed directly into a call in the function
body. None of these six had a proposal. The eight attempted changes
all needed something more. Expanding the candidate space increased
the cost of testing without improving this score.

## What depends on the examples

The [graph](../scripts/practice_forwarding.py) identifies an existing
parameter and its direct use in an argument list. It extracts two
added groups of tokens with their relative syntax, marks occurrences
of the instruction word and checks that replay accounts for the
complete edited tree. Anti-unification keeps a fixed label when
all examples agree and permits a different one where they vary.
Every transfer still requires permission to use the current name,
a complete parse and repeated evidence from the checker.

In a [controlled comparison](../tests/test_practice_forwarding_migrated.py),
`deliver receipt` on the same code produced three different results
after different pairs of examples. One used a positional argument
defaulting to 17, one a keyword-only parameter defaulting to zero
and a fixed label `count`, one the new name itself and `False`.
With three competing lessons, the comparison needed 14 runs and
withheld the answer when two passed.

## SDK check

The [original run](../evaluation/reports/ocelot_native_20261229/argument-placement/sdk-before.json)
located `max_file_bytes` at line 239 and had no match.
[The new run](../evaluation/reports/ocelot_native_20261229/argument-placement/sdk-first.json)
selected `adapt max_file_bytes` in six runs. It placed the argument
inside a nested constructor call, after the differently named
`initialize`. The entire file matched. The unchanged control still
exported a snapshot. The new limit test and both previously withheld
SDK conformance tests failed with the old function and passed on the
proposal and reference. The original input **already contained the
other upstream work**, including the class change in the same file.
The original two-target Ozagia comparison retained its identical
report.

The two library runs and all five-project probes repeated byte for byte.

## Reproduce

Use the [coding environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Set `LIB` to a directory of bare local repositories with the names
and commits from [the inventory](../evaluation/repository_coding/transfer/keyword_libraries.py).
Use separate output directories at `5c48de82` and `08f6feb9`.
The recorded selection can be used in place of another history walk.

```bash
set -eu
out=$(mktemp -d)
study=evaluation.repository_coding.transfer
python -m "$study.keyword_libraries" "$LIB" "$out/16-first.json"
check_history() {
  python -m "$study.keyword_history" "$1" "$2" "$out/$3.json" --expanded
  python -m "$study.keyword_history" "$1" "$2" "$out/$3.json" "$out/$3-grade.json"
}
check_history .. evaluation/reports/ocelot_native_20261229/keyword-history/forward.json five
check_history "$LIB" "$out/16-first.json" libraries
python -m "$study.keyword_sdk" ../ozma-sdk "$out/sdk.json"
```
