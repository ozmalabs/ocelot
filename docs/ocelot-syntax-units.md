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
