# Can Ocelot use several edit lessons on one input?

29 December 2026. At `54eab54c` the [guided SDK example](ocelot-native-learning.md#one-fully-guided-sdk-file)
needed three previews in order. The last two practices used the same
observation unit. Can a single review use them both? More importantly,
what happens if two practices have incompatible answers to a new
observation?

## Plan before implementation

```mermaid
flowchart LR
 A[Learn separate practices] --> B[Restart with an explicit selection]
 B --> C[Present the same records to each practice]
 C --> D[Check the live evidence for each response]
 D --> E[Combine predictions by observed position]
 E --> F[Hold disputed records for review]
 E --> G[Show undisputed edits]
 G --> H[Apply to a private copy and check independently]
 F --> I[Change one practice]
 I --> B
```

* The instructor chooses the practices. Each must have support. Each must
  read the same observations and context, with a single unit such as lines
  or calls. The original file stays fixed throughout a review. A subsequent
  step that depends on an earlier edit needs a new review.
* A practice that does not match makes no claim. An explicit exception,
  a matching pattern that keeps the input, or an unanswered question
  should prevent a contrary edit. Emit one copy of an agreed change.
  Keep the participating lessons, including the source of each objection.
* Make these decisions in the existing graph. Test them outside code,
  including disagreement after a restart, changing the order, adding
  another agreeing vote, a missing rule, and withdrawing evidence.
* Revisit the SDK example with both range lessons and count the
  instructions again. Check syntax, behaviour on controlled examples
  and the original separate lesson results. Compare with the hazardous
  alternative of accepting the first applicable edit even if another
  practice would object. This is a controlled test on known patterns.

## Result

`--recall-edits ID` is repeatable with the same `--load-session`.
Choose up to sixteen distinct practices. Correction, including
`--keep-line`, is a separate instruction to one practice at a time.
The graph records a `BindingReview` with links to each request and
each request's pattern. The original source digest and the sparse
results remain after archiving. The file stays unchanged.

In [controlled tests](../tests/test_binding_transfer_migrated.py) two
agreeing lessons made a single proposal. Adding a contrary one withheld
that change in either order. Taking the first answer would have released
a different edit in each order. Another row still changed. Removing the
agreement rule left the review pending. Withdrawing an example before
restoring the rule prevented release. An identity transformation, a
protected record, an ambiguous field and an uncertain spelling each
prevented an otherwise supported change.

The [file tests](../tests/test_code_practice_migrated.py) also checked
two calls on a single line with a multibyte prefix. After restart one
call had two conflicting lessons. Only the other call changed. Selecting
just two compatible practices then changed both calls. On a separate
small Python program the joint preview passed all 169 ordered pairs
of integers from −6 to 6.

In the [SDK replay](../evaluation/reports/ocelot_native_20261229/guided-sdk.json)
both range lessons ran together on the first preview's result.
One joint preview exactly matched the two separate previews. The
exercise still used all six demonstrations. Agreement at one site
does not check dependencies between edits at different sites.
