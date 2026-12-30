# Can the graph recognise a changed field in another position?

29 December 2026. Starting point `b30541b6`.

The [one-example study](ocelot-one-example.md) found only three
historical files where a second example finished the remaining
work. A class declaration, type annotation and call can contain
the same name in different positions. In Ozma `21b83239` changing
the declaration gave the graph no question about the annotation.

[Feedback-driven synthesis](https://www.microsoft.com/en-us/research/publication/feedback-driven-semi-supervised-synthesis-of-program-transformations/)
uses positive and negative judgements about other inputs alongside
demonstrated transformations. A [2026 study of transformation rules](https://arxiv.org/abs/2609.03592)
reports different results for applicability and correctness. Here a
candidate is useful only if the reviewer can recognise it, the graph
can learn from the answer and the new relation works elsewhere.

## Plan

```mermaid
flowchart LR
  A[Compare the two records] --> B[Isolate one replaced field]
  B --> C[Find the same field in a different position]
  C --> D[Ask about one occurrence]
  D --> E[Learn from the answer]
  E --> F[Replay every example]
  F --> G[Check the other positions]
```

* Reuse the graph's comparison of common beginnings and ends. A
  unique field replaced by a fresh field of the same kind can also
  appear in a different record. If the existing questions cannot
  help, ask whether the same replacement applies. No patch on the
  strength of this match. Keep the other fields intact.
* Require an address, respect explicit scope and negative examples,
  and recheck the evidence before accepting a saved choice. Check
  records outside coding, a restart, repeated fields, lookalikes,
  opposite answers and an independent behavioural example. An
  exact token match alone cannot establish symbol identity.
* Repeat the [same experiment](ocelot-one-example.md#repeat) and
  isolate what changed. Count extra questions on controls as a cost.
  Keep the first results even if the new behaviour is too broad.
* After development, freeze the graph and a separate historical
  selection procedure. Compare against `b30541b6` with the same one
  example and at most one answer. Freeze both sets of questions
  before the teacher consults the reference. Report overlaps and
  refusals. Exclude both instructed sites from credit.

## Development result

The [initial prompts](../evaluation/reports/ocelot_native_20261229/local-first.json)
at `3159a728` made six extra offers on the historical files. Two
were accepted, three turned down and one left unanswered.
[Accepting those two](../evaluation/reports/ocelot_native_20261229/local-answers.json)
resolved 17 more occurrences of the Ozma type and two method calls
in Ozagia `07833689`. One of those calls was outside the estimated
coverage. It used the original offset. At `c7174a99` the question
lists both offsets, and the graph bounds the answer by that list.

A separate counterexample showed a local parameter being renamed
because it had the same spelling as an outside class. A caller using
a keyword argument could break. The compiler reports local symbols
in named Python functions and classes. The reader now exposes
those sets. The graph checks for loss or capture of an occupied
value in an equal-width replacement. Names compare as sets across
restarts. An intermediate version using their JSON order rejected
37 valid answers after restart.

The [replay](../evaluation/reports/ocelot_native_20261229/local-guarded.json)
at `533fbce6` finished five files out of 103 with work left after
review. It got 45 of 237 remaining lines right. It made no wrong
changes and asked seven questions on the 75 controls. Repeating
both demonstrated lines literally got 12 right and 15 wrong, with
four extra changes on controls. Three constructed swaps renamed
locally bound helpers and now get no offer. That reduced additional
correct sites from 312 of 335 to 306 of 338. The constructed tasks
do not require that those new helpers exist.

The same [test](../tests/test_code_practice_migrated.py) exercises
the generated Python with a keyword call and checks that a different
function binding the intended new name gets no edit after reload.
This is a conservative local check. It does not follow imports or
resolve attributes and it cannot see inside opaque arguments.
Anonymous expressions are [checked separately](#a-name-bound-inside-an-expression).
Decorators, private names and nested classes need care. There is no
symbol table check for the other languages. Inspect the sites and
use `--target-site` to narrow a question.

## A name bound inside an expression

A rename can turn a call to a global constructor into a call to
an argument of the same name. Teach `Brush` to `Pen` by changing a
class declaration and confirming two references. On `15575c5e`
the resulting lesson incorrectly changed the second line here.

```python
draw = (lambda Pen:
    Brush())
```

The Python reader reports which parameter and iteration names
overlap each observed range. It reads parameter defaults and the
first iterable in the surrounding scope, following the
[expression rules](https://docs.python.org/3/reference/expressions.html#displays-for-lists-sets-and-dictionaries)
and [assignment expression rules](https://peps.python.org/pep-0572/#scope-of-the-target).
Where [the symbol table](https://docs.python.org/3.14/library/symtable.html#symtable.Symbol.is_comp_iter)
identifies an inlined iteration variable, the reader keeps it off
the enclosing function's list of locals. Older compilers may still
supply a wider set.

At `f08a8357` the graph checks whether a proposed change adds
or removes uses of a name bound in a narrower region. Such names
can rule out a change. They cannot provide an input to a larger
edit. The graph checks questions, partial edits and explicitly
addressed sites too. For example, the first call below is protected.
A question about the other two can still lead to two edits.

```python
items = (lambda Pen: Brush(c)), (lambda other: Brush(y)), Brush(x)
```

For an edit inside a syntax unit, the reader now also gives
[the field boundaries](../domains/code_practice.py) of these
expressions. The graph at `27f2f504` checks bindings that overlap
the matched fields. If it has no positions for a name, the wider
check still applies. This matters when a function contains two
independent expressions.

```python
def render():
    result = Brush(c)
    later = tuple(Pen for Pen in values)
```

The second line can be edited. The comprehension on the third line
binds `Pen` only within that expression. This distinction also restored
the [SDK loop preview](ocelot-integration-review.md#five-supervised-changes)
after a separate comprehension using `h` had blocked it.

At `655b8a25` the graph uses both the lesson's and the current
file's [Python identifier spellings](https://docs.python.org/3/reference/lexical_analysis.html#identifiers).
For example, a proposal to use `𝑃en` conflicts with a parameter
named `Pen`. Where it is safe to suggest the change, the preview
preserves the spelling in the example.

The [38 checks](../tests/test_practice_bindings_migrated.py) include
an executable example, a restart, UTF-8 addresses, different
scopes on the same line, a binding in a nested lambda, and a
record with no programming language. Reading an entire expression
at once can still combine several scopes and cause a refusal. Equal
occurrence counts do not establish that a name still means the
same thing. Use the smallest appropriate unit and run the code’s
tests after inspection.

## Separate historical comparison

Freeze `b30541b6` and `533fbce6` for the one-example task before
looking at the results. The previous filter already covered the
first-parent history of each project. Use non-merge commits reachable
through other parents of the same tips. There are 1,917 across the
five projects before exclusions. Exclude the eight matching revision
IDs already referenced by either line of work. Use the existing
line filter including adjacent edits, in the same order, with one
eligible path per commit and 1 to 64 replacements. Exclude exact
repeats of the parent file, target file or first edit in the 185
historical development cases or earlier in this selection. Record
repeated paths without using path names as a filter.

Use a fresh agent each time. Keep the questions and digests for
both versions before grading. Allow at most one choice per file.
Count a withheld change as no credit. Report separate controls and
the edits left after review. Compare with literal repetition both
before and after the same review. This tests replay on other
revisions of familiar projects. Related histories can share code
even where the exact file and demonstration are different.

### Result

We froze the [roster](../evaluation/reports/ocelot_native_20261229/branch-history.json)
and [earlier](../evaluation/reports/ocelot_native_20261229/branch-before.json)
and [later](../evaluation/reports/ocelot_native_20261229/branch-after.json)
questions at `b9ad5d14`. Of 85 files, 18 had a path already seen
during development or earlier in selection. All 85 could be parsed.
The 21 multi-edit files were from Ozma (12), Ozagia (8) and OzmaOS
(1). Four SDK files were controls. No Studio file qualified.

| Version | Questions on 21 files | Confirmed / kept | Additional changes | Questions on 64 controls |
| --- | ---: | ---: | ---: | ---: |
| [Earlier](../evaluation/reports/ocelot_native_20261229/branch-before-grade.json) | 2 | 2 / 0 | 0 of 27 | 2 |
| [Later](../evaluation/reports/ocelot_native_20261229/branch-after-grade.json) | 4 | 3 / 1 | 0 of 26 | 6 |

Both versions reproduced their approved sites and left all other
lines alone. Both used the teacher's choice to finish two files with
nothing left to predict. Neither made progress on the remaining 19.
Unconditional repetition got no credit either. It edited one control
in error. Taking account of the reviewer eliminated that error.

**No improvement in independent work here.** Asking four more
questions on the controls cost attention. In 17 of the 21 files
the demonstration left a single edit. The second change often
played a different role. For example several Ozma changes added
an option in one place and forwarded it in another. A relationship
between those two changes is a different lesson from repeating
the first one.

### Reproduce

Run the [one-example preparation](ocelot-one-example.md#repeat)
through `prepare`. Use directories with the five pinned siblings,
the existing native engine and the [study environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Run the selection at `62cb24aa` or a later revision with the same
selection code.

```bash
python -m evaluation.repository_coding.branch_history "$study/one" "$study/later"
cp -r "$study/later" "$study/earlier"
```

Run `python -m evaluation.repository_coding.second_example ask "$study/earlier"`
at `b30541b6` and the equivalent command for `"$study/later"`
at `533fbce6`. Compare the two question digests to the reports above
before repeating with `answer` and then `grade` in the respective checkouts.

## Can the question use a whole group?

30 December 2026. Start at `32e27a64`. A line changes one number
in a mapping. Another line has the same key beside the same old
value but also contains that number elsewhere. The field alone
gives no way to decide which occurrence to ask about.

An inspection of both history sets found 19 development files and
three other files with at least one named subtree disappearing
and another appearing on both the first change and a later line.
That count used the answers. It motivates a **development replay**.
Neither set can now support a new independent claim.

```mermaid
flowchart LR
 A[Observe a change and the named parts on either side] --> B[Align groups around the change]
 B --> C[Find a whole matching group in another record]
 C --> D[Ask about one example and list its scope]
 D --> E[Replay the answer with the original]
 E --> F[Require the same boundary on later uses]
 F --> G[Check retained lines and wrong proposals]
```

* Use the existing grammar and graph. The reader supplies the spans
  on every line. No new CLI options. Start with non-code records.
  An answer must still depend on the live example after a restart.
  Check repeated keys, repeated values, overwritten names, a change
  of group type, a different group at a new offset and declining.
* Use the same [one-example protocol](ocelot-one-example.md#repeat)
  and the same [other files](#separate-historical-comparison).
  Keep at most one response from a simulated reviewer. Exclude the
  accepted edit itself from credit. Include declines, unanswered
  questions, wrong patches and questions on unchanged controls.
  Compare the earlier choices with any new ones. Keep the constructed
  call tasks separate.

### What changed after the first trial

At `3633414d` the question preferred the longest matching
group. The [first replay](../evaluation/reports/ocelot_native_20261229/parts-first.json)
added one correct line to finish a Studio file (`4119e4bd`).
The [other branches](../evaluation/reports/ocelot_native_20261229/parts-branch-first.json)
still got no additional lines. For example in Ozagia `1b9a7856`
two lines used an attribute inside a call and a third used the
same attribute in a loop. Asking about the second call left the
smaller pattern undiscovered.

At `cc302900` the graph looks for the widest group common to the
matching records and asks about one with fewer possible explanations.
Here it picked the attribute and asked about the loop. An affirmative
answer supported the other call. In OzmaOS `31ed1ec7` it identified
a key/value pair among multiple appearances of the old number.
It previously asked about the wrong key at the same offset.

Every trial still requires a response. A confirmed change has
to explain both examples and stay inside the named group during
recall. The graph also checks that the example being answered
is still live. The reader [checks the changed syntax](../domains/code_practice.py)
before showing the question and after rendering an edit. In a
[precedence check](../tests/test_code_practice_migrated.py),
changing `a * b` to `a + b` works in `5 - (a * b)`. In
`5 - a * b` the new expression would parse as `(5 - a) + b`.
That proposal was possible during development and is now refused
even with two agreeing lessons.

### Group result

The last two rows use [the history replay](../evaluation/reports/ocelot_native_20261229/parts-history.json)
and [the side-branch replay](../evaluation/reports/ocelot_native_20261229/parts-branch.json).
Each starts with one demonstrated line. The simulated reviewer
chooses `use`, `keep` or neither by comparing the question with the
recorded change. A confirmed line is never counted as a prediction.

| Agent and sample | Questions | Use / keep / neither | Extra lines correct | Files finished with work left | Control questions |
| --- | ---: | ---: | ---: | ---: | ---: |
| Earlier, first parents | 34 | 18 / 14 / 2 | 45 of 237 | 5 of 103 | 7 of 75 |
| Earlier, other branches | 4 | 3 / 1 / 0 | 0 of 26 | 0 of 19 | 6 of 64 |
| Shared group, first parents | 36 | 20 / 14 / 2 | 48 of 235 | 7 of 103 | 8 of 75 |
| Shared group, other branches | 4 | 3 / 1 / 0 | 1 of 26 | 1 of 19 | 7 of 64 |

The graph applied every accepted label. The four conditions made
no unwanted edits. Seven of the 110 first-parent files and two
of the 21 other files needed no further work after the answer.
The 120 constructed tasks still had 306 correct sites out of 338
remaining. The two extra control questions both concerned whether
to transfer a visibility change. A question can still demand
review when the right action is to leave everything else alone.

The [same commands](#reproduce) at `cc302900` use one set of files
per selection and no custom unit for the history tasks. Use
`32e27a64` to repeat the earlier results. The new measurements
include no credit for the earlier manual examples and carry
no lessons from one file to the next.

## Separate test on isolated replacements in larger edits

Freeze the learner at `cc302900` and the earlier graph at
`32e27a64`. The previous comparisons used commits with the same
number of added and deleted lines in the chosen file. Could a
developer use the graph for **just the isolated replacements**
while doing the other work separately?

1. Walk the first parents of the five [pinned tips](../evaluation/repository_coding/mixed_history.py).
   Drop roots, merges, excluded topics, commits referenced at
   `c23e6973` and the [other exposures](../evaluation/reports/ocelot_native_20261229/mixed-excluded.json)
   from earlier experiments. Consider differing additions and
   deletions, both 1–256 in the chosen file. Preliminary counts
   put an upper bound of 102 files with several replacements before
   filtering individual examples and duplicates.
2. Use a zero-context Git diff with Myers and no indent heuristic.
   Allow only pure insertions, pure deletions and one-for-one
   replacement hunks. Require 1–64 such replacements and the same
   size, mode, line and path filters as [the earlier study](../evaluation/repository_coding/transfer/worked_inputs.py).
   Exclude files with an excluded topic in the patch. Include the
   first eligible path per revision in the previous digest order.
   Reject repeated file contents and first demonstration pairs
   within the sample or from the two earlier line studies.
3. Give a fresh agent the parent file with only the first isolated
   replacement demonstrated. Keep insertions and deletions out of
   both the prompt and the expected result. Classify files with
   just one isolated replacement as controls for this task. This
   is a partial-file exercise. Some projections may not make sense
   without the rest of the actual change. Count input refusals.
4. Save the first responses for **both** versions before consulting
   the answers. Use the previous one-answer protocol including a
   restart. Compare extra correct lines, incorrect changes,
   completions of the isolated replacements, controls and literal
   repetition. Report any overlapping paths. Keep this comparison
   fixed even if the result suggests another change.

### First comparison on larger edits

The [roster](../evaluation/reports/ocelot_native_20261229/mixed-history.json)
and the [earlier](../evaluation/reports/ocelot_native_20261229/mixed-before.json)
and [later](../evaluation/reports/ocelot_native_20261229/mixed-after.json)
questions were recorded at `129b1c91`. Of the 206 files, 53 repeated a
path. One of the 144 controls was refused by both versions. All 62
multi-edit files could be read. They came from Ozagia (16), Ozma (25),
the SDK (8), OzmaOS (12) and Studio (1). Fifty had a single remaining
replacement after the first example. The 62 files left 83 lines to
supply by answer or prediction.

| Version | Questions | Use / keep / neither | Finished by teaching alone | Extra correct | Unwanted | Control questions |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Earlier](../evaluation/reports/ocelot_native_20261229/mixed-before-grade.json) | 13 | 7 / 5 / 1 | 4 | 0 of 76 | 2 | 10 |
| [Shared group](../evaluation/reports/ocelot_native_20261229/mixed-after-grade.json) | 14 | 8 / 5 / 1 | 5 | 0 of 75 | 2 | 14 |

**Neither version predicted an additional correct line.** The
extra accepted question concerned an awaited expression. In both
runs the only two unrequested changes occurred together in OzmaOS
`0c5d30e7`. Repeating the first example literally made those same
mistakes. On controls the graph made no changes. Repetition made 22
in five files or 18 in four with the same reviewer's answers.

To repeat, start with the [previous inputs](#reproduce). Run this
selection at `365b5b61` or later.

```bash
python -m evaluation.repository_coding.mixed_history "$study/one" "$study/later" "$study/mixed"
cp -r "$study/mixed" "$study/mixed-earlier"
```

Run `python -m evaluation.repository_coding.second_example ask "$study/mixed-earlier"`
at `32e27a64` and the same command for `"$study/mixed"` at
`cc302900`. Check the question digests, then repeat with `answer` and
`grade` in order at each revision.

### Keep context across an exact repetition

All four occurrences of the first change in OzmaOS `0c5d30e7`
had the same text, adjacent lines and kinds of ancestors. The two
intended sites belonged to one function. The other two belonged to
different functions. In the first replay the source reader exposed
every name as a separate text observation. That stopped the two
wrong edits. It also lost four right ones on the earlier line tasks
and six when reusing a lesson in other files. There the demonstrations
shared a method name across classes.

At `7bc79137` the [reader](../domains/code_practice.py) supplies
ordered pairs of kind and name. The [graph](../scripts/gen_binding_transfer_seed.py)
retains shared names. A named part observed under more than one name
for an outer container can be recognised under another of that kind.
For example the same method seen in two classes can carry across to
a third. A pair of calls in one class still needs more evidence to
cross that boundary. The [test outside code](../tests/test_binding_transfer_migrated.py)
moves the same tool between trays, tries a different kind of container
and withdraws the evidence for varying the tray.

On the [mixed replay](../evaluation/reports/ocelot_native_20261229/owners-mixed.json)
the graph asked before crossing into another function. It made no
wrong changes and still predicted **zero of the 75** remaining lines.
The [first-parent replay](../evaluation/reports/ocelot_native_20261229/owners-history.json)
recovered all four lost method signatures. The other-branch report
was identical to the [previous one](../evaluation/reports/ocelot_native_20261229/parts-branch.json).
All three first-question digests stayed the same. The two-example
study kept the same grades on 110 teaching files and 783 other files.
In the [one-answer experiment](ocelot-context-answers.md) four
answers again recovered 17 of 195 lines on the 27 other changed files.

This affects exact repetition. A name is evidence about context.
It cannot identify a symbol uniquely. The [two layouts](../tests/test_code_practice_migrated.py)
of a method declaration also show why the same method immediately
below a new class header can cost an extra question. The adjacent
line varies independently.

## Can a replacement keep its role while its shape changes?

30 December 2026. Start at `7bc79137`. In one mixed file the same
qualified name became a single identifier in three calls. The earlier
graph asked about the second and missed the third. Varying the
arguments and the surrounding lines should be possible if the call
receives the same function in each example.

[Refazer](https://arxiv.org/abs/1608.09000) studies which parts of
an edit can vary across syntax trees. [Prefactory](https://arxiv.org/abs/2607.17211)
separates looking for possible library substitutions from making a
change. Here the supplier of evidence is still a developer. The
graph has to identify the role and check every candidate after use.

```mermaid
flowchart LR
 A[Observe named fields in the parse tree] --> B[Compare their roles before and after]
 B --> C[Ask about one occurrence]
 C --> D[Reload the choice and replay both examples]
 D --> E[Apply the relation at the same role]
 E --> F[Reparse and check the role]
 F --> G[Check behaviour and count errors on all three samples]
```

* Reject ambiguous matches. Check the same text outside a call,
  a conflicting binding, a repeated occurrence, the inverse edit,
  changed grouping after parsing, an invalidated lesson and a task
  outside programming.
* Test whether showing a group instead of a whole line helps when
  the whole line covers fewer possible occurrences. Preserve an
  exact match and require a teacher's choice. Measure the extra
  prompts and any loss of precision on the same three samples.
  These are development data now.

### Result for a change of shape

The [initial mixed replay](../evaluation/reports/ocelot_native_20261229/fields-first-mixed.json)
at `0901f97a` got the third change right. The second was still an
approved question. The [initial history replay](../evaluation/reports/ocelot_native_20261229/fields-first-history.json)
lost the two correct predictions in OzmaOS `31ed1ec7`. A positional
question covering five lines had displaced a question about a key
in three records. The larger number of positions alone was poor
evidence of relevance.

At `bf34d495` an exact match still has priority. Otherwise a shared
group across multiple sites can take precedence over a positional
question. Whole fields can now change shape. Given a qualified name
and a simple name used as the function in a call, the graph can
retain that role across different arguments. The [reader](../domains/code_practice.py)
reports all the named grammar fields that fit on the line. The
[graph](../scripts/gen_binding_transfer_seed.py) also checks the role
when the developer supplies both examples directly. Previously a
longer name ending in the same two components could be changed. If
the same spelling change occupies different roles, `need_common_role`
asks the developer to separate the examples.

| Development replay | Use / keep / neither | Extra correct | Files finished with work left | Questions on controls |
| --- | ---: | ---: | ---: | ---: |
| [First parents](../evaluation/reports/ocelot_native_20261229/fields-history.json) | 20 / 12 / 2 | 48 of 235 | 7 of 103 | 8 of 75 |
| [Other branches](../evaluation/reports/ocelot_native_20261229/parts-branch.json) | 3 / 1 / 0 | 1 of 26 | 1 of 19 | 7 of 64 |
| [Larger edits](../evaluation/reports/ocelot_native_20261229/fields-first-mixed.json) | 11 / 5 / 1 | 1 of 72 | 1 of 54 | 13 of 144 |

There were no wrong edits in these replays. Eight of the 62 larger
edits had nothing left to predict after the answer. The only new
prediction was the motivating example. The mixed and other-branch
reports at `bf34d495` were identical to those linked above. On the
constructed calls 306 of 338 additional sites were still correct.
There was no change in grades on the two-example file comparisons.

The [behaviour test](../tests/test_code_practice_migrated.py) checks
both directions after reload and executes only a controlled fixture.
A reference to the function left in a variable must keep its old
behaviour. Changing an operand also has to preserve the role of the
whole result. A multiplication that would be split by Python's
precedence rules is refused before the choice or patch is displayed.
The [separate records](../tests/test_binding_transfer_migrated.py)
exercise the same graph by replacing two fields of a route with one
and testing a different use of the same pair.
