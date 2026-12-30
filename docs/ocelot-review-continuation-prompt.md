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

| Start with | What to try | Limit |
| --- | --- | --- |
| One described edit | [Let the graph choose a grammar unit](ocelot-teaching-scope.md) and review a second example | All eight small exercises worked after approval. |
| Two edits without a grammar name | [Teach the change and keep the values it needs](ocelot-choose-a-unit.md#teach-two-edits-without-a-syntax-name) | Five guided steps kept the same sites and patches. Seven sites still needed approval. |
| Two repeated replacements | [Infer the fields](ocelot-select-structure.md), [ask about an occurrence](ocelot-scope-question.md#try-the-question) or [keep both roles](ocelot-agree-on-scope.md#try-a-separate-operation) | [With the argument checks](ocelot-keep-layout.md#five-withheld-sites) it completed 38 of 60 constructed files. With 21 answers it completed 55. |
| Both ends of a field change | [Keep a value in the middle](ocelot-choose-a-frame.md) | Recovered one historical file with an unseen value in a nested call. Five other files were withheld. |
| A call with new arguments | [Learn what to insert on each side](ocelot-surrounding-edits.md#try-a-different-argument-list) | Two examples and one approval restored two missing Ozagia checks. Both misplaced variants passed upstream tests. |
| A call that needs a missing input | [Approve a parameter and call together](ocelot-dependent-edits.md#try-one-combined-preview) | The instructor chooses how to supply the input. |
| The same call in several places | [Locate a missing transfer](ocelot-observed-transfers.md#ask-for-an-observation) | The teacher supplies the order of execution and readings. An incorrect location can mislead the graph. |
| A preview that broke a test | [Report the observed results](ocelot-check-feedback.md#record-a-check) | The same lesson withholds that exact change. Correcting the diagnosis still needs new evidence. |
| A learned edit that could go in several places | [Run trusted checks on the alternatives](ocelot-select-by-checks.md#try-a-trusted-suite) | [Studio worked without positions](ocelot-studio-without-positions.md#result). A teacher supplied six lessons, their order and the checks. |
| Two verified changes with the same steps | [Teach a single instruction](ocelot-learned-sequences.md#try-a-single-instruction) | One phrase recovered five Studio lessons after a restart. It still took 79 test runs. |
| Several changes with one test suite | [Try two instructions](ocelot-checked-sequences.md#try-two-instructions) | Five ordered lessons solved the same Studio exercise. Omitting a caller's guarantee led to six wrong Python previews. |
| A caller absent from the tests | [Review unobserved calls](ocelot-unmeasured-calls.md#results) | [Ask about passing tests too](ocelot-unmeasured-calls.md#new-evidence). A separate failure in the same method can still hide a missed check. |
| Two changes that only work together | [Check two placements at once](ocelot-joint-edits.md#try-a-joint-change) | 12 of 12 intended price proposals passed. All 12 that omitted a second customer's guarantee broke it. |
| Instructions that depend on each other | [Try a different order](ocelot-edit-order.md#results) and [reuse a previous success](ocelot-learning-order.md#results) | 80 of 120 orders worked on one Studio task. Recalling the order helped similar problems and wasted checks on the opposite ones. |
| Several plausible edits in a return expression | [Give an example of the desired result](ocelot-edit-examples.md#try-a-function-example) | One more answer resolved 35 generated cases. No changed function in the history sample fit this grammar. |
| Choose sites from tests | [Check sites inside an expression](ocelot-check-a-group.md#try-a-checked-group) | Three checks located both Ozagia edits. Two checks missed one and flagged it. On simple integer returns the graph can [suggest a distinguishing input](ocelot-question-a-test.md#try-the-question). |
| A proposed second example | [Test the confirmation](ocelot-select-by-checks.md#checking-a-proposed-second-example) | With one kernel edit and an approved VM change, a VM test prevented an extra appliance edit. Eleven other checks still failed. |
| A short option shared by unrelated programs | [Teach two edits and review a group](ocelot-command-arguments.md#try-two-examples) | Two real edits located ten more in OzmaOS. One approval produced nine byte matches and one indentation difference. A similar `echo` still got a question. |
| Two edits and a directory | [Review the tracked files](ocelot-locating-edits.md#try-one-review) | Twelve candidates across 23 scripts. Two used the wrong expression. The reviewer can leave them out of one preview. |
| Python inside a Bash script | [Reuse a standalone lesson](ocelot-embedded-source.md#try-a-literal-body) or [recall six steps](ocelot-embedded-source.md#sequence-results) | The phrase, a named section and seven supplied checks recovered one historical script. Bad examples passed the first six checks. |
| An insertion in a longer file | [Compare both sides of the change](ocelot-insertion-context.md#vm-result) | Seven demonstrations and five approvals restored the VM module. [One taught phrase](ocelot-insertion-context.md#from-six-lessons-to-one-instruction) repeated six edits after a restart. The separate recorder needed a contrasting example. |
| One change across files | [Choose a pair with project checks](ocelot-select-by-checks.md#what-the-checks-missed) | Sixteen upstream tests missed a version change. After one extra check Ocelot found both versions and kept a third unchanged. |
| A concurrent file update | [Teach the reader as well](ocelot-concurrent-update.md) | The first Studio writer preview still lost the trend in one order of events. The combined preview passed all three. |
| An edit inside a repeated operation | [Teach the inner change](ocelot-repeated-groups.md#try-the-right-operand) or [answer a question about a variable](ocelot-moving-a-value.md#try-a-question) | Two site selections and one answer recovered an Ozagia file using only the original examples. The five existing tests also passed on the broken version. |
| Two kinds of edit with a shared value | [Teach the follow-up from pairs](ocelot-linked-edits.md) | The examples must distinguish the target. |
| A new test with a missing calculation | [Fill a marked expression](ocelot-in-context.md#try-a-marked-expression) | Six examples and guidance reproduced the SDK file’s syntax tree. The suite also passes without the new loop. |
| Examples of a list or tuple | [Teach which items to keep](ocelot-collection-examples.md#try-a-question) | One comparison and one projected field. The SDK example supplies the rest of the test. |
| Calls with arguments of different lengths | [Preserve an expression and change its use](ocelot-surrounding-edits.md#teaching-the-graph) | The teacher chose three of six candidate writes. Only the complete proposal passed a delayed write to the second feed. |
| A confirmed calculation | [Reuse it at another site](ocelot-recall-function.md#try-a-second-caller) | All 2,720 generated transfers worked with search removed. The teacher must still choose the right comparison for the caller. |
| Examples of a condition | [Answer a question about a distinguishing input](ocelot-guard-examples.md) | The graph searches a bounded family of expressions. |
| Integer readings of a call | [Learn a comparison without changing the call](ocelot-measured-comparisons.md) | The teacher supplies the readings and intended outcomes. |
| A confirmed function and two changes of value | [Try an edit with a calculation](ocelot-computed-edits.md#try-a-calculation) | Eight of 14 changes matched with exact positions. Seven reused an input. |

The [coding guide](ocelot-coding-ability.md) separates these
lessons from older repository commands. [Earlier work](ocelot-review-history.md)
includes the working-line editor, SDK regression tests and Studio
checks. [Research notes](ocelot-coding-research.md) discuss how
an edit can be well formed and still change the wrong behaviour.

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
