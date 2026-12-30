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

## Teach a short instruction

From an Ocelot checkout with the [practice dependencies](ocelot-native-learning.md#environment-for-the-history-exercises),
try two demonstrations and two requests. Every invocation starts
a separate process. Use trusted sessions in private storage.

```bash
set -eu
work="$(mktemp -d)"
repo="$work/app"
git init -q "$repo"
printf 'send(user)\n' > "$repo/one.py"
printf 'fetch(order)\n' > "$repo/two.py"
printf 'add(page)\nemit(note)\n' > "$repo/future.py"
git -C "$repo" add --all
git -C "$repo" -c user.name=Guide -c user.email=demo@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm original
printf 'post(user)\n' > "$repo/one.py"
python -m scripts.ocelot_code --root "$repo" --file one.py \
  --learn-edits --unit auto --describe-edit 'route send through post' \
  --save-session "$work/start" --json > "$work/record" || test $? -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/record")
printf 'read(order)\n' > "$repo/two.py"
python -m scripts.ocelot_code --root "$repo" --file two.py \
  --learn-edits --lesson "$lesson" --describe-edit 'route fetch through read' --load-session "$work/start" \
  --save-session "$work/saved"
python -m scripts.ocelot_code --root "$repo" --file future.py \
  --ask-edit 'route add through emit' --load-session "$work/saved"
python -m scripts.ocelot_code --root "$repo" --file future.py \
  --ask-edit 'route emit through add' --load-session "$work/saved"
git -C "$repo" diff --exit-code -- future.py
```

The first demonstration [selects the call](ocelot-teaching-scope.md) and
asks for a different example. The second
teaches the graph that word 2 must match the callee and word 4
supplies the new one. It has also observed that the argument
survives. The first request changes only `add(page)` to `emit(page)`.
The second changes only `emit(note)` to `add(note)`. Both previews
start with the same file on disk.

* Pair `--describe-edit` with `--learn-edits` and a changed working
  file. To extend the same lesson, load the session and give its
  `--lesson` ID. All demonstrated changes in one invocation receive
  the same description. The teaching step offers no further changes.
* To use it, give `--ask-edit` with the saved session. A different
  connecting word gives `unknown_instruction`. If several lessons
  fit, inspect them and supply one `--lesson` ID. A word has to
  identify an input or the [enclosing record](ocelot-missing-inputs.md#learning-which-record-a-word-names).
  Only one eligible site may match before
  the graph will propose an edit without explicit locations.
  Otherwise select sites with `--target-site`. The usual
  [address and protection options](ocelot-coding-ability.md#specify-the-evidence)
  still apply.
* Text must fit in 1,024 bytes and 1 to 64 words on one printable
  line. Whitespace separates words. Case and punctuation matter.
  Use one word order and at least one fixed word. The input layouts
  and result layouts each need to agree across the examples, except
  when an [insertion](ocelot-instructed-insertions.md) retains an
  unchanged list of variable length. The two sides may differ.
  The graph considers up to 64 examples and 128 fields per side.
* The CLI numbers words and fields from 1. In JSON the arrays
  `inputs` and `outputs` under `word_roles` and the word `index`
  all start at zero. A gap between tokens can occupy a field.

## What the graph learns

The adapter splits text and supplies grammar facts. In the
[seed generator](../scripts/gen_binding_transfer_seed.py),
`instruction_relation` pairs the words with each observed
input. The existing learner recovers what varied, which positions
always agreed and which values reached the result. A new request
must satisfy the same fixed words and equalities. A changed word
must have some role. A varying input that disappears must be
accounted for by a word. Every example must replay. Withdrawing an
example, changing a description or altering the learned relation
invalidates the old support.

`binding_interpret` looks for a current verified practice owned by
that agent. `binding_predict` checks the input, learned scope,
reserved names, exceptions and requested sites. A separate parse
must agree with the predicted fields and the named groups shared
by the results. This also checks the syntax kind in an opaque role,
such as the difference between an identifier and a call used as
a callee. A successful parse cannot establish intended behaviour.
The Python binding check uses named enclosing functions and classes.
It does not trace imports, dynamic dispatch or JavaScript scope.

In the [record checks](../tests/test_binding_transfer_migrated.py),
two agents learn opposite meanings for `miv dry dar store` from
different demonstrations on shipments. One agent with both
lessons asks which was intended. In the [source checks](../tests/test_code_practice_migrated.py),
a new word supplies the same text in two different positions.
Running the proposed small program changes its answer from
`local 17` to `west 17 west`. No model, external editor or new
runtime operation supplies the mapping. Removing the graph rule
that selects a lesson stops automatic use in the coding probe.

## Guided lines in two inspected files

On `ec9f7dda` the [CLI replay](../evaluation/repository_coding/taught_words.py)
loaded the same agent with both lessons. Each successful lesson
used two synthetic edits. Only a file and an instruction were supplied
at use time. Each call reloaded a session. Teaching bytes below
count the two revised files, excluding their original versions,
descriptions, grammar selections and any failed experiments.

| Request | Teaching bytes | Request bytes | Match in parent | Full file |
| --- | ---: | ---: | --- | --- |
| `let lookup accept descriptor` | 155 | 28 | SDK line 82 | No |
| `check drag against e field pointerId` | 112 | 36 | Studio line 908 | No |

For the SDK at `9ad77016` the first unit `function_definition/parameters`
left the default value together with the name. It gave
`unbound_output`. Expanding the unit to
`function_definition/parameters/default_parameter` exposed the
name and produced `def lookup(self, operation_id, *, descriptor=None):`.
The SQL change and receipt validation are still missing. Studio
at `ad76155c` used `if_statement/*`. The guard also needs a change
that records the pointer ID. The first grader missed the Studio
match because a separate insertion shifted the reference to line
909. Aligning the one-line replacement in the full diff corrected
the grade with the original patch digest unchanged.

The [recorded comparison](../evaluation/reports/ocelot_native_20261229/taught-words.json)
includes the coarser unit and checks for both an absent input and
an unfamiliar instruction. Neither control produced a change.
No historical code ran in this study. These are exercises chosen
after inspecting the edits. They establish limited transfer under
precise instruction. They give no success rate on new tickets.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.taught_words .. "$out/words.json"
```

## What if one word is unknown?

With [`--infer-word`](ocelot-completing-instructions.md#try-a-missing-word)
and trusted tests, `--ask-edit 'route min to ?'` can use other calls
in the file as candidates. Ocelot needs demonstrations that teach
both changing words and their roles.
