# Choosing an edit by its effect

30 December 2026, Melbourne. Start at `917b692e`.

A lesson replaces one integer with another. In `n * 3 + 3`,
changing either 3 to 6 gives 9 when n is 1. Changing both gives
12. The original graph recognised both sites in the expression.
It asked for a position or approval of the pair. A function
example in `--observations` raised a format error. A useful next
step would be to ask about another input such as zero, then use
the resulting distinction to propose one edit.

[Interactive patch filtering](https://arxiv.org/abs/2004.08746)
uses developer answers to eliminate unsuitable patches.
[iFix](https://arxiv.org/abs/2503.00618) compares runtime values
across patches. The [program synthesis survey](https://www.microsoft.com/en-us/research/wp-content/uploads/2017/10/program_synthesis_now.pdf#page=114)
explains why two programs that agree on the examples may still
prompt a question. The experiment here uses Ocelot's own
[function verifier](../scripts/gen_function_practice_seed.py).
It can evaluate terms for one small return expression without
executing a repository file.

## Plan

```mermaid
flowchart TD
 A[Teach a named edit] --> B[Find supported alternatives]
 C[Name a function and required results] --> D[Read the original expression]
 D --> E{Does an example fail}
 E -->|No| F[Leave it unchanged]
 B --> G[Request one reading per eligible single edit]
 E -->|Yes| G
 G --> H[Verify all the examples for each proposal]
 H --> I{How many remain}
 I -->|None| J[Report no supported repair]
 I -->|Several| K[Look for an input on which the results differ]
 K --> L[Ask about the result or report ambiguity]
 L --> C
 I -->|One| M[Check the rendered bytes and prior counterexamples]
 M --> N[Preview and run separate controls]
```

1. Use one file and one top-level function in the existing integer
   grammar. Require source identity and a supported instruction.
   Never extend the search to an untested function or an unsupported
   location. Withhold on missing readings, unsafe arithmetic,
   overlapping sites or a prior possible result. Test both a
   multi-site ambiguity and an ordinary one-site prediction.
2. The graph requests the alternatives and verifies them. The
   adapter renders and reads only what the graph requests.
   Accept no more than 16 alternatives. Distinguish no repair,
   no change, a unique repair and multiple matches. Avoid asking
   for a target position when expected behaviour can decide.
3. Test across save and reload and with selected rules disabled.
   Exclude already labelled points from questions. Count the
   examples and answers required, wrong edits and abstentions.
   Include equivalent alternatives that no question can separate.
4. Compare the instruction alone, one example, responses to the
   graph's questions and the original exact-position option.
   Test all positions of an integer in a sum of two to eight
   weighted terms. At an all-ones input each change should look
   equally good. Vary the replacement and parameter names. Test
   the patch on additional inputs in an independent interpreter.
5. Separately inspect the five [pinned histories](../evaluation/repository_coding/comparison_history.py).
   Count changed top-level functions, those in scope, those with
   a single changed integer and those where the site is ambiguous.
   Compare with changing all occurrences and with an exact site.
   An empty population is a result. Keep data from mutations and
   actual changes separate.
