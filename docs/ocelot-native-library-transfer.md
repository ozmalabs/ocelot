# Can a fixed set of lessons repair another library?

31 December 2026. The [five-project field exercises](ocelot-selecting-an-instruction.md)
are deliberately constructed. They leave a known repair in the
space of possible edits. Use actual historical changes as a harder
test. The authors of these changes did not write their checks to
suit Ocelot.

## Protocol before preflight

Use the [More Itertools inputs](../evaluation/repository_coding/transfer/inputs.py)
at `dee080e1`. This is the same pinned history, test discovery,
fixture preparation and within-size ordering as the
[earlier comparison](ocelot-coding-transfer.md#results-on-the-next-ten).
The source files remain local. Exclude the following before trying
any checks, using indices starting at zero.

* Exclude the first 52 candidates considered in the two published
  trials. The first 20 eligible changes are development examples.
* Searching earlier experiments also identified revisions among
  indices 52 through 65, and two more references at 76 and 143.
  Reserve the entire first 66, plus 76 and 143. Exclude every
  remaining candidate whose commit or first parent matches either
  revision of a reserved change.
* This leaves 75 of 152 candidates. The remaining groups allow
  changes of up to 32 and 64 lines per side in the source file.
  None belongs to the smallest group. This is a new sample from
  a familiar project and time period. The history can overlap in
  content. A search for prior IDs cannot establish complete
  independence. Never compare rates as if difficulty were matched.

Use the first ten qualifying changes in order, or all of them
if there are fewer. Avoid reusing a selected commit or first
parent. Use the [existing admission tests](../evaluation/repository_coding/transfer/prepare.py).
Require matching test inventories, at least one initial failure,
three initial passes and a passing reference. Record all exclusions.
Repeat the selection. Before freezing the teaching and graph,
inspect only the aggregate preflight result and its digest.

```mermaid
flowchart TD
 A[Freeze sampling and scoring] --> B[Run preflight twice in disposable guests]
 A --> C[Develop examples on the earlier 20 changes]
 C --> D[Freeze the lessons and graph]
 B --> E[Pin eligible test inventories]
 E --> F[Seal each first response]
 D --> F
 F --> G[Reapply patches and run the full inventory]
 G --> H[Report exact changes, passes, regressions and abstentions]
```

## Inputs and scoring

Give the agent one entire original production module. Keep support
files fixed. Expose the original outcomes, visits and candidate test
results for three named methods selected by the earlier procedure.
Withhold locations, tickets, hints, target bytes and remaining checks.
Allow at most 64 suite runs per request, including original versions.
Compare the same saved lessons in two conditions. The first uses
`--compare-lessons`. The second also allows `--compare-bindings`,
the [joint comparison](ocelot-selecting-an-instruction.md). Do not
restrict by traceback. Preserve both first answers on every task
before grading any of them.

Grade resulting bytes in a fresh copy. Count exact bytes and exact
executable syntax separately. Count patches passing the full inventory,
initially passing checks broken and failures left. Require a passing
inventory and at least equivalent executable syntax under the existing
mechanical comparison for automatic credit. Other passing changes need
independent review. Count a refusal, observer error or timeout as no
credit. Retain the denominator even if a task turns out to require
unsupported reasoning. Compare to leaving the input alone. The
reference proves the tests can be passed. This is a small supervised
repair study with a specified file and public tests. It cannot measure
ticket comprehension, developer time saved or a general success rate.
