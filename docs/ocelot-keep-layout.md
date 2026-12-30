# Keep the target's layout

30 December 2026. Start at `931a3fbc`. In the
[second answer comparison](ocelot-agree-on-scope.md#one-more-answer)
the instruction required an edit at 331 sites. Six misses
had different spacing or punctuation from the demonstrations.
Another sixteen were in files where the examples themselves
used different layouts. The other seven involved local names.
Keep those checks.

[Separator syntax trees](https://homepages.cwi.nl/~storm/publications/sst2019.pdf)
separate the material between children from the children themselves.
[Layout preservation in refactoring](https://eelcovisser.org/publications/2011/JongeV11.pdf)
makes the unmodified source available to the transformation.
[Lossless syntax trees for collaborative programming](https://drops.dagstuhl.de/storage/00lipics/lipics-vol372-ecoop2026/html/LIPIcs.ECOOP.2026.5/LIPIcs.ECOOP.2026.5.html)
show why structure and exact text can both matter. For Ocelot
the question is when two examples warrant **keeping** the text
between values on a different observation.

## Plan

```mermaid
flowchart LR
 A[Read named values and material between them] --> B[Check which bytes stayed fixed in each pair]
 B --> C[Find a repeated role and its separator]
 C --> D[Replay the example using only values]
 D --> E[Check both scope and punctuation on a fresh input]
 E --> F[Carry only the learned values]
 F --> G[Reinsert the target's own separators and parse again]
 G --> H[Compare the exact file and run a separate check]
```

* Use ordinary graph terms to recognise a sequence with repeated
  roles inside two boundaries, with or without a preceding label.
  Require a consistent separator. Permit one copy immediately
  before the closing boundary. Preserve all intervening bytes
  on the target. The parser can expose the roles and the original
  slices. Put no language, token, project or identifier names
  into this rule.
* Require evidence on both sides of every teaching edit and on
  every new occurrence. Test repeated inputs, different punctuation,
  comments between elements, different arity, changes to spacing
  by the teacher, explicit targets, exceptions, contradictory
  observations and a damaged lesson. Include a non-code example.
* Freeze the rule before an unrelated transfer. Save and reload
  the graph. Verify the [two kinds of question](ocelot-agree-on-scope.md),
  including changed values on several lines. Check the CLI with
  the rule authors and the separate editor absent.
* Compare every patch on the same 135 files, both unanswered
  and with the same response policies. Count any new question,
  lost proposal, wrong edit, refusal or changed control. Keep
  the first results even if a correction is necessary. These
  inspected files cannot measure independent ticket completion.
