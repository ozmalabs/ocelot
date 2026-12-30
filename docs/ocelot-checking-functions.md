# Can the project answer a question?

30 December 2026. At `d2eab167` the [record learner](ocelot-record-shapes.md)
can ask which field identifies a row. An existing test suite may already
distinguish the alternatives. The CLI accepts `--test-edits` for working
edits, but a function learnt from examples has no such option.

## Evidence and limits

[Smith and colleagues](https://people.cs.umass.edu/~brun/pubs.php?bib=pubs%2Fbrun.bib&key=Smith15fse)
assessed repairs with tests kept out of the repair process and found
that passing the original suite could hide poor generalisation.
[Structured Comp-UT](https://arxiv.org/abs/2612.20535) studies
checking fixes and regressions separately in offline evaluation.
[Test-Centric Code Generation](https://arxiv.org/abs/2612.05192)
investigates using different kinds of tests to distinguish candidate
implementations. Ocelot needs its own measurements. Use the existing [comparison rules](../scripts/practice_checks.py)
and trusted test runner. Keep separate inputs for evaluating transfer.

## Plan

```mermaid
flowchart LR
 A[Examples] --> B[Find all compatible expressions]
 B --> C{One to eight choices}
 C -->|No| D[Withhold the patch]
 C -->|Yes| E[Run baseline and candidates in both orders]
 E --> F{Same files and stable named checks}
 F -->|No| D
 F -->|Yes| G[Compare fixes and regressions]
 G --> H{One candidate passes everything}
 H -->|None| D
 H -->|Several| I[Keep the question open]
 H -->|Yes| J[Read back and verify against examples]
 J --> K[Preview a draft]
 K --> L[Check fresh labels before reuse]
```

1. Start with a new collection function in a supplied file. Have
   the graph specify the comparisons. Never take the first few
   members of a larger set. Keep the ordinary learning path when
   the user does not opt in to running trusted tests.
2. Check the original and all alternatives twice. Require matching
   source digests, suite identity and complete sets of test names.
   Preserve passing tests and account for every failure. A test
   result must never be substituted for a labelled example.
3. Change the examples in the two Ozagia exercises so two keys
   agree. Leave the rest of the module intact. Compare no checks,
   a weak subset and the full 36-test module. Withhold changes if
   tests conflict, the evidence changes or no unique result remains.
   Measure held-out inputs including repeated IDs. Report the
   original and extra supervision separately.
