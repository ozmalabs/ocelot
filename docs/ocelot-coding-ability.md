# Coding with Ocelot

30 December 2026

Start with **a change you can demonstrate**. Show Ocelot what you
edited, check which other places it proposes, then answer any
question about your intent. It can reuse the answer on new code
after a restart. The [first exercise](#learn-from-a-working-edit)
uses a temporary Git repository. The [runtime check](ocelot-integration-review.md#check-the-runtime-in-isolation)
runs with the separate repository editor and the offline rule
generators absent.

**Review every patch.** An answer about one file can affect files
you haven't shown yet. [One mistaken answer](ocelot-directory-history.md#an-answer-that-makes-a-lesson-worse)
led to fourteen unwanted edits on later pages in a history replay.
[Five worked changes](ocelot-integration-review.md#five-supervised-changes)
show how much guidance the instructor supplied. The older repository
editors earned no credit on [ten independent tickets](ocelot-coding-transfer.md#results-on-the-next-ten).
There is no corresponding independent success rate for this learner.

Choose a lesson from the [worked examples](#worked-examples-and-limits).
Each one lists its inputs and the limits of the result.

* **One edit** — [Describe it in your words](ocelot-learning-instructions.md)
  and [answer a question](ocelot-confirm-an-instruction.md#try-a-question).
* **Several sites** — Teach [a sequence inside a function](ocelot-contained-edits.md#ask-about-a-sequence),
  [preserve each site's layout](ocelot-keep-layout.md#try-two-layouts)
  or [match edits by key](ocelot-instructed-values.md#try-a-batch).
* **Several steps** — [Retry a blocked edit](ocelot-edit-order.md#try-changing-the-order)
  and [reuse what the earlier attempt established](ocelot-learning-order.md#reuse).
* **Function examples** — [Teach a calculation](#teach-a-small-function)
  or [test two return expressions together](ocelot-joint-functions.md#try-two-functions).
* **Trusted tests** — [Complete a missing word](ocelot-completing-instructions.md#try-a-missing-word),
  [locate the wrong word too](ocelot-locating-words.md#try-two-missing-words),
  [compare sites across files](ocelot-select-by-checks.md#one-lesson-across-files)
  and [find callers the suite missed](ocelot-unmeasured-calls.md#use-the-question).

## Learn from a working edit

Use a checkout with the existing native substrate and the parsers
in [requirements-dev.txt](../requirements-dev.txt). From the Ocelot
root run `bash evaluation/repository_coding/check.sh --practice` to
check this path. The graph uses the
[binding](../scripts/gen_binding_transfer_seed.py) and
[function](../scripts/gen_function_practice_seed.py) rules. The CLI
reads source, exposes observations and prints a patch. These commands
use the existing engine directly. On Linux you can [check a minimal
runtime](ocelot-integration-review.md#check-the-runtime-in-isolation).
The practice commands leave the source files alone.
By default they read syntax. Using `--test-edits` runs the supplied
tests on disposable copies. Only use this option with trusted code.

Run the following Bash blocks in order. The first makes a temporary
repository. Change a logging call and two send calls, then teach
Ocelot from the Git difference.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'log(a)\nsend(a, 0)\nsend(b, 0)\n' > "$repo/first.py"
git -C "$repo" add first.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm baseline
printf 'note(a, b)\npost(0, a)\npost(0, b)\n' > "$repo/first.py"
python -m scripts.ocelot_code --root "$repo" --file first.py --learn-edits \
  --unit call/argument_list --save-session "$work/lesson" --json > "$work/first.json"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")
```

Look at `$work/first.json`. Its `grouping` shows which two examples
Ocelot used. The third change has a different shape. The status is
`no_change` because there is nothing left to edit in this file.

Now try the lesson in a new process on calls whose last arguments
are different. Ask for an explanation. Both examples used zero, so
the answer could be a constant or a value taken from the call.

```bash
printf 'send(customer, 1)\nsend(batch, 2)\nlog(c)\n' > "$repo/next.py"
python -m scripts.ocelot_code --root "$repo" --file next.py --load-session "$work/lesson" \
  --recall-edits "$lesson" --save-session "$work/asked" --json --explain > "$work/query.json" || test "$?" -eq 2
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/query.json")
# Inspect the effect of keeping each call's arguments without saving that answer.
python -m scripts.ocelot_code --root "$repo" --file next.py --load-session "$work/asked" \
  --answer-edit "$request" carry
# Now teach the alternative from the same saved question.
python -m scripts.ocelot_code --root "$repo" --file next.py --load-session "$work/asked" \
  --answer-edit "$request" fixed --save-session "$work/answered"
```

The question at line 1, byte 1 offers `post(1, customer)`,
`post(0, customer)` and the original `send(customer, 1)`.
The first preview (`carry`) keeps 1 and 2 in the calls. It leaves
the saved question unchanged. The second command saves `fixed`.
It also changes the next call to `post(0, batch)` and leaves
`log(c)` alone. A saved answer can affect other files. Check the
sites in `covers` and the patch before keeping the lesson. For
[an argument that needs a local name](ocelot-paired-changes.md#keep-the-arguments),
`fixed` can be withheld. Keep the question's original working file
unmodified. An answer is addressed to a **request ID**.
Use the **lesson ID** for the next file.

```bash
printf 'send(group, 3)\n' > "$repo/later.py"
python -m scripts.ocelot_code --root "$repo" --file later.py \
  --load-session "$work/answered" --recall-edits "$lesson"
```

The expected preview changes `send(group, 3)` to `post(0, group)`.
Keep sessions private and outside the source directory. Pick a new
file for each save. Load only trusted local sessions. IDs are local
to the saved agent. The CLI can return 2 for a question, a refusal or
an error. Check status and diagnostics. A partial preview can have
both a patch and unresolved questions.

### Specify the evidence

* `--learn-edits` compares working files with `HEAD` or `--revision REV`.
  It takes 1 to 64 nonempty replacements in total. Keep the number of
  lines or outer syntax units and the bytes around those units unchanged
  in each file. Each source must parse as Python, JavaScript, Rust
  or Bash and fit in 256 KiB. To [read one literal section in a
  script](ocelot-embedded-source.md#try-a-literal-body) use a quoted
  delimiter and name its grammar, for example `--heredoc PART python`.
* [Review related files together](ocelot-working-files.md#ask-about-two-other-files)
  by repeating `--file` or [giving a Git glob](ocelot-locating-edits.md#try-one-review)
  such as `--tracked 'src/*.py'`. Select up to 64 files, or 16 for
  `--test-edits`. Each snapshot can total 4 MiB. With multiple files prefix
  positions with the path, for example `--target-site lib/a.py:5:1`.
  To answer a question supply all the working files in the same order.
  If an offered group allows omissions, use `--omit-site PATH:LINE`
  to leave one site out of this preview. It remains eligible later.
* Use `--learn-edits --within` to [ask about a single change](ocelot-choose-a-unit.md#try-an-edit-from-one-example)
  inside a larger unit. With [two or more examples](ocelot-choose-a-unit.md#teach-two-edits-without-a-syntax-name)
  Ocelot can also infer which parts of the change vary.
  It checks which neighbouring statements supply values the edit needs.
  The examples can come from separate files in the same language.
* For repeated replacements try `--learn-edits --unit auto`.
  Ocelot can [infer which fields to keep whole](ocelot-select-structure.md)
  as they move or repeat. It can also [keep the middle of a field
  when both ends change](ocelot-choose-a-frame.md).
  Give it two changes with different values.
  If two interpretations cover different sites, it can
  [ask about one occurrence](ocelot-scope-question.md#try-the-question).
  Repeat the comparison with the saved session and `--scope-answer ID yes`
  or `--scope-answer ID no`, using the displayed request ID.
  When both scopes explain the same changes and no suitable site
  separates them, a [shared lesson](ocelot-agree-on-scope.md#try-a-separate-operation)
  restricts later edits to occurrences with both roles. These
  appear in `shared_units` in the JSON response.
  Review the order and number of times any expression would be evaluated.
* For ordinary line edits omit `--unit` and `--within`. Choose `call/argument_list` for
  Python calls with whole arguments, `call_expression/arguments`
  for JavaScript or Rust calls, or quote `'call/*'` to expose the
  terminals and named groups of Python calls. Only outermost
  occurrences of the requested kind are selected.
* If an edit replaces one kind of expression with another, name both
  kinds in the same argument. For example, `--unit 'string|identifier'`
  quotes the pipe for Bash. The reader presents
  both in source order. The graph still checks each site's context.
  In the [SDK exercise](ocelot-combining-partial-edits.md#sdk-exercise-chosen-after-inspecting-the-history)
  this lets a teacher replace a quoted message with a name.
* Repeat `--teach-site LINE[:BYTE]` to mark demonstrations in the
  working file. Coordinates start at 1. Give the UTF-8 byte column
  for multiple edits on a line. Other working edits are excluded.
  Repeat `--keep-line N` to give counterexamples on unchanged lines.
* Repeat `--target-site LINE[:BYTE]` to restrict a new preview to
  specific unchanged positions in the working file. For example,
  `--target-site 1:1 --target-site 5:1` selects the first byte on
  lines 1 and 5. The [initial statement lesson](ocelot-leading-statements.md)
  can ask which positions to use in `questions[].candidates`.
  Load the lesson again with your selection. It still checks each
  match and respects counterexamples. A later recall starts without
  that selection.
* Extend a single practice with `--load-session FILE --learn-edits
  --lesson ID` and more working replacements. To
  [check agreement](ocelot-combining-lessons.md), repeat
  `--recall-edits ID` for up to 16 lessons with the same unit.
  A contrary prediction can withhold an edit.
* Add `--follow-keys` to `--learn-edits --load-session FILE` to
  [use an existing paired lesson](ocelot-instructed-values.md#one-joint-preview)
  on 1 to 16 working changes. Each needs a shared key and its own
  unique destination. An unresolved change withholds the batch.
* Use `--within` with one `--recall-edits ID` to find a sequence
  inside a larger syntax unit. Check `windows` in the JSON, then
  pass `--target-site` for the enclosing unit. The
  [OzmaOS example](ocelot-contained-edits.md#guided-ozmaos-replay)
  combines this with two ordinary lessons. To [keep an expression
  whose arguments can vary](ocelot-surrounding-edits.md#teaching-the-graph),
  use `--within` on both the demonstrations and the new request.
* `--answer-edit` applies to questions with `options`. After just
  [one demonstration](ocelot-one-example.md), a question marked
  `trial` offers a possible second example. Choose `use` to teach
  the displayed change or `keep` to protect the original. Leave the
  question unanswered if neither fits. For Python you can
  [test a proposed second example](ocelot-select-by-checks.md#checking-a-proposed-second-example)
  before saving it with `--answer-edit ID use --test-edits TEST_FILE`.
  Check the resulting patch
  for changes beyond the example. The graph lists the possible
  sites and limits that preview to the list. A [field that moved](ocelot-local-questions.md)
  can match an unrelated name. A question marked `group` offers an
  [intact named part](ocelot-local-questions.md#what-changed-after-the-first-trial),
  such as a key and value in a larger record. A `use` answer keeps
  that boundary for future matches. For named Python functions and
  classes, the graph checks for conflicts with local names. Inspect
  the patch and unresolved questions even when the source parses.
  An [edit remembered in a new context](ocelot-context-answers.md)
  offers `use` to repeat it or `keep` to protect that occurrence.
  Inspect other changes after either response. Other
  questions may need a demonstrated replacement or a preserved line.
  See the [answer comparison](ocelot-edit-questions.md), the
  [group extension test](ocelot-group-extensions.md) and the
  [guided SDK change](ocelot-native-learning.md#one-fully-guided-sdk-file)
  or the [guided Studio replay](ocelot-leading-statements.md#guided-studio-replay).

## Learn a follow-up edit

A public option can require a different change at a call site.
Here `silent=False` in a declaration leads to `silent=silent`
in a call. Supply two pairs, then give the agent a new declaration
in a different process. This example runs independently.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
cat > "$repo/pairs.py" <<'PY'
def send(parcel):
    return post(parcel)
def wrap(box):
    return deliver(box)
PY
cat > "$repo/app.py" <<'PY'
def display(view, fast=False):
    return view, fast
def run(view):
    return display(view)
def other(view):
    return display(view)
PY
git -C "$repo" add pairs.py app.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm baseline
cat > "$repo/pairs.py" <<'PY'
def send(parcel, silent=False):
    return post(parcel, silent=silent)
def wrap(box, fragile=False):
    return deliver(box, fragile=fragile)
PY
python -m scripts.ocelot_code --root "$repo" --learn-edits --file pairs.py \
  --teach-pair 1 2 --teach-pair 3 4 --save-session "$work/taught"
sed -i 's/def run(view)/def run(view, fast=False)/' "$repo/app.py"
follow=(python -m scripts.ocelot_code --root "$repo" --learn-edits --file app.py
        --load-session "$work/taught" --follow-site 3)
"${follow[@]}" || test "$?" -eq 2
"${follow[@]}" --target-site 4
```

Ocelot finds the lesson from the change on line 3. It asks about
lines 4 and 6. The final command previews only
`return display(view, fast=fast)` in `run`. It leaves the working file
untouched. If several lessons apply, a dissent at a position withholds
that edit. Inspect `lesson_ids` and `questions` with `--json`.

Supply 2 to 32 pairs of distinct changed positions. Keep each change
to a single insertion within one record. The graph must be able to
copy at least one varying value to the next edit. With a saved
session give the same `--unit` as in training, or omit it for line
edits. Name one `--lesson ID` to extend it, add a counterexample or
restrict recall. A search with over sixteen matching lessons asks
you to select one. See [results and limitations](ocelot-linked-edits.md).

## Teach a small function

Use either temporary repository above. These observations leave open
which result to return at the boundary. `choices` supplies permitted
integer constants for a conditional expression.

```bash
printf 'def rate(x):\n    return 0\n' > "$repo/rate.py"
cat > "$work/values.json" <<'JSON'
{
  "name": "rate", "parameters": ["x"], "choices": [20, 100],
  "examples": [
    {"inputs": {"x": 10}, "output": 10},
    {"inputs": {"x": 61}, "output": 61},
    {"inputs": {"x": 101}, "output": 20},
    {"inputs": {"x": 250}, "output": 20}
  ]
}
JSON
python -m scripts.ocelot_code --root "$repo" --file rate.py --learn-function "$work/values.json" \
  --save-session "$work/function" --json --explain > "$work/trial.json" || test "$?" -eq 2
trial=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' < "$work/trial.json")
python -m scripts.ocelot_code --root "$repo" --file rate.py \
  --load-session "$work/function" --answer-function "$trial" 100
```

Ocelot asks about `x = 100` before offering a patch. The answer
above yields `return (x if (x <= 100) else 20)`. This is a revision.
To test it on further labels, save the answering session too, then
load it with `--lesson ID --learn-function MORE.json` where the new
file contains only an `examples` array. Check `reusable` before relying
on the [learned helper](ocelot-learned-functions.md) in a new search.

With `status` equal to `confirmed` and no outstanding question, save
that session and try `--load-session FILE --recall-function ID`. It
rechecks the examples and the saved program without another search.
[Try a call with different argument names](ocelot-recall-function.md#try-a-second-caller)
and [see the cost of repeated use](ocelot-recall-cost.md#result).

Integer functions take one to three parameters, inputs and outputs
of magnitude below `2**31` and a single eligible return expression. Omit `--file` to request source alone. Omit `choices` for
arithmetic search. Read the [conditional comparison](ocelot-conditional-functions.md)
for the number of labels needed and the limits of these exercises.

## Worked examples and limits

Each row concerns a particular exercise. Some start with the correct
location or most of a solution. Keep those costs in mind when
[comparing to a ticket](ocelot-integration-review.md#five-supervised-changes).
The numbers in different rows do not add up to a benchmark.

### Show the change

| Start with | What to try | Limit |
| --- | --- | --- |
| Two missing words in a taught instruction | [Use failing checks to locate the input](ocelot-locating-words.md#try-two-missing-words) | The file, object, operation and tests are supplied. Three observed lines led to two changes, only one on an observed line. |
| One missing word in a taught instruction | [Use `--infer-word` with trusted tests](ocelot-completing-instructions.md#try-a-missing-word) | Four alternatives in Ozagia and 32 suite runs. Without the object name the learner found 102 alternatives and stopped. |
| One described edit | [Let the graph choose a grammar unit](ocelot-teaching-scope.md) and review a second example | All eight small exercises worked after approval. |
| One working edit | [Ask about its use in a new file](ocelot-choose-a-unit.md#an-example-without-a-grammar-name) | After a confirmation, five complete matches across 98 named targets outside marked batches. |
| An insertion into a list | [Ask whether a second list needs the corresponding rows](ocelot-corresponding-rows.md#try-a-lookup-table) | A second approval completed two inspected examples. Similar order alone does not prove intent. |
| Two edits without a grammar name | [Teach the change and keep the values it needs](ocelot-choose-a-unit.md#teach-two-edits-without-a-syntax-name) | Five guided steps kept the same sites and patches. Seven sites still needed approval. |
| Two repeated replacements | [Infer the fields](ocelot-select-structure.md), [ask about an occurrence](ocelot-scope-question.md#try-the-question) or [keep both roles](ocelot-agree-on-scope.md#try-a-separate-operation) | [With the argument checks](ocelot-keep-layout.md#five-withheld-sites) it completed 38 of 60 constructed files. With 21 answers it completed 55. |
| Both ends of a field change | [Keep a value in the middle](ocelot-choose-a-frame.md) | Recovered one historical file with an unseen value in a nested call. Five other files were withheld. |
| A call with new arguments | [Learn what to insert on each side](ocelot-surrounding-edits.md#try-a-different-argument-list) | Two examples and one approval restored two missing Ozagia checks. Both misplaced variants passed upstream tests. |
| A call that needs a missing input | [Approve a parameter and call together](ocelot-dependent-edits.md#try-one-combined-preview) | The instructor chooses how to supply the input. |
| The same call in several places | [Locate a missing transfer](ocelot-observed-transfers.md#ask-for-an-observation) | The teacher supplies the order of execution and readings. An incorrect location can mislead the graph. |
| An edit inside a repeated operation | [Teach the inner change](ocelot-repeated-groups.md#try-the-right-operand) or [answer a question about a variable](ocelot-moving-a-value.md#try-a-question) | Two site selections and one answer recovered an Ozagia file using only the original examples. The five existing tests also passed on the broken version. |
| Calls with arguments of different lengths | [Preserve an expression and change its use](ocelot-surrounding-edits.md#teaching-the-graph) | The teacher chose three of six candidate writes. Only the complete proposal passed a delayed write to the second feed. |
| Two records | [Show a new member](ocelot-directory-history.md#try-two-examples) | The names and their order must agree. Matching type spelling alone cannot establish where a name is defined. |
| A change to an argument list | [Keep the arguments](ocelot-paired-changes.md#keep-the-arguments) | One answer reproduced one inspected Ozagia file. Check what the answer will affect on future files. |

### Check possible sites

| Start with | What to try | Limit |
| --- | --- | --- |
| A preview that broke a test | [Report the observed results](ocelot-check-feedback.md#record-a-check) | The same lesson withholds that exact change. Correcting the diagnosis still needs new evidence. |
| A learned edit that could go in several places | [Run trusted checks on the alternatives](ocelot-select-by-checks.md#try-a-trusted-suite) | [Studio worked without positions](ocelot-studio-without-positions.md#result). A teacher supplied six lessons, their order and the checks. |
| A caller absent from the tests | [Review unobserved calls](ocelot-unmeasured-calls.md#results) | [Ask about passing tests too](ocelot-unmeasured-calls.md#new-evidence). A separate failure in the same method can still hide a missed check. |
| Choose sites from tests | [Check sites inside an expression](ocelot-check-a-group.md#try-a-checked-group) | Three checks located both Ozagia edits. Two checks missed one and flagged it. On simple integer returns the graph can [suggest a distinguishing input](ocelot-question-a-test.md#try-the-question). |
| A proposed second example | [Test the confirmation](ocelot-select-by-checks.md#checking-a-proposed-second-example) | With one kernel edit and an approved VM change, a VM test prevented an extra appliance edit. Eleven other checks still failed. |
| One change across files | [Choose a pair with project checks](ocelot-select-by-checks.md#what-the-checks-missed) | Sixteen upstream tests missed a version change. After one extra check Ocelot found both versions and kept a third unchanged. |
| A concurrent file update | [Teach the reader as well](ocelot-concurrent-update.md) | The first Studio writer preview still lost the trend in one order of events. The combined preview passed all three. |

### Combine changes

| Start with | What to try | Limit |
| --- | --- | --- |
| Two verified changes with the same steps | [Teach a single instruction](ocelot-learned-sequences.md#try-a-single-instruction) | One phrase recovered five Studio lessons after a restart. It still took 79 test runs. |
| Several changes with one test suite | [Try two instructions](ocelot-checked-sequences.md#try-two-instructions) | Five ordered lessons solved the same Studio exercise. Omitting a caller's guarantee led to six wrong Python previews. |
| Two edits needed in three places | [Try a repeated step](ocelot-combining-partial-edits.md#try-a-repeated-step) | Two examples per edit and two explicit requirements recovered the SDK error message module. Omitting one requirement missed a branch. |
| Two changes that only work together | [Check two placements at once](ocelot-joint-edits.md#try-a-joint-change) | 12 of 12 intended price proposals passed. All 12 that omitted a second customer's guarantee broke it. |
| Instructions that depend on each other | [Try a different order](ocelot-edit-order.md#results) and [reuse a previous success](ocelot-learning-order.md#results) | 80 of 120 orders worked on one Studio task. Recalling the order helped similar problems and wasted checks on the opposite ones. |
| Two kinds of edit with a shared value | [Teach the follow-up from pairs](ocelot-linked-edits.md) | The examples must distinguish the target. |
| A declaration and its use | [Teach both in two files](ocelot-paired-changes.md#change-both-places) | One of four remaining Ozagia edits matched. The graph changed no other files. |

### Work across scripts

| Start with | What to try | Limit |
| --- | --- | --- |
| A short option shared by unrelated programs | [Teach two edits and review a group](ocelot-command-arguments.md#try-two-examples) | Two real edits located ten more in OzmaOS. One approval produced nine byte matches and one indentation difference. A similar `echo` still got a question. |
| Two edits and a directory | [Review the tracked files](ocelot-locating-edits.md#try-one-review) | Twelve candidates across 23 scripts. Two used the wrong expression. The reviewer can leave them out of one preview. |
| Python inside a Bash script | [Reuse a standalone lesson](ocelot-embedded-source.md#try-a-literal-body) or [recall six steps](ocelot-embedded-source.md#sequence-results) | The phrase, a named section and seven supplied checks recovered one historical script. Bad examples passed the first six checks. |
| An insertion in a longer file | [Compare both sides of the change](ocelot-insertion-context.md#vm-result) | Seven demonstrations and five approvals restored the VM module. [One taught phrase](ocelot-insertion-context.md#from-six-lessons-to-one-instruction) repeated six edits after a restart. The separate recorder needed a contrasting example. |

### Teach a calculation

| Start with | What to try | Limit |
| --- | --- | --- |
| Several plausible edits in a return expression | [Give an example of the desired result](ocelot-edit-examples.md#try-a-function-example) | One more answer resolved 35 generated cases. No changed function in the history sample fit this grammar. |
| A new test with a missing calculation | [Fill a marked expression](ocelot-in-context.md#try-a-marked-expression) | Six examples and guidance reproduced the SDK file’s syntax tree. The suite also passes without the new loop. |
| Examples of a list or tuple | [Teach which items to keep](ocelot-collection-examples.md#try-a-question) | One comparison and one projected field. The SDK example supplies the rest of the test. |
| Examples with named records | [Teach a list or a lookup](ocelot-record-expressions.md#try-an-ambiguous-lookup) | Supply a record variable and complete labelled results. The graph can [learn the schema](ocelot-record-shapes.md). |
| A collection question and a test suite | [Compare working programs](ocelot-checking-functions.md#try-the-comparison) | Execute trusted Python checks on up to eight possible answers. Ties still require guidance. |
| Two functions that depend on one another | [Test both choices together](ocelot-joint-functions.md#try-two-functions) | Neither single change passed. One of four combinations restored both Ozagia helpers. The instructor supplied the functions and tests. |
| A confirmed calculation | [Reuse it at another site](ocelot-recall-function.md#try-a-second-caller) | All 2,720 generated transfers worked with search removed. The teacher must still choose the right comparison for the caller. |
| Examples of a condition | [Answer a question about a distinguishing input](ocelot-guard-examples.md) | The graph searches a bounded family of expressions. |
| Integer readings of a call | [Learn a comparison without changing the call](ocelot-measured-comparisons.md) | The teacher supplies the readings and intended outcomes. |
| A confirmed function and two changes of value | [Try an edit with a calculation](ocelot-computed-edits.md#try-a-calculation) | Eight of 14 changes matched with exact positions. Seven reused an input. |

## Existing repository editor

The remaining sections cover the separate editor already in this
checkout. It can follow declarations across files, adapt examples,
plan prerequisites and try a bounded set of repairs. Start with
[one edited line](#repeat-an-edit-from-one-line), a
[ticket](#start-with-a-repository), a [failing Python check](#repair-a-python-expression)
or a [worked plan](#what-counts-as-sufficient-instruction).

In a [recent SDK example](#summarize-a-loop-on-a-frozen-record),
the subject alone left Ocelot unsure what to edit. Giving it two
trusted test files and permission to read them let it infer the two
missing properties. The change passed 46 checks. We developed this
capability on that task, so the result measures a supported workflow.

On [41 further SDK and Studio subjects](ocelot-instruction-cost.md), Ocelot
suggested a changed production file in the first ten leads in all 13
cases where one was present. **No subject alone produced a patch.**
After developing two operations using the parent code and requirements,
we [tested the resulting edits](#check-source-limits-and-pointer-ownership)
before opening the production changes. Both needed precise instructions.
Read the [earlier results](#earlier-ticket-and-repair-results) for the
separate library and sibling comparisons.

For a practical comparison, start with a programmable refactoring tool
such as [ast-grep](https://ast-grep.github.io/guide/rewrite-code.html).
The [comparison on 61 files](#comparison-with-ast-grep) shows how much
the precise rule matters. A repository agent such as
[SWE-agent](https://swe-agent.com/latest/) is a useful comparison for
the longer task of choosing a change, checking it and recovering from
failures. The [earlier subject trial](../evaluation/reports/ocelot_coding_followup_20261226.json)
documents a simpler input condition on 25 commits.

## Try a change

From the Ocelot root, build the [Rust editor](../runners/coding/src/lib.rs).
It uses the existing graph engine and syntax parsers. These commands create
a temporary input and print a diff. The file on disk stays unchanged.

```bash
cargo build --locked --manifest-path runners/coding/Cargo.toml
sandbox=$(mktemp -d)
printf 'def invoice(order):\n    return price(order)\n' > "$sandbox/bill.py"
printf 'from bill import invoice\n' > "$sandbox/client.py"
python scripts/ocelot_code.py --root "$sandbox" --file bill.py --file client.py \
  --instruction 'Teach charge from `price(item)` to `cost(item)` varying item.' \
  --instruction 'In matching file' \
  --instruction 'Apply charge in invoice.'
```

The example turns `price(order)` into `cost(order)`. Supplying both files
tests whether the editor can find the declaration despite a reference in
the client. The editor cannot establish that `cost` exists at runtime.
Run a caller-level check before relying on the result.

Pass one operation per line with `--instructions-file` or repeat
`--instruction`. Use `--json` for revisions, hashes, the patch and the
evidence graph. `proposed` and `already_satisfied` exit successfully.
`needs_clarification` exits with status 2, a reason and no partial patch.
The editor accepts at most 16 named UTF-8 files totalling 4 MiB and 64
instruction lines totalling 16 KiB. It preserves uniform CRLF or LF
endings. The [CLI](../scripts/ocelot_code.py) rejects symlinks, absolute
paths, parent traversal and Git or Ozagia metadata.

## Start with a repository

Use `--ticket` to search **committed** text. It defaults to `HEAD`.
This example uses an earlier parent of an Ozagia change. The command
prints search leads on standard error and the proposed patch on standard
output. It reads neither the index nor the working copy.

```bash
python scripts/ocelot_code.py --root ../ozagia --revision 3dfd3e67 \
  --ticket 'Report reasoning_cost as reasoning_tokens alongside estimated_tokens in context.'
```

The [snapshot reader](../domains/repository_snapshot.py) reads regular
Git blobs in supported formats, including committed tests. The CLI
includes HTML. Python callers use `read_commit(..., include_html=True)`
for that inventory. The default preserves older recorded inputs. It counts
ineligible paths, oversize files and binary or non-UTF-8 sources
separately. Use `--json` for the resolved commit, omissions, corpus
digest, up to ten leads and structural evidence. The limits are 8,192
files, 128 MiB total and 4 MiB per file. Repeating `--file` restricts
the Git input to the paths named. A unique result is relative to this
input. The final edit plan still has the smaller limits above.

[Search](../runners/coding/src/discovery/mod.rs) uses matching words
in paths, declarations and text. Each term counts once per location
type. Terms shared across many files carry less weight. The editor
checks declarations across the full eligible input even if a candidate
did not rank in the top ten. If more than 512 possible matches need
parsing, narrow the scope. A search lead carries no edit authority.

Some complete requests can be translated directly, including
`Install capture only on Linux.`, `Accept only explicit true for ok in read.`
and `Show "Try again." beside cards with class "retry" on HTTP 429 in load.`
For other tickets add the controlled operations below with `--instruction`.
That guidance supplies the edit plan. The original ticket provides search
terms and remains in the evidence. Check the proposed change against the
entire ticket. Ticket mode is preview only. Use the explicit file interface
for a reviewed write against current bytes.

### Repair a Python expression

Use `--repair` for one Python change on committed source. A concrete
instruction, a unique before/after pair, a small set of integer assertions
or a recognizable failure can identify a site. The ticket limit here is
64 KiB. Without a check the editor reads text and labels any proposed
patch `unmeasured`. It never runs a command from the ticket.

This example creates an isolated Git repository. After the build above,
try both requests from the Ocelot root.

```bash
lab=$(mktemp -d)
git init -q "$lab"
printf 'def eligible(total, limit):\n    return total < limit\n' > "$lab/orders.py"
cat > "$lab/checks.py" <<'PY'
import unittest
from orders import eligible


class Limit(unittest.TestCase):
    def test_boundary(self):
        self.assertTrue(eligible(8, 8))

    def test_below(self):
        self.assertTrue(eligible(7, 8))

    def test_above(self):
        self.assertFalse(eligible(9, 8))
PY
git -C "$lab" add orders.py checks.py
git -C "$lab" -c user.name=Example -c user.email=example@example.invalid \
    -c commit.gpgsign=false commit -qm "Reproduce the order boundary failure"
python scripts/ocelot_code.py --root "$lab" --repair --explain \
  --ticket 'In eligible(), make the upper limit inclusive.'
python scripts/ocelot_code.py --root "$lab" --repair --explain \
  --ticket 'The order threshold rejects a permitted amount.' \
  --repair-test checks.Limit.test_boundary \
  --repair-test checks.Limit.test_below \
  --repair-test checks.Limit.test_above
```

Both commands should suggest `total <= limit` and leave the source intact.
The second uses the checks to rule out a change that breaks an existing
case. `--explain` shows the trial order and named regressions on stderr.
A candidate must fix **every** supplied public failure, preserve passing
checks and repeat that result. The search tests equally ranked candidates and
challenges a success at another plausible site when available. A conflict,
incomplete evidence or an exhausted budget can lead to clarification.
`improved_twice` covers only those named checks. Review the diff and use
additional checks before adopting a change.

Use `In eligible(),` or `In Orders.eligible(),` to restrict the edit to a
function or method. A later clarification can supply that scope. If two
edits both pass, `--explain` shows the replacement text for each. Supply
a test on which they differ, including the original methods again.

#### Import from a package directory

For repositories that import Python from `src` or `python`, pass
`--python-root` with `--repair-test`, `--repair-suite`, `--repair-pytest` or `--repair-examples`. Use dotted
names relative to that directory. Keep Git paths for `--file`. The
editor searches Python files under the import root and keeps the full
supplied inventory in the snapshot digest. Tests from elsewhere can be
supplied as trusted `--repair-test-file` inputs. Repeat the import root
when answering a saved question or verifying the resulting patch.

With a trusted SDK checkout next to Ocelot, try an already correct
revision. Expect exit code 2 and `no failing public check on this snapshot`.

```bash
inputs=$(mktemp)
cat > "$inputs" <<'JSON'
{"function":"ozma_sdk.ozmapack_disk._aligned","examples":[
  {"args":[4097,4096],"expected":8192},
  {"args":[8192,4096],"expected":8192},
  {"args":[0,4096],"expected":0}]}
JSON
python scripts/ocelot_code.py --root ../ozma-sdk --revision 83fbca94 \
  --ticket 'Account for partially occupied space in the allocated size.' \
  --repair --python-root python --repair-examples "$inputs" || test "$?" = 2
rm "$inputs"
```

The [SDK and Ozagia replay](ocelot-coding-transfer.md#run-repairs-inside-a-package-directory)
also exercises an injected error with a verified `--repair-from` example.

#### Check a value across repeated observations

When an object and its live reading advance together, a comparison
between the two can miss the change. In a specific Python pattern
Ocelot can capture the field once, then compare both readings with
that initial value. Name the field in the ticket or failing check.
Provide a test that expected an exception, plus stable and absent
object controls. One failure must reach acquisition, the local
observation's optional-object guard, the first result and a later
check against that result. `--explain` shows the proposed local.

This repair assumes a field can be read safely at acquisition and
that its value stays meaningful when saved. Review descriptors,
mutable values and concurrent changes separately. See the
[SDK example](ocelot-fresh-siblings.md) for the scope and checks.

#### Supply integer assertions in the ticket

For a top-level integer function with a single return, one or two
assertions can rule out an otherwise passing change. With 3–33 distinct
examples Ocelot can synthesize an expression using addition, subtraction
and multiplication. It holds the final assertion out of synthesis and
rechecks the edited source. Supply decimal integers and 1–4 positional
parameters. Keep intermediate values within signed 64-bit range. For
example, the following ticket describes a missing adjustment to a total.

```text
Fix the adjustment.
assert billed(2,5,1) == 9
assert billed(3,4,2) == 10
assert billed(1,7,0) == 7
assert billed(6,8,4) == 44
assert billed(0,8,2) == -2
```

For `def billed(boxes, price, damaged)` returning `boxes * price`, the
preview subtracts `damaged`. If you also select tests, the return must
be reached by a failure and the new expression must pass those tests.
Assertions are parsed as data. Ticket text is never executed.

* Use `--repair-test`, `--repair-suite` and `--repair-pytest` only with **trusted** Python code and tests.
  It requires Linux with bubblewrap and unprivileged namespaces, plus
  `/usr/bin/python3`. It runs the exact `unittest` methods in fresh processes
  with no network, a read-only copy of the supplied Python files and at most
  one edited file overlaid. The standard runner uses the standard library
  without site packages or project data files. The Django study uses a
  [separate observer](../evaluation/repository_coding/repair/README.md).
* Select one failing method and passing boundary cases. Supply 1–128
  distinct method IDs. `--trial-budget` defaults to 32 and accepts 2–256.
  The baseline is extra. Challenges and confirmation cost trials. Neither
  test files nor the selected check modules can be edited in the run.
  A skipped method cannot establish a pass.
* To add a new test without changing the committed source, pass
  `--repair-test-file /tmp/extra_cases.py` and
  `--repair-test extra_cases.Threshold.test_equal`. Use a trusted,
  self-contained, top-level Python module. Each file needs a selected
  method. The name must be distinct from packages, standard library
  modules and supplied files. The combined limit is 4 MiB. Ocelot
  snapshots the files for this run and includes their digests in the
  suite identity. They stay outside the editable corpus. From Python,
  pass `test_files=[path]` to `domains.repository_checks.unittest_checks`.
* If Ocelot asks for clarification, preserve the original request with
  `--save-session` on that first command. With the same committed files,
  use `--load-session "$saved" --clarify "$id" --repair` and add
  `--detail 'In eligible(), make the upper limit inclusive.'` or supply the
  `--repair-test` options. The new request links to the old one. It starts
  with a fresh baseline if tests are supplied. Repeat all methods and
  files you still want checked, including earlier controls. An explicit plan
  uses [the instruction path](#answer-a-saved-question) instead.
* The corresponding methods on `WorldAdapter` are `repair_code_change`
  and `clarify_code_repair`. Pass a caller-owned observer with `checks=`.
  Checkpoints save the decision and trial evidence. They confer no
  permission to rerun checks, write files or replay a repair as a lesson.
  Use `record_code_checks` for independently measured outcomes.

### Ask about an input that distinguishes two repairs

Use `--repair-examples` with a **trusted, deterministic, top-level Python
function**. This runs the selected committed Python code. It has the same
Linux, Bubblewrap and dependency limits as `--repair-test`. Supply the
expected results as JSON. You can also permit calls on unlabelled inputs
where you have yet to specify the right behavior.

For example, suppose an order for the last item is being refused.
You know an order for all three items should succeed. Buying four of
three should fail. Both an equality check and an inclusive upper limit
agree with those two observations. Start from the Ocelot root after
[building the editor](#try-a-change).

```bash
shop=$(mktemp -d)
review=$(mktemp -d)
git init -q "$shop"
printf 'def allowed(count, supply):\n    return count < supply\n' > "$shop/shop.py"
git -C "$shop" add shop.py
git -C "$shop" -c user.name=Example -c user.email=example@example.invalid \
    -c commit.gpgsign=false commit -qm "Reproduce the final item error"
cat > "$review/examples.json" <<'JSON'
{
  "function": "shop.allowed",
  "examples": [
    {"args": [3, 3], "expected": true},
    {"args": [4, 3], "expected": false}
  ],
  "questions": [[8, 1], [2, 3]]
}
JSON
python scripts/ocelot_code.py --root "$shop" --ticket 'The last stock item was unavailable.' \
  --repair --repair-examples "$review/examples.json" --explain \
  --save-session "$review/before" --json > "$review/question.json" || test "$?" = 2
python -c 'import json,sys; print(json.load(open(sys.argv[1]))["reason"])' "$review/question.json"
```

Ocelot first considers other replacements of the **same expression**,
even those with a lower initial priority. A pair that passes the labelled
cases must reproduce both successes. The editor then compares the two
programs. Here both reject `[8, 1]`. They disagree on `[2, 3]`. It repeats
that call alone on each version, then asks what should happen. Exit code
2 means the request is unresolved. You get a question and an empty patch.

Assume the shop accepts smaller orders too. Reopen the same request
with the original example file and give just the expected JSON value.

```bash
id=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$review/question.json")
python scripts/ocelot_code.py --root "$shop" --repair --clarify "$id" \
  --load-session "$review/before" --repair-examples "$review/examples.json" --answer-json true \
  --save-session "$review/after"
```

Expect `count <= supply`. A shop that only sells whole lots would answer
`false` and get `count == supply` instead. Either route starts a fresh
search and checks all three labels twice before proposing a change.
Testing a hypothesis gives Ocelot no authority to write or teach it.

* An example is an array of positional arguments plus one expected
  result. Use null, Booleans, signed 64-bit integers, strings, lists
  and objects with string keys. `false` and `0` are different. Use at
  most 64 distinct labelled inputs and 32 unlabelled argument lists in
  64 KiB. To answer a question after restart, leave at least one
  example slot and enough space for the extra input and result.
  At 64 labels the editor still tests repairs, but it will leave a
  tie unresolved without running comparisons. Start a new request
  with fewer examples if you need a question.
  Use `--repair-test` for generators, expected exceptions, setup,
  effects, mutable arguments or floating-point comparisons.
* By default, only the labelled calls run. Add `questions` for specific
  unlabelled argument lists. With `"nearby": true` you also permit the
  native editor to vary one argument at a time. It may
  try adjacent integers or zero, toggle a Boolean, shorten or reverse a
  string or list, empty it or repeat the first list item.
* With `"complete_pairs": true`, two labelled calls can demonstrate a
  [field swap](../runners/coding/src/repair/questions/pairs.rs).
  All arguments except one list must match. One list must contain two
  records that differ only by exchanging two distinct strings or two
  integers. The second list must contain one record with those same
  fields and values, in either order. Ocelot can append a copy of
  that record with those two values exchanged. Other fields remain
  unchanged. The observer checks both examples before running the call.
* If several options are enabled, the editor tries explicit questions,
  completed pairs and nearby variations in that order, with a combined
  limit of 32 new inputs. Use explicit
  inputs for constrained domains. Calls that fail to return comparable
  values supply no answer. A stable difference poses a question. A
  missing difference leaves the ambiguity open.
* `--answer-json` pairs a JSON value with the arguments saved for this
  question. It leaves the input file alone. Include JSON quotes for a
  string, for example `--answer-json '"ready"'`. For private data or
  multiple new labels, append the additional cases to a copy of the
  file, including the question's arguments and expected result, and
  omit `--answer-json`. Keep all previous examples in order. The function,
  earlier labels, import root and committed corpus are checked before
  execution. Keep checkpoints and responses private.
* Python callers can use `domains.repository_examples.example_checks`
  as a context manager and pass it to `WorldAdapter.repair_code_change`
  or `clarify_code_repair`. The [native comparison](../runners/coding/src/repair/questions.rs)
  controls test selection. The [observer](../domains/repository_examples.py)
  transports the authorized inputs and outputs.

#### Answer the Ozagia cycle question

This [historical example](ocelot-coding-transfer.md#distinguish-a-real-cycle-from-a-false-alarm)
uses the local Ozagia checkout, the native Python extension and a
trusted Python package. The first run supplies a mutual impact link and
a single dependency. Neither should form a cycle. The examples permit
pair completion and contain no supplied questions. The editor finds a
skip condition in a related loop and tests it against a competing change.

```bash
case_dir=$(mktemp -d)
python -c 'import json
from evaluation.repository_coding.transfer.portfolio import contract
print(json.dumps(contract(mode="complete_pairs")))' > "$case_dir/inputs.json"
python scripts/ocelot_code.py --root ../ozagia --revision 9a9508e7 \
  --ticket 'fix: detect portfolio dependency cycles precisely' \
  --repair --python-root src --repair-examples "$case_dir/inputs.json" --explain \
  --save-session "$case_dir/before" --json > "$case_dir/first.json" || test "$?" = 2
python -c 'import json,sys; print(json.load(open(sys.argv[1]))["question"])' "$case_dir/first.json"
```

Check that the question has two `depends_on` edges, A to B and B to A.
The explanation shows where the editor saw `from` and `to` exchanged.
The existing portfolio tests expect both tasks in the cycle. Supply
the single cycle as a JSON list of lists.

```bash
id=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$case_dir/first.json")
python scripts/ocelot_code.py --root ../ozagia --revision 9a9508e7 \
  --repair --clarify "$id" --load-session "$case_dir/before" \
  --python-root src --repair-examples "$case_dir/inputs.json" --answer-json '[["A","B"]]' \
  --save-session "$case_dir/after" --explain
```

Expect a one-line diff in `src/ozagia/core/portfolio.py`. The explanation
names `_critical_path` as the source of the condition. This transfer is
limited to two top-level functions in the same file with matching
collection parameters, record fields and initial `continue` checks.
The editor can add a matching `or` comparison of a literal field with a
string. Run the [independent checks](../evaluation/repository_coding/transfer/README.md#ozagia-cycle-question)
before relying on the result.

### Try the cheaper checks first

On a wider public suite, name fast checks with `--repair-test` and
repeat `--repair-control` for additional methods. For example, reuse
the `orders.py` repository from [the first repair](#repair-a-python-expression).

```bash
python scripts/ocelot_code.py --root "$lab" --repair --explain \
  --ticket 'The order threshold rejects a permitted amount.' \
  --repair-test checks.Limit.test_boundary \
  --repair-control checks.Limit.test_below \
  --repair-control checks.Limit.test_above
```

The editor measures the entire public suite on the parent. It tries
the fast methods and **all original failures** on a candidate. A pass
earns a full run. Any newly broken control joins the fast group on
later attempts. If an earlier pass changes on the full run, Ocelot
withholds the proposal. A candidate still needs two complete successes.
With just two attempts left the editor goes straight to full checks.
Each extra screen costs one revision run. This can save expensive method
calls or increase cost when most candidates pass. For a small suite use
`--repair-test` alone. Use [review checks](#verify-a-reviewed-proposal)
to keep additional behavior completely separate from search.

### Search from a running agent

After building the editor, run this from the repository root with
`PYTHONPATH=.:runners/dsl/python`. The caller controls which committed
snapshots enter the search. The agent retains the ticket, corpus digest,
search leads and outcome in its graph. It can ask for clarification
without producing a partial change.

```python
from contextlib import closing
from pathlib import Path

from domains.repository_snapshot import read_commit
from substrate.world_adapter import WorldAdapter

parent, sources, _ = read_commit(Path("../ozma-sdk"), "336f697f6ed4da615a789aac1112a0226d85ab91")
ticket = "Run Live projections when the Office browser check itself changes"
steps = 'Watch "tools/check_office_browser.py" on push and pull_request.'
with closing(WorldAdapter(seeds=())) as agent:
    first = agent.discover_code_change(ticket, sources, instructions=steps)
    print(parent, first["status"], first["reason"])
    scoped = agent.clarify_code_change(
        first["request_id"], sources,
        instructions='In workflow named "Live projections".', prepend=True,
    )
    print(scoped["patch"])
```

The first request matches several workflows. The second names the
workflow as part of the instructions. Only a literal top-level YAML
`name` can select it. A job name or a comment cannot, and two workflows
with that name require clarification. The editor will also decline a
multi-document input or unsupported name syntax during this lookup.

Use `lessons=...` with explicit instructions to reuse demonstrations.
Use `replay_code_change` on selected snapshots to repeat the resolved
plan after restart. Run discovery again to search a larger corpus.
The agent rechecks declarations on every proposal. Search results,
demonstrations and reported tests grant no write permission.

### Answer a saved question

Each command starts a new process. Run from Ocelot with the sibling
SDK checkout available. The first command exits with status 2 because
more than one workflow could fit. It still saves a request ID and its
search evidence. The second process uses that ID and the one missing
piece of information.

```bash
session=$(mktemp -d)
snapshot=(--root ../ozma-sdk --revision 336f697f6ed4da615a789aac1112a0226d85ab91)
python scripts/ocelot_code.py "${snapshot[@]}" --json \
  --ticket 'Run Live projections when the Office browser check itself changes' \
  --instruction 'Watch "tools/check_office_browser.py" on push and pull_request.' \
  --save-session "$session/question.save" >"$session/question.json" || test "$?" = 2
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' <"$session/question.json")
python scripts/ocelot_code.py "${snapshot[@]}" \
  --load-session "$session/question.save" --clarify "$request" \
  --prepend --instruction 'In workflow named "Live projections".' \
  --save-session "$session/proposal.save"
```

`--prepend` inserts the answer before the earlier explicit steps and
keeps their lesson selection. Omit it to replace the steps, including
when the first search had only a ticket. The agent checks every path
and source digest in the original search. Start a fresh ticket if that
corpus changes. The new request links to the earlier question through
`clarifies`. In Python, use
`agent.clarify_code_change(request_id, sources, instructions=answer, prepend=True)`.

Session files contain private instructions, examples and evidence.
Load only trusted local files. Save to a **new** file outside the source
tree. Without `--save-session` the in-memory changes last for one command.
Session operations only preview changes or record reported checks. A
write requires the separate review described [below](#review-reuse-and-test).

## What counts as sufficient instruction

Use the controlled forms below. The [operation definitions](../runners/coding/src/operations/mod.rs)
and [recorded requests](../evaluation/repository_coding/cases.json) give
the exact vocabulary. Quoted text is data. No shell or workspace code runs
during proposal.

| Need | Example |
| --- | --- |
| Set the scope for subsequent lines | `In src/status.py` or `In matching file` |
| Require positive success evidence | `Require explicit true for ok in read_status and read_jobs.` |
| Expose an existing value in a report | `Expose elapsed as duration after started in snapshot.` |
| Reuse one demonstration twice | `Apply charge in invoice to 2 matches.` |
| Insert an item in a Python tuple or list | `Insert item freight after tax in invoice.` |
| Insert a standalone Python call | ``Insert call `audit(r)` after `check(r)` in invoice varying r.`` |
| Extend an existing Python sum | ``Insert term `r.get('freight', 0)` after `r['cost']` in invoice varying r.`` |
| Fit a Python return expression | ``Fit return of area from `[[0,0],[1,1],[2,4]]` check `[[5,25]]`.`` |
| Change a JavaScript prompt list | `Include "regions" after "landmarks" in confirm for save.` |
| Update plain HTML text | `Change text of hint from "Temporary" to "Cleared on reload."` |
| Add a button description | `Label button send from Send to Upload with help uploadHelp "Requires a file."` |
| Report a JavaScript click result | `Report click on send via notify on failure from "Missing." to "Choose a file." on success "Sent."` |
| Drop a selection removed from an array | `End stroke.tone outside swatches on entry to updateList.` |
| Restore unedited inputs on pointer cancellation | `Restore preview fields for stroke.tone on board cancellation using stroke.inputs unless edited.` |
| Defer an optional test library | `Defer optional playwright.sync_api as pw.` |
| Close a resource acquired in a private factory | `Close handles from sqlite3.connect after use.` |
| Close resources opened directly in named contexts | `Close direct handles from sqlite3.connect after use.` |
| Limit the change to single-resource statements | `Close standalone handles from sqlite3.connect after use.` |
| Register an additional CI input | `Watch tools/check.py on push and pull_request.` |
| Add an ordered group of workflow paths | `Watch patterns "tools/check_*.py" and "checks/extra.py" after "checks/base.py" on push and pull_request.` |
| Sample an instance counter | `Track maximum of level after += as highest in Meter.` |
| Read a value through an optional owner | `Report highest of optional current as peak after reading in Gauge.` |
| Extract a tagged validation call | ``Extract check _require tagged `inconsistent measured traffic` as _check_traffic in compare_batches.`` |
| Use an extracted sibling function | `Import extracted _check_traffic from .ozmapack_batch_comparison after _layouts.` |
| Share a worker between public functions | `Split compare_cache_contexts as compare_cache_contexts_once via _evaluate switching reuse.` |
| Trigger and run the supplied pytest files | `Run supplied tests alongside tests/test_grid.py in CI.` |
| Restrict a dependency in `requirements.txt` | `Limit capture to Linux.` |

One file gives an implicit scope. With several files, `In matching file`
selects the file for **each** following operation from the syntax of the
supplied snapshots. Named operands narrow the choice. Two equally valid
targets require an explicit `In <path>`. The editor repeats selection and
all postconditions on the final files before releasing a patch. New
bindings introduced by another edit can invalidate the first selection.

Python, JavaScript, HTML, Rust, workflow YAML and `requirements.txt` have
different capabilities. For example, the editor can trace an HTTP status
across a direct callback or a transparent forwarding arrow and update the
notice at the other end. It declines a wrapper that transforms arguments.
The Rust reading example separates a measured zero from a missing value.
The CI operation follows a peer already present in both trigger lists and
a standalone `python -m pytest -q` command. It can require a prior export
with `requiring executable OZMA_CHROMIUM`. `Watch supplied files on push
and pull_request.` includes every supplied path, including the workflow.

The [Studio plan](../evaluation/repository_coding/transfer/studio-scenes.json)
uses the HTML and click instructions together. The editor selects static
HTML IDs in the [parsed document](https://docs.rs/tree-sitter-html/latest/tree_sitter_html/),
escapes supplied text and declines nested markup or conflicting accessible
names. The click operation expects a direct DOM id lookup or a local
arrow function that delegates to `document.getElementById`. It needs a
block handler with a single top-level try, a literal failure message and
an immediate return in the catch. Success has to reach the end of the
handler. Preview the whole plan together. The reviewed write command
still handles one file at a time.

The [pointer plan](../evaluation/repository_coding/transfer/studio-drag.json)
addresses a different JavaScript pattern. The first step checks object
identity on entry to the function that iterates over the array. The
second follows direct pointer handlers on a DOM element. It needs a
fresh interaction object, a shallow backup on selection, a preview
using `Object.assign` and a loop that formats one to sixteen numeric
fields with `toFixed`. The loop must use literal keys and a simple
element ID prefix. Cancellation must already reset the object and
redraw. The editor captures the original input strings on the first
move and restores each only if its value still equals the formatted
preview. A manual edit to that very same string is indistinguishable.
Either instruction accepts an optional `because "Comment."` ending.
Use `--explain` to inspect the inferred keys, precision and storage.
Review and run your own browser tests before accepting a proposal.

The [workflow editor](../runners/coding/src/operations/lists.rs) accepts
one star inside a filename with a literal prefix and suffix. The pattern
is a string in the workflow. It never expands the set of files Ocelot can
read or edit. Each trigger needs one copy of the specified preceding path.
Use `In workflow named "Android E2E".` to disambiguate workflows.

The [counter editor](../runners/coding/src/operations/counters.rs)
supports `maximum` or `minimum` after `+=` or `-=`. Supply a zero-initialised
Python instance field and one to 64 direct updates of the chosen kind.
It samples immediately after each of those updates. Resetting the counter
to zero leaves the statistic intact. A change through the other operator
is unsampled, even if the operand is negative. Review that assumption.

For the last two examples in the table that refer to classes, issue the
two lines together. `Gauge.current` must be traceable to a local `Meter`
constructor and `Gauge.reading(self)` must already use it. The new
`Gauge.peak()` returns `None` when the meter is absent. It preserves a
measured zero. Conflicting fields, multiple possible classes or incomplete
measurements block the patch. The agent stores the checked updates and
the accessor as separate evidence for each revision.

`Fit` accepts a top-level synchronous Python function with one return
expression and one to four positional integer inputs. Rows give the
arguments in declaration order followed by the expected return. Supply
2–32 examples and 1–32 disjoint checks. The native search sees only the
examples and uses addition, subtraction and multiplication with a size
limit of 9 and at most 100,000 candidates. It checks results and intermediate
values in the signed 64-bit range. Ambiguous examples such as zero and one
can fit the identity as well as a square. A contradictory check blocks the
patch. The current editor does not automatically start another search
after a check rejects the proposal.

The [Python resource operation](../runners/coding/src/operations/lifetime.rs)
takes a named acquisition call. It can turn one private factory into a
context manager if the visible references in the file are direct `with`
uses. It protects setup with `try` and `finally` and keeps the original
context manager inside that boundary. A separate instruction wraps direct
`with` acquisitions with `contextlib.closing`. In both forms the caller
still receives the result of `__enter__`. Use these only when the acquired
object needs a separate `close()`. Check the resource contract and look
for callers outside the file. An external caller expecting the old
factory's raw return value would break.

Use `standalone` when a file also contains compound `with` statements or
calls wrapped in other context managers. It leaves these alone. The
broader `direct` form asks for clarification when it encounters an
unsupported combination. Both require a named binding and decline to
overwrite an existing temporary or a shadowed `closing` import.

### Summarize a loop on a frozen record

If a caller needs a count and sum, look for a factory that selects a
set of positions, measures each position and advances the unit on
each pass. The editor can project the selection onto the initial unit
and use the existing fields to compute two read-only properties. It
leaves the constructor, fields and factory intact.

With a trusted SDK history in `../ozma-sdk`, run these commands from
Ocelot. They use the code before the change and two test files from
the later commit. The source checkout stays untouched.

```bash
parent=7421a91009919c402499ba5795c61c3f0daaf3fb
checks=d8e6a3f4f341772d2a09aa65a9610efb1451fe94
ticket='Predict source leaf reads and bytes for bounded sparse edits'
suite=conformance/suites/python
python -m scripts.ocelot_code --root ../ozma-sdk --revision "$parent" \
    --ticket "$ticket" --repair --python-root python --tests-at "$checks" \
    --repair-suite "$suite/test_ozmapack_layouts.py" \
    --repair-suite "$suite/test_ozmapack_sparse_leaf_estimate.py" \
    --repair-records --trial-budget 2 --explain
```

The first assertion names the fields. Another checks the length and
sum of observed reads against the same parameter. The four failing
checks reached the factory return on line 91. `--explain` shows the
two assertions, the recovered instruction and the two runs of all
12 checks. Review the diff before applying it. The repair needs
permission to read the examples, a single factory imported directly
and a request that names both quantities. The observer still needs
trusted tests and the [local test environment](#repair-a-python-expression).

To preview the same change with an explicit instruction and no test
execution, keep the shell variables above and run

```bash
python -m scripts.ocelot_code --root ../ozma-sdk --revision "$parent" \
    --ticket "$ticket" --explain \
    --instructions-file evaluation/repository_coding/transfer/leaf-intervals.txt
```

The [loop summary study](ocelot-loop-summary.md) compares the
enumerating and interval forms, including allocation costs, the
[saved result](../evaluation/reports/ocelot_transfer_20261227/worked/leaf-repair.json)
and the limits of the example.

### Repeat an edit from one line

If you have already edited one line, use the [working-file
preview](ocelot-working-example.md#try-it). For a Git checkout
at `../project` with such a change in `queue.py`, run
`python -m scripts.ocelot_code --root ../project --file queue.py --repeat-edit --explain`
from Ocelot. This prints only additional edits. If identical text in
several functions should change in only some, [choose the lines](ocelot-working-example.md#choose-which-lines-to-change)
with an answer such as `--instruction 'At lines 5, 8.'`. Include the
line already changed. To supply an example directly, use the
instructions below.

Give the editor one change in Python, JavaScript or Rust. Include the
one-based line number and both versions without indentation. Here
Ocelot carries the argument `entry` through the second edit. The
third call already specifies its own value and stays untouched.

```bash
sandbox=$(mktemp -d)
cat > "$sandbox/queue.py" <<'PY'
def first(item):
    return submit(item)

def second(entry):
    return submit(entry)

def background(entry):
    return submit(entry, urgent=False)
PY
python -m scripts.ocelot_code --root "$sandbox" --file queue.py --explain \
  --instruction 'Repeat line 2 from `return submit(item)` to `return submit(item, urgent=True)` at 2 matches.'
```

The optional count includes the example and any matches already in
the desired state. The editor must find at least two sites and make
an edit beyond the example to propose it. Check the line numbers in
`--explain` and run tests. Matching syntax cannot tell you which
queues should be urgent. See the [Ozagia session](ocelot-worked-edit.md#answer-a-question-about-scope)
for a case where Ocelot asks before editing a different expression.

### Check source limits and pointer ownership

With the SDK and Studio repositories next to Ocelot, run these previews
from the Ocelot root. They read committed files and print diffs.

```bash
plans=evaluation/repository_coding/transfer
python scripts/ocelot_code.py --root ../ozma-sdk \
  --revision eeacc3a1f8b622d1b33d05ac79583bd08b921ce2 \
  --ticket 'Enforce source decoding and existing tail limits on bounded OzmaPack appends' \
  --instructions-file "$plans/sdk-limits-message.txt" --explain
python scripts/ocelot_code.py --root ../ozmastudio \
  --revision d95aa38a6561f064ea1bacdba1b0de3108298541 \
  --ticket 'Keep Studio camera and landmark drags bound to the initiating pointer' \
  --instructions-file "$plans/studio-owner.txt" --explain
```

For the [Python instruction](../evaluation/repository_coding/transfer/sdk-limits-message.txt),
`Bound append as bounded_append in Workspace` names the original method,
the new API and the class. A JSON argument to `using` supplies the rest.

| Key | What to give the editor |
| --- | --- |
| `via`, `edges`, `leaf_bytes` | A fresh private worker name and two new required keyword arguments |
| `invalid` | The error for a negative or non-integer allowance |
| `local`, `local_error` | The message identifying the existing locality check and optional wording for the copied check |
| `slot` | A method on the instance and its positional arguments from the entry point |
| `inspection` | The checked function, positions of its limit and discarded cost, and the flag to enable |
| `tail` | The method called by the final return |
| `read` | A local reader in another method, size and height positions and two errors |

Positions start at one. Inspect the reported call, ceiling, result
position and read sites. The [reader](../runners/coding/src/operations/bounded/reader.rs)
assumes a zero height denotes a leaf. It recognizes a local
callback that checks child slots before decoding and subtracts the
actual count afterwards. Verify that the chosen callback and cost
positions have those meanings. The proposal covers direct reads in
the tail and deducts the cost of inspection first. Both spend from
the same edge budget. It places no bound on total storage or I/O.

For JavaScript the [instruction](../evaluation/repository_coding/transfer/studio-owner.txt)
names a state variable, DOM element and fresh property. Ocelot expects
four direct handlers. Pointer capture must immediately precede a state
assignment. Both release and cancellation must end by clearing the
state. The new shared cancellation handler also runs on capture loss.
Check that a later event cannot undo a committed edit, and that another
pointer cannot take over a drag.

The [replay](../evaluation/repository_coding/transfer/README.md#recheck-the-next-41-subjects-and-two-guided-edits)
uses a disposable browser and isolated Python suites. Neither editor
output matched the reference bytes. [Additional checks](ocelot-instruction-cost.md#after-opening-the-production-files)
exposed SDK diagnostic differences that the feature tests missed.

### Change text on a Python call

Name the keyword, call, containing function and new text. For
example, suppose `banner` returns the result of
`display(heading='Old', detail='Obsolete')`. Supply one instruction
per argument.

```text
Set heading on display in banner to "Ready for collection".
Set detail on display in banner to "Collect your order at reception.".
```

Use the full spelling of a dotted call such as `ui.display`. Add
`In file declaring <helper>.` before the first line when a second
module defines the same function and call. You can also name a path
with `In <path>`. Select a unique call in the named function body.
Calls inside a nested definition, lambda or comprehension are outside
that scope. The keyword must already exist. A dynamic value, keyword
unpacking or multiple matching calls requires clarification.

Use backticks around text containing double quotes. Ocelot writes
the requested text as data, escaping the delimiter and backslashes.
It accepts ordinary strings and adjacent literals, including
parenthesized strings. It leaves equal text alone. When the keyword
starts its own line it can wrap longer wording at spaces. Run
`--explain` to see the keyword line and the number of literal segments
in the source read by each step.

In [the Ozagia replay](ocelot-other-files.md#try-the-wording-change)
the request supplied every word. It was longer than the added code.
Check each route that presents the text, even when the existing
tests pass.

### Share a checked helper between Python modules

Use the [cache comparison plan](../evaluation/repository_coding/repair/sdk-cache.json)
at the parent of SDK change `497a5919`. From the Ocelot root, with an SDK
clone next to it, preview the two existing production files.

```bash
python scripts/ocelot_code.py --root ../ozma-sdk \
  --revision 4d487926d7bf1ed1b6d592a0b8ef56e27b6c07d8 \
  --ticket 'Compare cache contexts with shared work' \
  --plan evaluation/repository_coding/repair/sdk-cache.json --explain
```

The first three operations extract a validation helper, verify the
relative import and place shared work behind two entry points. Four
worked examples specify what to validate, which row to compute, how to
reuse it and when to check the catalog. They use the names the earlier
operations actually created. The command supplies 2,390 bytes of guided
instructions. The operator author had already read the solution.

In the [separate supervised check](../evaluation/reports/ocelot_repair_20261227/sdk-guided.json),
the first result fixed one failure and kept nine passes. The renamed
version did the same. A repeated request had no remaining edits. A
missing definition, an incorrect package, a name collision and an
unknown validation message each blocked the change. This exercise
doesn't generate new files or the upstream tests. In the [subject-only
screen](../evaluation/reports/ocelot_repair_20261227/sdk-grade.json),
all 13 recent SDK subjects needed clarification.

### Add a Python regression test

Use an explicit plan when the intended change is a test. A repair search
still treats tests as read-only. For a fixture inside a sibling method
see [transaction tests](#test-rollback-after-a-failed-write). For a
class fixture, supply a module named `test_*.py`,
`*_test.py` or `tests.py` with an existing `unittest.TestCase`, a
`setUp(self)` method and a sibling test. For example, if `Orders.setUp`
assigns `self.cart` and `total(self, items)` returns its item count, the
following JSON plan specifies a check. Review the result with
`--plan plan.json` before running tests.

```json
{
  "lessons": {},
  "steps": [
    {
      "regression": "test_filled",
      "in": "Orders",
      "using": {
        "checks": [
          {"method": "total", "args": [{"fixture": "cart"}], "expect": {".": 1}}
        ]
      }
    }
  ]
}
```

Each call needs an expected result. Use `.` for the return value or a
field path such as `rows[-1].quantity`. Values include integers, Boolean
values, null, strings, lists and printable ASCII written as
`{"bytes": "cat"}`. The [SDK example](../evaluation/repository_coding/transfer/sdk-test.json)
also updates a record in a fixture mapping with `dataclasses.replace`.
It builds a callable from a factory in a module the test already
imports. Its callbacks check membership, look up a key or select a field
from a helper's result. Positional callback arguments come from the
class declaration.

### Test rollback after a failed write

Start from a sibling test that opens a store and writes one initial
record inside a transaction. Give the editor the new inputs and the
state you expect to survive. This [plan](../evaluation/repository_coding/transfer/rollback.json)
also corrects a comment that suggested every refusal would happen
before the first write. Try it on the SDK parent from the Ocelot root.

```bash
python -m scripts.ocelot_code --root ../ozma-sdk \
    --revision acc67146540520db7cd6c455542395a512f127c0 \
    --ticket 'Verify batch rollback after a sparse edit stores a leaf and exceeds its block limit' \
    --plan evaluation/repository_coding/transfer/rollback.json --explain
```

To request only the test, remove the first string from `steps` in
a copy of the plan. Discovery follows the import and checks the
method signatures even if the implementation stays unchanged. You can
[replay either plan](../evaluation/repository_coding/transfer/README.md#replay-each-plan-on-two-files)
from a saved session. Review the diff before running the test. The
command previews the change.

The `rollback` object names a sibling in `from`, extra arguments for
the seed write in `seed`, and arguments for another write in `stage`.
The editor reuses the first record's key and revision for the call
named by `reject`. Supply remaining arguments in `args` and `kwargs`
and optionally name a class dictionary in `using`. `raises` specifies
an exception type and the exact message. Check the `pending` mapping
at the point of failure and the original version after `reopen`.
The [worked comparison](ocelot-rollback-test.md#results) covers
optional SQLite checks, final verification and the supported setup.

The planner checks fixture and method bindings and rejects conflicting
test names. It cannot infer the correct expected values, guarantee that
an imported factory exists or prove that a generated test will detect
the intended fault. Run the resulting test and a negative control.
Only execute trusted local code.

### Preview the SDK and Studio plans

From the Ocelot root, use local histories that contain both commits and
their parents. The commands pass just the subject and the reviewed plan
to the editor. They leave both checkouts alone.

```bash
plans=evaluation/repository_coding/transfer
python scripts/ocelot_code.py --root ../ozma-sdk --revision b05c3bd4 \
  --ticket "$(git -C ../ozma-sdk log -1 --format=%s 83fbca94)" \
  --plan "$plans/sdk-test.json"
python scripts/ocelot_code.py --root ../ozmastudio --revision 834a5dec \
  --ticket "$(git -C ../ozmastudio log -1 --format=%s 805e3949)" \
  --plan "$plans/studio-scenes.json"
```

Expect a new test in the SDK's `Recovery` class and changes to the
Studio page and event handler. Each plan supplies 554 bytes of
instructions after serialization. The SDK plan gives all six expected
values. The Studio plan gives the wording and specifies the behaviors
on success and failure. The [separate checks](ocelot-coding-transfer.md#m-check-whether-the-instructions-affect-the-result)
change each expectation or remove one effect at a time. Run the
[replays](../evaluation/repository_coding/transfer/README.md#supervised-sdk-test)
for the actual SDK and browser checks. A preview only produces a diff.

### Check a changing value and a cancelled preview

The SDK command runs three trusted tests from local Git history. Inspect
them first. The subject and the observations from the tests are all the
editor gets besides the eligible parent files. The Studio command
previews two changes from a plan and runs no browser code.

```bash
(
  set -eu
  folder=$(mktemp -d)
  trap 'rm -rf -- "$folder"' EXIT
  args=()
  for module in staging_divergence staging_maximum layouts; do
    file=test_ozmapack_$module.py
    git -C ../ozma-sdk show "e504a658:conformance/suites/python/$file" > "$folder/$file"
    args+=(--repair-test-file "$folder/$file")
  done
  python scripts/ocelot_code.py --root ../ozma-sdk --revision 63a2cc34 \
    --ticket "$(git -C ../ozma-sdk log -1 --format=%s e504a658)" \
    --repair --python-root python --explain "${args[@]}" \
    --repair-test test_ozmapack_staging_divergence.Divergence.test_same_handle_same_head_serial_advance \
    --repair-test test_ozmapack_staging_maximum.MaximumStaging.test_empty_rotation_alone \
    --repair-test test_ozmapack_layouts.Layouts.test_empty_ranges_do_not_load_blocks
  python scripts/ocelot_code.py --root ../ozmastudio --revision 202f8f25 \
    --ticket "$(git -C ../ozmastudio log -1 --format=%s d95aa38a)" \
    --plan evaluation/repository_coding/transfer/studio-drag.json --explain
)
```

Look for `initial_serial` in the Python diff and the identity check and
field restoration in JavaScript. Both examples are development cases.
The [independent checks](../evaluation/repository_coding/transfer/README.md#next-51-sdk-and-studio-subjects)
also run the remaining upstream Python methods and Firefox with WebGL.

### Run the tests in supplied files

Use `--repair-suite` once per trusted external unittest file. The
following SDK example replaces the method list above. Inspect the
files and the committed code before executing them. Run from the
Ocelot root with the editor and Python substrate built.

```bash
review=$(mktemp -d)
repair=()
verify=()
for name in staging_divergence staging_maximum layouts; do
  file=test_ozmapack_$name.py
  git -C ../ozma-sdk show "e504a658:conformance/suites/python/$file" > "$review/$file"
  repair+=(--repair-suite "$review/$file")
  verify+=(--verify-suite "$review/$file")
done
python scripts/ocelot_code.py --root ../ozma-sdk --revision 63a2cc34 \
  --ticket "$(git -C ../ozma-sdk log -1 --format=%s e504a658)" \
  --repair --python-root python "${repair[@]}" --explain --json \
  --save-session "$review/first" > "$review/proposal.json"
python -c 'import json, sys; print(json.load(sys.stdin)["patch"])' < "$review/proposal.json"
```

Read the patch. To check it again from the saved session, continue in
the same Bash shell. This example repeats the same 22 checks. Use
other reviewed files for independent evidence.

```bash
id=$(python -c 'import json, sys; print(json.load(sys.stdin)["request_id"])' < "$review/proposal.json")
python scripts/ocelot_code.py --root ../ozma-sdk --python-root python \
  --load-session "$review/first" --record-checks "$id" --proposal-json "$review/proposal.json" \
  "${verify[@]}" --save-session "$review/verified" > "$review/result.json"
python -c 'import json, sys; d=json.load(sys.stdin); print(d["status"], d["fixed"], d["preserved"])' \
  < "$review/result.json"
```

Expect `improved`, one fixed method and 21 preserved. The original
checkout stays unchanged. The private directory holds two checkpoints,
the test modules and both JSON responses.

* Use self-contained top-level modules with distinct names outside the
  committed import tree. The combined limit is 4 MiB. There is no
  directory discovery. Each file must contribute at least one method.
  Ocelot collects up to 128 `test*` methods on local `unittest.TestCase`
  classes, including inherited methods. Imported classes are ignored.
  Functions written only for pytest are outside this selection.
* Methods run together in a fresh interpreter for each snapshot. Module
  and class fixtures run once per suite group. Coverage includes method
  setup and teardown. Shared fixtures run outside individual method
  traces. Module `load_tests` hooks, skips, expected failures, incomplete
  results or a changing method inventory prevent a successful check.
* Use the named options for subsets, cheap initial tests with
  `--repair-control` or tests already in the committed source. Choose
  one mode per run. In Python use `domains.repository_checks.suite_checks`
  and pass `suite_files=` to `verify_proposal`. The [timing comparison](ocelot-suite-observation.md)
  covers CPython 3.14. On older systems without `sys.monitoring` the
  fallback tracer can exceed the four-second CPU budget.

### Run a pytest file

From the Ocelot root, inspect the Ozagia file and the committed sources
first. This command runs trusted local code. It takes the subject and
one file with 15 tests. It needs no wrapper around `tmp_path`,
`capsys` or `monkeypatch`.

```bash
(
  set -eu
  folder=$(mktemp -d)
  trap 'rm -rf -- "$folder"' EXIT
  git -C ../ozagia show 65b8a906:tests/test_portfolio.py > "$folder/test_portfolio.py"
  python scripts/ocelot_code.py --root ../ozagia --revision 9a9508e7 \
    --ticket "$(git -C ../ozagia log -1 --format=%s 65b8a906)" \
    --repair --python-root src --repair-pytest "$folder/test_portfolio.py" --explain
)
```

Expect a change to the edge filter in `_cycles`, one original
failure and two successful runs of the chosen edit. To review a saved
proposal, use `--verify-pytest FILE.py` in the [preceding workflow](#run-the-tests-in-supplied-files).
Both file flags are repeatable. For Python use
`domains.repository_pytest.pytest_checks` and `verify_proposal` with
`pytest_files=`.

* Use the same Linux and Bubblewrap environment as for named tests.
  This mode also needs a compatible local installation of pytest in the
  Python environment running the CLI. The [measured run](ocelot-sibling-repairs.md#ozagia-portfolio-result)
  used pytest 9.0.2 with CPython 3.14.10. The guest receives the Python
  sources of pytest, pluggy, iniconfig, packaging and Pygments.
  The observer includes those bytes in the suite identity and does
  not install packages or mount the host's site directory.
* Files use their basenames. Keep them distinct from existing top-level
  modules. Project configuration, automatic plugin loading and
  `conftest.py` are disabled. Put any extra fixtures in the selected
  files. Project dependencies outside the staged sources and standard
  library can prevent collection.
* Supply 1–128 cases in total after parametrization. A skipped or
  expected failure, a fixture error or a change to the collected cases
  prevents a successful observation. Only a failure during a test call
  can serve as a reproducer.

### Repair more than one executed statement

With `--repair` use a title such as `labels: codes must match in full`.
Ocelot looks for one `labels.py` and direct calls to `match` on
`CODE_RE` and names ending in `_CODE_RE`. Use a relative path with
the extension if there are two modules with the same name. Keep
`import re` and the anchored patterns at module level. Each
`re.compile` needs a single plain or raw string with `^` and `$`.
The editor declines aliases, flags, alternation, additional arguments,
unfamiliar uses and groups over 16 patterns or 32 substitutions.

Without tests you get a preview. With tests a failed check must reach
at least one of the selected calls. All the bound callers in the
module change together. Read `--explain` for the coverage at each
site. Check especially the callers outside the failing execution.

For a preloaded constant try `Align the page labels` with a trusted
failing test such as `test_page_labels_are_aligned`. The assertion
should report the actual ordered lengths, for example
`All rows must have equal lengths, got: [2, 4, 2]`. The name and
all the lengths must match a single constant like `PAGE_LABELS`.
Use a plain list or tuple of 3–64 strings with no escapes. The editor
can trim up to eight trailing spaces from one longer row. This uses
Python character counts. Without the diagnostic it cannot infer
the desired padding. [Run both examples](ocelot-other-files.md#try-the-two-examples).

### Compare a failing record with a trusted test

For a validator that rejects an updated record, try the following
from Ocelot with the trusted OzmaOS history. The Git source and test
revisions can differ. The command shows a proposed diff and an
explanation. It leaves both repositories unchanged.

```bash
(
  set -eu
  repo=../ozmaos
  tests=3f493b0b98fe2fe43ef3007046b9d6304da461b8
  python -m scripts.ocelot_code --root "$repo" \
    --revision "$(git -C "$repo" rev-parse "$tests^")" \
    --ticket "$(git -C "$repo" log -1 --format=%s "$tests")" \
    --repair --python-root scripts --tests-at "$tests" \
    --repair-suite scripts/test_validate_windows_service_scm_report.py \
    --repair-records --explain
)
```

The [measured result](ocelot-sibling-repairs.md#development-results-on-report-fields)
matched one differing field after nine others agreed. Check the
example location, the reached comparison and the rejection line.
Only one token in a split string changed. All 46 methods passed on
both candidate runs.

* `--tests-at REV` reads the named trusted unittest or pytest files
  from one commit in `--root`. Use repository-relative paths. If a
  selected test is also tracked directly in the Python import root,
  the CLI separates that test from the implementation inventory.
  Its filename must start with `test_`, end with `_test.py` or be
  `test.py` or `tests.py`. Avoid naming it with `--file`. The JSON
  reports `test_commit`, `test_files` and `separated_tests`. For a
  [review after restart](#run-the-tests-in-supplied-files), repeat
  `--tests-at` and use the same paths with `--verify-suite` or
  `--verify-pytest`. Without `--tests-at`, the CLI reads local test files.
* `--repair-records` lets the editor parse the trusted files supplied
  via `--repair-suite` or `--repair-pytest`. In Python, set `records=True`
  on `suite_checks` or `pytest_checks`. This selects only record edits.
  Ordinarily the observer reports outcomes, traces and diagnostics
  without passing the separately staged files to the editor.
  A missing attribute on a frozen record can also lead to a
  [pair of derived properties](#summarize-a-loop-on-a-frozen-record).
* Look for a simple rejection raising `ValueError` or `AssertionError`,
  with direct `get` or subscript reads from the same name. A literal
  dictionary must match at least two other string or integer fields.
  A direct comparison permits one plain ASCII string edit. Escaped
  strings, computed keys and changes across two tokens are outside
  this operation. A later comparison reached by a failing trace
  rules the edit out. The editor reads at most 512 eligible example
  records within the 4 MiB suite limit.
* For repeated records, the editor may instead ask whether a value
  should vary by identity and be a positive integer. Review the
  proposed relationship before answering. The [worked clarification](ocelot-linked-fields.md#repeat-the-example)
  uses one 54-byte answer to bind two inputs to six destinations.

### Follow a sequence of failed comparisons

Some readers stop at the first mismatch. With `--repair-records` the
editor can now trace a partially successful candidate to find the next
comparison. [Try the three-step OzmaOS example](ocelot-other-files.md#try-the-three-comparisons).

* Put the literal records under unique dictionary keys in one test
  fixture builder. Each step must identify a single equality tested
  by a local function of the form `if not ok: raise ValueError(message)`.
  At least one failing stack must connect the caller and the raise.
  Every remaining failing test must reach the edited line and the raise.
* A set can gain one missing member if two other fields agree. An
  ordered list inside a compared dictionary can gain one member if
  the other fields agree and old items retain their order. A record
  can change one scalar field to a new name and string value if the
  names share a prefix before the underscore and three other fields
  agree. Only simple literal values qualify.
* A partial result is useful only when the remaining failures are a
  strict subset of the previous failures. The editor can extend the
  patch at up to four different comparisons in one production function.
  Every trial runs the full suite. Budget for one trial per edit plus
  an independent confirmation of the final version. A budget of four
  sufficed for the worked example.

### Extract a method and share a write path

Use `Extract tail at total as _price in Packing.ship.` to move a suffix
of an ordinary Python method behind a helper. The editor calculates
which values the helper needs. It checks the call and interface again
after all later instructions. A plan can also add a versioned state
transition through an existing reader and shared writer.

[Run the complete example](ocelot-method-extraction.md#try-the-compact-plan)
with [the short plan](../evaluation/repository_coding/transfer/sdk-history-compact.json).
The [operation guide](ocelot-method-extraction.md#how-to-adapt-the-instructions)
explains how to project an extra index, follow an existing key order,
choose a fallback and specify how each writer input changes.

### Describe just the additions

For a change to a Python sequence, suite or sum, name a function and a
single existing item, call or term. Each step finds its own anchor.
Keep the rest of the source out of the instruction. This SDK example
admits a new field, checks the allowed range and includes the value in
service time.

```bash
python scripts/ocelot_code.py --root ../ozma-sdk --revision bc761cd5 \
  --ticket 'Include calibrated execution overhead in inference service time' \
  --plan evaluation/repository_coding/transfer/sdk-overhead.json
```

The [plan](../evaluation/repository_coding/transfer/sdk-overhead.json)
contains these four instructions.

```text
In file declaring materialize and _rank.
Insert item overhead_ms after hops in materialize.
Insert call `_n(row.get('overhead_ms', 0), 3600000)` after `_n(row["tokens_s"], MAX, 1)` in materialize varying row.
Insert term `row.get('overhead_ms', 0)` after `row["ttft_ms"]` in _rank varying row.
```

* `Insert item` accepts identifier-shaped strings in a list or tuple of
  plain strings. It uses the anchor's quote style.
* `Insert call` needs a call on its own line. `Insert term` needs a
  direct operand of `+`. For a term use a call, attribute or subscript.
  Match the existing literal text, including its quotes.
* `varying row` binds the same placeholder on both sides of one
  instruction. Here it finds `o` in one function and `offer` in the
  other. Separate multiple placeholders with `and`. Omit `varying` for
  exact names. The editor rechecks the bindings on the finished source.

An adjacent match counts as complete. Multiple anchors, an existing
addition elsewhere among its peers or a conflict over a newly used key
can stop the entire plan. These are local syntax checks. Verify the
runtime behavior, especially the order of side effects and the meaning
of `+`. The [SDK replay](ocelot-coding-transfer.md#results-on-the-sdk-routing-change)
checks the three effects separately. The ticket alone gave no patch.

### Repair a lost status argument

When the expected notice already exists, supply observations at each
callback boundary. Each Boolean records whether the flag was true at
the sender, at a forwarding arrow if present, and at the renderer, in
that order. For example, a 403 reaches the sender but disappears before
the renderer. A 404 leaves the flag off throughout.

```python
import hashlib
import json

# `source` contains the unmodified bytes of the file that failed.
report = {
    "notice": "Access to linked values was denied.",
    "source_sha256": hashlib.sha256(source).hexdigest(),
    "observations": [
        {"status": 403, "flags": [True, False], "text": ""},
        {"status": 404, "flags": [False, False], "text": ""},
    ],
}
request = f"Repair HTTP 403 in refresh from `{json.dumps(report)}`."
result = agent.propose_code_change(request, {"suite.js": source.decode()})
```

Provide two to 32 observations including a different status as a negative
control. The editor requires an empty notice and one consistent point of
loss. It derives one missing argument from the source and rechecks the
completed callback path. A conflicting control, changed source, second
gap or reassigned binding blocks the edit. The report is supplied evidence.
Ocelot does not instrument an arbitrary application or run it for you.

## Teach a sequence of statements

A JSON plan groups worked examples under `lessons` and instructions under
`steps`. You can give the operations in order or ask for a named result.
The same `--plan` file works with `--file` or `--ticket`.
In this example, the first lesson learns which names change across two
examples. The second uses the name the first lesson found. Run this
after building the editor.

```bash
work=$(mktemp -d)
printf 'def send(key):\n    entry = fetch(key)\n    report()\n' > "$work/send.py"
cat > "$work/plan.json" <<'JSON'
{
  "lessons": {
    "measure": {
      "language": "python",
      "before": "row = fetch(index)",
      "after": "row = fetch(index)\nsize = len(row)",
      "also": {
        "before": "data = fetch(name)",
        "after": "data = fetch(name)\nsize = len(data)"
      },
      "exclude": ["row = fetch(None)"]
    },
    "publish": {
      "language": "python",
      "before": "report()",
      "after": "report(value, length)",
      "inputs": {"value": "measure.row", "length": "measure.size"}
    }
  },
  "steps": ["Achieve publish in send."]
}
JSON
python scripts/ocelot_code.py --root "$work" --file send.py --plan "$work/plan.json" --explain
```

The diff should contain `size = len(entry)` and `report(entry, size)`.
The schedule on standard error shows how Ocelot got there.

```text
  1. send.py  Apply measure in send.
  2. send.py  Apply publish in send.  [requires 1]
```

The second lesson can only get `measure.row` and `measure.size` from a
single preceding site in this file. Ocelot repeats the lookup on the
final source. This checks the identifier spelling at both sites. The
instructor still needs to establish that the first statement runs before
the second and that both refer to the same value at runtime.

| To do this | Supply |
| --- | --- |
| Select a file by its declarations | `In file declaring exercise and check_events.` |
| Derive the prerequisites for one result in a function | `Achieve publish in send.` |
| Derive a shared plan anywhere in the selected file | `Achieve forward and write.` |
| Restrict evaluation to one named function and exclude nested functions | `Apply measure in send.` |
| Match once anywhere in the file, including an anonymous callback | `Adapt measure.` |
| Pick one binding from the choices after an ambiguous match | `Adapt measure where row is entry.` |
| Require an exact count including completed sites | `Adapt measure to 2 matches.` |
| Add a Python keyword with a constant default | `Add keyword layout default 'stream' to put.` |
| Append a JavaScript parameter | `Add parameter preference to layoutChoice.` |

The last two operations change only the declaration. Specify the uses
and callers separately. The plan can cite a parameter as `put.layout`.
Use `Adapt` inside an explicit file scope for repository searches.
An ambiguous request can display up to eight unique identifier choices.
The line number helps review the suggestion. The instruction matches
the captured name, including after a line moves.

* Choose `python`, `javascript` or `rust`. Give 1–16 statements per side
  in at most 48 lines. Omit comments. A plain triple-quoted multiline
  Python string is allowed only in `before` with explicit slots. Include
  its exact content and indentation. Keep multiline strings out of
  `after` and paired demonstrations. The JSON file can be up to 64 KiB. Its compact
  instructions still need to fit in 16 KiB and 64 lines.
* Use `"scope": "top_level"` for a file setup lesson. With `Adapt setup.`
  or `Achieve setup.` the editor checks only direct children of the
  source file, including when it checks the result and any exclusions.
  The default `"any"` allows nested matches. A function-specific request
  conflicts with a top-level lesson. For Python, the editor also checks
  simple import bindings and refuses to drop a top-level binding whose
  name still occurs outside the match. This check is conservative. A
  local variable of the same name can cause a refusal. Dynamic lookups
  and references in other files still need review.
* Use `also` for consistent identifier renaming across two examples.
  Operators, literals and field names stay fixed. Alternatively, use
  `vary` to specify variable names and `carry` for a subtree that occurs
  once on each side. For example, `"carry":{"payload":"dictionary"}`
  lets `emit(payload)` match `emit({'rows': body})`. The matched dictionary
  stays byte-for-byte intact. The [matcher](../runners/coding/src/operations/blocks.rs)
  lists the allowed node types.
* A `block` marker in Python takes the place of a suite and must keep
  its indentation. Use `{ work; }` with `"carry":{"work":"block"}` for
  Rust or `"carry":{"work":"statement_block"}` for JavaScript. Only
  identifiers can be used as `inputs` of other lessons. A new helper
  exposes its name. Its local declarations stay inside it. Inspect
  [the Rust example](../evaluation/repository_coding/pilot/remaining/document-deltas.json)
  for two helpers connected to three changes at their call sites.
* A match that would edit an `exclude` snippet blocks the rule. Check
  the emitted diff for name conflicts and unintended behavior. The
  parser checks source structure and simple reachability. It cannot
  prove runtime correctness or check every language rule.

### How goal planning works

The [planner](../runners/coding/src/evidence/goals.rs) follows the declared
`inputs` backwards and schedules each required block lesson once per
`Achieve` instruction. Use `and` for results that share a prerequisite.
All derived steps inherit the same function or selected file. Without
a function, select a single file first. Parameter additions still need
an earlier explicit instruction. A missing, cyclic or ambiguous dependency
blocks the proposal. Only supply lessons the request will use. The limit
is 64 editing operations after expansion.

When another edit changes the body a lesson tried to preserve, Ocelot
can move that lesson later within the same goal. It stops before the
first consumer of the lesson. It tries once from the original files,
requires identical output bytes and repeats every structural check.
This does not retry a failed behavioral test. Use ordered `Apply` or
`Adapt` steps for a fixed sequence, different function scopes, explicit
match counts or binding choices. The [goal trial](ocelot-coding-pilot.md#can-ocelot-plan-the-steps)
includes both the first failed schedules and the repair.

An example can contain `return`, `break` or `continue` without the
enclosing code. For Python and JavaScript the editor checks the actual
destination in the selected file, including the final revision. A
file-level `raise` or `throw` blocks a later direct statement. The body
of a named function can still be previewed independently of module
startup. Check that callers can load and reach it in the real program.

For a real example, this command previews four linked changes without
reading the Ozagia working tree.

```bash
python scripts/ocelot_code.py --root ../ozagia --revision 15d0c7eaa \
  --ticket 'Report per-round fleet and event projection metrics and check sequence continuity.' \
  --plan evaluation/repository_coding/pilot/linked/projection-metrics.json
```

The [other four plans](../evaluation/repository_coding/pilot/linked)
show how to teach a browser fallback, workspace restore, paged storage
and a bounded verification display. These examples include substantial
implementation guidance. The [results](ocelot-coding-pilot.md) record
what happened when we removed that guidance.

## Teach an integer condition

Use a `guards` entry when you know where a decision belongs and have
examples of both outcomes. This Python example learns a shipping limit
and applies it to a variable named `weight`. It only previews the change.

```bash
work=$(mktemp -d)
printf 'def label(weight):\n    ship(weight)\n' > "$work/box.py"
cat > "$work/limit.json" <<'JSON'
{
  "lessons": {
    "limit": {
      "language": "python",
      "before": "ship(x)",
      "after": "if fits(x):\n    ship(x)",
      "vary": ["x"],
      "guards": {
        "fits": {
          "examples": [[4, 1], [6, 0], [5, 0]],
          "checks": [[0, 1], [7, 0]]
        }
      }
    }
  },
  "steps": ["Achieve limit in label."]
}
JSON
python scripts/ocelot_code.py --root "$work" --file box.py --plan "$work/limit.json" --explain
```

The explanation gives `x <= 4` in the example. The patch uses
`if (weight <= 4):`. Remove `[5, 0]` from the examples and repeat the
command. Both 4 and 5 fit as the maximum, so the editor asks whether
`[5]` should pass. No patch is available until the ambiguity is resolved.

- Each row gives the arguments in call order and a final `1` for accept
  or `0` for reject. Supply 2–32 examples covering both outcomes and
  1–32 separate checks. Every input tuple must be distinct. The checks
  can veto a rule. Only the examples choose it.
- Give each guard a new name. Use it exactly once as a direct call in
  an `if` or `elif` condition in `after`. Use one to four distinct plain
  identifiers per call, on one line, with at most four guards per lesson.
  Use explicit slots where needed. Omit `also` and keep carried subtrees
  out of guard arguments.
- The [Rust search](../runners/coding/src/operations/guards.rs) tries
  one-sided bounds, signed differences between disjoint groups and
  the spread between readings. It can use a subset of the columns.
  All the comparisons in one rule share one threshold. The editor
  requires a single relation and a single integer threshold. On a tie,
  it looks for an input one unit away from an example that would
  distinguish the alternatives.
- The editor parses its comparisons and rechecks every supplied row
  using signed 64-bit arithmetic. It also rematches the final source.
  Verify that runtime values are integers and that the variables
  describe the intended observations. The editor cannot infer those
  facts or choose the surrounding control flow from the rows.

For an example with four conditions, inspect the
[playback lesson](../evaluation/repository_coding/pilot/repair/playback-lifecycle.json)
and [how it was tested](ocelot-coding-pilot.md#which-conditions-did-ocelot-infer).

## Review, reuse and test

A proposal records structural evidence and any supplied arithmetic
checks. Test it separately in its target project. To write one file with Ozagia
installed, run the same request with `--prepare`, inspect the diff, then
repeat it with `--apply --base-sha256 <hash> --review <token>`. A reviewed
write recomputes the edit, checks the pins and records a backup. Changes
to the source or request require another review. Multi-file proposals
remain previews. The Ozagia generic dispatcher routes third-party engines
for Python. The CLI calls Ozagia's governed dispatcher directly for the
other supported formats. Graph-owned files require their native editor.

To repeat the same instructions on fresh source, pass the original
request ID to `world.replay_code_change`. To change the instructions,
pass individual lesson IDs to `world.propose_code_change`. Both kinds of
ID belong to the same world and survive saving and loading it. In this
example the second invoice uses a different variable. The third preview
uses the same demonstration in a different function and language.

```python
from substrate.world_adapter import WorldAdapter

world = WorldAdapter(seeds=())
try:
    change = world.propose_code_change(
        "Teach charge from `price(item)` to `cost(item)` varying item.\n"
        "Apply charge in invoice.",
        {"bill.py": "def invoice(order):\n    return price(order)\n"},
    )
    repeated = world.replay_code_change(
        change["request_id"],
        {"renewal.py": "def invoice(line):\n    return price(line)\n"},
    )
    print(repeated["patch"])
    other = world.propose_code_change(
        "Apply charge in quote.",
        {"web.mjs": "function quote(part) { return price(part); }\n"},
        lessons=change["lesson_ids"],
    )
    print(other["patch"])
finally:
    world.close()
```

The [replay trial](ocelot-coding-pilot.md#reusing-a-complete-request)
used a new snapshot for each preview. The editor binds the names again,
rechecks the resulting source and returns a new `request_id`. The
`replayed_from` field points back to the original request even when
repeating a replay. Neither test observations nor write approval carry
over. Check each new patch in its own project.

Only a nonempty, structurally checked proposal in which every
demonstration contributed an edit can supply a whole request. The
editor records the instruction digest and lesson count on the proposal.
Changed or incomplete references and old requests without that record
cannot be replayed as a unit. With an older checkpoint, reuse individual
lessons with the desired steps once. A new qualifying proposal gives
you a reusable request ID. The [checkpoint trial](ocelot-coding-pilot.md#what-did-the-plans-cost)
tests lesson reuse across versions.

`world.record_code_checks(change["request_id"], parent=before, candidate=after)`
takes host observations. Each contains `suite_sha256`, `sources` mapping
every input path to its SHA-256, and disjoint `passed` and `failed` lists
of named checks. Pin the same suite and check names on both revisions.
The [repository comparison](../runners/coding/src/assessment.rs)
and [learned preview rules](ocelot-check-feedback.md) report fixes,
preserved passes, regressions and remaining failures. The host is
responsible for the truth of its observations. Audit evidence grants no
permission to apply edits, adopt learned programs or roll out a worker.

For CLI replay, combine `--load-session FILE` and `--replay ID` with
one `--file` per current source. To use part of an earlier plan, combine
`--load-session FILE` with `--lesson ID` for each demonstration and supply
new instructions. To store results, supply `--load-session FILE`,
`--record-checks ID`, `--observations checks.json` and
`--save-session NEW_FILE`. The JSON object must have exactly two fields,
`parent` and `candidate`, each in the observation format above. The
command saves the comparison even on regression or incomplete results
and exits with status 2 in those cases. Check the reported status to
distinguish improvement from preservation alone.

### Verify a reviewed proposal

Use the `orders.py` repository from [the repair example](#repair-a-python-expression).
Keep the JSON response and the session private. Save them outside the
target repository. The first command reads the ticket and the source.

```bash
review=$(mktemp -d)
python scripts/ocelot_code.py --root "$lab" --repair --json \
  --ticket 'In eligible(), make the upper limit inclusive.' \
  --save-session "$review/before" > "$review/proposal.json"
python -c 'import json,sys; print(json.load(open(sys.argv[1]))["patch"])' "$review/proposal.json"
id=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["request_id"])' "$review/proposal.json")
```

Inspect the patch and trust the inputs before running the next command.
The example supplies the three named checks for the first time after
search. The same procedure works for a guided `--ticket` with a plan,
including a change to several Python files.

```bash
python scripts/ocelot_code.py --root "$lab" --load-session "$review/before" \
  --record-checks "$id" --proposal-json "$review/proposal.json" \
  --verify-test checks.Limit.test_boundary \
  --verify-test checks.Limit.test_below \
  --verify-test checks.Limit.test_above \
  --save-session "$review/checked" > "$review/result.json"
python -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["status"], r["fixed"], r["preserved"])' "$review/result.json"
```

Expect `improved`, one boundary fix and two preserved passes. The new
checkpoint retains the comparison. The original session and source stay
unchanged. The verifier checks all edited bytes against the proposal in
the saved graph before executing any test. It reads the response's
committed tree and materializes the entire proposed change in a separate
temporary directory. The JSON includes both sets of observations. A
regression or incomplete fix is recorded and returns exit code 2.

* Repeat any original `--file` restrictions. Use `--python-root src` for
  imports rooted at `src/`. Every proposed file must be Python within
  that root. Selected test modules cannot be among the edits.
* To keep new checks outside discovery, provide `--verify-test-file`
  with a trusted local file and select its methods using `--verify-test`.
  The limits and isolation are the same as for `--repair-test-file`.
  Tests already used by the search can check repeatability. Choose
  distinct cases to check behavior the proposal has never encountered.
* Use the original `--observations` form above for other languages,
  dependencies or custom test runners. A stored result only establishes
  the measured behavior of the supplied suite.

#### Verify a reviewed proposal with examples

For an ordinary Python function you can review the same proposal using
new [labelled examples](#ask-about-an-input-that-distinguishes-two-repairs).
Start from the original checkpoint. Choose inputs independently of the
search and give the expected results yourself.

```bash
cat > "$review/order-checks.json" <<'JSON'
{"function":"orders.eligible","examples":[
  {"args":[10,10],"expected":true},
  {"args":[0,10],"expected":true},
  {"args":[12,10],"expected":false}]}
JSON
python scripts/ocelot_code.py --root "$lab" --load-session "$review/before" \
  --record-checks "$id" --proposal-json "$review/proposal.json" \
  --verify-examples "$review/order-checks.json" \
  --save-session "$review/example-checked" > "$review/example-result.json"
python -c 'import json,sys; r=json.load(open(sys.argv[1])); print(r["status"], r["fixed"], r["preserved"])' "$review/example-result.json"
```

Expect `improved`, a fix for `example_0` and two preserved passes. The
verifier runs labelled cases in order on both snapshots. It ignores
unlabelled `questions`, `nearby` and `complete_pairs`. Choose one
verification format per run. To add another comparison, load the last checked session, use
the same reviewed proposal and save a new checkpoint. Repeated search
examples only measure repeatability.

### Try a verified expression on another function

Use the checked request above as one additional candidate. This example
has renamed arguments and a fresh set of checks on a new repository.
Either verified checkpoint works. Use `"$review/example-checked"` in
place of `"$review/checked"` if you ran the JSON checks.

```bash
next_repo=$(mktemp -d)
git init -q "$next_repo"
printf 'def fits(size, capacity):\n    return size < capacity\n' > "$next_repo/load.py"
git -C "$next_repo" add load.py
git -C "$next_repo" -c user.name=Example -c user.email=example@example.invalid \
    -c commit.gpgsign=false commit -qm "Reproduce a capacity error"
cat > "$review/capacity.json" <<'JSON'
{"function":"load.fits","examples":[
  {"args":[3,3],"expected":true},
  {"args":[2,3],"expected":true},
  {"args":[4,3],"expected":false}]}
JSON
python scripts/ocelot_code.py --root "$next_repo" --repair --explain \
  --ticket 'Handle a load that exactly fills the container.' \
  --load-session "$review/checked" --repair-from "$id" \
  --repair-examples "$review/capacity.json"
```

Expect `return size <= capacity`. The numeric ID selects one request in
a trusted session. It must contain a simple Python repair with a single
return, one to six ordinary parameters and all inputs used on both sides.
The editor retains the arithmetic, comparisons and Boolean operators by
argument position. It accepts small constants and excludes calls, member
access, strings in the expression, defaults and unrelated statements.
A plain docstring, comments, simple scalar annotations (`int`, `float`
or `bool`) and simple validation guards that raise are allowed. Conflicting
explicit types prevent reuse. The target keeps its original declarations
and guards. See the [two measured examples](ocelot-coding-transfer.md#additional-measurements)
for how much this helped on deliberately changed code.

An executed verification must have fixed a failure and preserved at
least one pass. Any recorded regression or incomplete comparison blocks
reuse. A caller-supplied `--observations` report alone cannot authorize
it. The target expression must be covered by both a failure and a passing
control. The old expression competes with fresh proposals. All still
need two successful checks. The `consulted_repair` field records the
requested source. Check `--explain` for an actual `verified_expression`
trial. No saved result is an instruction to write files.

## What the evaluation establishes

The [transfer comparison](ocelot-coding-transfer.md) separates first
answers on two sets of library changes from repeated work on known
tasks, algorithm exercises and instructed changes. On the first ten
library changes, two patches that passed every listed method both lost
previously working behavior. After development, five assisted changes
on that same set met the credit rule. That gain did not repeat on the
next ten. No study measured developer time saved.

The [independent repair results](ocelot-independent-repair.md#what-the-revised-editor-recovered)
separate the original submissions from subsequent development, including
the invalid controls. The earlier experiments below answer different
questions about instruction, location and reuse.

The first sample uses ten [single-file cases](../evaluation/reports/ocelot_coding_ability_20261226.json)
and a [three-file SDK case](../evaluation/reports/ocelot_coding_office_20261226.json).
The generator received original snapshots and recorded instructions. The
evaluator used temporary Git archives and separate parent controls.

| Repository and revision | Requested behavior | Parent failures fixed | Existing passes retained |
| --- | --- | ---: | ---: |
| Ozagia `565ac792` | Detect missing success and report degraded follow-up reads | 6 | 28 |
| Ozma Studio `1339f1e` | Disclose region names before export | 1 | 0 |
| Ozma SDK `ce9eed1` | Show a notice on explicit denial | 1 | 0 |
| Ozma SDK `bc39478` | Include the browser check in both workflow triggers | 2 | 1 |
| OzmaOS `8d95c10` | Opt-in execution details and private save state | 3 | 0 |
| OzmaOS `3acc4a3` | Require one record per target | 2 | 14 |
| Ozma `1a1d5e8b` | Keep the media selection visible and improve feedback | 5 | 7 |
| Ozma `a191a4a9` | Retain evidence for measured device temperature | 2 | 2 |
| Ozagia `d941ea7d` | Include reasoning cost in token reports | 1 | 7 |
| Ozagia `8f699118` | Record coordinator model turns | 1 | 0 |
| Ozma SDK `336f697` | Keep collection working and reveal mobile Undo | 3 | 2 |
| **Total across 11 instructed changes** | **88 passing checks** | **27** | **61** |

The operator author saw the first eight solutions. The two Ozagia report
cases used the parent and subject to develop the operation and the
acceptance diff to specify field names. The first three-file proposal was
pinned at `2db86019` before reading the reference patch. It passed all five
checks. A later request added explicit disclosure-state assertions. The
table counts those checks once. Six single-file proposals matched the
production source exactly, including one Rust file whose tests differed.

Removing each primary instruction separately brought back a failure in
**18 of 19** trials. Removing the Ozma format helper left a dependent
instruction unresolved. Its independent behavior went unmeasured. Check
counts include both broad browser scripts and individual assertions. They
are not independent measures of the chance of solving a ticket.

### Earlier ticket and repair results

On [eight other changes](ocelot-sibling-repairs.md#first-answers), all
first requests needed clarification even with the upstream test files.
After inspecting the changes, we added a way to [compare a failed
check with a literal record](#compare-a-failing-record-with-a-trusted-test).
It reproduced two consecutive edits to one OzmaOS validator. A third
change to the same file [needed a clarification](ocelot-linked-fields.md)
before Ocelot could match the production code.

[Eight more tasks](ocelot-other-files.md#first-answers) gave the same
first result. The full test files put every target in the first ten
leads. After inspection two new operations reproduced the Ozagia
changes to a terminal header and four identifier checks. See
[the scope and evidence](#repair-more-than-one-executed-statement).
With explicit access to trusted records Ocelot can also
[follow failures from one comparison to the next](#follow-a-sequence-of-failed-comparisons).
On one inspected OzmaOS validator all three edits were necessary.
For the third Ozagia task a [request with all three help
strings](#change-text-on-a-python-call) reproduced the production
file. Two incomplete requests passed all 20 upstream checks.

For a change that adds a method, try the [SDK history
example](ocelot-method-extraction.md#try-the-compact-plan). The editor
shares a checked write path between two methods and adapts an existing
lookup to another field. A 575-byte plan matched the production file
and passed 11 checks. Two incomplete variants passed the upstream
pair but failed separate checks. The instructor had inspected the patch.

On [51 more SDK and Studio subjects](ocelot-fresh-siblings.md), all
needed clarification. Where the input contained a changed production
file, it appeared among the first ten leads in 18 of 26 cases. After
studying two selected changes, the revised editor matched the production
file for each. The SDK example used three named checks. You can now
[supply the three test files](#run-the-tests-in-supplied-files) and
run all 22 methods. The other change needed 318 bytes of Studio
instructions. [Try both](#check-a-changing-value-and-a-cancelled-preview).

On the [latest ten library changes](ocelot-coding-transfer.md#results-on-the-next-ten),
both frozen editors found the right module ten times in a three-file
snapshot. Neither proposed a ticket-only patch. With three public checks
each proposed the same one repair. It passed all 555 methods and seven
extra probes. It differed from the reference on a malformed iterator
and earned no automatic credit. There was **no measured improvement on
new tickets**. Try a [guided SDK test or Studio change](#preview-the-sdk-and-studio-plans)
or [answer a question about an Ozagia dependency cycle](#answer-the-ozagia-cycle-question).

The [independent repair study](ocelot-independent-repair.md) used two
separate sets of ten historical Python issues. **Neither frozen editor
earned a first repair on its new set**, with or without a failing test.
Six patches passed the public check. Four broke existing checks and two
failed extra examples. After studying both sets, the revised editor
recovered 8/20 from tickets and 13/20 with a check. Those are development
results. We have no estimate of developer time saved.

In the [ten-ticket pilot](ocelot-coding-pilot.md), a relevant file appeared
in Ocelot’s first ten leads nine times. **No ticket alone produced a
patch.** With 55 worked lessons across two development groups, the editor
later passed all 68 selected checks on the ten tasks. The instructor knew
the solutions. The [comparison of plans and editors](ocelot-coding-pilot.md#how-much-did-the-editor-contribute-on-the-other-five-tickets)
shows where both needed changes. A [repeat on the merged editor](ocelot-coding-pilot.md#recheck-on-the-merged-editor)
confirmed 31 failing checks recovered and 37 existing passes preserved.
The [newer SDK example](#share-a-checked-helper-between-python-modules)
shows how much information a two-file edit still needs.

### Does the running agent find the same edits?

The [agent search trial](../evaluation/ocelot_utilisation/repository_search.json)
gave Ocelot every eligible file from the eleven pinned parents above.
With just the subjects it found a target among its leads nine times
and requested clarification eleven times. The recorded operations
with file selection removed reproduced ten prior edits byte for byte.
The SDK workflow request was ambiguous. After seeing that failure we
supplied the workflow name as shown above. That extra instruction
reproduced the eleventh edit.

At `bd43a0bc`, the evaluator restarted the agent before each answer.
All eleven searches retained their source digests and ranked leads. All
twelve answers remained linked to the original questions after another
restart. Replaying the ten guided plans and the additional scoped
plan on the files they selected reproduced each patch. Repeating each
plan on its own output made no further change. This trial measures
search, persistence and repeatability on known examples. It did not
rerun the 88 checks or measure independent task completion. Reproduce
it with all five sibling histories present.

```bash
PYTHONPATH=.:runners/dsl/python python evaluation/repository_coding/agent_discovery.py \
  --report /tmp/ocelot-agent-search.json
```

### Can an observed failure guide a repair?

In the [SDK repair trial](../evaluation/ocelot_utilisation/status_repair.json),
we separately removed the argument at the sender and at the renderer
in the same working SDK revision. Chromium recorded the flag and notice
for 403, 404 and 503 using intercepted requests. Both faults broke the
unmodified upstream browser test. Given the file, handler, expected
notice, status and observations, Ocelot restored the exact original
bytes in both cases. The same test then passed without instrumentation.
After restart each plan repeated without a second edit and rejected an
unrelated one-line change. These are injected faults in one known case.

Run from the Ocelot root with the trusted sibling SDK history, Playwright
and Chromium available. Set `OZMA_CHROMIUM` for a non-default executable.

```bash
PYTHONPATH=.:runners/dsl/python python evaluation/repository_coding/status_repair.py \
  --report /tmp/ocelot-status-repair.json
```

### Can the editor handle newer changes?

We selected [two more requests](../evaluation/ocelot_utilisation/transfer_baseline.json)
after inspecting new sibling commits. Both guided requests initially
stopped without a patch. We added the counter and workflow operations
above and [repeated the original inputs](../evaluation/ocelot_utilisation/later_changes.json)
at `6ffbfac4`. Both commit subjects still needed clarification. A further
run at `bd43a0bc` saved the questions and loaded each before supplying
the instructions. Both proposals and all outcomes stayed the same. The
workflow suite digest changed because it includes the evaluator itself.

| Parent search | Result with instructions |
| --- | --- |
| Ozma `7a8828e7`, 2,474 files, target first | Added eight entries to each Android trigger list. Both ordered lists and all other settings matched. The workflow matched `ba71ceb9` byte for byte. No Android job ran. |
| SDK `16f06bc0`, 952 files, target fifth | Fixed the one failing lifetime peak test and preserved 70 passing checks. The historical source at `04842cb` passed the same 71. The proposed production edit differs in initialiser placement, a local name and documentation. |

Each case recovered its evidence after restart, reproduced the patch on
the parent, proposed no further change on the result and declined a
second matching target. The instructor supplied the eight patterns and
named the fields, classes, update operation and adjacent method. These
are development cases. The SDK proposal covers only the implementation.
The tests came from the historical commit.

Run with the trusted Ozma and SDK histories, PyYAML and pytest installed.

```bash
PYTHONPATH=.:runners/dsl/python python evaluation/repository_coding/later_changes.py \
  --report /tmp/ocelot-later-changes.json
```

### Can a setup edit transfer between files?

In the [checkout trial](../evaluation/reports/ocelot_coding_checkout_transfer_20261226.json)
Ocelot reproduced six worked edits exactly. The evaluator read both
sides of each change to teach those six examples. It then used the
`enriched_hvpt_accept.py` example with two literal quote spellings to
propose a change in 77 other scripts at `203f6dd8`. Two of the 77 also
appear in the worked set. The file list came from an exact text search.

The first instruction produced 47 exact edits and 30 refusals. A revised
instruction using private names for the import and root directory produced
76 exact edits and one refusal. The remaining file shared the target line
with another statement. Each exact result matched a specified substitution
byte for byte, compiled, and produced an empty patch on a second request.
This measures transfer with a located pattern and explicit instructions.
The evaluator never ran the scripts or changed the source files. The
separate [world test](../tests/test_repository_coding.py) checks that a
saved lesson retains its scope after restart.

After building the editor, reproduce the comparison with the two
historical commits available locally.

```bash
python evaluation/repository_coding/checkout_transfer.py
```

### How much help mattered

[File selection](../evaluation/reports/ocelot_coding_localization_20261226.json)
used the same 11 changes. The score is exact reproduction of the previously
tested edits. All shortlists contained the correct files. The declaration
search was refined after examining its first four failures.

| Input | Reproduced |
| --- | ---: |
| Original subject and known files | 0/11 |
| Explicit operations and known files | 11/11 |
| Same operations, highest distinct word overlap among 8–16 supplied files | 7/11 |
| Same operations, declaration and operand matching in the same files | 10/11 |

Eight workflows could match one trigger request. Naming the file resolved
the tie. This first comparison was limited to shortlists.

In a [repository-wide development replay](../evaluation/reports/ocelot_coding_discovery_20261226.json),
the same explicit operations without file scopes reproduced ten of the
eleven earlier changes. Each successful proposal was already satisfied
on a second run. The SDK workflow needed a path to disambiguate several
workflows. The new selector used these cases during development.

### What transferred to later commits

At `bd93dee9` the operator set was frozen before the second fetch. The
[subject trial](../evaluation/repository_coding/followup.py) includes every
first-parent commit between the five starting points and the following
tips. OzmaOS reached `79a23f6`, the SDK `36e4bd0`, Ozma `61e05374`, Studio
`834a5de` and Ozagia `bf25ddf6`. The original `Watch` operation handled two
partial requests before inspecting the patches. Later work added support
for the remaining operations. These are development results, separate from
the first 11 changes.

- **[SDK workflow](../evaluation/reports/ocelot_coding_ci_20261226.json).**
  The frozen operation added six triggers. Following a peer test into the
  Chromium step met 9 of 12 workflow checks. The first proposal was pinned
  at `a1e22736`. The upstream patch revealed two requirements the first
  version missed. Watching the Office fixture on both events and checking
  the executable brought the result to 12/12. The selected pytest command
  passed 13 tests locally. Hosted CI was not run.
- **[Android dependencies](../evaluation/reports/ocelot_coding_android_20261226.json).**
  The parent met 3 of 9 checks. Four workflow triggers raised that to 7.
  A Linux-only requirement marker added after reviewing the target reached
  9. Checks parsed the YAML and evaluated package selection on Linux,
  Windows and macOS. They did not build Android or run an emulator.
- **[Ozma database lifetime](../evaluation/reports/ocelot_coding_lifetime_20261226.json).**
  The editor at `763ac0f2` needed clarification even with the named API.
  I added a resource operation using the title and two parent files.
  The [first proposal](../evaluation/repository_coding/lifetime.json) was
  pinned at `06466da3` before opening the reference patch at `a959d555`.
  Ocelot identified the private factory and left 20 existing `with`
  statements intact. It passed four new upstream tests and three independent
  checks. The parent failed all seven. I added the direct form after
  reviewing the upstream changes to the original test fixture. Ocelot did
  not write the new upstream test module.

The same five existing tests passed in every database trial. The observer
counted explicit closes separately for production calls and direct calls in
the fixture. The seven additional tests checked setup errors, successful
transactions and rollback, including a failed commit.

| Database trial | Production handles closed once | Fixture handles closed once | Additional checks passed |
| --- | ---: | ---: | ---: |
| Parent | 0/611 | 0/5 | 0/7 |
| First proposal, factory only | 611/611 | 0/5 | 7/7 |
| Direct contexts only | 0/611 | 5/5 | 0/7 |
| Both instructions | 611/611 | 5/5 | 7/7 |
| Upstream solution | 611/611 | 5/5 | 7/7 |

The 616 calls belong to a single exercise. The observer was necessary
to distinguish the fixture change even after all seven checks passed.

### Comparison with ast-grep

We asked each tool to wrap one specific kind of Python `with` statement
and preserve every other statement. The [harness](../evaluation/repository_coding/rewrite.py)
selected every tracked Python file matching the same text search at the
five pinned tips. There were 31 SDK files, 23 Ozma files, four Ozagia
files and three OzmaOS files. Studio had no hits. Sixty files contained
158 eligible statements. One file had only a compound statement and had
to stay unchanged. Five additional controls required no edit.

Both tools received the same files with `closing` imported. The reference
used CPython source offsets. The harness compared full files, compiled
the outputs and compared syntax trees. It did not execute sibling code.

| Tool and instruction | Exact files | Matching syntax | Controls unchanged |
| --- | ---: | ---: | ---: |
| ast-grep 0.51.4, one rewrite | 58/61 | 59/61 | 3/5 |
| Ocelot at `5ac8206f`, direct | 58/61 | 58/61 | 5/5 |
| ast-grep with guards added after inspection | 60/61 | 61/61 | 5/5 |
| Ocelot after import handling improved, direct | 59/61 | 59/61 | 5/5 |
| Ocelot after inspection, standalone | 61/61 | 61/61 | 5/5 |

The [first comparison](../evaluation/reports/ocelot_coding_rewrite_20261226.json)
exposed different risks. The plain rule dropped the second resource in
two compound statements. Ocelot declined four files, including the one
that should remain unchanged. It left 13 eligible statements untouched.
The revised ast-grep rule excludes compound contexts and conflicting
parameters. One multiline call changed layout. The
[follow-up](../evaluation/reports/ocelot_coding_standalone_20261226.json)
also gave Ocelot the original files without preparing the import. All
61 syntax trees matched. Twenty-four files matched exactly and the
remaining 37 differed only in the position of the import.

Both approaches needed work on the observed cases. For one repeatable
transformation a guarded rule is a strong baseline. This comparison
measures one operation on preselected files. It gives no estimate of
how often either tool could diagnose an unfamiliar issue.

### Function writing and synthesis

The conversation path now checks the function before releasing it. A
teaching example attaches to the preceding unanswered request by the same
participant in the same session. An unrelated lesson cannot resolve that
gap. Floor division retains Python rounding for negative numbers.

[Paired synthesis](../evaluation/reports/ocelot_coding_synthesis_20261226.json)
compares `31925ce4` and `bd93dee9` with an identical evaluator.

| Fixed examples | Before | After | Previous passes lost |
| --- | ---: | ---: | ---: |
| Native programs, synthetic | 83/125 | 91/125 | 0 |
| Executed emitted Python, synthetic | 46/125 | 91/125 | 0 |
| MBPP sanitized test split, native | 87/257 | 89/257 | 0 |

Python runs only after native validation. The other 34 outputs were
unmeasured. The harness allows eight builtins and two named standard library
imports. An older empty-builtins measurement used a different protocol.
The MBPP harness reveals examples and withholds the last runnable assertion.
The graph includes 90 training exemplars. The broader 139/420 result mixes
splits and excludes seven unrunnable tasks. Neither figure is a blind
benchmark score.

Two initial programs passed every fixed example for the wrong reason.
One returned a minimum when asked for the first item. Another happened
to match the position of the maximum. Both now pass reordered probes.
The [sequence tests](../tests/test_program_synthesis_grounding_migrated.py)
also compare native and Python behavior on 484 cases covering permutations,
ties and empty inputs. First encounters win ties. Empty inputs return `None`.

The [subsequent run](../evaluation/ocelot_utilisation/synthesis.json) compared
`7168d93e` with `f2ebc9d8`. Both synthetic measures remained at 91/125.
The test split gained one correct minimum-product answer and kept all
89 previous passes. Five wrong test answers and two wrong synthetic
answers became explicit gaps. The broader mixed split reached 140/420.

Two older passing cases failed additional probes. Positive examples did
not show whether to take the magnitude of a signed product. Lists of
different values did not show whether to count duplicates. The revised
search can require a complete composition of operations named by the
request. In [three inspected cases](../evaluation/ocelot_utilisation/collection_witnesses.json)
the native programs went from 707/2,031 to 2,031/2,031 on extra inputs.
The new Python functions passed the same checks. The additional inputs
are development diagnostics outside the fixed counts.

### Wider regression checks

The [integration review](ocelot-integration-review.md) covers the
merged editor and a separate run of 11,842 migration checks. All
665 failures and errors in that run also failed or errored at the
starting revision. The selected coding checks passed.

The [19-module comparison](../evaluation/reports/ocelot_coding_regressions_20261226.json)
records the separate synthesis regression sweep at `d920dbe3` and
`bd93dee9`. The same tests were run in each condition. The test count
grew by five, including a former passing check split into two passing
parameter cases. No matching pass became a failure or error.

| Condition | Revision | Passed | Failed | Setup errors | Skipped |
| --- | --- | ---: | ---: | ---: | ---: |
| Clean checkout | Earlier | 333 | 31 | 68 | 2 |
| Clean checkout | Later | 349 | 26 | 62 | 2 |
| Same historical inputs | Earlier | 417 | 16 | 0 | 1 |
| Same historical inputs | Later | 427 | 11 | 0 | 1 |

Seven missing historical reports account for 62 setup errors and 22
failures in the later clean run. A diagnostic run supplied the same 11
historical files in both disposable checkouts. Their hashes are in the
report. They were not copied into the project. Eleven checks still failed,
including five search-result comparisons, four rejection and repair checks,
one construction choice and one nested sweep. Some accepted programs still
fail unseen examples. Preserve these failures when comparing a new version.

The [component review](../evaluation/ocelot_utilisation/verification.json)
repeated the 19-module sweep with two sets of inputs. Each run skipped
one module with unavailable historical revisions.

| Input condition | `85d954b5` passed / failed | `f2ebc9d8` passed / failed |
| --- | ---: | ---: |
| Ten archived files and the tracked chunk data | 427 / 11 | 428 / 10 |
| All eleven archived files | 426 / 12 | 427 / 11 |

Each comparison recovered the same rejection check, with no lost passes.
The tracked condition still has five historical search differences,
three rejection and repair differences, one construction mismatch and
one nested historical comparison. The older chunk data adds a difference
in the selected construction for `br_19_pick_or_boost`. Three additional
modules covering programs, properties and the operator grammar passed
122 checks and failed one nested comparison.

The tracked corpus inputs support a different set of live checks. The
coverage, baseline and construction artifacts were generated against
`6f7478bc`. The 4,580 function identifiers are the corpus for mining 22
reusable idioms. These are historical inputs. The starter baseline and the
paired synthesis experiment have different prompts, examples and scoring.

## Reproduce the measurements

The [transfer guide](../evaluation/repository_coding/transfer/README.md)
covers the frozen library comparison, supervised SDK and Studio trials
and explicitly selected lessons on existing functions in the SDK, Ozma
and Ozagia. Keep first submissions separate from replays.

The [repair protocol](../evaluation/repository_coding/repair/README.md)
shows how to run the two samples, grade the original answers again and
replay the latest development cases. The published records can be
checked offline with `tests/test_repository_repair_records.py`.

From a disposable Ocelot checkout, run the [coding checks](../evaluation/repository_coding/check.sh).
The script builds and tests the editor, then runs the selected Python
tests in a temporary home. It keeps the installed Rust toolchain visible
and adds `../ozagia/src` for the reviewed-write tests. The renderer checks
also need Lua 5.4, LuaJIT and the Python syntax parsers. Check for skipped
tests when dependencies are absent. If the native preflight finds stale
Rust inputs, rebuild with `bash scripts/engine_build.sh` first.

```bash
bash evaluation/repository_coding/check.sh
```

The [clean repair build at `74fc62d0`](../evaluation/reports/ocelot_repair_validation_20261227.json)
passed 803 selected Python tests and 167 native tests in both debug and
release. The [earlier run at `71a18da8`](../evaluation/reports/ocelot_coding_validation_20261226.json)
passed 101 native editor tests and 675 selected Python tests. A separate
release build passed the same 101 native tests. The [pilot reproduction
guide](../evaluation/repository_coding/pilot/README.md) covers the six
report comparisons and the checkpoint measurements.

For a shorter pass, filter the Python checks. The Rust editor tests run
in both commands.

```bash
bash evaluation/repository_coding/check.sh -k 'render_rust_lua or repository_coding or ozagia_adapter or ir_edit_migrated'
```

The scripts below default to five sibling Git repositories in `..`.
Override the parent with `--siblings`. Use only trusted snapshots.
The editor never runs the inputs. The evaluation scripts for real changes
do execute selected tests from the archived projects. They need the local
project dependencies, Cargo's offline cache, PyYAML, packaging, pytest,
wasmtime, Tk/Xvfb, TypeScript, Python and Node Playwright with their browser
binaries. Put `tsc` on `PATH` and set `NODE_PATH` for the temporary Studio
archive. The SDK uses Chromium and Studio uses Firefox.
The lifetime replay runs the Ozma controller unit tests and needs the
controller's Python dependencies.

```bash
out=$(mktemp -d)
for trial in run office locate followup ci android lifetime; do
    python "evaluation/repository_coding/$trial.py" --report "$out/$trial.json" || break
done
```

For the rewrite comparison, install ast-grep 0.51.4 on `PATH` or pass
`--ast-grep /path/to/ast-grep`. Use `08ce17d7` for the first comparison
and `d5e39e9e` for the refined one.

```bash
python evaluation/repository_coding/rewrite.py --report "$out/rewrite.json"
```

For a paired run use the same synthesis script in two fresh processes,
with `old` and `new` pointing at detached checkouts of the two revisions.
The script checks the engine and fixture hashes. Run from the new checkout
without a conflicting `PYTHONPATH`.

```bash
unset PYTHONPATH
python evaluation/repository_coding/synthesis.py --root "$old" --report "$out/old.json"
python evaluation/repository_coding/synthesis.py --root "$new" \
  --before "$out/old.json" --report "$out/pair.json"
```

See the [ticket pilot](ocelot-coding-pilot.md) for the repository results
and [the validation report](ocelot-review-validation-2026-12-26.md) for the
independent worker's rollout hold. These coding results leave the full
conversation checkpoint limit unresolved.
