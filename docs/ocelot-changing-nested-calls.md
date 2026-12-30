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
