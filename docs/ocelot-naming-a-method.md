# Teach a change in a particular method

31 December 2026. Start at `1e367572`. The instructor can already
[teach the role of a name](ocelot-naming-a-coding-scope.md) inside
a top-level function. In a class, two independent implementations of
the same operation can legitimately use the same name. An instruction
such as `in Preview.render change fetch into load` should tell the graph
which declaration the instructor means even when both classes refer
to `fetch`. Moving the class should preserve the meaning.

## Motivation

[CODESTRUCT](https://arxiv.org/abs/2604.05407) describes addressing
named syntax trees and checking that edits parse.
[SHERLOC](https://arxiv.org/abs/2606.24820) distinguishes finding a
file from supplying a diagnosis a repair can use.
[Agentless](https://arxiv.org/abs/2407.01489) separates location,
repair and validation. Those studies concern model-based agents.
Here the question is how far Ocelot can go using the existing graph
operations and two local examples. Measure what the instructor
supplies at each stage. A matching location alone earns no credit.

## Plan

```mermaid
flowchart TD
 A[Freeze real method changes and two examples per role] --> B[Measure the existing graph]
 B --> C[Read declarations and their enclosing syntax]
 C --> D[Match both parts of the requested name in each revision]
 D --> E[Learn which word refers to the pair of declarations]
 E --> F[Find a fresh site after restart]
 F --> G[Swap the classes and reverse the teaching]
 F --> H[Refuse repeated identities and unrelated inner scopes]
 G --> I[Replay history and grade the isolated change and the complete file]
 H --> I
 I --> J[Check a historical change with tests, including another implementation]
```

## Method

Start with the same five project pins, path and source limits, and
[split by grammatical role](ocelot-finding-a-role.md#historical-comparison).
Use direct named methods in bodies of top-level Python or JavaScript
classes. Keep test sources in this sibling replay. Use direct definitions
to keep the first exercise small. Exclude a repeated class within a file
or a repeated method in one class. A class and method may have the same
name. Qualify the method with the class name everywhere. Select changes
of exactly one named field inside a method. Ignore blank, long or
multiword fields as in the earlier study.

Teach using the first two distinct examples per role from raw Git
snapshots and let the graph infer the field. Test all remaining
eligible changes in each group, including the cases for which it
cannot use a teacher. Give both spellings in every instruction.
Separate the result with a line and column from the location-free
attempt. Retain string replacement as a comparator. Repeat on
finished files to detect edits that should have stopped. Keep the
first answers, repeat in reversed teaching order, and identify any
subsequent change as development. This replay reuses familiar
histories and supplies the right address by name. It tests
instruction following. It says little about bug finding.

## The sibling sample did not leave a test case

The first [sibling selection](../evaluation/reports/ocelot_native_20261229/named-methods/first.json)
at `d1008ada` yielded only four eligible changes among
3,034 file pairs considered. All four were already exposed.
Two changed the target of a call. Each of the other roles occurred
once. Applying the two-example split leaves **zero** targets.
There is no success rate on these projects under this protocol.

Before changing the graph, repeat the same sampling and grading
on the original [sixteen development libraries](ocelot-learning-argument-placement.md#additional-library-check)
using their previous exclusions for test paths and prior references.
Preserve the first answers. Report teacher failures alongside the
number of resulting misses. Keep the four sibling cases available
for separate exercises with explicitly supplied examples. Do not
mix these cases with the [new library comparison](ocelot-separate-library-check.md).

## Baseline for the development libraries

Among 12,225 file pairs, the [method selector](../evaluation/reports/ocelot_native_20261229/named-methods/library-selection.json)
found 259 changes. Forty-seven went to teaching, two were excluded
and 210 became targets. Every teaching group with targets stopped at
`missing_declaration` on the first qualified name. That meant
[zero of 210](../evaluation/reports/ocelot_native_20261229/named-methods/library-before-grade.json)
with or without a location. Global string replacement reproduced 81
isolated changes, including 26 entire files, and changed 129 other
files differently.

## Reading a qualified name at `71f5bd4b`

The syntax reader records each body, its enclosing declaration and
the number of siblings with the same compiler spelling. The
[graph](../scripts/practice_units.py) tests a proposed qualified
name on both versions and requires uniqueness at both levels. It
also checks that a varying word denotes the same pair of declaration
kinds in each demonstration. A closer declaration blocks transfer
to a nested call. An explicit line cannot make the wrong name fit.
The assembled text is compared directly with the word from the
request. Equality of whole tuples would distinguish a calculated
text value from the stored word even with identical text.

[The first run](../evaluation/reports/ocelot_native_20261229/named-methods/library-initial-grade.json)
produced ten exact changes of 210, no other edits, zero whole files
and zero edits to finished files. Supplying the location gave the same
ten. The [reverse order](../evaluation/reports/ocelot_native_20261229/named-methods/library-initial-reverse-grade.json)
gave identical outcomes in every case. Of the 200 omissions, 28
requested clarification, 21 gave no change and 151 had no usable
lesson. All six affected roles had at least one historical example
whose surrounding file the current Python compiler could not read.

The [tests](../tests/test_practice_methods_migrated.py) cover
Python, JavaScript and TypeScript, including two classes with
the same method name, moved classes and changes to the stored
lesson. This names a declaration by syntax. It says nothing about
which implementation will be called at runtime.

## Repeat the comparison

In the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
use a private output directory. Omit `--libraries` and supply the
five sibling repositories to repeat the empty split.

```bash
set -e
directory=$(mktemp -d)/methods
compare=(python -m evaluation.repository_coding.transfer.role_history "$libraries" "$directory")
"${compare[@]}" --libraries --members
"${compare[@]}" --run initial --named --auto
"${compare[@]}" --run initial-reverse --named --auto --reverse
"${compare[@]}" --grade initial
"${compare[@]}" --grade initial-reverse
```

## Two methods called `_run`

The sibling example `621a2768` contains two implementations of
`_run` in `tests/test_audio_outputs.py`. The instructor supplied
two unrelated classes in [a short local history](../evaluation/repository_coding/method_demo.sh).
In each example a call on an intermediate result becomes a direct
call on an attribute of the original object. Both the function
and argument names differ. The intended effect in Ozma is to call
`asyncio.run(coro)` in place of
`asyncio.get_event_loop().run_until_complete(coro)`.

At `71f5bd4b` the graph identified each method. The reader rejected
the location-free preview because the number of calls fell from
118 to 117. With `--target-site 89:16` and `--target-site 239:16`
the graph could explain both losses and reproduced the entire
historical file. On Python 3.14.10 the old file had 13 errors
in 26 tests, the first change left one error and both passed all
26. This was a separate development exercise after viewing the
target. Keep that distinction.

Test a stronger address. Require a unique qualified member as
established by the demonstrations, the input and output words,
one surviving candidate and the [same proof for dropping one nested call](ocelot-changing-nested-calls.md).
Withhold on a missing owner, a second candidate, an unobserved
shape, a changed binding or another occurrence inside the selected
field. Do not change the rule for ordinary unqualified requests.
Exercise either change alone and both orders on the real module
without giving the coordinates. Require exact file equality
before awarding the combined result.

### Result without coordinates

The [command-line replay](../evaluation/repository_coding/method_demo.sh)
reads the fixed parent of `621a2768`. It trains from two committed
examples, saves the session and reloads it before each request.
It gives the qualified name and both spellings in each instruction.
The instructor supplied the target filename. For example,

```text
in TestAudioOutputManager._run change asyncio.get_event_loop().run_until_complete into asyncio.run
```

No line or column is supplied. The graph uses the full address to
select a single member. If the demonstrated replacement removed one
nested occurrence it checks the same structural evidence at the
specific field. The reader accounts for the omitted call again
after parsing the new text. In one negative control the same call
appeared in a statement and a return expression. The graph initially
offered one change and asked about the other. It now withholds
both until that ambiguity is resolved.

| Requested method | Tests run | Errors | Failures | Skips |
| --- | ---: | ---: | ---: | ---: |
| Neither | 26 | 13 | 0 | 0 |
| `TestAudioOutputManager._run` | 26 | 1 | 0 | 0 |
| `TestAudioOutputManagerLifecycle._run` | 26 | 12 | 0 | 0 |
| Both, in either order | 26 | 0 | 0 | 0 |

Both orders reproduced the entire historical file byte for byte.
The result repeated after the ambiguous-call correction.
This is a supervised replay of two named helpers in one test
file. The checks ran independently of the learner. The instructor
provided the new API and the order of the requests. The graph did
not infer the need to migrate the second method or the rest of
the commit.

Run from Ocelot with the trusted Ozma history, Python 3.14.10,
Git and the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises).

```bash
bash evaluation/repository_coding/method_demo.sh ../ozma
```
