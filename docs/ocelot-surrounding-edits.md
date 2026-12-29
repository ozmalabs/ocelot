# Learning what to keep between two additions

30 December 2026. Start at `22385768`.

[Ozagia](ocelot-call-history.md) added a project plan preview
in `1b954697`. The observer runs once before the plan is computed
and once after. Start from the new module with **just those two
calls removed**. The developer has seen this commit. The planner,
observer, their definitions and all validation already exist.
Can two much shorter examples teach where those calls belong?

The [earlier block learner](ocelot-contained-edits.md) requires
the same groups at the same offsets in its examples.
[Refazer](https://arxiv.org/abs/1608.09000) studies how to
generalise syntax edits across programs. Here the question is
which part can vary in size if all demonstrations keep it intact.
Use only the existing graph operations and already observed
groups, including examples outside programming.

## First trial

Show `one = plan_project_wave(x)` and
`two = plan_project_wave(a, b, limit=2)`, each between
calls to `observe_all()` in the new version. The inputs use
bodies of small functions with the observer in local scope.
Both ordinary recall and `--within` give `inconsistent_layout`
on Ozagia and on a shorter function using a different keyword.
The view `function_definition.body/expression_statement/assignment/call`
can leave the arguments as one field but still needs the whole
body to match. It declines the larger body.

The Ozagia module has nine tests at the pinned revision. Eight pass
with the gap. All nine pass on the upstream change. They also all
pass with both calls on the same side of planning. Count order
separately from the number of observations.

## Plan

```mermaid
flowchart TD
 A[Observe at least two pairs of different widths] --> B[Find one intact child copied into each result]
 B --> C[Check identical additions on each side and replay every group]
 C --> D[Identify the smallest common variable group]
 D --> E[Learn the stable outer fields and context]
 E --> F[Match one complete child of a larger record]
 F --> G[Check bindings and reject partial or duplicate applications]
 G --> H[Ask which enclosing record to use]
 H --> I[Insert both sides and verify all groups after parsing]
 I --> J[Check the fixture, the upstream tests and the actual event sequence]
```

Use the same two demonstrations throughout. Test the effects of
a changed name, different scope, lost groups, extra or partial
insertions, ambiguity, removal of a graph rule, new arguments
and an altered example after restart. Do not edit Ozagia or
make dispatches. Observe an in-memory plan over fixed records
and the before and after calls in a temporary checkout.
