# Ocelot handoff, 28 December 2026

**Current status** — Use Ocelot for reviewed changes with a clear scope,
examples or a trusted reproducer. [Try one edited line](ocelot-coding-ability.md#repeat-an-edit-from-one-line),
[the SDK and Studio examples](ocelot-coding-ability.md#check-a-changing-value-and-a-cancelled-preview)
or the [earlier plan and evidence](ocelot-coding-transfer.md).

## Latest coding milestone

The [next 62 working files](ocelot-working-check.md) exposed two
unwanted suggestions. On 28 files with multiple changes the editor
finished one, made one wrong proposal and withheld 26. It also edited
one of 34 single-change controls. The revised editor withheld both
mistakes on replay and preserved the complete file. One earlier correct
proposal now needs confirmation. A reviewer can [choose the matching
lines](ocelot-working-example.md#choose-which-lines-to-change).
Keep the original results separate from the answers supplied after review.

## Guided SDK rollback test

All [nine further SDK subjects](ocelot-rollback-test.md) needed
clarification. The one selected for guided work already passed all
15 checks on its parent. The production change was a comment. A new
[explicit test plan](ocelot-coding-ability.md#test-rollback-after-a-failed-write)
can now reuse a sibling test's local setup. On this known task the
generated test and the upstream test each detected all four injected
faults. The earlier suite detected one. This task is closed for
independent scoring.

## Recovery from trusted examples

For an [SDK example](ocelot-coding-ability.md#summarize-a-loop-on-a-frozen-record),
Ocelot now recovers a 132-byte instruction from the subject, parent
source and two explicit test files. It can add a count and a sum to
a frozen record while preserving its fields and constructor. The
[recorded comparison](ocelot-loop-summary.md#recovery-results) includes
two passes of 12 checks, a separate verification after restart and
46 passes in the wider run. The seven SDK subjects in that sample
still scored zero. Keep this example in development.

## Working edits

[Use the working file](ocelot-working-example.md#try-it) to supply
one edit. The preview matched typing out the examples on 55 files.
On 75 separate controls with just one recorded change, Ocelot first
suggested six additional lines across three files. After inspection
it asks or declines on all 75. Keep that replay separate from the
first results.

The [worked line comparison](ocelot-worked-edit.md) used 17 files
for development and 38 for review. Given one edit and its location,
Ocelot initially finished 5 of the 38 files, made 2 partial edits and
3 wrong ones and declined 28. Repeating the literal line finished 4.
Keep these results closed. The updated editor withheld the three wrong
edits on replay. Answers to two scope questions reproduced two more
test files after inspection. [Repeat the comparison](../evaluation/repository_coding/transfer/README.md#repeat-the-worked-line-comparison)
using all five histories.

## What still needs supervision

On the [last ten independent library tickets](ocelot-coding-transfer.md#results-on-the-next-ten)
neither editor proposed a change from the ticket alone. Adding public
checks produced one plausible patch and **zero accepted repairs**.
The five successes on ten earlier tasks came after studying them.
Keep both samples closed. The latest tests above cover guided work.

The [integration review](ocelot-integration-review.md#recheck-after-explicit-line-selection) records the
coding checks, profile measurements and unresolved failures in the
wider suite. See the [earlier reviews](ocelot-review-history.md) for
the five sibling repositories, the original pilot and the component
audit. The [research review](ocelot-coding-research.md) explains how
a structurally valid change can still lose information across a call.

## Continue from a clean checkout

```bash
git status --short --branch
git log -5 --oneline
bash evaluation/repository_coding/check.sh
```

If the preflight fails, check the import path and the
[build manifest](../runners/dsl/python/substrate_rs/_native.build.json).
Rebuild changed Rust sources with `bash scripts/engine_build.sh`. Use
disposable checkouts and bounded test groups. The original checklist is
available with `git show 42b4ca41:docs/ocelot-review-continuation-prompt.md`.

## What would demonstrate more progress

1. Reduce the cost of instruction. Measure where real requests stop
   before a candidate is offered. For a request with two viable patches
   check whether a question about one input resolves the choice. Keep
   the first miss, additional evidence and a distinct final test.
2. Keep all [ten contracts](../evaluation/repository_coding/pilot/contracts.json)
   and both Django samples as regression cases. The first library set
   and exercises have also been used for development. Keep the final
   library comparison closed.
   Keep edit selection in the Rust graph under
   the [architecture rule](../CLAUDE.md#architecture-rule--the-agent-is-rust).
3. Before the next independent comparison freeze the engine, sampling
   and budget. Use new tickets with a separate author. Measure time
   spent supplying instructions, testing and correcting errors. The
   [paired study](../evaluation/repository_coding/repair/README.md#measuring-developer-time)
   needs volunteers and fresh tasks. The
   proposed milestone remains five accepted first proposals out of ten,
   no new failures and an overall developer time saving. That last
   measure has no human observations yet.

The latest reviewed tips are `79a23f6c` for OzmaOS, `5a5bf657` for the SDK,
`c10d1d44` for Ozma, `ad76155c` for Studio and `bf25ddf6` for Ozagia.
The Ozma working branch has local-only work and an edited lockfile.
Use the fetched history for that repository. Nothing in the pilot
authorizes live execution or a change to the autonomous worker rollout.
