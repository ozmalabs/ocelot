# Can one learned change protect an identifier across files?

31 December 2026. The [historical comparison](ocelot-field-history.md)
gave Ocelot enough information to change a membership lookup in
Ozagia. Applying only this lookup would refer to a set that does
not exist in the parent. Can we teach the connected change on
other code and use it on real files?

## Before the attempt

Start with Ocelot `7f691e80` and Ozagia
`5a08c8b49f50984150bcf7d18a5b23126e16d533`. The instructor
has inspected the three-file change at
`a0b393243b5cd0b0c60c77c6609655d53d61c430`. This is a supervised
exercise. File choices, the idea of using a set, error wording,
types, the test scenario and the order of the edits are guidance.
Do not supply the resulting files to Ocelot.

```mermaid
flowchart TD
 A[Teach changes on unrelated identifiers] --> B[Try the same lessons after restart]
 B --> C[Declare a set beside the mapping]
 C --> D[Reject recorded IDs when replaying an event]
 D --> E[Remember a successful insertion]
 E --> F[Reject recorded IDs when accepting a request]
 F --> G[Exercise reuse after removal]
 G --> H[Compare all three files against the inspected change]
 H --> I[Measure which omissions the checks can detect]
```

* First try the existing graph. Record where it needs help.
  Check that variable words and surrounding statements really
  change. Preserve nearby operations that use the active mapping.
* Start with a new set and a duplicate check. Use small examples
  and the existing interpreter. Any new ability should work on
  another operation and survive a restart. Test incomplete evidence,
  conflicting names and repeated use.
* Score each edit, the complete parsed files, the new test, prose
  and exact bytes separately. Keep a patch and verify that Git can
  apply it. Record any sites supplied or decisions made by hand.
* Keep assessment separate from prediction. Only run inspected
  versions in an isolated checkout. Compare the original and new
  tests and remove parts in turn. A passing suite alone may overlook
  a missing change. A matching diff cannot show that Ocelot designed
  the change or selected its implementation independently.
