# Extending a named group

29 December 2026. Begin at `37230e94`. A [recorded revision](ocelot-record-transfers.md)
in Ozma `916d3b81` changes the way several methods access a shared
object. In two demonstrations the same object gains the same chain
of method calls. The following method names differ. The current
learner sees no shared text after the insertion. It withholds all
remaining edits. This is a development case.

## Plan

```mermaid
flowchart TD
  A[Observe typed fields and group boundaries] --> B[Find a shared insertion]
  B --> C[Require the original group in both versions]
  C --> D[Check that the outer group still ends with one varying field]
  D --> E[Require the extension itself to form a group]
  E --> F[Replay every example]
  F --> G[Check the same groups and surrounding roles on a new record]
  G --> H[Skip existing or partial extensions]
  H --> I[Render and check the affected units]
```

* Limit the experiment to an insertion after a shared start when
  there is no matching text on the right. Require a repeated boundary
  field and evidence of a complete inner group up to that boundary.
  The longer prefix must also form a group. The next field must vary
  in value and keep the same kind inside the same enclosing group.
  Use no programming language names or literal delimiters in the rules.
* Require support from a non-code example. Refuse missing, shifted or
  conflicting groups. Keep the usual exclusions and enclosing roles.
  Confirm reuse after restart and the effect of removing evidence.
* Replay both views of the 120 mixed files with two examples and
  the 37 with three. Count changes to the 83 and 21 respective controls.
  Keep any effects on the other recorded and constructed tasks visible.
  A complete scoped exercise leaves the rest of the revision undone.
