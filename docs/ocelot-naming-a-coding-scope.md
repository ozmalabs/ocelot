# Naming the declaration that should change

31 December 2026. In the [field comparison](ocelot-finding-a-role.md)
the assisted learner recovered 21 isolated edits with both words and
40 with both words and a line and byte column. A declaration name is
easier to give and can survive line movement. The graph already
learns [enclosing words](ocelot-learning-instructions.md#what-the-graph-learns).
Can it learn how to use them with full commits and automatic field selection?

## Plan

```mermaid
flowchart TD
 A[Freeze a new instruction on the same files] --> B[Use existing enclosing words with no code changes]
 B --> C[Compare two spellings, a declaration name and a byte location]
 C --> D[Inspect stopped and partial previews]
 D --> E[Check which cases actually need new knowledge]
 E --> F[Try repeated names, changed nesting and conflicting contexts]
 F --> G[Repeat on another language and after a restart]
 G --> H[Replay the comparison and account for regressions]
```

Start at `38290e55`. For each demonstration and each request use
`in NAME change OLD into NEW`, with the same names already supplied
to teach from Git. Give the target name from the selected historical
declaration. Keep the original selection, grading, order control,
incompatible compiler checks and second teacher policy. A name is
additional guidance. Do not infer developer time savings or
independent task success. Preserve the original answers. Keep a
separate explicit location requirement for removal of a nested call.

## First answers

On both teaching orders, the [first named attempt](../evaluation/reports/ocelot_native_20261229/role-history/five-named.json)
gave no exact answer on the two sibling requests. The SDK
instruction `in attempt_leaf_reader change ValueError into _AttemptBudget`
changed a budget check at line 29. The historical change at line
79 belongs inside `fetch`, which is inside `read`, which is inside
`attempt_leaf_reader`. The old rule recognized only the nearest
subject. Giving the outer name and an exact location together
excluded the desired change. Repeating the name on the historical
result also changed the wrong check.

On the [same library requests](../evaluation/reports/ocelot_native_20261229/role-history/library-named-grade.json),
39 of 98 first attempts were exact isolated changes, six matched
whole files and no other patch was issued. This used the two
additional lessons from the [second teacher](ocelot-finding-a-role.md#second-teacher).
With locations the scores were 40 and seven respectively. The
[reverse comparison](../evaluation/reports/ocelot_native_20261229/role-history/library-named-reverse-grade.json)
gave identical outcomes.

One **repeat** was wrong. In Packaging `82ca37d9`, the words
`in sys_tags change () into (warn=warn)` originally left two
possible sites. In the completed function, `generic_tags` had
received the argument. The prior learner redirected the same
words to `interpreter_name`, the one remaining empty call. A check
for existing results had excluded instructions with a name.
