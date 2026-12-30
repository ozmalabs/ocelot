# What would another check tell us?

30 December 2026. A [two-check suite](ocelot-check-a-group.md#result)
accepted an incomplete change in Ozagia. All the evidence
needed for a warning was already present. Trying the omitted
site alone left exactly the same test failing.

[Mutation-guided diagnosis of regression suites](https://arxiv.org/abs/2604.01518)
uses alternative versions of a program to find gaps in tests.
[An evidence framework for patch correctness](https://arxiv.org/abs/2611.10837)
examines how far the reported tests support a claim about a
repair. Ocelot can use the alternatives that it measured while
selecting a site. A passing check on one of those alternatives
might still be insensitive to a relevant change.

## Compare the observed cases

For a single lesson with a unique smallest passing choice, take
each omitted location. Compare the original with a version
changing that location alone. If pairs were tested, compare
each pair containing it with the corresponding change at just
the other site. The graph reports a location if **every measured
comparison leaves every named result unchanged**.

This involves no extra execution. Switching which test failed
counts as a difference even if the totals stay the same. A change
to a result only in combination also counts as a difference.
[The tests](../tests/test_practice_placements_migrated.py)
exercise both cases and loss of an existing pass.

In the [repeat on Ozagia](../evaluation/reports/ocelot_native_20261229/checked-groups.json)
the weak suite still produced the partial preview. It now flagged
line 322, the one missing location. The three-check suite selected
both lines and reported no remaining site. No other result changed.
This is a prompt to test the location. An unchanged result can
also mean that the alternative is equivalent or irrelevant.

## Next question

Consider these two candidate implementations of `held`. A test
at zero exercises the changed line and passes either way.

```diff
-def held(n): return n * 3
+def held(n): return n * 6
```

The teacher has already shown two changes from three to six. A
test on `billed(4)` requires 24 and one on `legacy(4)` requires
12. Only the change to `billed` passes the suite. Can Ocelot
suggest a concrete input where the versions of `held` disagree?

```mermaid
flowchart LR
 A[Compare measured singles and pairs] --> B[Report sites with unchanged outcomes]
 B --> C[Read the two return expressions]
 C --> D[Bind the readings to the versions already tested]
 D --> E[Ask the existing graph for a distinguishing input]
 E --> F[Verify both predictions independently]
 F --> G[Supply each answer as another test and compare previews]
```

Keep the warning when the code is outside the small integer
grammar. Try equivalent expressions, interaction between sites,
changed evidence and removal of the rule that asks the question.
Do not run additional project code to generate a question or use
its suggested values as a test oracle.
