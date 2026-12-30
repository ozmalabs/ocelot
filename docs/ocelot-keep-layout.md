# Keep the target's layout

30 December 2026. Start at `931a3fbc`. In the
[second answer comparison](ocelot-agree-on-scope.md#one-more-answer)
the instruction required an edit at 331 sites. Six misses
had different spacing or punctuation from the demonstrations.
Another sixteen were in files where the examples themselves
used different layouts. The other seven involved local names.
Keep those checks.

[Separator syntax trees](https://homepages.cwi.nl/~storm/publications/sst2019.pdf)
separate the material between children from the children themselves.
[Layout preservation in refactoring](https://eelcovisser.org/publications/2011/JongeV11.pdf)
makes the unmodified source available to the transformation.
[Lossless syntax trees for collaborative programming](https://drops.dagstuhl.de/storage/00lipics/lipics-vol372-ecoop2026/html/LIPIcs.ECOOP.2026.5/LIPIcs.ECOOP.2026.5.html)
show why structure and exact text can both matter. For Ocelot
the question is when two examples warrant **keeping** the text
between values on a different observation.

## Plan

```mermaid
flowchart LR
 A[Read named values and material between them] --> B[Check which bytes stayed fixed in each pair]
 B --> C[Find a repeated role and its separator]
 C --> D[Replay the example using only values]
 D --> E[Check both scope and punctuation on a fresh input]
 E --> F[Carry only the learned values]
 F --> G[Reinsert the target's own separators and parse again]
 G --> H[Compare the exact file and run a separate check]
```

* Use ordinary graph terms to recognise a sequence with repeated
  roles inside two boundaries, with or without a preceding label.
  Require a consistent separator. Permit one copy immediately
  before the closing boundary. Preserve all intervening bytes
  on the target. The parser can expose the roles and the original
  slices. Put no language, token, project or identifier names
  into this rule.
* Require evidence on both sides of every teaching edit and on
  every new occurrence. Test repeated inputs, different punctuation,
  comments between elements, different arity, changes to spacing
  by the teacher, explicit targets, exceptions, contradictory
  observations and a damaged lesson. Include a non-code example.
* Freeze the rule before an unrelated transfer. Save and reload
  the graph. Verify the [two kinds of question](ocelot-agree-on-scope.md),
  including changed values on several lines. Check the CLI with
  the rule authors and the separate editor absent.
* Compare every patch on the same 135 files, both unanswered
  and with the same response policies. Count any new question,
  lost proposal, wrong edit, refusal or changed control. Keep
  the first results even if a correction is necessary. These
  inspected files cannot measure independent ticket completion.

## What transferred

The [graph](../scripts/practice_layout.py) at `d46b0b8d` chose
the named values when every gap in a demonstration survived
unchanged. It kept both allowed endings. A change to the
separator itself still taught the literal edit. In a separate
[exercise](../tests/test_practice_layout_migrated.py) a label
on an inventory strip changed as two values traded places. The rule left strips
with another separator or extra material alone.

After the freeze we taught a longer list. Change the label and
move the last of three values to the front. A restored lesson
handled new values, a different layout and non-ASCII text in
Python, JavaScript and Rust. A second application left all three
alone. The Python check also read the new literal values. The
[CLI check](../evaluation/repository_coding/check_runtime.sh)
verified a different change across processes, applied its patch
in a temporary repository and checked the exact bytes. Removing
the graph rule stopped the transfer in the coding probe.

### Try two layouts

In a temporary Git repository commit a Python file `sides.py`
containing `left(a, b)` and `left(c,d,)` on separate lines.
Change them to `right(b, a)` and `right(d,c,)`. Leave both
edits uncommitted. In `more.py` put the following calls.

```python
left(shelf[i],  key,)
left(a, # note
     b)
```

Run this from Ocelot with `repo` set to the temporary repository
and `state` to a fresh path outside it.

```bash
run=(python -m scripts.ocelot_code --root "$repo")
lesson=$("${run[@]}" --file sides.py --learn-edits --unit auto --save-session "$state" --json |
    python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])')
"${run[@]}" --load-session "$state" --file more.py --recall-edits "$lesson"
```

The preview shows `right(key,  shelf[i],)`. The comment on the
other call falls between values. That call is outside the lesson.

## Same 135 files

Apply the original [scope protocol](ocelot-scope-question.md#reproduce-the-study)
and [field protocol](ocelot-agree-on-scope.md#one-more-answer).
The editor and expected files were hidden during submission. Each
of the 60 constructed files with work left had two teaching edits.
Ten scope answers and eleven field answers reached **18 different
files**, with three receiving both. No target positions were given.

| Constructed files | Complete | Partial | Withheld | Wrong | Exact sites |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Automatic](../evaluation/reports/ocelot_native_20261229/layout-auto.json) | 40 | 5 | 15 | 0 | 198/331 |
| [Answer about scope](../evaluation/reports/ocelot_native_20261229/layout-scope.json) | 47 | 8 | 5 | 0 | 277/331 |
| Opposite scope answer | 40 | 10 | 7 | 3 | 219/331 |
| [Answer about scope and carry](../evaluation/reports/ocelot_native_20261229/layout-field.json) | 57 | 0 | 3 | 0 | 324/331 |
| Answer about scope and fix | 47 | 1 | 3 | 9 | 247/331 |
| Answer about scope and keep | 47 | 8 | 5 | 0 | 267/331 |

Compared with the [previous graph](ocelot-agree-on-scope.md#one-more-answer),
the automatic, scope and carry runs gained 27, 28 and 22 sites
respectively. All previous suggestions survived in those three
runs. Three field questions disappeared. One now includes a
multiline call. Among the eleven remaining questions, carry
kept all 41 previous suggestions and added 47. Keep withdrew
ten suggestions in three files. All seven sites still missing
after carry involved potentially local names. There were no
refusals or changes to any of the 69 controls.

The **historical result stayed at one of six files**, or one of
ten remaining sites. All 15 historical first replies stayed
identical. Layout explains a gap in a constructed argument swap.
It does little for a change whose meaning is missing.

### Limits found after the comparison

A separate trial at `b9d99b6e` showed why the original file sample
is insufficient. The same input role can contain `*items`,
`name=value` or `...items`. Moving these as ordinary arguments
can change the meaning. Swapping the arguments of
`left(x, b=y)` even caused Python's symbol reader to reject
the preview. A parsed output alone cannot establish that the
reordering is appropriate. Calls may also have side effects.

## What counts as the same kind of value

A [call](https://docs.python.org/3/reference/expressions.html#calls)
can use names and unpacking. A parser can give two values the
same field yet give their roots different grammatical categories.
[Tree-sitter's language interface](https://tree-sitter.github.io/py-tree-sitter/classes/tree_sitter.Language.html)
exposes the category hierarchy. In the installed Python grammar
an unpacked sequence belongs to a class that also contains
ordinary expressions. The hierarchy alone will miss that case.

Before changing the graph, five [examples](../tests/test_practice_layout_migrated.py)
failed at `ce818e5d`. An unpacked argument was even used to ask
a question about the scope of a positional edit. Measure each
field's symbol, enclosing grammar categories, direct child count
and anonymous boundaries. For an unfamiliar value, require the
graph to find category evidence for every position in one
demonstration. Keep values that have one operand with a prefix
or suffix distinct unless the symbol itself matches. Apply
that test to both scope questions and proposals, including a
saved lesson.

Repeat the previous 135 files and try a new case after the
freeze. Count the cost in otherwise correct proposals. A
restriction on shape will sometimes withhold a useful change,
and still cannot account for evaluation order.

### Five withheld sites

At `5da85c73` all five failures passed. After the freeze,
separate examples with one marked operand on either side left
both unmarked and doubly marked pairs alone. A JavaScript example
preserved the postfix increment in an array. The inventory strips
used two different kinds of package and weight. The graph moved
the new kinds when a whole example supported the combination.
It withheld an unknown marker and an unclassified record.

The [complete difference in grades](../evaluation/reports/ocelot_native_20261229/layout-kinds.json)
contains just two files for every run. Three uses of `not` in
Python and two string literals in a position that had only seen
a reference in Rust lost suggestions. In each run the two files
moved from complete to partial. These were appropriate changes
for the constructed exercise. The earlier graph made them.

| Constructed files | Complete | Partial | Withheld | Wrong | Exact sites |
| --- | ---: | ---: | ---: | ---: | ---: |
| Automatic | 38 | 7 | 15 | 0 | 193/331 |
| Ten scope answers | 45 | 10 | 5 | 0 | 272/331 |
| Ten opposite answers | 38 | 12 | 7 | 3 | 214/331 |
| Scope and eleven carry answers | 55 | 2 | 3 | 0 | 319/331 |
| Scope and eleven fixed answers | 45 | 3 | 3 | 9 | 242/331 |
| Scope and eleven keep answers | 45 | 10 | 5 | 0 | 262/331 |

Every historical first response stayed identical. The same one
historical file was recovered, and all 69 controls stayed intact
in every run. The follow-up did not use a new sample. The same
lesson can still exchange expressions with side effects.

## Add an example later

At `510f0ca5` teaching a third example with a negation worked
when it arrived together with the first two examples. Adding
that same example to an existing lesson left the new input
unrecognised. Compare both routes, including a restart, the
withdrawal of the new evidence and the withdrawal of an original
example. Do not let a saved comparison keep a retracted form alive.

For each of the two partial files, supply one extra demonstration.
Keep it separate from all original targets. Test the unchanged
working files after restart. Count every supplied edit and every
lost suggestion, including any change to the controls.

At `b061e84f` the initial comparison still determines how to read
a record. Which forms can transfer now depends on the live
examples for the current pattern. The two original tests failed
in opposite directions. Adding an example did too little and
withdrawing one left its effect behind. Both now pass through
three restarts. The [isolated CLI run](../evaluation/repository_coding/check_runtime.sh)
also teaches a third example after a restart.

All 135 original replies, the replies in both scope conditions
and all three field conditions were byte identical to the
`5da85c73` run. That includes the errors under opposite answers.
The [extra demonstrations](../evaluation/reports/ocelot_native_20261229/layout-add.json)
were a separate, targeted follow-up. We knew which files and
forms had been missed. The expected files and separate editor
were hidden during the runs.

| Constructed file | Example supplied after a restart | Before | After another restart | After withdrawal |
| --- | --- | ---: | ---: | ---: |
| Studio `b84f310` | A negated input and the text `"sample"` | 20/23 | 23/23 | 20/23 |
| OzmaOS `ec16051` | A reference and the text `"sample"` | 2/4 | 4/4 | 2/4 |

To repeat the comparison, start from the two working snapshots in
the [constructed sample](../evaluation/reports/ocelot_native_20261229/units-constructed-selection.json).
Teach with `--learn-edits --unit auto`. Save the agent and the lesson
ID. In a separate file show one change with the same name change
and argument exchange. The calls were `require(not empty, "sample")`
and `write_control(&buffer, "sample")`. The second was the only
statement in a function. The original and revised examples totalled
66 and 126 bytes respectively. Pass `--load-session`, `--learn-edits`,
`--lesson ID` and a fresh `--save-session`. Reload and request
`--recall-edits ID` on the original working file. Use
`domains.binding_transfer.withdraw` on the added observation and
repeat. No target addresses or question answers were given on
these two files. Each completed patch matched every expected
byte. Withdrawal restored the original partial patches.
