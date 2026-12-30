# Can Ocelot learn a change inside its own graph?

29 December 2026. Start at `a58ee2b8`. Keep the engine, the existing
repository editor and the agent's initial vocabulary fixed. The previous
working-file study found [one complete file among 28](ocelot-working-check.md#first-results)
from a single edit. Here we supply more than one example. Report the
cost and measure only the remaining work.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
shows why related edits with different expressions are useful evidence.
[Feedback-driven synthesis](https://www.microsoft.com/en-us/research/publication/feedback-driven-semi-supervised-synthesis-of-program-transformations/)
suggests testing what happens after an example contradicts a generalisation.
For Ocelot the question is whether existing operations for learning shapes
and comparing structures can do this work in the ordinary agent.

## Plan

```mermaid
flowchart LR
 A[Supply paired observations] --> B[Infer constants and shared roles in the graph]
 B --> C[Try a new observation]
 C --> D[Show where competing answers disagree]
 D --> E[Supply a distinguishing example]
 E --> F[Save and restore the agent]
 F --> G[Predict a different change]
 F --> H[Remove evidence or contradict it]
 G --> I[Check source and behaviour independently]
 H --> I
```

* Load the same seed in a small world and in Ocelot's coding profile.
  Use the existing runtime unchanged. Keep decisions in graph rules and
  the grammar. A world adapter can translate syntax and return previews.
  No search in a second editor, model call or code execution by the learner.
* Learn a relation from distinct observations. Cover moved and repeated
  values, constants and an output with no support. Given `f(x, x) → g(x)`
  and `f(y, y) → g(y)`, let the agent surface the uncertainty on
  `f(a, b)`. Try both possible disambiguating examples in separate copies
  of the same world. Keep earlier predictions auditable.
* Verify that answers depend on live evidence owned by the right agent.
  Check restart, removal of evidence, a contrary example, unrelated inputs
  and a body outside programming. Record what the agent still cannot do.
* Test useful coding behaviour on unseen inputs. For sibling changes
  separate the demonstrations from the remaining edits. Compare with
  literal repetition on exactly the same inputs. Keep replays of previously
  inspected files separate from first attempts.

## Environment for the history exercises

The [interactive examples](ocelot-coding-ability.md#learn-from-a-working-edit)
need only a temporary repository. To repeat the private history
experiments, run from an Ocelot checkout with the pinned Git objects
in the five sibling repositories. The published selection retains
the original labels for prior exposure, so repeating it does not
require the experimental branch.

The runs used the checkout's existing native module and Tree-sitter
0.26.1 with Python and JavaScript at 0.25.0, Bash at 0.25.1 and Rust
at 0.24.2. The development requirements include these parsers.
Use this checkout's module path in each shell that runs evaluation
modules. The interactive CLI sets its own path.

```bash
export PYTHONPATH="$PWD:$PWD/runners/dsl/python:$PWD/../ozagia/src"
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1 OCELOT_TEST_LIVE_STATE=0 OZAGIA_EVAL_LIVE=0
export RAYON_NUM_THREADS=2 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
bash evaluation/repository_coding/check.sh --practice
```

Use private temporary directories for inputs, sessions and detailed
submissions. Use new output names for each run. Only the independent
grader reads held replacements and applies patches in temporary
directories. Where an answer is part of the experiment, the teacher
also sees the expected result. Keep those labels separate from
the predictions. Do not run the historical projects.

## Sibling comparison before viewing the edits

Use the same [Git inventory and line filters](../evaluation/repository_coding/transfer/worked_inputs.py)
as the worked examples, permitting adjacent rows. Take the last 2,000
first-parent commits per project, two to 64 replaced lines. Keep one
eligible path per commit in the existing digest order. Deduplicate
identical before and after files as pairs. Mark as previously referenced
any commit in the published studies at `a58ee2b8` or the separate editor
experiments at `a6fbc0a0`. Record any overlap in the first two examples
between files. Earlier unpublished local inspection is possible.
This measures historical repetition within projects.

| Repository | Starting commit |
| --- | --- |
| ozagia | `1b954697` |
| ozma-sdk | `f2a1d561` |
| ozma | `25d5a2a2` |
| ozmaos | `79a23f6c` |
| ozmastudio | `ad76155c` |

1. Use the parent file with the first two replacements made in line
   order. Record their cost. The agent sees those observations and the
   rest of that file. Give no target count, later edits, policy or tests.
2. For comparison, apply a demonstrated replacement literally everywhere
   the old line matches, ignoring indentation. Withhold conflicting literal
   replacements. One pass from the same working file for each method.
3. Freeze the first pass for every file before reviewing discrepancies.
   Count complete files, correct but incomplete work, wrong changes and
   no changes. Report extra suggestions on two-line cases separately.
   A parser refusal, timeout or unsupported pattern earns no credit.
   Count every eligible file even if the examples are duplicates.
4. Keep code and diffs out of the public report. Verify reconstructability
   from pinned histories, repeat after restart and test changes in a
   separate small program. Matching a recorded file says nothing about
   the time saved or general ticket solving.

## First result

The editor at `51b70339` made four proposals. Its
[first responses](../evaluation/reports/ocelot_native_20261229/first.json)
were frozen at `b74bed02`. An independent
[comparison](../evaluation/reports/ocelot_native_20261229/grade.json)
applied each patch with Git and compared exact bytes.

| History | Files | Agent complete / partial / wrong | Literal complete / partial / wrong | Correct remaining lines, agent / literal |
| --- | ---: | ---: | ---: | ---: |
| No earlier reference | 12 | 0 / 0 / 0 | 0 / 1 / 0 | 0 / 1 of 51 |
| Previously referenced | 36 | 2 / 0 / 0 | 4 / 2 / 3 | 22 / 13 of 94 |

The two completed files were successive module renames on the **same**
Ozma test file (`d939c615` and `1cf45504`). The agent inferred which
imported name to retain. No literal line repetition would do that.
On the first 14 controls, the agent added four unwanted lines to one
file. Literal repetition added one line in one file. On the 48 prior
controls the agent added **26 unwanted lines in one file**. Literal
repetition added 17 across four files. No pair of demonstrations
appeared twice across the 110 files.

Of the 110 inputs, 82 had inconsistent field layouts, 14 lacked distinct
examples and five had outputs the agent could not bind. Four patterns
had no further matches. One working file could not be parsed. The other
109 requests returned the same answers and reused their one learned
pattern after save and restore. The median saved world among those 109
was 150,028 bytes. It retained the input rows, including source text.

## Plan after inspecting the misses

The two scope mistakes involve constants and comparisons. In both cases
the changed identifiers or keys retained some internal structure. The
graph represented these as unconstrained slots. In other files even the
right operation could not carry between rows with different surroundings.

* Compare the common structure of each varying field with the candidate.
  Surface uncertainty when a relationship held by every example breaks.
  Check whether one distinguishing demonstration changes that result.
* Look for the same smaller edit inside different contexts. Derive the
  span and which side conditions it needs from the observations. Insist on
  replay of all examples and preserve the original locations.
* Measure effect, ambiguity, retention and effort separately. Repeat all
  110 inputs without changing the original result. Any improvement there
  is development evidence.

## A separate file after a restart

This comparison starts with the same 110 teaching files. Their outcomes
are known. Commit metadata shows many changes to other paths, particularly
in Ozagia. This is a test of transfer within a change. It cannot establish
generalisation to a new task. Count both files and teaching commits so
a large change cannot pass for many independently learned skills.

* Use each other regular source file of the same suffix in the same
  commit with one to 64 additions and equally many deletions in Git's
  diff against the parent. Keep the path and topic filters above, plain
  UTF-8 and a 192 KiB limit on the parent. Include changes that turn out
  to rearrange lines. Record exclusions.
* Add one unchanged file per teaching commit where available. Prefer
  the longest shared directory prefix, then order by the original
  digest. Do this even if the commit has no eligible second change.
* Teach once from the same two edits. Restart from that checkpoint for
  **each** other path. Supply only its original source. Include refusals
  in the totals. Record if the learned pattern was reused. Compare with
  repeating either demonstrated line literally on the new file.
* Pin a digest of the roster and the first answers before reading
  the target versions for grading. Apply patches with Git. Count exact
  matches, partial matches, wrong edits, withheld edits and unwanted
  changes on controls as above. Treat a parser rejection as a refusal.
  Keep inputs, proposals and full paths out of the public summary.

### Results on 29 December

With the new scope and span rules at `01a89d08` the
[same-file replay](../evaluation/reports/ocelot_native_20261229/replay.json)
completed six files after inspection and partially edited one. That is
45 of 145 remaining lines, with no wrong changes. Two of the completions
came from the 12 files without earlier references. All 62 controls
remained untouched. A first attempt to learn insertions produced an
invalid proposal that the parser blocked. The graph now asks for both
neighbours of an insertion in differing contexts. One input could
not be parsed. The other 109 checkpoints reproduced their responses,
with a median size of 184,650 bytes. The two teaching edits per file
totalled 24,501 bytes of old and new text.

Common structure learned within fields left four of the original
30 unwanted changes. Checking structure shared across the varying fields
removed those four. Six questions cover all 30 lines. Their scopes
overlap. This does not measure how people would answer.

**Transfer to other paths failed.** After the
[first responses](../evaluation/reports/ocelot_native_20261229/other-first.json)
were frozen at `6487ebdb`, [independent application and grading](../evaluation/reports/ocelot_native_20261229/other-grade.json)
found zero changes on **673** other files across 49 commits. Ocelot
reused the graph node on all 673. Reusing a node says little about
its utility. On 110 controls there were two questions and one refusal,
with zero changed files.

Literal repetition completed 17 files from three commits, partially
matched five, and made mistakes in three. It proposed two unwanted
changes on controls. The 673 include 572 Ozagia files, many generated
copies where the change updates a comment. Editing a generated copy
is a poor substitute for changing its source.

### What to learn next

Repeated observations and the same observation imported twice are
different. Two identical edits at separate sites can support recall at
a third comparable site. They alone cannot explain how to vary the
arguments. Expose the syntax enclosing the source as typed observations
and the occurrence as a separate address. Check whether an example
in a new context removes an accidental restriction. Measure both what
it unlocks and what it wrongly changes. Keep these replays separate
from first results.

## Recall, context and one answer

The graph now distinguishes repeated edits at different locations
from importing one edit twice. It records the enclosing syntax and the
two adjacent lines. If a later occurrence lacks a shared condition,
it can ask for an example in that context. A protected line supplies
negative evidence. When only some reasons for protection match, the
graph asks which cases the instructor intended. These operations use
the same typed observations as the non-code tests.

[Teaching file replay](../evaluation/reports/ocelot_native_20261229/recall.json)
at `e9595334`. Ocelot finished eight of 48 files and partly matched
one. One further file contained both a correct and a wrong change.
Across 145 remaining lines, 52 edits matched and one did not. All
62 controls remained untouched. The mixed file, Ozma `97bb6f4d`,
had two identical assertions in different contexts. In a separate
guided replay protecting the first one yielded exactly the expected
file after reload. The first mistake counts.

The graph now archives the evidence, sparse replies and document
fingerprint, omitting the bulk input rows from completed requests.
109 checkpoints reproduced their replies, one input failed to parse.
The median checkpoint decreased to 81,033 bytes. Checkpoints can
still contain private examples and surrounding source.

[Other file replay](../evaluation/reports/ocelot_native_20261229/other-replay.json).
Of 673 changed files Ocelot completed three, all from one commit,
and partly matched two, with no wrong edits. That covered seven of
1,099 changed lines. It edited no controls. Literal repetition still
completed 17 files and partly matched five at the cost of mistakes
in three changed files and two controls. Many teaching pairs show
two different operations. Joining them into a single pattern fails.

### Protocol for one additional answer

[One answer](../evaluation/repository_coding/one_answer.py) uses the
same inspected files. For each lesson take the first question in the
saved other-file responses in roster order. That order prioritises
changed files. Supply just that line from the recorded change, or mark
the original line to keep when unchanged. If the single-line example
cannot be parsed, retain the original responses. Save the world again.
Omit the entire shown path from both scores. Restore independently
for each remaining path. Record submissions before grading them,
counting both the cost of instruction and mistakes on controls. This
simulates a helpful reviewer with access to the actual outcome.

[One-answer results](../evaluation/reports/ocelot_native_20261229/one-answer.json)
at `50289d95`. Five lessons had questions. Three answers supplied
an edited line and two protected a line. One lesson had no remaining
path. On 27 remaining changed files, complete matches rose from three
to 14. Both conditions had two partial matches, no wrong changes and
no changes to the four remaining controls. Correct edits rose from
seven to 18 of 195 lines. Ten extra completions came from a single
Ozma commit and one came from Ozagia. This measures the value of
review in those cases. It does not justify extrapolating to other
commits or to all 673 files.

After generating the other-path submissions, reproduce the comparison
with fresh directories. `$inputs` holds the two demonstrations per
lesson, and `$other` holds the `other_paths` submissions.

```sh
python -m evaluation.repository_coding.one_answer "$inputs" "$other" --output "$answers"
python -m evaluation.repository_coding.one_answer "$inputs" "$other" --output "$answers" --grade
```

## Asking about identical text in a new context

What if the next occurrence has a different context from both
examples? At `e5174398` the graph asks a question when a single
location accounts for all the evidence that a surrounding role can
vary. Supplying an edit or protecting the line can settle it. A change
in a second source can disprove a condition repeated at independent
sites in the first. In an intermediate run without that distinction,
one answer finished only nine of the 27 other files.

* On the [110-file replay](../evaluation/reports/ocelot_native_20261229/context-lines.json)
  the new rule delayed a correct result in `a0d3d7be` and withheld
  the mixed result in `97bb6f4d`. The graph finished seven of 48
  files, partly matched one and made 49 correct edits out of 145.
  It made no wrong edit and left all 62 controls unchanged. Of the
  110 inputs, 109 reproduced after restart. One failed to parse.
* For each of the six files with questions, [one answer](../evaluation/reports/ocelot_native_20261229/context-same.json)
  supplied the first requested line from history, including four
  instructions to keep the original. After another restart, both
  Ozma files matched exactly. Each had one remaining change beyond
  the demonstration and answer. Three controls remained unchanged.
  The last question left three changes unresolved. The two answers
  are additional instruction and the two completions are guided.
* On [other files](../evaluation/reports/ocelot_native_20261229/context-other.json)
  the new rule cost one correct partial edit. Three complete files,
  one partial, six exact lines out of 1,099 and no wrong edit. In the
  [one-answer comparison](../evaluation/reports/ocelot_native_20261229/context-answer.json)
  Ocelot still finished 14 of 27 remaining files, with one partial
  and 17 of 195 lines correct. No controls changed. Questions can
  change which path is shown. The samples can differ even at the
  same count.

To repeat the same-file check, run `python -m evaluation.repository_coding.one_answer
DEMONSTRATIONS SUBMISSIONS --same-file --output NEW_DIR` against the
inputs and responses from `binding_transfer`. Confirm that the initial
questions match. Check that the protected and taught rows receive
no credit and that a fresh restore reuses the same pattern.

## Two further replays on the inspected files

The [first change](../evaluation/reports/ocelot_native_20261229/bracketed.json)
at `9083d928` used neighbouring fields to recover a shared piece of text
inside a name. This added one completed file from OzmaOS. The
[syntax comparison](ocelot-syntax-units.md) describes the related
case of moving whole expressions.

An [initial attempt](../evaluation/reports/ocelot_native_20261229/choice-first.json)
to handle alternatives let one observed value choose a different
output layout. This finished an Ozma assertion change. It also treated
two pairs of ordinary numbers as instructions. **25 wrong edits**
resulted across two files. At `7241407f` each alternative requires a
distinct field kind or repeated evidence across different inputs.
One other field must vary and survive the change. The agent can still
learn the wrong association if both conditions happen to hold.

The [corrected replay](../evaluation/reports/ocelot_native_20261229/choice-replay.json)
finished nine of 48 files and partially matched one. It made **51 of 145**
remaining edits, no wrong edits and no changes on 62 controls. Two
completions came from the 12 originally unreferenced files. The separate
783-file comparison and both syntax-unit comparisons were unchanged.
These are repeat measurements after examining the examples. The small
reports give the differences from `context-lines.json` and the digest
of the complete score.

### One fully guided SDK file

Without additional instruction Ocelot withheld the SDK change at
`333fa184`. After inspection I chose `comparison_operator/call/argument_list`
as the unit for the original two demonstrations. The graph inferred two
different edits, one for each comparison operator. Its preview matched
12 more comparisons on ten lines. Another edit was needed on one of
those lines and on another line.

I wrote four more demonstrations in two small files. They showed
two forms of an integer range check, each with two variable names.
The [CLI exercise](../evaluation/repository_coding/guided_sdk.py) uses
a fresh process for each instruction or recall. A [joint review](ocelot-combining-lessons.md)
can now apply both range lessons in one preview. The harness accepts
the previews with Git in a disposable directory. The [final bytes](../evaluation/reports/ocelot_native_20261229/guided-sdk.json)
match the recorded change. Another similar comparison correctly stayed
unchanged. The reviewer supplied six examples, the grammar view and
the sequence of lessons. This demonstrates supervised transfer on a known
case. It gives no estimate of success on a new ticket.

After recreating the two-example inputs, run
`python -m evaluation.repository_coding.guided_sdk INPUTS ../ozma-sdk`.
The harness never executes the SDK code.
