# Teach the change using two real functions

31 December 2026. The [fragment exercise](ocelot-learning-argument-placement.md)
taught examples of uniform length. On `08f6feb9` teaching two real
Ozagia functions failed with `unsupported_instruction`.

| Selected function | Before | After | Description |
| --- | ---: | ---: | --- |
| `dispatch_once` at `c9107397` | 250 | 269 | `pass baseline_ref` |
| `investigate` at `f69c6db6` | 101 | 111 | `pass sources` |

The counts are syntax fields after finding the changed region.
The first example exceeds 128 fields. The two examples also differ
in length, layout, names, intervening statements and the type of
the previous parameter. In both examples the new parameter and use
repeat the corresponding earlier groups under a fresh name.
Recognizing that relation should let the graph explain more than
the common prefix of these records.

## Plan

```mermaid
flowchart TD
 A[Pin two original function pairs and their instructions] --> B[Reproduce the teaching failure]
 B --> C[Locate the varying word in the graph]
 C --> D[Require complete replay of both demonstrations]
 D --> E[Compare the added groups with their proposed sources]
 E --> F[Save the relation with the evidence for this lesson]
 F --> G[Reload and try a new name on new code]
 F --> H[Exercise the outer worker with its inner function already changed]
 G --> I[Check conflicts and changed teaching after restart]
 H --> I
```

* Preserve ordinary short instruction learning. Bound the separate
  comparison of complete Python functions. Keep the learned relation
  on the graph with the examples and their normal invalidation rules.
* Supply the function boundaries and describe each change. The
  examples themselves remain intact. Require two different names
  and receivers, one varying instruction word and a replay of every
  field and syntax group. Exclude opaque defaults and ambiguous
  forwarding sites. A different type or default can only travel
  when the demonstrations actually exhibit the same relation.
* Compare an explicitly named edit and one derived from failing
  calls. Keep the option of refusing the edit. Changing a
  demonstration or the graph relation must not leave a stale patch.
* Score the new-name exercise separately. The outer worker
  `run_once` belongs to the same commit as the first example and
  uses a word seen during teaching. It is a check of supervised
  reuse. Neither exercise changes the library scores.
