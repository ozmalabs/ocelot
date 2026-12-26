# Ocelot handoff, 26 December 2026

**Current goal** — Give Ocelot enough context to propose a real change, then
check the result against the requested behavior. Start with the
[coding guide](ocelot-coding-ability.md) for examples and measured limits.
The [research review](ocelot-coding-research.md) explains how to tell whether
a change did useful work.

## What changed

- The [25 December review](ocelot-review-2026-12-25.md) recorded 18 failures.
  The [implementation plan](ocelot-review-implementation-dag.md) is historical.
  Integration `e0b117fe` combined the local work, `main` and the Jabberwock branch.
  The [validation report](ocelot-review-validation-2026-12-26.md) covers
  `011ff667`. All 220 focused checks passed. The four original groups yielded
  232 passes, five historical digest mismatches, three opt-in skips and
  48 deselections. Sixteen of the original 18 failing checks passed.
- **Autonomous rollout remains on hold.** A reduced worker can learn and
  restart. It omits situation reasoning. One full conversation checkpoint
  measured 145,845,627 bytes against a 64 MiB worker limit. Source comparison
  verified no improvements in six cases. A reviewed source edit does not
  authorize learning, deployment or access to live state.
- At `42b4ca41` the function-writing group had 33 passes and 14 failures.
  The eight starter prompts worked in the writer but failed in conversation.
  An incoming message could have both `code_write_outcome=handled` and
  `instruction_gap_noted=1.0`. The conversation path now validates the
  generated function before releasing the reply. A teaching example binds
  to the previous unanswered request from the same participant.
- The [native editor](../runners/coding/src/lib.rs) now proposes changes to
  explicit source snapshots. It can also fit integer arithmetic from examples
  and reject a candidate on separate checks. The [pinned cases](../evaluation/repository_coding/cases.json)
  and [three-file SDK case](../evaluation/repository_coding/office.json)
  preserve exactly what the instructor supplied.
- The [file selection comparison](../evaluation/reports/ocelot_coding_localization_20261226.json)
  reproduced ten of eleven instructed edits from shortlists containing
  the right files. Word overlap reproduced seven. The next 25 commit
  subjects produced no proposals. The [later CI](../evaluation/repository_coding/ci.py),
  [Android](../evaluation/repository_coding/android.py) and
  [database](../evaluation/repository_coding/lifetime.py) exercises record
  where the editor needed more instructions or another operation. Keep
  these results separate from the first 88 passing checks.
- In the [comparison with ast-grep](ocelot-coding-ability.md#comparison-with-ast-grep)
  the first editor matched 58 of 61 files exactly. The scoped instruction
  and guarded ast-grep rule each matched all 61 expected syntax trees
  after refinement. These are variants of one transformation. Freeze
  the next comparison before choosing another task family.

## Final integration checks

The [integration record](../evaluation/reports/ocelot_integrated_validation_20261226.json) gives the commands,
source hashes, outcomes and revisions for the merged builds. The rebuilt
library matched the committed bytes. All 133 input hashes matched.
The 220 focused review checks and the four original groups reproduced
the same individual outcomes as `011ff667`. The five mismatches compare
older evidence to changed source files. The worker's rollout hold stands.

The combined coding run passed 644 checks across program synthesis,
reading, writing, replay, the repository editor, report consistency and
Ozagia integration. The 50 native editor checks and 88 selected Rust engine
checks passed. The two dispatch tests passed with and without Python.
Groups overlap. The [separate 19-module sweep](ocelot-coding-ability.md#wider-regression-checks)
still has failures, including eleven with the historical inputs available.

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

1. Freeze Ocelot before selecting an unfamiliar change. The last measured
   tips were `ozmaos` at `79a23f6`, `ozma-sdk` at `36e4bd0`, `ozma` at
   `origin/main` revision `61e05374`, `ozmastudio` at `834a5de` and
   `ozagia` at `bf25ddf6`. The [previous window](../evaluation/repository_coding/followup.py)
   pins both ends. Ozma had local-only work and an edited lockfile.
   Use a detached snapshot of its fetched history.
2. Record the task, limits and success conditions before examining the
   target patch. Try the outcome alone, then add one instruction at a
   time. Preserve unsuccessful attempts and identify when an operator
   was added. Keep decisions in the Rust engine and graph under the
   [architecture rule](../CLAUDE.md#architecture-rule--the-agent-is-rust).
3. Run the same checks on parent and proposal. Include a case where behavior
   must stay unchanged. Withdraw each instruction separately. Reserve a
   final check unseen during repair and report which inputs discriminate
   between plausible solutions. Preserve earlier reports with their
   original source revisions.
