# Ocelot handoff, 30 December 2026

**Use Ocelot for supervised edits you can demonstrate.** It can
learn what your words mean in one kind of change and reuse the
instruction after a restart. [Try one demonstration and a question](ocelot-confirm-an-instruction.md#try-a-question).
The CLI previews a patch. You decide whether to apply it and how
to check the result.

The [existing substrate](../CLAUDE.md#architecture-rule--the-agent-is-rust)
runs the graph. Author decisions in the
[binding rules](../scripts/gen_binding_transfer_seed.py) or
[function rules](../scripts/gen_function_practice_seed.py).
Keep source observations, parsing, rendering and checks at the
boundary. This phase started at `a58ee2b8` and changes no Rust
source. The separate `milestone/behavioural-repair` experiment is
outside this line of work.

## What works

The [coding guide](ocelot-coding-ability.md#worked-examples-and-limits)
lists what each exercise established and what the instructor had to
supply. These exercises cover different levels of guidance.

* [Give two examples](ocelot-paired-changes.md#keep-the-arguments).
  Review exactly which values Ocelot proposes to preserve. Save the
  answer and try a different file after restarting.
* [Teach a sequence](ocelot-learned-sequences.md#try-a-single-instruction).
  Use `--ask-edit` for either one step or a learned sequence.
  [The same phrase](ocelot-learned-sequences.md#what-changed-for-the-instructor)
  recovered five Studio edits with 79 trusted test runs after training.
* [Repeat one step](ocelot-combining-partial-edits.md#try-a-repeated-step).
  Two incomplete edits led the graph to combine three placements
  in one SDK module. Both requirements mattered. With one missing
  the preview passed the supplied checks and failed project tests.
* [Follow a new row](ocelot-corresponding-rows.md#try-a-lookup-table).
  With `--learn-edits --follow-rows` Ocelot can use earlier pairs in
  one file to suggest a companion edit. Check that the runs really
  do belong together before using `--answer-edit`. Check the
  [history comparison](ocelot-corresponding-rows.md#longer-lists-and-a-comparison-with-whole-units)
  and [record what failed](ocelot-corresponding-rows.md#what-if-a-check-fails).
* [Try a directory](ocelot-directory-history.md). The older examples
  exposed a risk when a single answer widened a lesson to unrelated
  methods. Test changes on other operations as well as new arguments.

The [integration review](ocelot-integration-review.md) connects
the five sibling exercises, runtime isolation and component checks.
[Earlier work](ocelot-review-history.md) covers the existing editor.
[Research notes](ocelot-coding-research.md) discuss how an edit can
be well formed and still change the wrong behaviour.

## What remains open

* The [last ten independent library tickets](ocelot-coding-transfer.md#results-on-the-next-ten)
  produced **zero accepted repairs**. The new supervised exercises
  do not replace that comparison. No developer time saving has
  been established.
* On [larger edits](ocelot-local-questions.md#result-for-a-change-of-shape)
  the replay predicted one of 72 remaining lines. A lesson can
  produce exactly the right fragment and leave most of the job undone.
* On [two dependent edits](ocelot-dependent-edits.md#what-changed)
  both changes matched in two of 17 distinct historical examples.
  None of the complete files matched in that comparison.

## Resume

```bash
git status --short --branch
git log -5 --oneline
bash evaluation/repository_coding/check.sh --practice
# Additional isolation check on Linux with Bubblewrap
bash evaluation/repository_coding/check_runtime.sh
```

Use the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The [five guided changes](ocelot-integration-review.md#five-supervised-changes)
list what the instructor supplied. [Repeat them](ocelot-integration-review.md#repeat-the-five-checks)
with the separate editor hidden. Preserve the first result on each new
task. Log any instruction, approval, location or test supplied
afterwards. Keep inspected examples for regression testing.

The [history comparison](ocelot-call-history.md) pins Ozagia
`1b954697`, Ozma `da1aafca`, OzmaOS `79a23f6c`, the SDK
`f2a1d561` and Studio `ad76155c`. Use the fetched Ozma history.
Its local branch has independent work and a modified lockfile.

For an independent comparison freeze the graph, sampling and
budget in advance. Use new tickets written by someone else.
The [paired study](../evaluation/repository_coding/repair/README.md#measuring-developer-time)
needs volunteers and unseen tasks. The proposed goal remains five
accepted first proposals out of ten, no new failures and a net
developer time saving. These exercises do not authorize live
deployment or changes to the autonomous worker.
