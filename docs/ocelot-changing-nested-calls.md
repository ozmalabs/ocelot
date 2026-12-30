# When an instructed replacement contains another call

31 December 2026. In the [two history requests](ocelot-finding-a-role.md)
the graph proposed `asyncio.run(coro)` at Ozma `621a2768`. Two
independent checks stopped the preview at `cb9470ff`.

* Both demonstrated results used a single identifier. The desired
  result uses an attribute. A third demonstration changing
  `panel.load().show(data)` to `panel.render(data)` let the
  learner consider a member as an output.
* The full module contains 382 calls. Replacing the entire old
  name, `asyncio.get_event_loop().run_until_complete`, also removes
  the call to `get_event_loop`. The reader still required all 382
  calls to survive.

Any solution should preserve independent checks on the surrounding
program. One occurrence disappearing somewhere in a file is not
evidence that this is the right occurrence to remove.

## Plan

```mermaid
flowchart TD
 A[Observe the old and new grammar of one named field] --> B[Record the change with its demonstration]
 B --> C[Require a requested site and exact source and result words]
 C --> D[Require one prediction and the same recorded structural change]
 D --> E[Check the removed ranges are wholly inside the named field]
 E --> F[Reparse and verify every unaffected occurrence and argument]
 F --> G[Change the examples, target, shape or neighbours and try again]
 G --> H[Compare the Ozma candidate with the recorded file]
```

Keep the original library and five-project scores. This is a
development exercise motivated by an inspected file. Check the same
mechanism on another grammar. Do not authorize removal on inferred
words alone, at other occurrences, or by changing the total count
allowed in an ordinary lesson. Preserve the stricter ordinary check
when the teacher supplies no matching example. A structural match
cannot tell whether it is desirable to stop evaluating the old call.

## What the graph checks

Use one explicitly addressed site with a two-word substitution
demonstrated on the same grammatical unit. Each instruction can
also have fixed words, as in `change A into B`. The graph must
already know which word describes the old field and which describes
the new one. It must predict exactly one replacement.

* The parser observes each direct named child's byte extent,
  named syntax tree and count of occurrences of the parent kind.
  This works for a normal working example as well as one selected
  from Git. Old lessons without those observations do not establish
  that a nested occurrence can be dropped.
* The [graph rule](../scripts/practice_units.py) checks the current
  evidence, the entire old and new fields and the other fields in
  both the example and the prediction. It requires agreement on the
  structural result for this starting shape. A single nested
  occurrence must disappear. It identifies that occurrence by its
  original byte span, even when it starts at the same byte as its
  parent. The decision records both indices, the exact field and
  both shapes. No language or function name is part of this rule.
* The [source reader](../domains/code_practice.py) checks the
  rendered bytes outside the selected field, the old and new ranges
  and the result's grammar. It verifies all surviving occurrences in
  the original order, with adjusted offsets. A count discrepancy
  without the matching graph decision still fails. The CLI warns
  about the omitted occurrence. The JSON field is
  `removed_occurrence`.

The [tests](../tests/test_practice_history_migrated.py) teach from
Git and working copies and restart between examples. In Python and
JavaScript they cover both an invoked name and an argument, including
a preceding multibyte character and several calls at the same byte.
They change the teacher's evidence, supply conflicting effects, point
at the wrong descendant, change a second argument, protect the line,
omit the address and try a different result shape. None of those
controls produces a patch that removes a call.

## Try the historical example

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with Ozma and Ozagia under `..`. The following script executes
a historical Ozma test module with its original controller in a
temporary directory. Use trusted repositories.

```bash
bash evaluation/repository_coding/nested_demo.sh ..
```

The [exercise](../evaluation/repository_coding/nested_demo.sh)
teaches from Ozagia `48c74712` and `2362d44f` and then a small
constructed Git example. It restarts after each example and asks
for the change at `30:12` in
`tests/unit/controller/test_saas_management.py` at Ozma `17f2d51e`.
Without the location the comparison still fails. With it the
graph names the sixth call, inside the fifth, at the same address.
`git apply` on a copy yields the complete file at `621a2768`.
The source checkout stays untouched.

On Python 3.14.10 the original module ran 65 tests. Six errored
because there was no current event loop. All 65 passed with the
proposed `asyncio.run(coro)`. This is one guided test helper.
The instructor had seen the answer, provided both spellings and
the location, and constructed the third example after seeing the
refusal. The rest of the routing change is outside this exercise.
The comparison was repeated with the separate repository editor
hidden.
