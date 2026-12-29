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
