# Can two short demonstrations teach a change across a long function?

31 December 2026. The [call experiment](ocelot-rejected-keyword.md)
found an option that was missing from the target. Its first
demonstrations also fixed the shape of the intervening body.
A six-line function and a 52-line function can need the same edit.

## What prompted this exercise

We inspected 2,912 Python file pairs under the [earlier sampling
limits](ocelot-field-history.md#plan-before-selecting-examples).
For ordinary, undecorated module functions with matching names,
we found 52 changes that added one optional parameter without
reordering old ones and read it in the new body. Reject positional-only
and variadic signatures. Count each function, including copies across
projects. The largest possible history here is 2,000 first-parent
commits per repository.

| Project | File pairs | Functions | Body changed only by forwarding |
| --- | ---: | ---: | ---: |
| Ozagia | 1,687 | 22 | 5 |
| Ozma | 512 | 8 | 1 |
| Ozma SDK | 437 | 22 | 2 |
| OzmaOS | 263 | 0 | 0 |
| Ozma Studio | 13 | 0 | 0 |

For eight functions, removing direct argument uses of the new
parameter restored the old body syntax. In Ozagia `c9107397`
two such changes comprise the entire commit. This is an inspected,
deliberately selected example. Other relevant changes include
`f69c6db6` in Ozagia and `02be9ca1` in the SDK.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
learns tree transformations from demonstrations.
[Getafix](https://arxiv.org/abs/1902.06111) uses the unchanged context
of edits to distinguish applications of learned fixes. Test an idea
suggested by both. Preserve the relation between two syntax groups
while allowing unrelated statements between them. Ocelot already
[replays two connected changes](../scripts/practice_two_changes.py)
and can verify the resulting groups after rendering.

## Plan before implementing transfer

```mermaid
flowchart TD
 A[Freeze exposed cases and examples] --> B[Measure the current lesson]
 B --> C[Find two connected additions in the demonstrations]
 C --> D[Replay every example including its syntax groups]
 D --> E[Locate one matching pair in a new declaration]
 E --> F[Insert both copies with the new name]
 F --> G[Reparse and check both the old and new calls]
 G --> H[Measure opportunity on all 52 changes]
 G --> I[Exercise a real dispatch and its caller]
 I --> J[Compare the entire file and run independent project tests]
```

* Teach one pair of examples with a string option defaulting to
  `None` and another pair with a plain default of `None`. Vary
  the function, receiver, old option and new option names. Use
  short unrelated functions. Include both a parameter and a
  keyword use. Withhold each new target's file location and name
  of the old parameter.
* Require evidence for the connection. An existing option at the end
  of the declaration is already forwarded to a call under the same
  name. The new option follows it in both places. Refuse a missing
  or ambiguous use, a name collision or a demonstration that would
  change other material. Check existing indentation, annotations,
  defaults and a following keyword. Keep the original exact lesson
  available for unchanged contexts.
* Compare the frozen and expanded rules on the same 52 subjects.
  Use the known new name in a simulated failed call. Log the
  candidate bytes requested by the graph, always return failure
  and require no patch to be released. Score opportunities at the
  function and file level. Inspect differences including types.
  No project tests or correct answer are supplied in that probe.
* Separately use a real trusted caller. Target dispatch first and
  its caller second on the resulting copy. Measure how many examples,
  hints and test runs this requires. Examine each step as well as
  the combined change. Preserve the distinction between accepting
  an argument and passing its value on. A structural match cannot
  substitute for an exercise of the actual worker.

## Baseline at `6f9efab2`

The [selection](../evaluation/reports/ocelot_native_20261229/keyword-history/forward.json)
retains both sides of each revision and the 52 function names.
The [baseline](../evaluation/reports/ocelot_native_20261229/keyword-history/base-grade.json)
tried no changes. Only the unannotated lesson qualified. Both lessons
were learned as exact instructions. On the [worker](../evaluation/reports/ocelot_native_20261229/keyword-history/worker-base.json)
the first request identified `dispatch_once` on line 17 without a
candidate. The second saw two different failures, so the graph
could not supply a unique declaration. Three of the four checks
failed on the parent and all four passed on the upstream change.

Use the [same collector and examples](../evaluation/repository_coding/transfer/keyword_history.py)
and [the same trusted checks](../evaluation/repository_coding/transfer/keyword_worker.py)
for both measurements.

## Separate the effect of reading a type

Admitting a `typed_default_parameter` lets the two demonstrations
compete when we ask for the same operation on a new two-line
function. This alone makes no change to either measurement. Both
lessons qualify for all 52 requests, with [no proposals](../evaluation/reports/ocelot_native_20261229/keyword-history/typed-grade.json).
The two worker steps give byte-identical reports to the baseline.
