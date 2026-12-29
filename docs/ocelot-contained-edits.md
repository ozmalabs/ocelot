# Using a demonstrated edit inside a larger block

30 December 2026, Melbourne. Start at `47b4ab1e`.

Ocelot can [change a complete expression](ocelot-instructed-values.md#change-a-scoring-expression)
after the teacher selects the level of syntax. A longer function
may share only part of its body with either example.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
learns edits that can apply at other sites with different names or
expressions. [NES](https://arxiv.org/abs/2508.02473) separates location
from generation when suggesting what a developer might do next.
Here we can test both steps in the existing graph. Keep the evidence
and confirmation costs separate from the resulting patch.

## Plan

```mermaid
flowchart LR
 A[Learn from two complete groups] --> B[Check the common structure]
 B --> C[Find that structure inside a larger record]
 C --> D[Ask about positions with a unique match]
 D --> E[Bind local values and preserve the rest]
 E --> F[Reparse and compare the patch]
 F --> G[Check behaviour and negative cases]
```

1. Start with records outside programming. The user opts in to a
   search inside larger units. The graph needs a relation that
   already works on entire records. Use the same role constraints
   and require complete children of the requested container.
   Check changed names, unmatched types, exceptions, missing group
   information, unrelated nesting, multiple occurrences and replay.
2. Use the saved lesson from a different process. Check inserted
   and removed statements, data flow and the unmodified prefix
   and suffix. An eligible outer unit may contain two different
   matches. Withhold both in that case. A target position cannot
   make a partial or ambiguous match valid.
3. Revisit OzmaOS `79a23f6c`. The changed script maintains a list
   of documents and the digest of each source. The old writer
   cannot distinguish records with a common old value. This is a
   guided exercise. The developer has seen the patch. Include
   demonstration bytes, positions and any code supplied directly.
   Check the pinned regression on synthetic documents and test
   the consequences of omitting individual edits. Do not touch
   the checkout's actual documents.
4. Try the same mechanism with another file or application. Keep
   the guidance explicit. Do not count a repeated template as
   discovering the right algorithm.
