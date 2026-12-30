# A changing field with an intact middle

30 December 2026. Start at `5b7d740d`. During the first
[scope study](ocelot-scope-question.md) we found a different cause
of withholding. A field moved by a rule can be copied unchanged.
A field changed at both ends may still contain an intact value.
The graph already uses [text boundaries](ocelot-syntax-units.md#after-inspection)
after a teacher supplies the unit. Can it apply the same check
when deciding what unit to learn?

## Plan and controls

```mermaid
flowchart LR
 A[Keep views with direct bindings] --> B[When none survive, test an internal capture]
 B --> C[Check the same named column on every observation]
 C --> D[Learn the two boundaries and test every pair]
 D --> E[Rank only the views that explain the examples]
 E --> F[Teach and verify using the normal rules]
 F --> G[Check another observation after restart]
 G --> H[Recheck every first proposal and saved question]
```

1. Reuse the existing graph terms. Keep the field bounds, shape
   checks, exact replay, exceptions and repeat prevention. Do not
   infer a missing value from the test result or an off-graph search.
2. Test nested expressions, a record outside coding, conflicting
   examples, two fields changing together and an already changed
   result. Verify the effect of removing the rule. Compare with
   the same examples and an explicit syntax unit.
3. Recheck all 135 files with automatic selection. Compare the
   actual patch text and every scope question with the preceding
   result before answering. Count any lost success, extra change
   or changed control. The larger [Ozma example](ocelot-syntax-units.md#after-inspection)
   is known from development. Continue to report all six unfinished
   historical files and all nine historical controls.
4. Check a new family of examples after freezing the graph.
   The fact that an edit preserves the observed text proves
   neither that it implements a requirement nor that a function
   call is safe to repeat.
