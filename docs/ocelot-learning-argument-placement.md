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
