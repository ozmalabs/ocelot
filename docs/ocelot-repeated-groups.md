# Carry an edit through a repeated operation

30 December 2026. Begin with `3e671d81`. In the
[recorded calls](ocelot-select-structure.md) two edits in Ozagia
changed a path calculation. Neither a supplied view of a call
nor the automatic view recovered either remaining change.
The [earlier work on groups](ocelot-contained-edits.md) also
withheld both. The original two examples always used the
same quoted directory. That is weak evidence for what to do
with a variable. A [later run](ocelot-moving-a-value.md#result)
found both sites and asked about the first use of the variable.

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
learns transformations from changed programs. The [Stratego traversal
combinators](https://spoofax.dev/background/stratego/strategy-combinators/traversal/)
separate which subterms to visit from the rewrite itself.
[Code transformation rule synthesis](https://arxiv.org/abs/2609.03592)
evaluates how far examples carry across changes. Here we can hold
an already learned rule fixed and ask how much of the difficulty
lies in finding a place to apply it.

## Plan

```mermaid
flowchart LR
 A[Compare known examples and an extra lesson] --> B[Freeze offered sites and resulting patch]
 B --> C[Check tests on the original and partial changes]
 C --> D[Measure the link around a complete group]
 D --> E[Recognise more copies of that operation]
 E --> F[Rebuild the enclosing groups]
 F --> G[Require one site per record and explicit confirmation]
 G --> H[Reparse and compare every group]
 H --> I[Check transfer on a different operation]
 I --> J[Repeat the project checks and other guided changes]
```

* The teacher shows two short changes to expressions in a
  different file. Vary the first component. Retain the operation
  that joins it to the rest. Use `--learn-edits --within` without
  a grammar name. Reload on the same working file as before,
  where two changes to binary paths have already been made.
  Record the first response, then approve **every offered
  address**. No expected locations go into the request. Retry
  on the result. This is a guided exercise on a known file.
* Compare full files with Ozagia `8267c65b`. Run its five module
  tests on the parent, working file, partial changes and full
  result. Separately create a nested package with direct and
  directory targets. Check every discovered target. The tests
  run against an isolated copy. Do not build a package.
* Require evidence for the side, grouping and linking token in
  each teaching pair. Check each enclosing level in the graph.
  Keep ordinary lessons and the prohibition on crossing an
  unrelated boundary. Test both directions, a different operator,
  an incomplete group, duplicate matches, local names, exceptions,
  a record outside programming, restart and a second application.
* Revisit the isolated CLI and previous guided exercises. Count
  changes to prior proposals, extra questions and supplied work.
  A successful extra lesson leaves the original result from two
  examples alone unchanged as evidence.

## What changed

The [first run](../evaluation/reports/ocelot_native_20261229/chain-before.json)
with graph `3e671d81` selected `binary_operator/*` and found one
of the two remaining calls. The same operation had a second
enclosing group in the other call. Treating any enclosing
group as a possible match would also cross unrelated boundaries.

At `b2984a4f` the [graph](../scripts/practice_chain.py) records
which edge of a group changed and what joined it to the other
operand. It requires one complete child of the enclosing kind
on input, a complete replacement and the same marker on both
sides of the demonstration. Every example must agree. The graph
can then verify up to 32 enclosing groups on the same side. It
checks the whole structure of the matching child. A second
possible child, a different operator or a crossing boundary
withholds the change. Each ancestor keeps its place and its end
moves by the size of the edit. The [reader](../domains/code_practice.py)
checks the resulting groups against a fresh parse. Neither
the reader nor the runtime needed a change here.

## Ozagia result

The Python module `src/ozagia/core/rust_modules.py` searches for
targets relative to a manifest. Its helper already adds the
manifest's directory. Several callers added it too. The effect
could go unnoticed when the manifest was at the root.

In addition to the two binary path edits already in the
historical exercise, the teacher supplied these **two examples
in another file**, 128 bytes across both versions.

```diff
-use(Path(manifest_dir) / entry / tail)
-use(Path(manifest_dir) / column / rest)
+use(Path(entry) / tail)
+use(Path(column) / rest)
```

The [repeat](../evaluation/reports/ocelot_native_20261229/chain-after.json)
found both sites on lines 319 and 322 after a restart. Two
confirmations gave exactly the historical file. Repeating the
request offered no sites. Both runs inferred the same syntax
unit. Without the extra lesson neither run offered a site.

| File | Pinned module tests | Nested target checks |
| --- | ---: | ---: |
| Parent | 5/5 | 0/6 |
| Two edits already shown | 5/5 | 2/6 |
| Plus the first missing call | 5/5 | 4/6 |
| Plus the second missing call alone | 5/5 | 4/6 |
| Both, identical to the historical file | 5/5 | 6/6 |

The [test driver](../evaluation/repository_coding/repeated_groups.py)
creates independent cases for binaries, tests and benchmarks.
Each has a file and a directory variant under a nested package.
Only the complete version found all of them. The original
test suite missed this difference. We knew the solution when
designing the exercise. Ocelot did not diagnose the bug,
select the operation or write the checks.

After freezing the graph, a [power expression](../tests/test_practice_chain_migrated.py)
tested the other direction. Python and JavaScript transferred
the change on the right. A parenthesized case was left alone.
Both directions of a route record also retained the exact group
boundaries. All [five earlier guided steps](ocelot-choose-a-unit.md#results-with-the-extra-context)
gave the identical report, including unconfirmed suggestions.

## Try the right operand

In a temporary Git repository, commit a file `teach.py` with the
two removed lines below. Replace them with the added lines and
leave the change in the working tree. Put the third expression
in a separate file `events.py`.

```diff
-emit(n ** x ** count(base))
-emit(m ** y ** count(base))
+emit(n ** twice(x))
+emit(m ** twice(y))
```

```python
emit(size(k) ** 3 ** power ** count(base))
```

From Ocelot with `repo` set to that repository and `state` to a
fresh path outside it, teach and then review the site.

```bash
run=(python -m scripts.ocelot_code --root "$repo" --within)
lesson=$("${run[@]}" --file teach.py --learn-edits --save-session "$state" --json |
    python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])')
recall=("${run[@]}" --file events.py --load-session "$state" --recall-edits "$lesson")
"${recall[@]}" || test "$?" -eq 2
"${recall[@]}" --target-site 1:6
```

The preview ends in `3 ** twice(power)`. The lesson changes
the calculation deliberately. Check its meaning before use.
