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

## Results

At `620d54eb` one more answer identified a single edit in
[all 35 generated cases](../evaluation/reports/ocelot_native_20261229/observable-edits.json).
The [exercise](../evaluation/repository_coding/observable_edits.py) taught substitution twice.
For each new expression it supplied the old and new integers in
the instruction. The teacher named the function, both arguments
and its expected result at (1, 1). That first example left
**every** candidate open. The graph then chose one input and
the teacher supplied its output.

| Evidence supplied | Exact patches | Wrong patches | Withheld |
| --- | ---: | ---: | ---: |
| Instruction | 0 | 0 | 35 |
| Instruction and first example | 0 | 0 | 35 |
| Also answer the graph's question | 35 | 0 | 0 |
| Instruction and exact position | 35 | 0 | 0 |

Every position in sums of two through eight terms was the
intended site once. Another function used the same integer.
All changed files matched exactly. A separate interpreter
checked 121 input pairs per file and the untouched function,
4,270 checks in total. This total includes the two labelled
points per case. Reversing each patch restored the original.
These questions can require substantial arithmetic from the
teacher. There is no evidence here of faster editing.

The [history count](../evaluation/reports/ocelot_native_20261229/observable-history.json) is a different result.
The usual path, change size and history filters selected 2,912
pairs of Python files. The [reader](../evaluation/repository_coding/observable_history.py)
excluded or could not read 1,778 pairs, including exclusions
based on content. Of 472 changed top-level definitions matched
by name, 384 had one to three positional parameters. **None
passed the return-expression checks on both versions.** There
was no historical opportunity to make the planned comparison.
Most repository tasks need ways to check parts of larger functions.

## Try a function example

Run from Ocelot with the [practice dependencies](ocelot-coding-ability.md#learn-from-a-working-edit).
Teach two small changes, then put a fresh file in a temporary directory.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
mkdir "$work/repo"
python - "$work/taught" <<'PY'
from contextlib import closing
import sys
from substrate.world_adapter import WorldAdapter
with closing(WorldAdapter(seeds=())) as agent:
    shown = agent.preview_working_edits("a.py", "x = 4\n", parent="x = 1\n",
                                        unit="integer", instruction="swap 1 for 4")
    agent.preview_working_edits("b.py", "def f(): return 5\n", parent="def f(): return 2\n",
                                instruction="swap 2 for 5", lesson_id=shown["lesson_ids"][0])
    agent.save(sys.argv[1])
PY
printf 'def due(n):\n    return n * 3 + 3\n' > "$work/repo/bill.py"
pin=$(sha256sum "$work/repo/bill.py" | cut -d' ' -f1)
ask_due() {
    cat > "$work/examples.json" <<EOF
{"sources":{"bill.py":"$pin"},
 "function":{"name":"due","parameters":["n"],
             "examples":[{"inputs":{"n":1},"output":9}$1]}}
EOF
    python -m scripts.ocelot_code --root "$work/repo" --file bill.py \
        --load-session "$work/$2" --save-session "$work/$3" \
        --ask-edit 'swap 3 for 6' --observations "$work/examples.json"
}
ask_due '' taught asked || test "$?" -eq 2
```

Ocelot asks about zero. Try giving either answer, starting
from the same question each time.

```bash
ask_due ',{"inputs":{"n":0},"output":6}' asked add
ask_due ',{"inputs":{"n":0},"output":3}' asked multiply
```

The first preview should add 6. The second should multiply by 6.
With `--json`, `effect.baseline.failed` and the `tested` entries
use zero-based example indices. Locations use one-based lines
and byte columns. Add `probes` inside `function` to supply an
explicit list of possible question inputs such as `[{"n":2}]`.
Without that list the graph tries combinations of zero, ±1,
±2 and ±4. It chooses an input giving the most distinct results
among the remaining alternatives. If the examples leave a tie
and none of those inputs separates it, the graph withholds the edit.

Use one Python file with one named, undecorated top-level function,
one to three positional parameters and a single integer return
expression. The syntax, intermediate values and outputs must fit
the [function reader](../domains/function_site.py). The graph
tests individual edits only inside the return expression. It
will also consider changes of operation such as replacing one
of two `min` calls with `max` after suitable demonstrations. A
patch can still fail on another input. [Report independent
checks](ocelot-check-feedback.md#record-a-check) on the reviewed
change before relying on it.

Reproduce the measurements with unused output paths and
[the five checkouts](ocelot-native-learning.md#environment-for-the-history-exercises).

```bash
python -m evaluation.repository_coding.observable_edits /tmp/new-examples.json
python -m evaluation.repository_coding.observable_history .. /tmp/new-history.json
```
