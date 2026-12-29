# Learning an initial statement from different bodies

29 December 2026. Begin at `3de22976`. Studio `ad76155c` gives a
pointer handler an early return. [SYDIT](https://www.microsoft.com/en-us/research/publication/systematic-editing-generating-program-transformations-from-an-example/)
derives edits for new locations from a demonstration and its context.
[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
generalises expressions across examples. Here the practical question
is whether an event name in a newly inserted statement can come
from the **new** handler, even if every handler body is different.

The initial test showed two short JavaScript callbacks with parameters
`event` and `pt`. The inserted statement compared the corresponding
pointer ID to the active ID and returned on mismatch. In separate
trials the two names were the same. Neither `arrow_function` nor
`assignment_expression`, with or without terminals, transferred the
guard to Studio. The terminal layouts were inconsistent. The other
views either could not bind the inserted value or matched nothing.

## Plan before changing the graph

```mermaid
flowchart LR
    A[Show two different insertions] --> B[Locate the preserved remainder]
    B --> C[Check complete groups on each side]
    C --> D[Learn parameter bindings on the shorter region]
    D --> E[Replay every full demonstration]
    E --> F[Check the same structure on a new record]
    F --> G[Ask the instructor which sites are intended]
    G --> H[Check existing content and exclusions]
    H --> I[Render and verify the selected region]
```

* Use the existing binding and replay operations. A new statement
  must be complete and its insertion preserve all of the original
  body. Never take an unbound value from a teacher's example. Check
  duplicate insertion, changed evidence, conflicting or missing groups
  and several sites on one line.
* A common parameter layout alone says little about where to insert
  a statement. Let a caller name the intended sites by line and byte,
  independently of where the teaching examples came from. Preserve
  this instruction on restart. It cannot override an exception, a
  conflict or a mismatch.
* Test non-code records first. Then exercise different languages,
  check behaviour with independent inputs on controlled fixtures and
  reproduce the Studio guard using separately authored demonstrations.
  Compare the actual scoped edit to the recorded source. Record any
  remaining production work and distinguish hand guidance from
  automatic predictions. Do not run the sibling projects.
