# Using a demonstrated edit inside a larger block

30 December 2026, Melbourne. Start at `47b4ab1e`.

Ocelot can [change a complete expression](ocelot-instructed-values.md#change-a-scoring-expression)
after the teacher selects the level of syntax. A longer function
may share only part of its body with either example.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-from-examples/)
learns edits that can apply at other sites with different names or
expressions. [NES](https://arxiv.org/abs/2508.02473) separates location
from generation when suggesting what a developer might do next.
Here we can test both steps in the existing graph. Keep the evidence
and confirmation costs separate from the resulting patch.

## Plan

```mermaid
flowchart LR
 A[Learn from two complete groups] --> B[Check the common structure]
 B --> C[Find that structure inside a larger record]
 C --> D[Ask about positions with a unique match]
 D --> E[Bind local values and preserve the rest]
 E --> F[Reparse and compare the patch]
 F --> G[Check behaviour and negative cases]
```

1. Start with records outside programming. The user opts in to a
   search inside larger units. The graph needs a relation that
   already works on entire records. Use the same role constraints
   and require complete children of the requested container.
   Check changed names, unmatched types, exceptions, missing group
   information, unrelated nesting, multiple occurrences and replay.
2. Use the saved lesson from a different process. Check inserted
   and removed statements, data flow and the unmodified prefix
   and suffix. An eligible outer unit may contain two different
   matches. Withhold both in that case. A target position cannot
   make a partial or ambiguous match valid.
3. Revisit OzmaOS `79a23f6c`. The changed script maintains a list
   of documents and the digest of each source. The old writer
   cannot distinguish records with a common old value. This is a
   guided exercise. The developer has seen the patch. Include
   demonstration bytes, positions and any code supplied directly.
   Check the pinned regression on synthetic documents and test
   the consequences of omitting individual edits. Do not touch
   the checkout's actual documents.
4. Try the same mechanism with another file or application. Keep
   the guidance explicit. Do not count a repeated template as
   discovering the right algorithm.

## Ask about a sequence

Teach two short bodies and try the lesson in a third function with
different names and extra work either side. Use a new directory and
the [usual setup](ocelot-coding-ability.md#learn-from-a-working-edit).

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/repo"
git init -q "$repo"
printf 'def one():\n    request(a)\n    flush(b)\ndef two():\n    request(c)\n    flush(d)\n' > "$repo/show.py"
git -C "$repo" add show.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf 'def one():\n    send(b, a)\ndef two():\n    send(d, c)\n' > "$repo/show.py"
python -m scripts.ocelot_code --root "$repo" --learn-edits --unit 'block/*' \
  --file show.py --save-session "$work/state" --json > "$work/lesson.json"
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/lesson.json")
printf 'def run(p, q):\n    begin()\n    request(p)\n    flush(q)\n    end()\n' > "$repo/app.py"
recall=(python -m scripts.ocelot_code --file app.py --root "$repo"
        --load-session "$work/state" --recall-edits "$lesson")
"${recall[@]}"
"${recall[@]}" --within --json || test "$?" -eq 2
"${recall[@]}" --within --target-site 2:5
```

Ordinary recall has no proposal. With `--within` the graph
identifies one sequence on lines 3 and 4. Look at `windows` and
confirm the **enclosing block** at line 2, column 5. The resulting
patch replaces those two lines with `send(q, p)`. Both other calls
stay in place. The preview leaves the file untouched.

The [graph rules](../scripts/gen_binding_transfer_seed.py) require
consistent input and output group structure and a variable copied
from the input. They check the boundaries of complete siblings and
shift the surrounding groups after the substitution. The adapter
checks the resulting groups against a new parse. The
[record tests](../tests/test_binding_transfer_migrated.py) and
[code tests](../tests/test_code_practice_migrated.py) cover
ambiguity, lost structure and local names. This cannot establish
that the new calls have the same effects as the old ones.

## Guided OzmaOS replay

At `3083f320` the [three previews](../evaluation/reports/ocelot_native_20261229/ozmaos.json)
together reproduced `scripts/refresh-pinned-digests.py` from
`79a23f6c`. The two changes to record updates used ordinary recall
with `if_statement/*`. The third used `block/*` on a longer
function. Only `--within` found the writer on lines 76–92 after
the first two edits. One confirmation selected the block at line 35.
Each step read a saved session in another process. A second application
of each lesson produced no further patch.

The developer had seen the change and supplied **six examples**
(3,453 bytes counting both versions), including the old region on
parent lines 74–90 and the new 306-byte writer, with names varied
across demonstrations. Ocelot learned which values to carry into
the larger body. The teacher supplied the algorithm, document
names and formatting. This measures placement and substitution.

The upstream regression fails on the parent and passes on the
preview. It fails again if any one of the three edits is omitted.
The [driver](../evaluation/repository_coding/guided_ozmaos.py)
uses temporary files and synthetic documents. To repeat, set up
the [study environment](ocelot-native-learning.md#environment-for-the-history-exercises).
Omit `--check` to skip running the trusted regression.

```bash
python -m evaluation.repository_coding.guided_ozmaos "$study/ozmaos.json" --check
```

## Ozagia and the cost of guidance

An exploratory count used the latest 1,500 first-parent commits per
[project](../evaluation/repository_coding/binding_transfer.py) with
Ozma advanced to `da1aafca`. We dropped roots, merges and revisions
with an [excluded topic](../evaluation/repository_coding/transfer/sibling_history.py)
in a title or path. We found 1,163 Python file revisions with 2–256
lines added and 2–256 removed under the
[path filter](../evaluation/repository_coding/transfer/worked_inputs.py).
We also excluded unsuitable file modes, files over 256 KiB, carriage
returns, nulls, excluded topics anywhere in either version and failed
parses. We required unchanged text outside the outer blocks, the
same number of blocks and 2–64 changed blocks with different first
and second examples. Only **six** files had a third change to
predict. Nineteen stopped after two. None of these 25 pairs of
whole blocks shared the group layouts required by `--within`.

Two files in Ozagia had the same shorter statement changed twice
inside different blocks. We used these as guided examples after
inspection. The teacher wrote short demonstrations with different
values and the same edit, then accepted all the proposed locations
in the parent file. The [replay](../evaluation/reports/ocelot_native_20261229/ozagia.json)
at `cc33dbc1` reproduced both test files byte for byte.

| Revision | Change | Example bytes | Confirmations |
| --- | --- | ---: | ---: |
| `ba41b2fc` | Add a keyword argument to six methods | 322 | 6 |
| `0e4a7a4a` | Update two lambdas in separate try blocks | 654 | 2 |

Each file took two before/after examples. Whole-block recall from
those examples produced no edits. After applying each confirmed
preview, another query found no remaining matches. The
[driver](../evaluation/repository_coding/guided_ozagia.py)
uses independent CLI processes and does not run historical code.

```bash
python -m evaluation.repository_coding.guided_ozagia "$study/ozagia.json"
```

A simpler approach was cheaper here. In the
[one-example study](ocelot-one-example.md#first-run-on-the-development-files)
the method edit took one actual line and one answer to get the other
four lines. Use the smaller example when it already describes the
change. The extra context matters when the replacement depends on
several neighbouring statements.
