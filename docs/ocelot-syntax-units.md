# Transferring an edit across syntax boundaries

29 December 2026, agent `31015a90`. In the [previous replay](ocelot-native-learning.md)
typed rows were whole physical lines. Moving a nested expression or
matching a call in an assignment required the entire line to fit.
Ask whether a person specifying the unit of attention can do better
with the same graph, number of examples and files.

## Representation and limits

Choose a named Tree-sitter node as a unit. Open a child kind to
expose another level. For example, `call/argument_list` exposes a
Python call's function, punctuation, whitespace and arguments. Another
call inside an argument stays a single field. A unit can cross lines
or occupy just part of a line. A working demonstration must retain
the same number of outermost units and leave every byte between them
alone. The reader checks that the proposed fields still describe the
same boundaries after parsing. A saved practice retains the view.

Ocelot still learns the relation from typed observations. Choosing
`call/argument_list` supplies no name, number of arguments, change
to apply or location of the next example. The instructor can also
choose a different syntax kind. There is no proof of type correctness,
name resolution or evaluation order. Reordering arguments can change
side effects.

## Comparison before seeing results

Use the five commits pinned in the [working edit study](ocelot-native-learning.md).
Compare whole lines and syntax units on the same working snapshots.
Use outermost calls for Python, JavaScript and Rust. The reviewer
supplies the first two changed calls in each file. Include controls
where that finishes the entire change. Never offer the recorded
answer to the graph. Save both submissions before scoring with Git.
Do not execute sibling code.

* **Recorded changes.** Take up to 500 eligible files per project
  in the existing digest order from the most recent 2,000 first-parent
  commits. Take only edits that preserve all bytes outside calls and
  the order and number of sites. Keep two to 64 changed calls.
  At most one file per commit. Label overlap with prior reports.
* **Constructed change.** In up to 500 current source files per project
  in digest order, look for repeated calls to the same function with
  two arguments. Give a new function name and reverse those arguments
  in two distinct calls. Independently build the expected source at
  every remaining eligible occurrence. Other calls stay put.
  This measures a requested mechanical migration, not a real fix.
* Cap each sample at twelve unfinished files and twelve controls per
  project. Keep undersized samples. Require an exact file match for
  completion. Count exact subsets as partial edits. Any change outside
  the recorded sites is wrong. Count refusals as withheld. A control
  should receive no changes.

## First result

The [recorded sample](../evaluation/reports/ocelot_native_20261229/units-recorded-selection.json)
yielded just six unfinished files and nine controls in 2,093 inspected
files. One unfinished revision and five controls had appeared in
previous evaluations. The [constructed sample](../evaluation/reports/ocelot_native_20261229/units-constructed-selection.json)
filled the quotas in all five projects. The protocol and grader were
fixed at `98965762`. The comparison counts files, with exact edits
also counted separately by site.

| First attempt | View | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Recorded](../evaluation/reports/ocelot_native_20261229/units-recorded-first.json) | Lines | 0 | 0 | 6 | 0 | 0/10 | 0/9 |
| Recorded | Syntax | 0 | 0 | 6 | 0 | 0/10 | 0/9 |
| [Constructed](../evaluation/reports/ocelot_native_20261229/units-constructed-first.json) | Lines | 5 | 6 | 49 | 0 | 29/331 | 0/60 |
| Constructed | Syntax | 19 | 17 | 24 | 0 | 159/331 | 0/60 |

The syntax reader admitted all six recorded examples. The graph
could not account for a varying output in four, found incompatible
layouts in one and found contradictory examples in one. The line
reader refused five of the six inputs. On the constructed task,
repeated characters inside the moved arguments still led the graph
to question scope even when the instructor specified a syntax unit.

To reproduce either selection, use a new directory with the same
sibling repositories. Run `python -m evaluation.repository_coding.syntax_units
select DIR --mode recorded` (or `constructed`), then use the same
module with `submit DIR` and finally `grade DIR`. The directory contains
private source and proposed patches. Only the digests, counts and
outcomes belong in this repository.

## After inspection

Two general changes to the [binding rules](../scripts/gen_binding_transfer_seed.py)
addressed different failures.

1. At `74d99110` a named unit allowed a copied field to move intact
   with different spelling. Every varying input must still have an
   output use. A missing constant, a disagreement about which value
   to copy or an explicit exception can still stop the edit.
2. At `376a65fd` a single changed field can have a fixed opening and
   closing around an intact variable part. The graph learns both pairs
   of boundaries. It keeps the full opening and carries text up to
   the first difference in a changing closing. It checks the observed
   text shapes, rejects empty or overlapping captures and requires
   exact replay of every pair. It also checks for an already present
   result. The comparison examines at most 4,096 characters per field
   and excludes NUL. An example outside that bound cannot teach this
   relation. The same tests cover labelled readings outside coding.

| Syntax replay | Complete | Partial | Withheld | Wrong | Exact sites | Controls changed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Recorded](../evaluation/reports/ocelot_native_20261229/units-recorded-replay.json) | 1 | 0 | 5 | 0 | 1/10 | 0/9 |
| [Constructed](../evaluation/reports/ocelot_native_20261229/units-constructed-replay.json) | 40 | 14 | 6 | 0 | 255/331 | 0/60 |

The first change alone gave the entire constructed gain. The second
reproduced one call in Ozma `bd18eac6`. Two examples had added an argument
and split a chained expression across lines. The third call had a new
numeric value in the middle. The learned edit preserved it. This is a
replay of a case used in development. The earlier line view scores
stayed the same. None of these file matches establish behavioural
correctness. A new expression might fit the same boundaries and
still have a different purpose.
