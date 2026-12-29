# Which changes carry over to different packages?

29 December 2026

The [last closed test](ocelot-cross-package-repair.md) gave both editors
one accepted repair in twenty. A large improvement on the same examples
after study cannot establish general coding ability. Try a separate set
of packages. Include an intermediate editor to distinguish changes from
the last review from improvements already in place.

## Decisions before screening

Use [the previous selection and grading rules](ocelot-cross-package-repair.md#sampling-fixed-before-setup).
Draw together from the first-parent histories below, in digest order.
Take up to ten single-line and ten broader examples. Keep a short group
if there are too few qualifying cases. Preserve the counts including
setup failures. Use the current isolated observer with return events
and a pinned copy of `typing_extensions` in each guest.

| Project | Git tip |
| --- | --- |
| [tinydb](https://github.com/msiemens/tinydb) | `378f4af53c4f02fa70228fc21e2658fc2ec7c2db` |
| [sortedcontainers](https://github.com/grantjenks/python-sortedcontainers) | `3ac358631f58c1347f1d6d2d92784117db0f38ed` |
| [jmespath](https://github.com/jmespath/jmespath.py) | `2812594e69d43098ef60f81f4efc404c071b0418` |
| [lark](https://github.com/lark-parser/lark) | `68c8727e1ed13d07c267cd08b780c256b3fee63f` |
| [markdown](https://github.com/Python-Markdown/markdown) | `b0c93672fa16296f6b88c875f878eae93d981b20` |
| [pyparsing](https://github.com/pyparsing/pyparsing) | `0c614e2d8a1d0d15e7b88b577dc71d0280210b0e` |
| [dotenv](https://github.com/theskumar/python-dotenv) | `3343253353f8a1a3acef6b2563c8f9a5d3206a4c` |
| [parso](https://github.com/davidhalter/parso) | `eb39be03008100a707df6c361ced685c955fe154` |
| [pygments](https://github.com/pygments/pygments) | `20a546bcd3567d637bac057203fc156a9e5823a6` |
| [tqdm](https://github.com/tqdm/tqdm) | `58cfdc637a73d96aa9b0869438727e6eb1e47585` |
| [jsonpath](https://github.com/jg-rp/python-jsonpath) | `3ec9eadd13bb43f2a309b580b1acaa0d2260e68a` |

Only inspect aggregate setup and collection status until all answers
are frozen. Do not look at individual cases, changes, traces, scores or
tests. Use `a58ee2b8` as the original baseline and `3b0ee08a` as the
intermediate editor, followed by a revision developed on open examples.
Hold the guest and inputs fixed. Grade each revised editor separately
against the same baseline submissions.

## Work order

```mermaid
flowchart TD
  A[Lock the sample design] --> B[Observe parent and reference in disposable copies]
  A --> C[Study failing and ambiguous edits from earlier trials]
  C --> D[Test whether the proposed operation can satisfy the local contract]
  C --> E[Recover missing checks and argument roles from nearby uses]
  D --> F[Repeat previous tasks and record lost repairs]
  E --> F
  B --> G[Seal baseline and intermediate answers]
  B --> H[Seal new answers]
  F --> H
  G --> I[Compare each first proposal with the full module and published code]
  H --> I
  I --> J[Check shortcuts on additional examples]
```

The primary condition gives a ticket, one failing test function and
two passing functions. A first proposal earns credit if it passes the
full inventory and matches published executable syntax. Count passing
alternatives separately. Report ticket-only and instrumented runs too.
The target remains five accepted first proposals per ten with no lost
passes. All subsequent experiments on these examples are development.

## Screening

Of 239 changes screened, **five single-line and ten broader tasks**
qualified. Keep the smaller group. Setup accounted for 191 exclusions,
20 lacked sufficient controls, eight failed reference checks, three
had no executable change and two had no failure. The selection digest is
`1011fe8435c5c922e4fdfbefd885a1b2e68d5aa6f43a45f8efe67ebe3419e987`.

## Editors and additional comparison

The third editor is `b57c0e0f`. It was built before opening any of
these tasks. The [two replays](ocelot-cross-package-repair.md) supplied
the development examples. Use the evaluation code and observer at
`237f1213` for all three editors. The submissions for the third editor
are in progress at the time of this decision.

A separate question emerged on the older Marshmallow examples.
An earlier passing test can populate a cache and hide its construction
from a failing test. Try the same fifteen tasks with `90971e11` and its
updated guest. Run each task in the normal public condition and again
with the initial failures first on the repeated parent and confirmation.
Use identical limits, no condition instrumentation, and a complete
inventory in each process. Count the repeated parent against the limit.
Record changed outcomes or diagnostics, additional lines reached by
failing tests, accepted and lost repairs, additional trials and overall
time. Freeze both answers before examining individual examples or any
scores in either comparison. Keep the original comparison unchanged.

## Blind results

**No accepted repair in fifteen tasks.** The
[intermediate comparison](../evaluation/reports/ocelot_behaviour_20261228/general-intermediate-grade.json)
and [third editor](../evaluation/reports/ocelot_behaviour_20261228/general-latest-grade.json)
agree with the baseline on every submitted patch. The first file
suggestion was correct on 13 tasks. No ticket alone produced a change.
The 15 examples comprise eleven TinyDB revisions, two JSONPath
revisions, one Pyparsing revision and one Lark revision. Seven projects
contributed no qualifying tasks before the limits were reached. Repeated
changes to the same module reduce the diversity of this sample.

| Public checks, each editor | Agreed and passed | Other passes | Failed proposals | Withheld | Lost checks | Trials |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single line | 0/5 | 2 | 0 | 3 | 0 | 78 |
| Broader | 0/10 | 0 | 2 | 8 | 4 | 372 |

The full inventory contained 319 checks, of which 79 were public.
Twenty-two failed on the original sources. Observing conditions cost
459 trials across both groups and produced the same four patches.
The [order comparison](../evaluation/reports/ocelot_behaviour_20261228/general-order-grade.json)
also produced identical patches. All fifteen repeated parent outcomes
and diagnoses agreed. No extra lines were reached by failing tests.
The ordinary runs took 450 reported trials and 183.5 summed seconds.
Reordering took 464 trials and 186.0 summed seconds. The budget is
shared with search, so a second parent can displace a trial. Concurrent
execution and machine load limit any inference about speed.

### Additional checks after opening

All four proposals failed at least one
[extra check](../evaluation/reports/ocelot_behaviour_20261228/library-extra.json).
They passed four of eleven checks, compared with two for the parent
and nine for the published edits. This is a diagnostic comparison.
The extra checks were designed after reading the proposals.

* A check for an existing cache entry changed to a test for a non-null
  value. An entry containing `None` was evicted in the wrong order.
* An update looked up the new value as if it were a key. A list value
  or a value equal to another key exposed the error. The published fix
  also missed the case where the old value was false.
* A query replaced its identity tuple with a callback. Different flags
  could now give different identities, but repeated equivalent calls
  lost equality. Four previously passing tests failed.
* A range formatting change passed the exposed case. Four failures
  remained in the module. An independent deeply nested list exposed
  another part of the request. The published implementation also fails
  the declared capacity of three after eight insertions and deletions.

The results rule out treating the large gains on the preceding replay
as estimates of independent performance. See the
[reproduction guide](../evaluation/repository_coding/behaviour/README.md)
for the separate environments and scoring rules.


## Development replay after reading the fifteen tasks

Use the [original trial](#blind-results) for independent performance.
After inspection we developed and tested the following changes. The
[replay](../evaluation/reports/ocelot_behaviour_20261228/general-storage-grade.json)
used editor `ba0eacf7` and the same observer, task inputs and original
baseline as the initial trial.

| Public checks | Agreed and passed | Other passes | Failed proposals | Withheld | Lost checks | Trials |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single line | 4/5 | 1 | 0 | 0 | 0 | 18 |
| Broader | 4/10 | 1 | 0 | 5 | 0 | 212 |

Five changes matched the reference exactly and three had the same
executable syntax. Of the ten proposals, nine were for TinyDB and one
was for Lark. No ticket alone produced a patch. The file ranked first
on 13 tasks. Extra condition observations reproduced the same proposals
in 238 trials. Ordinary runs used 230 trials, down from 450. Of the
remaining 230, 127 went to precompiled JSONPath expressions and 63
to leading zeros in JSON pointers. Both were withheld. The other
unresolved requests involved two new query operations and the
four-part Pyparsing change.

### Why the ten changes passed

* A mapping's containment test, insertion branch and refresh call
  identify the key that owns the value. An update must store the new
  value even if the old one is false. A stored null is different from
  a missing key in both `get` and `__getitem__`. Ocelot chose membership
  checks in both readers. This adds lookups. The reference uses a
  private sentinel and a type cast.
* Two query builders used the same option in distinct callbacks but
  omitted it from the operation keys. The request named both methods.
  The editor added the option to both keys. Substituting the callback
  for the key would defeat reuse by equivalent operations.
* A display method appended to a list shared with a later reader.
  Taking a shallow copy before appending preserves the original list.
  Another builder could reuse the runtime class from a sibling method
  to construct a subclass.
* The sequence request specified the collection interface and three
  excluded types. The editor extended the existing import and changed
  the named predicate. A rejected serialization keyword and a request
  for extra arguments justified storing options on the writer.
* For the rename the editor followed a local override, updated a
  documented example and a cross-reference, and checked that the
  reverse rename recovered the original source. In Lark the failing
  stack connected a wrapper to its caller's handler. The editor
  extended a bare re-raise to preserve that control exception.

The [additional checks](../evaluation/reports/ocelot_behaviour_20261228/general-storage-controls.json)
included all four initial proposals and seven further cases. On the ten
replayed proposals the parents passed 6/22, published changes 20/22
and proposals 22/22. One difference concerned a false old value during
an update. The other concerned a stale documentation reference.
Among the other three probes on the withheld Pyparsing change, the
parent passed none and the reference passed two. There is no
candidate score for a refusal. We designed these checks after opening
the cases. Passing them cannot establish that other callers, invalid
inputs or new projects are covered.

The [collection trial](ocelot-collection-repair.md) limits how many
tasks one project can contribute to each size group.
