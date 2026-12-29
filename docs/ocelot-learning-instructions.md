# Learning an edit instruction from demonstrations

30 December 2026. Start at `b803f007`.

The [first hunk study](ocelot-choose-a-unit.md#separate-comparison-on-first-edits)
gave Ocelot an edit in 41 files. It finished none of the 19 with
more work left. Even related edits often needed information outside
the example. Can the instructor teach a short, reusable instruction
and then supply new information through the instruction itself?

[Learning Language Games through Interaction](https://aclanthology.org/P16-1224/)
asks how people and a system can establish meanings for language
through use. [Compositional Program Synthesis from Natural Language
and Examples](https://www.microsoft.com/en-us/research/publication/compositional-program-synthesis-natural-language-examples/)
combines words and demonstrations as evidence about a desired
program. Here the question is whether Ocelot can learn a relation
between changing words, fields it reads and fields it writes.

## Plan

```mermaid
flowchart LR
 A[Short instruction and observed edit] --> B[Compare aligned demonstrations]
 B --> C[Recover which words name inputs or results]
 C --> D[Replay the complete evidence]
 D --> E[Find a supported lesson for another instruction]
 E --> F[Check local scope and matching sites]
 F --> G[Preview and read back the candidate]
 G --> H[Run separate checks on new inputs]
 D --> I[Withdraw or contradict an example]
 I --> E
```

* Start with one order of words per lesson. Keep the existing
  binding, parsing, site selection and checkpoint facilities. Let
  the graph learn the words, correspondence and direction. Keep
  language examples out of the seed. Use an unrelated record type
  as well as code, and test novel words with no English meaning.
* Teach two different changes and ask for a third with previously
  unseen names. Try reversing just the two names in the request and
  changing just the words of the instruction. Check ambiguous
  lessons, unseen roles, protected sites and unsafe substitutions.
  Remove the responsible rules and check that the ability disappears.
* Verify the result after a restart, with independently checked
  behaviour and an unchanged control. Count the teaching cost,
  restrictions on wording and required addresses. Try a previously
  inspected project change separately from any new transfer test.
  Keep the first results for every new sample.
