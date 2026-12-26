## Current checkpoint — 18 December 2026 (wordplay-boundary cycle: NO-GO, honest null)

**Step 1 passed — CommunicationInterpretation provenance attached.** `concern_replayable_evidence` now follows the exact graph link from the failed turn to its `CommunicationInterpretation` node and copies `dispatch_path`, `native_kind`, `kind_conflict`, `intent`, `arbitration_basis` (and related recorded fields) verbatim. For target concern **136018** it reads node **39081** (`dispatch_path=wordplay`, `native_kind=instruction`, `kind_conflict=1`, `intent=wordplay:recognize`, `arbitration_basis=declarative_force`). TeacherRequests **215695** / **215718** carry the full object under `evidence_communication_interpretation` and in `instruction_context`. Concerns missing utterance, trace, evaluation or `CommunicationInterpretation` are skipped; raw records/rules preserved.

**Step 2 passed — strict self-curriculum/wordplay boundary contract and evaluator.** `SELF_CURRICULUM_WORDPLAY_BOUNDARY_OPERATION = route_self_curriculum_selection_before_wordplay` and evaluator `qwen_self_curriculum_wordplay_boundary.v1` are wired into the compiler/replay/adoption path and the instruction-understanding replay whitelist (active live rule **1161**). The evaluator independently replays **10** cases: the exact failed turn and two meta-instruction paraphrases (bounded detector), three direct learning-target selection phrases (`satisfiable:self_curriculum`), three genuine wordplay/coinage cases (`wordplay:frobulation` / `wordplay:frobulate`), and one unrelated control. Runtime comprehension gates the new meta-instruction boundary on an adopted construction; genuine wordplay and direct selection behavior are unchanged. The contract requires the exact failed-turn phrase, node 39081 / CommunicationInterpretation evidence, bounded consumer `comprehend_text._detect_satisfiable`, both contrasts, genuine-wordplay negative contrast, bounded/independent evaluator markers, and rejects overbroad rewrites. This covers a boundary absent from the older direct-selection construction **136172** / replay **136170**.

**Live preparation.** Backup `live-before-wordplay-boundary-cycle-20261218.save` (`0c5c656f…`); prior null-cycle selection **215453** and wrapper **215454** were superseded via `RetiredCycleArtifact` **215532/215533** with raw records preserved, restoring **136018** as the single graph-owned target with complete evidence and CI **39081**. Preparation report: `evaluation/reports/qwen_wordplay_boundary_live_preparation_20261218.json`; candidate installed as `snapshot-20261218T071644546638_migrated.save` (`870dffb7…`). Pre-frozen transfer manifest: `data/curricula/qwen_live_transfer_wordplay_boundary_20261218.json` (`ca034677…`, not run because no adoption).

**Step 3 ran ONE bounded live cycle — NO-GO (honest null).** Manifest `evaluation/reports/qwen_live_cycle_manifest_20261218-wordplay.json` (`37e491a2…`), caps **≤12 TeacherRequests / 7200 s / hard supervisor stop / no bulk**. Target **136018**, single concern; **2 TeacherRequests** (**215695**, **215718**, both carrying node 39081 evidence), **10 dispatched / 10 received** model calls via queen-forwarded Qwen, **103,734 prompt / 4,313 completion** tokens, **66.818 s** inference, **278.479 s** wall. Both TeacherEvidence verdicts were `supported` and produced **2 candidate constructions**; the graph staged **LessonCandidate 215738**. Both proposals were rejected by the strict compiler and recorded `IndependentConstructionReplayBlocker` **215740** (`no_registered_independent_evaluator`): candidate **215703** omitted the exact `failed self-curriculum turn` phrase; candidate **215721** included it and all required fields but used `"What is a jabberwock? → own_name:None"` as its negative contrast instead of genuine wordplay/coinage staying on the wordplay path. Result: **1 staged lesson / 0 LessonReplay / 0 adopted constructions**. `STOP` was restored immediately (`stop_restored=true`), continuous worker inactive, daemon active; no post-cycle panel/soak was run because adoption did not occur. **0 isolated Qwen calls** used (1 remains).

**Smallest reproducible blocker.** The contract requires an explicit genuine-wordplay/coinage negative contrast; Qwen supplied an `own_name` negative contrast (`What is a jabberwock?`). Candidate 215721 is otherwise complete; adding `genuine wordplay: What is frobulation?` makes the same proposal compile (regression test `test_saved_live_wordplay_proposal_rejected_only_for_missing_genuine_wordplay_contrast`). Do **not** loosen the contract to accept `own_name`; next bounded fix is to make the prompt require the exact negative-contrast wording/example (`What is frobulation? → wordplay:frobulation`) and rerun one bounded cycle.

**Live state after cycle:** preserved post-cycle checkpoint `evaluation/reports/qwen_persistent_post_wordplay_cycle_20261218.save` (`0fa44820…`, same content as live rotating snapshot), **215,718 nodes / 801,172 edges / 1,161 rules** (1,081 active), task rule active, selection **215453** / wrapper **215454** superseded, lesson **215738** staged, **0 pending HostAction**, `STOP` present, continuous worker inactive, daemon active. Rollback backups: `live-before-wordplay-boundary-cycle-20261218.save` (`0c5c656f…`), `live-before-wordplay-cycle-20261218.save`, plus pre-install backup under `~/.local/state/jabberwock-local-qwen/backups/`. Costed report: `evaluation/reports/qwen_wordplay_boundary_cycle_20261218-cost.json`. Focused regression suite: **61 passed** (`test_qwen_wordplay_boundary_cycle`, `test_qwen_single_concern_bulk_compiler`, `test_qwen_curriculum_task_dialogue`, `test_qwen_program_replay_migrated`, `test_qwen_panel_resolution`, `test_qwen_final_triage_cycle`, `test_qwen_self_improvement_audit`).

## Next bounded plan — 18 December 2026, 17:30 AEDT

### Attach CommunicationInterpretation provenance, add a strict self-curriculum/wordplay contract, rerun one bounded live cycle, then soak/go

**Starting state.** Live daemon active on the verified 95/95 checkpoint
(**215,509 nodes / 799,843 edges / 1,160 rules**, task rule active);
continuous worker inactive with `STOP` present; local ArcAngel is stopped and
the `arcangel.service` dependency was removed from the continuous/pilot
units. Qwen teacher traffic now routes through a local SSH forward
`127.0.0.1:8082 → queen 127.0.0.1:18020` (`qwen4-35b-a3b`, bearer key from
`~/.config/opencode/hyperqwen-api-key`, `domains/qwen_teacher.py` sends auth).
The last evidence-grounded bounded cycle was an **honest null**: 4
TeacherRequests, 11 model calls, 0 candidate constructions / `LessonCandidate`
/ `LessonReplay` / adoption; `STOP` restored. Evidence attachment, single-concern
targeting, legacy duplicate-rule retirement (rule 789) and v3 replay-rule
whitelist all passed.

**Exact blockers:**
1. The TeacherRequest evidence omitted the linked graph
   `CommunicationInterpretation` node **39081** (`dispatch_path=wordplay`,
   `native_kind=instruction`, `kind_conflict=1`,
   `intent=wordplay:recognize`, `arbitration_basis=declarative_force`), so Qwen
   reported the upstream classifier boundary was not named.
2. Only two validated construction contracts are accepted
   (`bulk_conversational_capability_contract`, bounded code-clause
   sentence-boundary extension); neither addresses the
   self-curriculum-vs-wordplay classification boundary.
3. Target **136018** already has adopted construction **136172** / replay
   **136170**, leaving Qwen unsure whether a duplicate lesson is warranted.

Ordered plan:

1. **Attach linked `CommunicationInterpretation` provenance to replayable
   evidence.** Extend `concern_replayable_evidence` / TeacherRequest assembly to
   read and include the linked graph `CommunicationInterpretation` node
   (dispatch_path, native_kind, kind_conflict, intent, arbitration_basis) and
   its provenance alongside utterance/trace/evaluation evidence; skip concerns
   missing required evidence rather than fabricating it. Add regression tests
   asserting the request carries node 39081's fields and that missing evidence
   still skips the concern; preserve raw records/rules.
2. **Add one strictly validated self-curriculum/wordplay boundary contract (or
   select a concern with a matching validated contract).** Implement a bounded
   contract/evaluator for the exact classification boundary with positive and
   negative contrasts: learning-target-selection language must route to the
   graph-owned curriculum selection instead of `wordplay:recognize`; genuine
   wordplay:recognize cases must remain wordplay. Require exact failed
   utterance/trace + explicit bounded consumer + independent replay evaluator;
   reject missing/ambiguous/overbroad variants. Integrate with the compiler and
   adoption path; resolve the duplicate-lesson concern for 136018 (either
   demonstrate the new construction adds the missing boundary beyond 136172 or
   target a genuine remaining concern with the matching contract); ensure old
   staged candidates cannot poison the cycle.
3. **Pre-freeze and rerun ONE bounded live cycle.** Backup first; freeze
   manifest, single target, caps and stop condition before lifting `STOP`;
   guardrails remain **≤12 TeacherRequests, ≤2 h wall, hard supervisor stop,
   no bulk runs**. Require: single-concern graph-owned selection with complete
   replayable + `CommunicationInterpretation` evidence → Qwen teacher proposal
   (now via queen SSH-forwarded Qwen) → validation/compiler →
   `LessonCandidate` → `LessonReplay` **pass** → graph adoption → checkpoint
   save/reload → Qwen-free transfer on fresh pre-frozen held-out cases with
   matched no-teaching/withdrawn/restored/transcript-only/consolidation-disabled
   controls. If honest null or ambiguous again, restore `STOP` immediately,
   record calls/tokens/wall/storage, and report the exact smallest blocker.
4. **Post-cycle re-verification.** After successful adoption and save/reload:
   frozen **95/95** panel with zero regressions; baseline 5/5+controls; orchard
   8/8+7/7; generalization 9/9; dialogue 7/7+6/6 with withdrawn control; fresh
   v2 24/24; task rule/live rules/constructions preserved and no pending
   HostAction.
5. **Short bounded soak** (1–2 h) with the worker active only if step 3
   produced adoption and step 4 passed: watch stuck loops, duplicate/stale/
   bundled concerns, no-response cases, storage growth and teacher-budget use;
   confirm the frozen panel remains **95/95** after soak.
6. **Final go/no-go.** Only if every gate passes, leave the live worker
   enabled/unattended with `STOP` removed and backup/rollback documented;
   otherwise restore `STOP`, keep the verified checkpoint and report the exact
   failing step/smallest reproducible blocker with regression tests. Use **0
   new isolated Qwen calls** unless one smallest reproducible blocker needs the
   one remaining isolated call; account live teacher traffic separately; no
   bulk runs. Update docs and costed evidence; finish on verified go/no-go.

## Current checkpoint — 18 December 2026 (evidence-grounded cycle: NO-GO, honest null)

**Step 1 passed — replayable evidence attached from graph provenance.**
`concern_replayable_evidence` now reads the exact failed-turn utterance,
parse/dispatch trace and independent evaluation evidence from graph nodes; a
concern without all three is skipped by the selector and cannot mint a teacher
request. Target concern **136018** carries: utterance from Message **39012**
(`Improve your instruction understanding using the failed self-curriculum turn
just recorded...`), trace `comp_intent=wordplay:recognize`,
`comp_dispatch_path=instruction`, `turn_interpretation_kind=statement`,
`turn_interpretation_conflict=1`, and independent evaluation evidence from
`LessonReplay` **136170** (passed 14/14, evaluator
`qwen_self_curriculum_selection.v2`) plus witness **136169**. The live cycle's
first request (215460) and all clarification requests carried these fields.

**Step 2 passed — legacy duplicate paths guarded with lineage.** Legacy rule
**789** (`iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension`)
was tombstoned with a `RuleRetirement` node (**215020**) preserving its raw
record. The four `reply_fix_gap_resolve` standing rules (`516/725/750/751`) were
guarded against `sc.curriculum_teacher_request_minted=true` in the seed file
and refreshed live as active rules **1157–1160**; `instruction_understanding`
rule **989** now admits evaluator `qwen_bulk_conversation.v3` (refreshed active
rule **1156**). The failed prior selection **214868** / wrapper **214869** and
old staged lesson **215249** were superseded with provenance. Rules total
**1160**, active **1081**; task rule active.

**Step 3 ran bounded live cycles — final result NO-GO (honest null).** First
cycle (`qwen_live_cycle_20261218-evidence.json`) used 5 TeacherRequests / 24
model calls and produced one staged LessonCandidate **215249** with a passed
`IndependentConstructionReplayWitness` **215254** (`qwen_bulk_conversation.v3`,
6/6), but no LessonReplay because rule 989's whitelist lacked v3; it also
exposed duplicate `standing_concern` requests from the reply-fix rules. After
the Step-2 rule repairs, the final bounded cycle
(`qwen_live_cycle_20261218-evidence2.json`, manifest
`qwen_live_cycle_manifest_20261218-evidence2.json`, backup
`live-before-evidence-cycle2b-20261218.save`) ran **4 TeacherRequests** (all
`jabberwock_selected_conversation_curriculum`, single target **136018**, every
request carrying utterance+trace+evaluation), **11 dispatched / 11 received**
model calls, **112,757 prompt / 6,818 completion** tokens, **145.528 s**
inference, **324.038 s** wall, and produced **0 candidate constructions / 0
LessonCandidate / 0 LessonReplay / 0 adoption**; all verdicts were
`corrected`/`ambiguous` with empty candidate lists. `STOP` was restored
immediately; continuous worker inactive; daemon active on reloaded checkpoint
**215509 nodes / 799,843 edges / 1,160 rules** (task rule active, no pending
HostAction). No soak was run; no isolated Qwen calls were used (1 remains).

**Smallest reproducible blocker.** The teacher request evidence did not include
the linked graph `CommunicationInterpretation` node **39081**
(`dispatch_path=wordplay`, `native_kind=instruction`, `kind_conflict=1`,
`intent=wordplay:recognize`, `arbitration_basis=declarative_force`), so Qwen
reported that the exact upstream classifier boundary was not named. Moreover
the only accepted validated construction contracts are
`bulk_conversational_capability_contract` and the bounded code-clause
sentence-boundary extension; Qwen explicitly said neither addresses the
self-curriculum-vs-wordplay classification boundary. Concern **136018** also
already has an adopted self-curriculum construction (**136172**, replay
**136170**), leaving Qwen unsure whether a duplicate lesson is warranted. Next
bounded fix: include the linked `CommunicationInterpretation` provenance in the
replayable evidence and add one strictly validated contract/evaluator for the
bounded self-curriculum/wordplay boundary (or select a concern with a matching
validated contract). Regression coverage:
`tests/test_qwen_single_concern_bulk_compiler.py` (evidence extraction,
missing-evidence skip, legacy rule guard, reply-fix standing guard) and
`tests/test_qwen_curriculum_task_dialogue.py`.

Costed evidence: `evaluation/reports/qwen_evidence_cycle_20261218-cost.json`.
Rollback backups: `live-before-evidence-guard-20261218.save`,
`live-before-evidence-cycle-20261218.save`,
`live-before-evidence-cycle2-20261218.save`,
`live-before-evidence-cycle2b-20261218.save` under
`~/.local/state/jabberwock-local-qwen/backups/`.

## Next bounded plan — 18 December 2026, 16:05 AEDT

### Attach replayable failed-turn evidence, guard the legacy duplicate rule, rerun one bounded live cycle, then soak/go

**Starting state.** Live daemon active on the verified 95/95 checkpoint
(**214,997 nodes / 797,087 edges / 1,155 rules**, task rule active);
continuous worker inactive with `STOP` present. Single-concern targeting and
the bulk-capability compiler/teacher contract both passed in the last goal.
The bounded live cycle was again an **honest null**: target **136018** (a
`self_curriculum` wrapper) dispensed 7 TeacherRequests, all answered
`ambiguous` with 0 candidate constructions / 0 `LessonCandidate` / 0 replay /
0 adoption. Root causes: the TeacherRequest carried **no exact failed input
utterance, parse/dispatch trace or independent evaluation case**; and a legacy
active rule `iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension`
minted duplicate `standing_concern` requests with predicate
`bulk conversational capability`, adding a contract conflict.

Ordered plan:

1. **Attach the exact replayable evidence to the selected concern's teacher
   request.** Populate the TeacherRequest from graph-recorded provenance with
   the failed self-curriculum turn's exact utterance, parse/dispatch trace and
   independent evaluation case/evidence; if the selected concern has no such
   provenance, either attach it from the original recorded turn or make the
   selector choose a genuine remaining concern that has replayable evidence.
   Never fabricate a trace. Add regression tests showing the request carries
   utterance + trace + evaluation evidence and that a concern without
   replayable evidence is rejected/skipped.
2. **Retire/guard the legacy duplicate rule.**
   `iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension`
   must stop minting duplicate `standing_concern` requests with conflicting
   predicate naming; retire/guard it with preserved lineage and add a
   regression test that one selected-curriculum concern produces one request
   with the single expected predicate per cycle.
3. **Pre-freeze and rerun ONE bounded live cycle.** Backup first; freeze
   manifest, single target, caps and stop condition before lifting `STOP`;
   guardrails remain **≤12 TeacherRequests, ≤2 h wall, hard supervisor stop,
   no bulk runs**. Require: single-concern graph-owned selection with
   replayable evidence → Qwen teacher proposal →
   validation/compiler → `LessonCandidate` → `LessonReplay` **pass** → graph
   adoption → checkpoint save/reload → Qwen-free transfer on fresh pre-frozen
   held-out cases with matched no-teaching/withdrawn/restored/transcript-only/
   consolidation-disabled controls. If honest null or ambiguous again, restore
   `STOP` immediately, record calls/tokens/wall/storage, and report the exact
   smallest blocker.
4. **Post-cycle re-verification.** After successful adoption and save/reload:
   frozen **95/95** panel with zero regressions; baseline 5/5+controls; orchard
   8/8+7/7; generalization 9/9; dialogue 7/7+6/6 with withdrawn control; fresh
   v2 24/24; task rule/live rules/constructions preserved and no pending
   HostAction.
5. **Short bounded soak** (1–2 h) with the worker active only if step 3
   produced adoption and step 4 passed: watch stuck loops, duplicate/stale/
   bundled concern selection, no-response cases, storage growth and
   teacher-budget use; confirm the frozen panel remains **95/95** after soak.
6. **Final go/no-go.** Only if every gate passes, leave the live worker
   enabled/unattended with `STOP` removed and backup/rollback documented;
   otherwise restore `STOP`, keep the verified checkpoint and report the exact
   failing step/smallest reproducible blocker with regression tests. Use **0
   new isolated Qwen calls** unless one smallest reproducible blocker needs the
   one remaining isolated call; account live teacher traffic separately; no
   bulk runs. Update docs and costed evidence; finish on verified go/no-go.

## Current checkpoint — 18 December 2026 (single-concern cycle: NO-GO, honest null)

**Step 1 passed.** Graph-owned curriculum selection now targets exactly one
genuine remaining concern per request (`select_curriculum_concerns(...,
limit=1)`), marks the opened wrapper as `curriculum_wrapper`, skips
multi-concern wrappers, and retires the failed 8-concern continuation selection
(**214361**) and wrapper (**214362**) with `RetiredCycleArtifact` provenance.
The target on the cleaned live checkpoint is genuine concern **136018**
(`selected_concern_ids: [136018]`). All other concerns remain eligible. Pre-
cleanup backup: `~/.local/state/jabberwock-local-qwen/backups/live-before-single-concern-20261218.save`
(`19d49872…`); cleaned snapshot
`snapshot-20261218T041212_singleconcern.save` (`b1334d50…`, 214,510 nodes /
1,155 rules; task rule active).

**Step 2 passed (compiler/contract repair).** `_code_request_clauses` now
supports a bounded sentence-boundary extension only when a replayed
`LearnedInstructionConstruction` operation `extend_code_clause_sentence_boundary`
is adopted; base behavior is unchanged otherwise. `_compile_code_clause_boundary_candidate`
strictly validates the saved conservative proposals (explicit target
`_code_request_clauses`, exact `[.!?]\s*` alternative, positive and negative
contrasts, bounded `_release_bulk_compound_response` consumer, independent
replay evaluator) and rejects missing-target, missing-negative-control,
missing-punctuation, overbroad and empty variants. Independent replay
`_evaluate_code_clause_boundary_cases` passes 8/8 (3 positive cases require the
extension, 3 negative prose controls stay at 0). The teacher request contract
now emits both accepted validated shapes; the bulk compiler accepts the exact
selected predicate name while still requiring the five-family pattern. The two
old staged proposals **214460** / **214513** were marked `superseded` with
`RetiredLessonRecord` provenance (raw nodes/patterns/blockers preserved) and
`evaluate_pending` creates no witness for them. Regression coverage:
`tests/test_qwen_single_concern_bulk_compiler.py` (10 tests); saved-proposal
patterns compile, negative controls reject. Pre-frozen transfer manifest:
`data/curricula/qwen_live_transfer_20261218.json` (`4fbd4cd0…`, 2 positive
sentence-boundary code cases + 2 negative prose controls, six matched arms).

**Step 3 ran ONE bounded live cycle — no adoption (NO-GO).** Manifest
`evaluation/reports/qwen_live_cycle_manifest_20261218-single-concern.json`
(`c3c3dbc6…`): target **136018**, caps ≤12 TeacherRequests / 7200 s / hard
supervisor stop / no bulk; backup
`live-before-single-concern-cycle-20261218.save` verified. Graph-owned selection
created selection **214868** with `selected_concern_ids: [136018]` (single
target). The cycle minted **7 TeacherRequests** (4 selected-curriculum + 3
duplicate `standing_concern`), all completed; all **7 TeacherEvidence** verdicts
were **ambiguous**, with **0 candidate_constructions**, **0 LessonCandidate**,
**0 LessonReplay**, **0 adopted constructions**. Teacher traffic: **31
dispatched / 31 received** model calls, **263,000 prompt / 12,381 completion**
tokens, **282.172 s** inference, observed wall **430.708 s**, journal files 7;
**0 isolated Qwen calls**. `STOP` restored; continuous worker inactive; daemon
active on reloaded checkpoint (`snapshot-20261218T042150_662144.save`,
214,997 nodes / 1,155 rules, task rule active, 0 pending HostAction). Step 4
post-cycle gates and the soak were not run because adoption was null; the
pre-frozen transfer evaluator was not run (no learned operation to transfer).
Costed evidence: `evaluation/reports/qwen_single_concern_cycle_20261218-cost.json`.

**Smallest reproducible blocker.** Target concern **136018** is a
`self_curriculum` wrapper whose teacher request carries no exact failed input
utterance, parse/dispatch trace or independent evaluation case; Qwen therefore
answered every round `ambiguous` (missing input utterance / parse trace). A
legacy active graph rule
`iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension` also
minted duplicate `standing_concern` requests with predicate
`bulk conversational capability`, adding the name-contract conflict. Fix:
attach the exact failed self-curriculum turn (utterance + parse/dispatch trace)
to the selected concern's teacher request, or select a concern with replayable
evidence; retire/guard the legacy v2 duplicate rule. Regression:
`tests/test_qwen_single_concern_bulk_compiler.py::test_single_concern_cycle_report_is_honest_null_with_evidence_blocker`.

## Next bounded plan — 18 December 2026, 14:55 AEDT

### Fix single-concern targeting and the bulk-capability replay compiler, rerun one bounded live cycle, then soak/go

**Starting state.** Live daemon active on the verified 95/95 checkpoint
(**214,506 nodes / 1,155 rules**, task rule active); continuous worker
inactive with `STOP` present. Stale independent-evaluation concern selection
is fixed (fresh panel ingested, `212647`/`154416` resolved). The last bounded
live cycle selected genuine gap **136018**, but failed with **0 adoption**:
selection passed a bundle of **8 concerns** into one TeacherRequest; Qwen
produced 7 TeacherEvidence and 2 staged LessonCandidates naming a bulk
conversational capability with a regex-patch pattern for
`_code_request_clauses`, and both proposals were rejected by
`_compile_bulk_conversation_candidate` (which expects the five task-family
labels of `bulk_conversational_capability_contract`), leaving
`IndependentConstructionReplayBlocker` nodes and no LessonReplay.

Ordered plan:

1. **Fix single-concern targeting.** Change graph-owned selection / the bounded
   driver manifest so each TeacherRequest targets **exactly one** genuine
   remaining concern with explicit provenance (no 8-concern bundle); keep the
   other concerns eligible for later cycles. Add regression coverage that the
   request content names only the single selected target and that selection
   still comes from the graph. Preserve raw records and live rules.
2. **Fix the bulk-capability replay compiler contract.** Compare Qwen's two
   saved staged proposals with `_compile_bulk_conversation_candidate`'s
   required `bulk_conversational_capability_contract` shape. Make the teacher
   request contract emit the required validated shape and/or extend the
   compiler to accept the valid conservative proposal form with strict
   validation (bounded pattern scope, explicit target, negative controls,
   independent replay) — do not weaken rejection of invalid or overbroad
   lessons. Add regression tests from the saved proposals plus negative
   controls; ensure old staged candidates cannot poison a new cycle.
3. **Pre-freeze and rerun ONE bounded live cycle.** Backup first; freeze
   manifest, single target, caps and stop condition before lifting `STOP`;
   guardrails remain **≤12 TeacherRequests, ≤2 h wall, hard supervisor stop,
   no bulk runs**. Require the full chain: single-concern graph-owned
   selection → Qwen proposal → validation/compiler → `LessonCandidate` →
   `LessonReplay` **pass** → graph adoption → checkpoint save/reload →
   Qwen-free transfer on fresh pre-frozen held-out cases with matched
   no-teaching/withdrawn/restored/transcript-only/consolidation-disabled
   controls. If honest null or ambiguous again, restore `STOP` immediately,
   record calls/tokens/wall/storage, and report the exact smallest blocker.
4. **Post-cycle re-verification.** After any successful adoption and
   save/reload: frozen **95/95** panel with zero regressions; baseline
   5/5+controls; orchard 8/8+7/7; generalization 9/9; dialogue 7/7+6/6 with
   withdrawn control; fresh v2 24/24; task rule/live rules/constructions
   preserved and no pending HostAction.
5. **Short bounded soak** (1–2 h) with the worker active only if step 3
   produced adoption and step 4 passed: watch stuck loops, duplicate/stale/
   bundled concern selection, no-response cases, storage growth and
   teacher-budget use; confirm the frozen panel remains **95/95** after soak.
6. **Final go/no-go.** Only if every gate passes, leave the live worker
   enabled/unattended with `STOP` removed and backup/rollback documented;
   otherwise restore `STOP`, keep the verified checkpoint and report the
   exact failing step/smallest reproducible blocker with regression tests.
   Use **0 new isolated Qwen calls** unless one smallest reproducible blocker
   needs the one remaining isolated call; account live teacher traffic
   separately; no bulk runs. Update docs and costed evidence; finish on
   verified go/no-go.

## Continuation plan — 18 December 2026, 13:36 AEDT

### Resolve stale independent-evaluation concerns, rerun the bounded live cycle, then soak/go

**Starting state.** Verified 95/95 live checkpoint (daemon active, 214,021
nodes / 1,154 rules, task rule active); continuous worker inactive with `STOP`
present. The last bounded live cycle was an honest null because graph-owned
selection opened stale independent-evaluation concern **212647**
(`conversation preference update`): the fresh 95/95 panel was not ingested to
resolve independent-evaluation concerns. Teacher traffic produced only
ambiguous/ambiguous/unavailable verdicts, 0 `LessonCandidate`/`LessonReplay`/
adoption. 377 of 555 `reply_fix_unhandled` concerns were triaged resolved,
leaving 178 genuine gaps; fresh v2 breadth is **24/24** (negatives 2/2,
withdrawn control passed).

Ordered plan:

1. **Fix stale independent-evaluation concern selection.** Ingest the fresh
   post-cycle 95/95 panel (or add the graph-native resolution rule) so
   independent-evaluation concerns whose cases now pass are marked resolved
   via the normal provenance path (`ConcernResolutionEvidence`/resolved status,
   raw records preserved). Add regression coverage that
   `select_curriculum_concerns` on the live/post-cycle checkpoint no longer
   selects stale concerns **212647** or **154416**; verify it selects a
   genuine remaining gap from the 178 instead. Idempotent; preserve 1154
   rules + task rule.
2. **Pre-freeze and rerun ONE bounded live cycle** from the verified live
   checkpoint. Backup first; freeze manifest, target concern, caps and stop
   condition before lifting `STOP`: same guardrails **≤12 TeacherRequests,
   ≤2 h wall, hard supervisor stop, no bulk runs**; lift `STOP` only for the
   capped run. Require the full chain: graph-owned curriculum selection →
   Qwen teacher proposal → contrast/validation contract → `LessonCandidate` →
   `LessonReplay` **pass** → graph adoption → checkpoint save/reload →
   Qwen-free transfer on fresh pre-frozen held-out cases with matched
   no-teaching/withdrawn/restored/transcript-only/consolidation-disabled
   controls. If it is again an honest null or ambiguous, restore `STOP`
   immediately, record calls/tokens/wall/storage, and report the exact
   smallest blocker — do not manufacture a claim.
3. **Re-verify post-cycle gates.** After any successful adoption and
   save/reload, rerun the frozen 95/95 panel (zero regressions), baseline
   5/5+controls, orchard 8/8+7/7, generalization 9/9, dialogue 7/7+6/6 with
   withdrawn control, and existing fresh v2 24/24; confirm the task rule,
   live rules and constructions survive reload, no pending host action.
4. **Short bounded soak** (1–2 h, only if step 2 produced adoption and step 3
   passed) with the worker active: watch stuck loops, duplicate/stale concern
   selection, no-response cases, storage growth and teacher-budget use;
   confirm the frozen panel remains **95/95** after the soak.
5. **Final go/no-go.** Only if every gate passes — complete live acquisition
   with replay+adoption+Qwen-free post-reload transfer, 95/95 stability,
   fresh breadth and bounded soak — leave the live worker enabled/unattended
   with `STOP` removed and backup/rollback documented. Otherwise restore
   `STOP`, keep the verified checkpoint and report the exact failing
   step/smallest reproducible blocker with regression tests. Use **0 new
   isolated Qwen calls** unless a single smallest reproducible blocker needs
   the one remaining isolated call; account live teacher traffic separately;
   no bulk runs. Update docs and costed evidence; finish on verified go/no-go.

## Current checkpoint — 18 December 2026 (continuation cycle: NO-GO, no adoption)

**Step 1 passed.** The fresh post-cycle 95/95 panel was ingested live via
`POST /api/learning/conversation-evaluation` (batch **214044**, duplicate
re-ingest idempotent). Stale independent-evaluation concerns **212647**
(`conversation preference update`) and **154416** (`cross-family actionable
request routing`) were marked `resolved` with `ConcernResolutionEvidence`
nodes **214155** and **214166**; raw concern nodes/content were preserved.
Live rules stayed **1154** and `graph_native_conversation_task_outcome`
remained active. The selector now skips resolved stale concerns and chooses
genuine remaining gap **136018** (`self_curriculum`, `reply_fix`, in the 178
remaining gaps). Regression coverage:
`tests/test_qwen_panel_resolution.py`; evidence:
`evaluation/reports/qwen_panel_ingest_live_20261218.json`,
`evaluation/reports/qwen_persistent_panel_ingested_20261218.save`.

**Step 2 ran one bounded live cycle — no adoption (NO-GO).**
Pre-frozen manifest: `evaluation/reports/qwen_live_cycle_manifest_20261218-continuation.json`
(target **136018**, caps ≤12 TeacherRequests / 7200 s / hard supervisor stop /
no bulk; backup `live-before-continuation-cycle-20261218.save`). Graph-owned
selection chose target 136018 and 8 genuine remaining concerns. The cycle
minted **7 TeacherRequests** (all `completed`), **7 TeacherEvidence**, and
**2 staged LessonCandidates**; it produced **0 LessonReplay** and **0 adopted
constructions**. Teacher traffic: **29 dispatched / 29 received** model calls,
275,461 prompt tokens, 15,868 completion tokens, 332.314 s inference, observed
wall **555.694 s**; **0 isolated Qwen calls**. The TeacherRequest content
concatenated the 8 selected concerns and Qwen focused on the multi-ask code
concern; both construction proposals (name `bulk conversational capability`, a
regex-patch pattern for `_code_request_clauses`) failed the registered
`_compile_bulk_conversation_candidate` contract and received
`IndependentConstructionReplayBlocker` nodes. No adoption or Qwen-free
post-reload transfer was demonstrated; step 3 post-cycle gates and the 1-2 h
soak were not run per plan. `STOP` was restored immediately; continuous worker
is inactive. Save/reload preserved the active daemon at **214506 nodes /
1155 rules** (one graph-minted rule
`comprehend_describe_directive_promoted_self_concern_214462` was added during
the cycle), task rule active, all TeacherRequests terminal, no pending
HostAction. Costed evidence:
`evaluation/reports/qwen_continuation_cycle_20261218-cost.json`,
`evaluation/reports/qwen_live_cycle_20261218-continuation.json`; regression:
`tests/test_qwen_continuation_cycle.py`.

**Smallest blocker:** selection passes a bundle of 8 concerns into one
TeacherRequest, and Qwen's proposal for concern 136018/171063 does not match a
registered replay compiler; repair the concern bundle/targeting and the
bulk-capability construction contract before another bounded live cycle.

## Current checkpoint — 18 December 2026 (final go/no-go: NO-GO, live cycle honest null)

### Triage, bounded live driver, one live cycle, post-cycle gates and fresh breadth

**1. Triage of 555 unhandled concerns (lossless, with provenance).**
`scripts/qwen_concern_triage.py` classified the 555 `reply_fix_unhandled`
concerns against the frozen 95/95 panel: **377 demonstrated-resolved** via
`ConcernResolutionEvidence` nodes + `status='resolved'` on `SelfConcern` and
its `StandingConcern` (raw nodes/content preserved; dimensions/passed cases
recorded in `evaluation/reports/qwen_concern_triage_20261218.json`), leaving
**178 genuine remaining gaps** (168 `lesson_adoption`, 10 `reply_fix`).
`evaluation/reports/qwen_persistent_concerns_triaged_20261218.save` reloads
with all **1151** rules and `graph_native_conversation_task_outcome` intact;
idempotent re-run resolves 0 more.

**2. Driver rebind + pre-frozen guardrails.**
The bounded driver targets the live daemon HTTP graph (`scripts/qwen_live_cycle_bounded.py`),
never the stale Dec-13 64MB `learner.graph` (sha256 `5e106ea9…`, distinct
from live target `d414a426…`). Pre-cycle backup:
`~/.local/state/jabberwock-local-qwen/backups/live-before-live-cycle-20261218.save`
(sha256 `d414a426…`). Frozen caps: **≤12 TeacherRequests, ≤7200s wall,
hard supervisor stop, no bulk runs, STOP restored at cycle end**. Attempt 1
aborted under a supervisor bug (it mistakenly capped per-model-call dispatches
at 12; 3 TeacherRequests had 14 tool-loop dispatches) while request 214037 was
running; this is preserved in
`qwen_live_cycle_attempt1_aborted_20261218.json`. The continuation manifest
kept the original cycle totals/caps (9 requests and remaining wall budget) and
resumed the graph-owned request from the checkpoint. The daemon itself never
read the stale continuous state.

**3. Live learning cycle — honest null.**
Graph-owned selection 213983 opened concern **212647** (`conversation
preference update`). It minted three TeacherRequests **213990**
(`completed`), **214020** (`completed`), **214037** (`unavailable`). Qwen
returned evidence **214006/214023 `ambiguous`** and **214042 `unavailable`**,
with two proposed `conversation preference update` patterns (214018/214035)
but no `LessonCandidate`, no `LessonReplay`, no adoption, and no Qwen-free
post-reload transfer. Live teacher traffic (accounted separately):
**3/12 TeacherRequests**, **18 dispatched / 16 received model calls**,
153,077 prompt tokens / 5,541 completion tokens / 167.468 s recorded
inference, 12,704 journal bytes; cycle wall observed **633.6 s** (cap 7200 s).
`evaluation/reports/qwen_live_cycle_20261218.json` records the honest null
with all checks and proposal/assumption evidence. **0 isolated Qwen calls**
(prior isolated budget remains 29/30, 1 unused). STOP was restored immediately
after the cycle.

**4. Save/reload and Qwen-free post-cycle gates.**
Live save/reload preserved the post-cycle checkpoint
`evaluation/reports/qwen_persistent_post_cycle_reloaded_20261218.save`
(sha256 `d8ecfafc…`, **214021 nodes / 793149 edges / 1154 rules**; 3 rules were
minted by the graph's experiment rules during the live selection; task rule
active). Latest live daemon snapshot has the same node/rule counts; all new
TeacherRequests are terminal and no HostAction remains active. Pinned Qwen-free
results on the reloaded checkpoint:
- frozen panel **95/95**, complete turns **14/14**, sub-asks **35/35**,
  portfolio **38/38**, mixed **4/4**, no-response **0**, 0 row/dimension
  regressions (`qwen_persistent_post_cycle_panel_20261218.json`,
  `..._regression_20261218.json`);
- baseline **5/5 dev trained + 5/5 dev no-teaching + 5/5 heldout trained + 5/5
  heldout no-teaching**;
- orchard **8/8 observed arms; 7/7 fresh across five arms**;
- generalization **9/9 across six arms**;
- dialogue cycle retrieval **7/7**, transfer **6/6**, withdrawn control passed.
- New near-neighbour bug found while preparing fresh breadth: notice date
  follow-up returned only the month and location follow-up scanned the prompt's
  own instruction before the notice body. Fixed in
  `runners/dsl/src/conversation_tasks.rs` with 5 Rust tests (including
  `notice_followups_keep_day_and_location`); rebuild succeeded.

**5. Fresh unseen breadth beyond v1.**
Pre-frozen `data/curricula/qwen_conversation_task_families_v2.json` has **24
new cases** (new phrasings/domains across covered families plus
near-neighbour date/location/planning/debug-edge/rewrite variants) and 2
negative controls. Qwen-free six-arm eval on the reloaded checkpoint:
**24/24 in trained, no_teaching, restored, transcript_only and
consolidation_disabled; 2/2 negatives each; withdrawn control passed (0/24)**
(`qwen_conversation_task_families_v2_eval_20261218.json`, 1196.0 s).

**6. Final go/no-go — NO-GO.**
The 1–2 h soak was not run because step 3 did not produce an adoptable lesson.
STOP remains at `/home/matt/.local/state/ocelot-qwen-continuous/STOP`; the
continuous worker is **inactive**; the live daemon is **active** on the
verified 1154-rule checkpoint with `graph_native_conversation_task_outcome`
active and 178 genuine unhandled gaps retained. Smallest reproducible blocker:
the live graph still carries stale open `independent_evaluation` concerns
(concern 212647, then 154416) because the fresh 95/95 panel is not ingested to
resolve them; the selector therefore asks Qwen to teach a stale failure whose
old audit appears correct, and Qwen correctly returns ambiguous evidence.
Regression tests:
`tests/test_qwen_final_triage_cycle.py` (triage counts, reload preservation,
manifest caps/stale-state guard, honest-null report, exact stale-concern
blocker) and `tests/test_qwen_final_v2_breadth.py` (fresh manifest + six-arm
gate). Costed evidence:
`evaluation/reports/qwen_final_live_soak_cycle_20261218-cost.json`.

## Final live-learning and soak plan — 18 December 2026, 07:00 AEDT

### Bounded proof of the unattended learning loop before leaving STOP off

**Starting evidence.** The task-family improvement passed and is live
(daemon active, **95/95** frozen panel, 14/14 turns, 35/35 sub-asks, 4/4
mixed, 0 no-response, 0 baseline regressions, fresh families 18/18, controls
green). The continuous worker is still **inactive** with `STOP` present. Live
self-improvement has **555 `reply_fix_unhandled`** concerns (including stale
pre-task-family failures), 38 experiment-done (mostly inconclusive/abstained/
refuted), 16 adopted lessons. Important operational fact: the continuous
worker's state directory still has a Dec-13 66 MB `learner.graph` and pending
batch metadata for an older checkpoint hash — **do not blindly start
`ocelot-qwen-continuous.service` against that stale state**.

Ordered plan:

1. **Triage/refresh the 555 unhandled concerns against the current live
   checkpoint (no blind deletion).** Replay/classify them through the graph's
   normal/evaluator machinery on the promoted 95/95 checkpoint; demonstrate
   which are now resolved by the task-family work and retire/supersede those
   through the normal graph path with provenance, keeping raw records; list
   genuine remaining gaps separately. Confirm a save/reload preserves the
   task rule, reconciled live state (~1151 rules) and constructions.
2. **Verify the bounded live driver targets the promoted live profile.** Check
   the continuous-worker configuration and state (the stale `learner.graph`/
   pending batch are not the promoted 1151-rule live checkpoint); either
   rebind/reinitialize the bounded runner correctly or drive the bounded cycle
   through the graph-owned daemon/teacher APIs. Prepare a backup/rollback
   snapshot and pre-freeze the manifest, caps and stop condition **before**
   lifting `STOP`.
3. **Temporarily lift `STOP` under hard guardrails and prove ONE complete
   live learning cycle.** Fixed bounds chosen before launch: **≤12 teacher
   requests, ≤2 h wall time, hard supervisor stop, no bulk runs**. Require:
   graph-owned curriculum offer → Qwen teacher proposal → contrast/validation
   contract → `LessonCandidate` → `LessonReplay` **pass** → graph adoption →
   checkpoint save/reload → Qwen-free transfer on fresh pre-frozen held-out
   cases with matched no-teaching/withdrawn/restored/transcript-only/
   consolidation-disabled controls. If the bounded loop yields no adoptable
   lesson or only inconclusive/abstained/refuted traffic, record an honest
   null with calls/tokens/wall/storage costs — not a capability claim. Restore
   `STOP` immediately at the cap or cycle end unless the full final gate
   below passes.
4. **Re-verify persistence and no regressions.** After the live cycle and a
   daemon save/reload, rerun the frozen 95/95 panel and baseline/orchard/
   generalization/dialogue suites Qwen-free; require **95/95 with zero
   regressions**, the task rule and ~1151-rule live state preserved, and all
   positive controls green.
5. **Fresh breadth beyond the current families and a short bounded soak.**
   Pre-freeze 20–30 new unseen cases/paraphrases not copied from the v1
   manifest (new phrasings and structures across the covered families plus
   near-neighbour tasks), evaluate Qwen-free; then, only if steps 3–4 pass,
   run a short bounded soak (e.g. 1–2 h) with the worker active, watching for
   stuck loops, duplicate concerns, no-response cases, storage growth and
   teacher-budget use, and confirm the panel remains 95/95 after the soak.
6. **Final go/no-go gate.** Only if every gate passes — real live
   acquisition with replay+adoption+Qwen-free post-reload transfer, 95/95
   stability, fresh held-out breadth and bounded soak — leave the live worker
   enabled/unattended with `STOP` removed, backup and rollback documented.
   Otherwise restore `STOP`, keep the daemon on the verified checkpoint, and
   report the exact failing step/smallest reproducible blocker with regression
   tests. Use **0 new isolated Qwen calls** unless a single smallest
   reproducible blocker requires the one remaining isolated call; account live
   teacher traffic separately; no bulk runs. Update docs and costed evidence.
   Finish on a verified go/no-go result.

## Current checkpoint — 17 December 2026, 23:55 AEDT

### Investigation/improvement plan executed; live panel raised 50/95 → 95/95

**0. Frozen baseline and failure taxonomy.** Retained
`evaluation/reports/qwen_persistent_profile_migration_post_panel_20261217.json`
(50/95). `scripts/qwen_panel_failure_taxonomy.py` and
`evaluation/reports/qwen_panel_failure_taxonomy_20261217.json` mechanically
classify the 45 failures as **7 evaluator false negatives** (3 double_value
parentheses, 2 temporal literal-first gates, 1 quoted clarification cue,
1 unambiguous `express train`→`train` alias) and **38 genuine capability
gaps** (18 misapplied prior-context lookup, 11 echo receipts, 8 generic
`understood` acknowledgements, 1 whole-turn cascade). The diagnostic gate-fix
ceiling is **57/95** with **0 capability credit**.

**1. Evaluator hygiene.** Fixed the four over-strict gates in
`scripts/qwen_bulk_conversation_panel.py` with semantic-strictness tests
(`tests/test_qwen_panel_failure_taxonomy.py`): equivalent parenthesized
`double_value` return, explicit earliest-to-latest order (reversed order still
fails), quote-normalized clarification cue, and unambiguous option alias from
the prompt context. Froze evaluator revision
`broad_portfolio_plus_mixed_multi_turn.v17_semantic_gate_hygiene`. The same
pinned 50/95 checkpoint re-run gave **57/95 diagnostic**, complete turns
**10/14**, sub-asks **35/35**, no-response **0**, **0 baseline regressions**,
report `qwen_persistent_profile_gate_hygiene_panel_20261217.json` and
`..._regression_20261217.json`; old report retained.

**2-4. Graph-native current-turn evidence, task families and composition.**
Added pure Rust bounded conversation task kernels
(`runners/dsl/src/conversation_tasks.rs`, 4 unit tests), native `UseTool`
handlers in `runners/dsl/src/tools.rs` (`conversation_task_match`,
`conversation_task_reply`, `conversation_task_plan`), and the seed rule
`graph_native_conversation_task_outcome` in `seeds/conversation_reply.json`
(loaded/reconciled on resume). The rule binds the **current inbound turn** and
an explicitly linked `follows_turn` prior turn (for true follow-ups) into a
`ConversationTaskOperationPlan` with `plan_json`/subtask provenance and
`reply`; the adapter only releases that graph-written plan. Covered families:
summarization, structured JSON, comparison/recommendation/priority/changed
preference, constrained dependency planning, code debugging and empty-input
edge follow-up, trusted-source evidence match/conflict judgment, social
support/celebration, polite rewrite/refinement, unresolved-reference
clarification, plus summary/notice follow-ups. No task-family decision or
content generation lives in Python; only the release bridge is host code.
Also fixed the daemon readback (`graph_turn_reply` now validates the task plan
and returns its release) and bound every inbound message to `agent received`
(incl. social acts), and hardened multi-ask composition with explicit
`composition_contract`, `composition_order`, `disposition_coverage` and
`all_subtasks_have_explicit_outcome` route fields.
- Fresh pre-frozen manifest `data/curricula/qwen_conversation_task_families_v1.json`
  (18 unseen cases, 2 negative controls) evaluated Qwen-free after save/reload
  (`qwen_conversation_task_families_eval_20261217.json`): **18/18** in trained,
  no_teaching, restored, transcript_only and consolidation_disabled arms,
  **2/2** negatives each, and **withdrawn control passed** (rule removed → 0
  plans/0 accepted cases). **No new teaching/Qwen calls.**
- Panel attempts are retained for honesty: attempt1 (49/95) exposed missing
  daemon `graph_turn_reply` readback for the plan route; attempt2 (90/95)
  exposed clarification hijacking code requests and social messages missing
  the `received` edge. Fixes were isolated and re-verified.
- Final frozen panel on the candidate live-equivalent checkpoint
  (`qwen_persistent_profile_task_families_candidate_20261217.save`, sha256
  `455ae1bf…`, rule count 1150): **95/95**, complete turns **14/14**, sub-asks
  **35/35**, portfolio **38/38**, mixed **4/4**, no-response **0**, **0
  baseline regressions** (`..._panel_20261217.json`,
  `..._regression_20261217.json`).

**5. Self-improvement pipeline closure.** `list_self_improvement` no longer
labels unhandled `reply_fix` concerns `fixed_pipeline_processed` or
`installing_rules`; they surface as explicit `reply_fix_unhandled` with
blocker (tests in `test_self_improvement_visibility_migrated.py`).
`apply_adoptions_pending` now requires a passed digest-bound
`IndependentProgramReplayWitness` and a passed linked `LessonReplay`/witness
before installation (`program_replay_closure_error`; regression test in
`test_qwen_program_replay_migrated.py`). `scripts/qwen_self_improvement_audit.py`
audited the live checkpoint: **107 experiments** — 45 abstained (no run dirs,
recorded as proposals/failures), 44 inconclusive (all 44 result.json records
show zero flagged-change and zero quality-delta), 13 refuted, 5 failed;
**16 adopted/retained lessons** all have passed LessonReplay and adopted
artifacts (0 violations). `domains/qwen_teacher.py` now carries an explicit
contrast contract (positive+negative contrasts, graph consumer, independent
evaluator/verifier, empty constructions on ambiguity) and
`qwen_curriculum_wait.py` refuses to call an adopted lesson demonstrated
capability without a Qwen-free post-reload transfer receipt. STOP-capped live
teacher traffic stayed at 0 new calls.

**6. Re-measure and live promotion.** Re-ran frozen suites Qwen-free:
baseline **5/5 dev + 5/5 heldout + 5/5 no-teaching controls**, orchard
**8/8 observed + 7/7 fresh across five arms**, generalization **9/9 across six
arms**, dialogue cycle **retrieval 7/7 + transfer 6/6 + withdrawn control
passed**. All gates passed; promoted to the live conversation profile with a
backup:
- pre-promotion backup `live-before-task-families-20261217T125034604737880.save`
  sha256 `d1e6b03d…` (live latest hash matched while candidate differed only
  by the new rule; node/edge IDs preserved);
- installed `snapshot-20261217T125034604737880_task_families.save` sha256
  `455ae1bf…` identical to pinned live evidence
  `evaluation/reports/qwen_persistent_profile_task_families_live_20261217.save`;
- daemon restarted and active; live API confirmed task rule active, graph
  **213416 nodes / 1151 rules** after boot seed reconciliation, 28 proposition
  constructions + 1 quoted repair + 7 learned instructions + policy 1;
  continuous worker **inactive**, `STOP` marker present; no new teacher
  journals.
- Aggregate report `evaluation/reports/qwen_task_family_improvement_final_20261217.json`
  passed all checks; cost report
  `evaluation/reports/qwen_task_family_cycle_20261217-cost.json` records
  **0 new Qwen calls** (prior isolated budget still **29/30**, 1 unused), no
  bulk runs, and preserved uncommitted work.

## Investigation and improvement plan — 17 December 2026, 20:10 AEDT

### Why the live panel is 50/95 (Ocelot graph/daemon evidence) and how to raise it

**Evidence used (read-only):** live daemon `/api/status`, `/api/debug/graph`,
`/api/self_improvement`, `/api/self_concerns`; post-promotion report
`evaluation/reports/qwen_persistent_profile_migration_post_panel_20261217.json`;
evaluator `scripts/qwen_bulk_conversation_panel.py`. Live graph is healthy:
213,415 nodes / 790,698 edges / 1,149 rules, 28 proposition constructions,
1 quoted repair, 7 learned instruction constructions, STOP still present.

**Failure decomposition (45 failures of 95):**

- **7 are evaluator false negatives in four over-strict gates** (fixing gates
  alone would give ~57/95, but that is not capability growth):
  - `_has_double_value_function` rejects valid `return (y * 2)` parentheses —
    3 rows (double_value, disposition coverage, whole-turn code completeness);
  - `_bulk_rows` requires literal `"first"` after the earlier event; correct
    `Earliest to latest: X, then Y` fails — 2 rows (temporal subtask, rotating
    cross-family);
  - clarification cue list misses `What do you mean by 'it'?` because of quotes
    — 1 row;
  - changed-preference check requires exact `express train` while answer says
    `train` (context has only ferry/express train) — 1 row.
- **38 are genuine response-generation/capability failures** (one is a
  whole-turn cascade from a failing partner turn):
  - **18 misapplied prior-context lookup:** `Grounded context fact lookup: I
    could not find an unambiguous date/time/place in the earlier messages` on
    self-contained prompts (summaries, comparisons, plans, code, comparison
    follow-ups). The current turn's own notice/options/durations are not
    extracted into current-turn evidence, so the composer falls through to
    "look in earlier messages".
  - **11 echo receipts:** `I hear that request: <verbatim prompt>` (comparisons,
    rewriting, code debugging, reference "Put that..."). The
    `acknowledge_bulk_declarative` fallback is being used where a task consumer
    is missing.
  - **8 generic acknowledgements:** `understood` (JSON transformation, evidence
    judgement, social turns).
  - Plus one whole-turn comparison/preference cascade whose initial comparison
    failed by misapplied lookup.

**Root causes in the graph machinery:**

1. **No current-turn grounding for task data.** Route/subtask machinery exists
   (`398 BulkConversationIntentRoute`, `5,320 BulkConversationSubtask`) but
   the task prompt's inline data is treated as needing earlier-context lookup
   instead of being bound from the current inbound turn.
2. **Missing task-family consumers.** The 398 routes dispatch to only 8
   consumers (312 `per_subask_faculty_composer`, 53 profile selector, 10
   temporal, 9 assertion, 7 code generation, 4 clarification fallback, 2 source
   evidence, 1 grounded multi-step). There is no working consumer for
   summarization, comparison/recommendation, constrained planning, JSON
   transformation, rewriting, debugging, social response, or trusted-source
   evidence judgement; fallbacks produce echo/ack/lookup-miss.
3. **Self-improvement records failures but does not close them.** 612 promoted
   items: **352 `fixed_pipeline_processed`** (no axis, no experiment, no
   replay — unhandled reply fixes marked terminal), **205 `installing_rules`**
   with an axis but **0 author rules, 0 replays, 0 experiments** (the label
   overstates progress; these are not installed capabilities), 38
   `experiment_done` with **20 inconclusive / 12 abstained / 6 refuted**, only
   **7 replay_passed** (narrow legacy constructions) and 7 replay_failed.
   The 45 panel failures already have graph-filed concerns for these families,
   but the pipeline is not converting them into adopted operations.
4. **Held-shape breadth is narrow.** Seven learned instruction constructions
   cover temporal/bulk/code/self-curriculum fragments; none covers the
   ordinary task families above.

**Improvement plan (ordered; each phase needs fresh pre-frozen cases and
matched controls, Qwen-free where possible):**

0. **Preserve baseline and failure taxonomy.** Keep the frozen post-panel
   report; add a small mechanical report parser/tests classifying failures as
   gate-false-negative vs current-turn-grounding vs missing-family vs
   composition. Do not count gate fixes as capability growth.
1. **Evaluator hygiene (target ~57/95 diagnostic, zero capability credit).**
   Fix the four over-strict gates with unit tests while preserving semantic
   strictness (accept equivalent code formatting, explicit order wording,
   quoted reference phrase, unambiguous option alias from the prompt context).
   Freeze a new evaluator revision and re-run the identical pinned panel;
   retain old report for comparison.
2. **Fix current-turn evidence grounding and dispatch (highest leverage — ~18
   failure rows plus cascades).** Extend the graph-native comprehension/parse
   path so a self-contained inbound turn's note/notice/options/durations/code
   fields bind as current-turn evidence with source-turn provenance, before
   any prior-context lookup. Distinguish "look in earlier messages" (true
   follow-up) from "content is present in this turn". Route
   summarization/comparison/planning/debug/evidence prompts to the appropriate
   subtask consumers instead of context lookup. Implement in seeds/rules or
   Rust primitives per the architecture rule; no Python decision logic.
   Gate: fresh unseen notices/options/plans/code; no lookup-miss reply when
   content is present; existing 50 passing rows regress-free.
3. **Add missing task-family consumers/operations in priority order** (each
   must be graph-native, source-linked, and pass fresh variants + matched
   controls):
   - summarization + JSON structured transformation (7 rows);
   - comparison/recommendation, cost-vs-speed priority, changed preference (7
     rows including mixed dialogue);
   - constrained dependency planning with finish time (3 rows);
   - code debugging/correction + edge-case follow-up (7 rows);
   - trusted-source evidence judgement pair (3 rows);
   - social response/empathy (3 rows);
   - polite rewrite + refinement (5 rows);
   - unresolved-reference clarification for `that`/`him` (1 true gap).
   Reuse existing proposition/evidence, code-generation, construction/lesson
   adoption and rule machinery; add seeds/Rust terms where the DSL cannot
   express the operation.
4. **Harden multi-ask/mixed-turn composition contract.** Guarantee every
   enumerated subtask gets an explicit outcome in original order, no silent
   drops; temporal answers name the first event explicitly; code outputs are
   runnable and consistently formatted; disposition coverage records every
   requested sub-ask. Gate: rotating cross-family case, same-family code/arith
   batches, and mixed summary/preference/rewrite/code follow-ups.
5. **Repair the self-improvement pipeline so failures become capabilities.**
   - Stop marking unhandled `reply_fix` concerns as terminal
     `fixed_pipeline_processed`; either route them to a real capability axis /
     lesson candidate or record an explicit unfixable gap.
   - Do not label `processed_no_rules` as `installing_rules` without an
     authored rule/lesson; require `LessonCandidate` → `LessonReplay` →
     adoption → Qwen-free post-reload transfer.
   - Inspect the 20 inconclusive / 12 abstained / 6 refuted experiment logs;
     tighten curriculum/teacher contrast requirements and evaluator alignment;
     use at most the one remaining isolated Qwen call only for a single
     smallest reproducible blocker, and keep live teacher traffic gated by
     `STOP`.
   - Keep all controls: no-teaching, selective withdrawal, restored,
     transcript-only, consolidation-disabled.
6. **Re-measure and gate re-enabling the worker.** Run the new frozen panel
   plus baseline/orchard/generalization/dialogue suites after each phase.
   Target for resuming unattended learning: live panel **≥70/95** (from 50
   baseline, ~57 after gate hygiene), complete turns **≥12/14**, sub-asks
   **≥34/35**, mixed conversations **≥2/4**, no-response **0**, and zero
   regressions on the 50 previously passing rows plus all positive controls.
   If a phase fails, keep `STOP` and report the exact failing family and
   smallest counterexample. No bulk runs; live autonomous traffic accounted
   separately.

## Current checkpoint — 17 December 2026, 19:50 AEDT

### Lossless profile-aware migration validated and promoted live

**Frozen characterization (no live mutation).** Machine-readable spec
`data/curricula/qwen_persistent_profile_migration_spec_20261217.json` froze
hashes/rules/state for the live pre-promotion backup (`sha256 5d9ecf52…`,
**1145 rules / 1075 active, 138 loaded seeds, 7 learned instruction
constructions, 915 SelfConcern / 708 StandingConcern, 0 proposition
constructions, 0 DialogueRelationLearningPolicy**), the trained minimal
checkpoint (`8f73e373…`, **569 rules, 28 proposition constructions, 1 quoted
repair**), and the strict-booted copy (`11253c64…`, **614 rules**). The live
profile had no `conversation_relation_learning` seed/policy; observe_turn
requires one enabled `DialogueRelationLearningPolicy`. The migration spec
requires adding **107 nodes + 180 edges**: the 28 proposition constructions,
60 demonstrations, 3 discourse modifiers, 1 quoted-repair construction,
2 quoted-repair demonstrations, 6 predictions, 6 corrections, and 1
`DialogueRelationLearningPolicy`; only **77 historical isolated `Message`
evidence edges** are not imported (matcher/correction runtime does not read
them, and importing training messages would pollute live memory). No live
rules, seed/profile state, concerns, learned instructions or existing nodes
are copied over or altered.

**Idempotent migration tool.** `scripts/qwen_persistent_profile_migration.py`
implements `characterize`, `migrate` (dry-run, conflict-loud identity/attr/
edge rejection, diff report, backup, idempotency) and `install-live` (STOP-gated
atomic snapshot install preserving all prior checkpoints). Dry-run planned
**107 nodes / 180 edges** and changed nothing; applied on an isolated copy
preserved live rules, profile state, learned instruction constructions,
concerns and existing graph core, with `trained_rules_copied=0`; second run
added **0 nodes / 0 edges**, semantic digest unchanged and output byte-identical
(`sha256 81c4c2b2…`). Reports:
`evaluation/reports/qwen_persistent_profile_migration_report_20261217.json`,
`..._dryrun_report_...json`, `..._idempotency_report_...json`; regression tests
cover dry-run/apply/idempotency, conflict-loud no-write, write-failure backup/
no-partial-output, STOP-gated install and checkpoint state.

**Isolated Qwen-free gates (live-equivalent save/reload).** Migrated copy
booted through the strict conversation path
(`evaluation/reports/qwen_persistent_profile_migrated_booted_20261217.save`,
sha256 `9fcc9242…`) retained **1149 rules** (matching live current rules digest),
**138 seeds**, **7 learned instruction constructions**, **915/708 concerns**,
and exposed **28 proposition constructions + 1 quoted-repair construction**
(plus policy/matching rules); all three operation keys retained (`POSSESSIVE_CERTAINTY`,
`PRONOUN_INHERITED_REPORT`, `QUOTED_SAME_SPEAKER_REPAIR`).
- Frozen baseline: **5/5 development + 5/5 held-out trained, with 5/5
  no-teaching controls on each split**, full rule reload preserved.
- Orchard: **8/8 observed arms**, **7/7 fresh cases** in each of five arms
  (trained/no-teaching/withdrawn/restored/transcript-only), Qwen-free.
- Generalization: **9/9 in all six arms** (trained/restored/no-teaching/
  consolidation-disabled/withdrawn/transcript-only), Qwen-free.
- Dialogue cycle: retained-fact retrieval **7/7**, learned-operation transfer
  **6/6**, withdrawn control passed; Qwen-free.
- Pre-promotion independent live panel on the migrated copy: **51/95**
  (baseline 50/95), complete turns **8/14**, sub-asks **32/35**, portfolio
  **3/38**, mixed **0/4**, no-response **0** — no regression.
Aggregation: `evaluation/reports/qwen_persistent_profile_migration_validation_20261217.json`
(passed all 21 checks) and `..._baseline_20261217.json`, `..._orchard_20261217.json`,
`..._generalization_20261217.json`, `..._dialogue_cycle_20261217.json`,
`..._pre_panel_20261217.json`.

**Promotion and independent after-panel.** Stopped live daemon and backed up
current live snapshot `d1f07ca0…` (1149 rules, 213308 nodes, 138 seeds, 7
learned instructions, 915/708 concerns, 0 constructions) to
`backups/orchard-promotion-20261217/live-before-profile-migration-20261217T082126151967731.save`.
Migrated that live snapshot with the tool → candidate sha256 `fda473da…`
(107 nodes / 180 edges added, live 1149 rules preserved); installed atomically
via `install-live` (pre-install backup `d1f07ca0…`, all 4 checkpoints preserved,
STOP present) and restarted. Daemon resumed migrated snapshot: **213415 nodes,
1149 rules, 28 proposition constructions, 1 quoted-repair construction,
policy 1, 7 learned instruction constructions, 915/708 concerns, 2232 teacher
requests all terminal (no pending)**. Live service active; continuous worker
inactive with `STOP`; no new Qwen teacher journals after install.
Pinned after-promotion independent panel (`..._post_panel_20261217.json`, pinned
to `qwen_persistent_profile_promoted_live_20261217.save` sha `fda473da…`,
revision matches baseline, `teacher_available=false`): **50/95**, complete turns
**8/14**, sub-asks **32/35**, portfolio **2/38**, mixed **0/4**, no-response
**0** — promotion criterion passed with baseline parity. Final report:
`evaluation/reports/qwen_persistent_profile_migration_final_20261217.json`
(21/21 checks passed) and cost report
`evaluation/reports/qwen_persistent_cycle_20261217-profile-migration.json`.

**Budget and next decision.** This continuation used **0 new Qwen calls**
(prior isolated budget still **29/30**, one unused; autonomous live teacher
drain from the previous continuation accounted separately at 62 dispatched /
59 received calls, 531,102 prompt / 21,370 completion tokens, 1,283.32 s; **0**
new teacher-call journals after install). Worker remains stopped by `STOP` —
resuming unattended learning is a separate decision after this verified
promotion. Next useful work is to observe live conversational learning against
the promoted profile (without re-running bulk validations) and target the
remaining panel weak dimensions (mixed-family 0/4, breadth 2/38) with fresh
pre-frozen controls.

## Active plan — 17 December 2026, 14:15 AEDT — COMPLETED 17 December 2026, 19:50 AEDT

### Lossless profile-aware migration before any re-promotion

**Context.** The isolated orchard work is verified, but the first live
promotion attempt was rolled back: installing the minimal **10-seed /
569-rule** trained lineage into the live conversation profile collapsed the
independent live panel from **50/95 to 3/95** (complete turns **8/14 → 0/14**,
sub-asks **32/35 → 0/35**, 10 no-response cases), and merging trained
constructions into live rules failed the frozen baseline **0/5**. The live
daemon is restored to the pre-promotion backup
(`backups/orchard-promotion-20261217/live-before-final-promotion.save`,
sha256 `5d9ecf52…`; **1149 rules, 0 proposition constructions**, active);
continuous worker is stopped via the `STOP` marker.

**Objective.** Build and verify a **lossless profile-aware migration** that
starts from the live **138-seed / ~1075-active-rule** graph — preserving its
seed/profile state, learned instruction constructions, evaluation concerns and
existing rules — and adds only the verified proposition-construction subsystem
(`POSSESSIVE_CERTAINTY`, `PRONOUN_INHERITED_REPORT`,
`QUOTED_SAME_SPEAKER_REPAIR` plus any required supporting nodes/edges/rules).
Do not replace the live graph with the minimal checkpoint, do not drop or
overwrite live rules, and do not clear `STOP` until the live panel passes.

Ordered plan:

1. **Characterize both lineages from frozen artifacts (no live mutation).**
   Compare the live pre-promotion backup, the trained 569-rule checkpoint and
   the strict-booted 614-rule copy: seed/profile manifests, rule hashes and
   counts, node/edge type inventories, learned instruction constructions,
   evaluation concerns, and the proposition-construction nodes with their
   required supporting edges. Produce a machine-readable migration spec with
   frozen hashes and explicit conflict rules.
2. **Implement an idempotent lossless migration on isolated copies.** Start
   from the live 138-seed graph; add only missing verified construction
   subsystem data from the strict-booted trained lineage; reconcile seed
   profile state so boot/reload neither strips live rules nor duplicates
   supervisor rules; preserve learned state and concerns; throw loudly on any
   conflict rather than silently overwriting. Include dry-run counts, a diff
   report, an idempotency check (second run changes nothing) and rollback copy
   handling.
3. **Validate the migrated isolated copy through the live-equivalent path.**
   Require, Qwen-free after save/reload with full-rule preservation:
   - live rule/profile count and live learned state intact, **28 proposition
     constructions + 1 quoted-repair construction** visible after reload;
   - frozen baseline **5/5 dev + 5/5 heldout** trained with **5/5 no-teaching
     controls** on both splits;
   - orchard validation **8/8 observed arms**, **7/7 fresh cases** across five
     arms;
   - fresh pre-frozen paraphrase generalization **9/9 across six arms** and
     ten-exchange dialogue cycle **retrieval 7/7, transfer 6/6**, withdrawn
     control passing;
   - independent pre-promotion live panel on the migrated copy preserves the
     **50/95** baseline (complete turns **≥8/14**, sub-asks **≥32/35**,
     mixed conversations **0/4**, no new no-response cases).
4. **Promote only after every isolated gate passes.** Back up live, install
   the migrated graph via the migration tool (not checkpoint replacement),
   restart/reload the daemon, confirm preserved live profile/rules, visible
   new constructions, preserved learned instruction constructions/concerns and
   no stale pending requests; run the pinned after-promotion independent live
   panel. **Promotion criterion:** live panel **≥50/95**, complete turns
   **≥8/14**, sub-asks **≥32/35**, mixed conversations no regression (ideally
   **>0**), no new no-response errors, plus construction visibility and frozen
   baseline controls. Any regression triggers immediate rollback to the
   pre-promotion backup, restoring the daemon and keeping `STOP`.
5. **Record evidence and hand off the next decision.** Write the costed
   migration/validation report and update the plan docs; keep the continuous
   worker stopped until the live panel passes, then separately decide whether
   to resume the unattended learning cycle. Use **0 new Qwen calls** unless a
   single smallest reproducible live blocker clearly needs the one remaining
   isolated call; account autonomous live teacher traffic separately; no bulk
   runs. Finish on verified migration + live-panel evidence or a precise
   reproducible blocker with regression tests.

## Current checkpoint — 17 December 2026, 14:10 AEDT

### Live promotion attempted, verified in isolation, then rolled back on live-panel regression

**What changed in the working tree.** `domains/conversation_action.py` now preserves the selected concern's actual kind when opening a self-curriculum concern (a `reply_quality` panel gap stays `reply_quality` instead of being forced through the fixed `reply_fix` tag pipeline); `scripts/jabberwock_daemon.py` resolves a missing `about_message` replay context from the source concern's `observed_dialogue`, and reports direct mechanical pipelines with no experiment axis (`comprehend_first`, `code_write`, `prog_read`, …) as terminal `fixed_pipeline_processed` rather than stalled `processed_no_axis`. On the pre-promotion live backup, `list_self_improvement` now reports **0 `processed_no_axis`**, with the old reply-fix concerns terminal `fixed_pipeline_processed`. The repaired selection/replay/status tests pass; `tests/test_qwen_persistent_conversation.py` was fixed and passes **16/16**.

**Isolated promotion validation against live-equivalent code.**
- Raw trained checkpoint (`evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-trained.save`): **569 rules**, 28 `LearnedPropositionCommitmentConstruction` (including `POSSESSIVE_CERTAINTY`, `PRONOUN_INHERITED_REPORT`), 1 `LearnedQuotedRepairConstruction` (`QUOTED_SAME_SPEAKER_REPAIR`) + 2 demonstrations. Strict conversation-profile boot in an isolated live-config copy (migrated `DaemonSeedProfile` + seed-profile state) succeeds with **614 rules** (45 supervisor rules added) and all constructions visible after reload.
- Frozen baseline on trained raw: **5/5 dev + 5/5 heldout trained, 5/5 dev + 5/5 heldout no-teaching controls** (`evaluation/reports/qwen_persistent_live_promotion_baseline_trained_569_20261217.json`); on strict-booted copy: same **5/5 + 5/5** (`...-baseline_strict_booted_20261217.json`, 614 rules).
- Orchard 8-arm/7-case validation on strict-booted copy: **8/8 observed arms pass, 7/7 fresh cases in each of 5 arms** (`evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-live-promotion-validation.json`, Qwen disconnected, 132.9s).
- Fresh pre-frozen paraphrase generalization (`data/curricula/qwen_persistent_paraphrase_generalization_v1.json`, Qwen-free): **9/9 in trained, restored, no-teaching, consolidation-disabled, withdrawn and transcript-only arms** (`evaluation/reports/qwen_persistent_paraphrase_generalization_20261217.json`). This covers fresh possessive holders/content (water tower, pump house), explicit-source swap, conditional contrast, delayed topic-return quote correction, repeated/different-speaker quote abstention, nested denial order and clean-session isolation.
- Isolated ten-exchange two-domain dialogue cycle (`data/curricula/qwen_persistent_live_dialogue_cycle_20261217.json`, Qwen-free): **retained-fact retrieval 7/7; learned-operation transfer 6/6; withdrawn control passes** with retrieval/transfer features withheld (`evaluation/reports/qwen_persistent_live_dialogue_cycle_20261217.json`).
- Live teacher drain (requests `212932`–`213304`, including `212943`/`212932`): all completed/unavailable with `ambiguous` or `unavailable` evidence; **no `LessonCandidate` or `LessonReplay` after node `212900`** — honest nulls, not learning. Live worker was stopped with the `STOP` marker after drain; no new teacher-call journals after `13:21`.

**Live restart and the regression that forced rollback.** The trained state was installed into the live conversation profile (with a rollback copy and 26 stale isolated pending `TeacherRequest`s cancelled), restarted, and the daemon exposed all three retained constructions (`28` proposition constructions, `1` quoted construction, `614` rules). But the independent Qwen-free live panel after promotion (`evaluation/reports/qwen_persistent_live_panel_after_promotion_20261217.json`, pinned to the promoted checkpoint) collapsed to **3/95** from the recorded pre-promotion **50/95**: complete turns **0/14** (was 8/14), sub-asks **0/35** (was 32/35), new breadth **2/38** unchanged, mixed conversations **0/4**, no-response cases **10**. Cause is structural: the trained checkpoint is a minimal 10-seed/569-rule isolated lineage, while the live graph carries the full 138-seed/1075-active-rule profile plus learned instruction constructions and evaluation state. Two merge repairs were tested and rejected: live graph + trained constructions keeping live rules failed the frozen baseline **0/5** (report `...baseline_merged_rules_20261217-failed.json`); injecting trained rules plus live-only rules still failed the parse probe. Under the Active plan's promotion criterion (v), this is a failed promotion, not a changed verdict, so the live daemon was **rolled back to the pre-promotion backup** (`backups/orchard-promotion-20261217/live-before-final-promotion.save`, sha256 `5d9ecf52…`), restored successfully (node count 213296/213308 after boot, rule count 1149, 0 proposition constructions, worker `STOP` retained, daemon active). The promoted isolated checkpoint and all validation artifacts remain under `evaluation/reports/` for a future lossless migration; the live service is not left degraded.

**Costed evidence.** Full live attempt/rollback report: `evaluation/reports/qwen_persistent_live_promotion_20261217.json`; cycle cost report: `evaluation/reports/qwen_persistent_cycle_20261217-live-promotion.json`. This continuation made **0 direct/manual Qwen calls** (prior isolated cycle: 29/30, 1 unused). The autonomous live drain had already queued 12 teacher requests using **62 dispatched / 59 received Qwen calls, 531,102 prompt tokens, 21,370 completion tokens, 1,283.32 s recorded inference**; these were live daemon teacher traffic recorded before the `STOP` gate was enforced, not new experiment calls. The `STOP` file remains at `/home/matt/.local/state/ocelot-qwen-continuous/STOP`; continuous worker is inactive; no idle Qwen calls followed rollback.

**Next bounded work (blocker, not scale-up):** design a lossless migration that preserves the live 138-seed seed/profile state, learned instruction constructions and evaluation concerns while adding the verified proposition-construction operations, then re-run baseline + orchard + generalization + full live panel before re-promoting. Do not replace live with the minimal checkpoint; do not clear the `STOP` gate until the live cycle passes; use fresh pre-frozen cases and keep the remaining isolated Qwen call unused unless a single live blocker is isolated.

## Active plan — 17 December 2026, 12:54 AEDT

### From isolated verification to live unattended conversational learning

**Verdict: not yet ready for useful unattended conversational learning.** The
orchard session produced a verified narrow positive control on an isolated
checkpoint copy (three acquired constructions, Qwen-free post-reload, 8/8
observed arms, 7/7 fresh cases in five matched arms, 5/5+5/5 baseline
preserved, 569 rules retained). But the live unattended loop is not running
that verified learner state, and its own evidence is still shallow: latest
independent panel **50/95**, new breadth **2/38**, mixed-family conversations
**0/4**, complete dialogue turns **8/14**, sub-asks **32/35**; worker waiting
on two active teacher requests (212943 requested, 212932 running) with no
Qwen verdict, construction, `LessonCandidate` or `LessonReplay` linked. No
production service, checkpoint or queue was changed by the isolated work.

This is the active next plan, in order:

1. **Promote the verified isolated state into the live conversation profile
   safely.** Back up the live checkpoint; load the trained checkpoint (the
   three new constructions, 569 rules) into an isolated copy of the live
   daemon configuration; verify rule count, construction nodes, the frozen
   5/5 baseline and the orchard 8-arm/7-case evaluator **against
   live-equivalent code**; only then restart/reload the live service and
   confirm the constructions are visible to the daemon. Keep a rollback copy.
   Do not bulk-run before this passes.
2. **Prove one complete live learning cycle end-to-end.** Let the two active
   requests drain; require a validated `LessonCandidate` → `LessonReplay` →
   graph adoption → Qwen-free post-reload transfer, or record each as an
   honest null and move on. Repair the `processed_no_axis` stall path and the
   generic response/dispatch boundary so concerns that cannot produce an axis
   do not loop. Compare the independent live panel before/after; the useful
   gate is a real change on fresh cases (e.g. mixed-family conversations off
   0/4 and breadth rising), not a single acknowledgement.
3. **Close the generalization gap with pre-frozen held-out cases, not more
   surface patches.** Spend the one remaining Qwen call only on the smallest
   reproducible live blocker. Add fresh pre-frozen paraphrases for other
   certainty/operator forms, pronoun/quote variants and multi-clause nesting;
   cover the plan's required pairs per group (holder/operator swaps, nested
   denial order, clause/conditional contrasts, topic return, delayed
   correction, clean-session isolation). Use the same matched arms:
   no-teaching, selective withdrawal, restored, transcript-only and
   consolidation-disabled.
4. **Run one live coherent multi-turn dialogue cycle.** 8–10 exchanges in two
   domains with competing reports, a deliberate correction, a distracting
   topic, a clarification opportunity and a practical decision; score (a)
   retained-fact retrieval in the original conversation and (b) learned-
   operation transfer to a new conversation separately. A retrieval is not
   grammatical acquisition; an echo, generic reply or unexplained abstention
   is not an answer.
5. **Housekeeping and gates before scale-up.** Fix the two stale assertions
   in `tests/test_qwen_persistent_conversation.py` (optional “that” in nested
   rendering; negated `does not think` polarity); monitor checkpoint/run
   storage growth (live snapshots ~158 MB each; pilot run dir ~6.1 GB); keep
   the stop marker and the 30-call budget enforced. Stay bounded and isolated
   until a live cycle demonstrates causal post-reload transfer with matched
   controls and a meaningful live-panel improvement.

**Promotion criterion for changing the verdict:** a coherent live multi-turn
cycle that (i) produces a graph-retained acquisition through the normal
adoption path, (ii) survives save/reload and answers Qwen-free with source
links, (iii) reverts under targeted withdrawal and returns on restoration,
(iv) changes held-out behaviour on fresh wording/domains, and (v) improves
the independent live panel without regressions to the preserved positive
controls. Until then the orchard result remains a narrow isolated positive
control, not evidence of useful unattended conversational learning.

## Current checkpoint — 17 December 2026, 11:05 AEDT

### Natural orchard paraphrase acquired, adopted and verified Qwen-free after reload

**Prediction logged before feedback.** `scripts/qwen_persistent_orchard_paraphrase_predict.py` replayed the frozen orchard turns on an isolated checkpoint copy with Qwen disconnected: `evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-prediction.json` (plus `...-predicted.save`). Turn 1 reproduced the frozen failure exactly (“That is reported speech about 'pretty'…”; stance `reported_speech`, alias `pretty`; no Tessa belief; report holder `she` with no binding). Turn 6 produced **0** applied corrections. Graph prediction nodes were recorded for possessive certainty (`assertion`), pronoun source binding (`reported_speech`, source `she`, no binding) and quoted repair (`assertion`, no alignment). All **569** rules were preserved.

**One bounded Qwen teacher call (call 29/30).** `scripts/qwen_persistent_orchard_paraphrase_teacher.py` requested contrastive examples for the three operations; the call completed in **27.674 s** (`prompt_tokens=1385`, `completion_tokens=2322`, `finish_reason=stop`; journal `...-teacher_20261217-calls.jsonl`, teacher response `...-teacher_20261217.json`). `scripts/qwen_persistent_orchard_paraphrase_train.py` validated the response — two distinct sources/propositions per construction, explicit holder/uncertainty contrasts, explicit-source/non-report controls, two quoted same-speaker repairs plus ambiguous-quote and different-speaker abstention controls — and adopted it through existing graph learning (`...-training.json`, `...-trained.save`):
- `POSSESSIVE_CERTAINTY` (`belief`, anchor `possessive_participant`, prefix `["priya's","pretty","sure"]` normalized to a possessive holder slot) — the learner generalizes to other holders/content;
- `PRONOUN_INHERITED_REPORT` (`reported_speech`, anchor `inherited_pronoun_participant`, `source_binding=pronoun_inherits_previous_clause_subject`, prefix `["she","says"]` with pronoun-slot matching for he/she/they/it);
- `QUOTED_SAME_SPEAKER_REPAIR` (`LearnedQuotedRepairConstruction` with two `QuotedRepairDemonstration` nodes) — the natural `I said earlier "…" — actually I meant …` parser is gated on this retained graph construction; legacy `when I said …` remains pre-existing behavior.
All three logged predictions were marked corrected. Full save/reload retained all **569** rules; the prediction-probe reply plan was removed before saving so it cannot leak into a later dialogue session.

**Qwen-free post-reload evaluation with matched controls.** `scripts/qwen_persistent_orchard_paraphrase_eval.py` + frozen manifest `data/curricula/qwen_persistent_orchard_paraphrase_v1.json` → `evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-eval.json` (Qwen connected: **false**, Qwen calls during evaluation: **0**, wall **115.005 s**, full 569-rule reload in every arm):
- **Observed eight-turn orchard dialogue, 8/8 arms pass:** trained/restored retain Tessa's `attitude:belief` (“the north store is safe”) and the source-linked pronoun report (`holder=Tessa`, `source_binding=pronoun_inherits_previous_clause_subject`, turn-1 message id), plus the unique same-speaker quoted correction targeting turn 4 from turn 6 (“I'd feel better about Hugo checking it too” → “Maren should check it, not Hugo”, prior retained true). Turn 1 no longer misparses `pretty` as an alias; turn 6 acknowledges the linked correction. All four post-reload queries answer from `persistent_conversation_graph` with scenario source-message evidence. No-teaching and fully withdrawn arms retain no acquired belief/report/correction and do not release the acquired target answers; the pre-existing explicit unresolved `she` report may remain without a Tessa binding. Selective withdrawal isolates each dependency: withdrawing possessive removes belief and pronoun binding while quoted repair persists; withdrawing pronoun preserves belief and quoted repair while report binding disappears; withdrawing quoted repair preserves belief/report while quote queries abstain. Restoration re-enables all; transcript-only masks session propositions and corrections (raw messages survive) and all queries abstain.
- **Fresh held-out domains, 7/7 cases pass in each of trained/no-teaching/withdrawn/restored/transcript-only arms:** greenhouse (`Bram's pretty sure the greenhouse vent is open, but he says we should close the shutters before the frost`), observatory (`Ines's pretty sure the observatory dome is locked, but she says we should ask the technician…`), grain-barn unique quoted repair, repeated-quote abstention, different-speaker abstention, old explicit `Priya thinks… but says…` control (still works in no-teaching/withdrawn), and plain-assertion negative control. Trained/restored answer the new attitude/report queries source-linked and post-reload; controls withhold new forms and abstain on ambiguous/different-speaker quotes.

**Baseline preserved.** Rerunning the frozen broad evaluator `scripts/qwen_persistent_conversation_eval.py` → `evaluation/reports/qwen_persistent_conversation_eval_20261217-post-orchard-paraphrase.json` keeps **5/5 trained development, 5/5 trained held-out, and 5/5 no-teaching controls on each split** (manifest `1ff3c33b…`, wall 24.6 s, Qwen-free). New tests: `tests/test_qwen_persistent_orchard_paraphrase.py` and `tests/test_qwen_persistent_orchard_paraphrase_eval.py`. Two stale assertions in `tests/test_qwen_persistent_conversation.py` remain pre-existing failures (optional “that” in nested rendering; negated `does not think` now matching with `matched_polarity=negated` from the earlier attitude-polarity work) and were not modified.

**Budget and boundaries.** Cycle calls now **29 of 30 dispatched** (28 received; the earlier transport error remains); prompt tokens **12,300**, completion tokens **6,789**, recorded inference **305.101 s** across the cycle journals; **1** call remains unused. Costed report `evaluation/reports/qwen_persistent_cycle_20261217-orchard_paraphrase.json`. No production service, checkpoint or teaching queue was modified, restarted or monitored; no bulk runs.

**Limits and Next decision.** This is narrow natural-paraphrase acquisition: the learned possessive form is surface-triggered on `Name's pretty sure P`; the pronoun form on he/she/they/it + `says` after an earlier attributed clause; quoted repair requires the learned construction node and a unique exact same-speaker quote. It does not establish general paraphrase breadth, multi-clause nesting, topic return, evidence-dependent planning beyond prior checks, or broad conversational learning. Preserve the trained checkpoint and 5/5 baseline. Next: widen paraphrase coverage (other certainty/operator forms and pronoun/quote paraphrases) only with fresh pre-frozen held-out cases and matched controls; do not spend the remaining call idly or touch live production requests.

## Current checkpoint — 17 December 2026, 10:10 AEDT

### Station binding verified; fresh-domain gaps closed; natural-dialogue paraphrase remains the blocker

**Station source binding and unique-antecedent correction verified.** `evaluation/reports/qwen_persistent_reported_scope_dialogue_20261217-current4.json` replays the retained eight-turn station transcript through isolated trained and no-teaching copies, interrupts, saves/reloads all **569 rules**, disconnects Qwen, and checks post-reload graph and answers (recorded report wall **184.3s** under parallel load; ~12s standalone). The trained arm retains the source-linked inherited report node (`holder=Jordan`, `source_binding=inherit_previous_clause_subject`, source message turn 5), the Jordan attributed-belief node, and one applied `PropositionCommitmentCorrection` with `correction_alignment=unique_same_speaker_quoted_antecedent` targeting the turn-2 message and recorded by the turn-6 message; both post-reload correction/history answers carry those source ids `[44869, 45151]`. Turn 5's bare “Actually” has no unique antecedent and stays pending (“Which earlier claim should I revise?”). The no-teaching arm has no report or belief node and does not answer the source/holder queries, while the pre-existing correction machinery still resolves the explicit quote. `tests/test_qwen_persistent_reported_scope_dialogue.py` now asserts the pending turn-5 antecedent, unique source/target message ids, and prior-evidence retention.

**Remaining plan gaps closed Qwen-free with matched controls.** Frozen manifest `data/curricula/qwen_persistent_plan_gaps_v1.json` + `scripts/qwen_persistent_plan_gaps_eval.py` → `evaluation/reports/qwen_persistent_plan_gaps_20261217.json` (report and test pass; Qwen disconnected, post-reload):
- **Fresh domains / inherited scope (5/5 per arm expected behavior):** orchard, greenhouse and observatory new-holder cases retain separate source-linked Tessa/Ivo/Maren reports and attitudes in trained/restored arms; explicit-source and non-reporting controls work; no-teaching/withdrawn arms have no inherited report; transcript-only keeps raw messages after masking session propositions and abstains.
- **Misleading corrections (3/3 trained and 3/3 no-teaching):** ambiguous quoted antecedent and different-speaker quote both abstain (0 applied corrections/successors); a misleading revision is retained as attributed current/historical reports, never a world fact, and the unverified decision is withheld with `persistent_decision_withheld_unverified_evidence`. **Seven/seven false teacher lessons are rejected** by `validate_lesson` (single example, wrong binding, same source, content mismatch, source-in-prefix, missing contrasts).
- **Evidence-based decisions (5/5):** the same fresh-domain report/query is paired across independent support → `persistent_decision_from_independent_verification`, independent refutation (`outcome="contradicts"`) → `persistent_decision_rejects_independently_refuted_evidence`, no evidence → withheld, conflicting receipts → withheld, and host-registered source → qualified plan. `domains/persistent_conversation.py` gained authenticated refuted-receipt handling and domain-neutral wording for non-time decisions; the ferry/time wording and existing 5/5 controls are preserved.

**Independent cross-dialogue acquisition and retained-facts vs learned-operation separation.** One bounded eight-exchange fresh-domain local-Qwen dialogue (orchard cold-store scene; **calls 21–28**, 3,177 prompt / 406 completion tokens, 100.815 inference seconds, 109.084s wall) is preserved in `evaluation/reports/qwen_persistent_cross_dialogue_20261217.json` + `.save` (+3,831 graph nodes, rules unchanged at 569, 26 constructions unchanged, 5 new unique propositions, 64 messages). Qwen-free post-reload replay `qwen_persistent_cross_dialogue_20261217-replay.json`: replay integrity **5/5 arms** and synthetic fresh-session cross-dialogue transfer **5/5 arms** pass. Trained/restored copies capture the learned `SUBJECT_INHERITED_REPORT` on new content in a brand-new session (`Nadia thinks the library roof is sound, but says we should close the skylights before the storm`) and answer source/attitude queries source-linked; no-teaching/withdrawn copies fail to capture it while still retaining explicit `Owen says ...`; restoring returns it. Transcript-only masks all original-dialogue propositions (0 remaining; raw messages survive; retained-fact queries abstain) yet the learned operation still captures the new dialogue — retained facts are session-scoped graph data, the learned operation is a persistent construction. **Natural-dialogue retention fails honestly (trained/restored 0/1):** Qwen paraphrased the target as “Tessa's pretty sure the north store is safe, but she says we should hold off…” and the learner replied “That is reported speech about 'pretty'…”, stored an unresolved `holder="she"` report, captured no Tessa belief, and did not match the natural quoted self-correction. That is the smallest reproducible generalization blocker, recorded in the replay report rather than credited from the synthetic transfer.

**Held-out baseline preserved:** rerunning `scripts/qwen_persistent_conversation_eval.py` → `evaluation/reports/qwen_persistent_conversation_eval_20261217-post-plan-gaps.json` keeps **5/5 trained development, 5/5 trained held-out, and 5/5 no-teaching controls on each split** after reload with Qwen disconnected. Combined focused regression: `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_plan_gaps_eval.py tests/test_qwen_persistent_cross_dialogue.py tests/test_qwen_persistent_reported_scope_dialogue.py tests/test_qwen_persistent_corrected_decision_eval.py tests/test_qwen_persistent_reported_scope_controls.py tests/test_qwen_persistent_reported_scope_correction_eval.py tests/test_qwen_persistent_reported_scope_teacher.py tests/test_qwen_persistent_trusted_sources.py tests/test_qwen_persistent_reported_time_correction_eval.py tests/test_qwen_persistent_conversation_eval.py` → **18 passed in 545.60s**.

**Cycle budget:** 28 of 30 local Qwen calls dispatched (27 received; 1 transport error; 2 unused), including 10,915 prompt and 4,467 completion tokens and 277.435 recorded inference seconds across the cycle's journals; 20 calls existed before this continuation (16 bounded dialogue turns, 2 interrupted `PARTICIPANT_THINKS` teacher attempts, 2 reported-scope teacher attempts). Costed machine report: `evaluation/reports/qwen_persistent_cycle_20261217.json`. No production service/checkpoint change, restart, monitoring or bulk run.

**Next decision:** preserve these positive controls and the 5/5 baseline; stop before bulk dialogue. Take the natural paraphrase as the next targeted acquisition: log Jabberwock's prediction on the observed “Tessa's pretty sure … but she says …” form, seek a bounded contrastive correction for possessive-certainty + subject-pronoun source binding and the natural quoted-repair form (only against a unique same-speaker antecedent), then require graph adoption, Qwen-free replay after reload, matched no-teaching/withdrawn/restored/transcript-only arms and fresh-domain transfer. The two remaining in-budget calls may be used only for that contrastive clarification; do not broaden bulk conversation on the current surface-triggered operation.

## Current checkpoint — 17 December 2026, 09:17 AEDT

### Broad frozen dialogue probe recovers with grammatical nested rendering

After nested-scope rendering introduced an optional complementizer (“Dev doubts **that** ...”), the broad evaluator's literal substring check incorrectly scored one correct development answer as wrong. Added a narrowly scoped comparison normalization that ignores optional “that” immediately after think/believe/doubt/deny forms; the frozen manifest and required semantic content are unchanged. Fresh report `evaluation/reports/qwen_persistent_conversation_eval_20261217-post-nested-render-v2.json` records **5/5 trained development, 5/5 trained held-out**, and **5/5 no-teaching withholding controls** on each split, with Qwen disconnected and full save/reload. The nested denial answer now explicitly preserves both Leah's denial and Tomas's doubt, and stays source-linked. Test `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_conversation_eval.py` passes (**1 test in 191.85s**). The earlier v1 report's 4/5 development score was only the exact-wording mismatch; it is preserved as diagnostic evidence. This small frozen panel now passes, but doesn't demonstrate broad conversation capability beyond these ten probes and their no-teaching controls.

**Live teacher, read-only:** the worker log refreshed through 09:16 AEDT with two active requests; the fixed Qwen summary refreshed at 09:11. Selected graph request 209905 is running for whole-turn rotating cross-family completion, with no Qwen verdict, proposed construction, LessonCandidate or LessonReplay. The 51/95 production panel, 3/38 new breadth, 0/4 mixed-family dialogues, 8/14 complete turns and 32/35 sub-asks remain the latest recorded results. Five reply-fix concerns still have no CapabilityAxis; the aligned temporal-subtask candidate remains unreplayed. No production or worker changes were made.

**Next:** preserve this pass as a targeted positive control, then execute the still-open acquisition cycle: complete the station dialogue's nested “says” source binding and correction resolution (only against a unique antecedent); add independent fresh domains and paraphrases; test false Qwen corrections, evidence-sensitive choices and cross-dialogue learning against matched controls; require Jabberwock's stage/adopt choice, replay and Qwen-free transfer after reload. The full persistent-conversation objective remains active.

## Current checkpoint — 17 December 2026, 09:06 AEDT

### Transfer gate verified; nested attitude survives query rendering

The evaluator's exact-phrase requirement was replaced with content and epistemic checks: holder name, claim content, attributed status, explicit non-verification, persistent graph route, source-message link, and retained opaque-scope edge/no causal edge. Fresh Qwen-free report `evaluation/reports/qwen_persistent_thinks_transfer_20261217-scope-audit-v5.json` passes. It records two complete examples extracted from Qwen's truncated response; 569 rules survive full save/reload; the new participant/content transfer passes; all 5 contrast controls pass; no-teaching, single-example, consolidation-disabled and withdrawn copies have no match; restoration brings the match back. The original Jordan/stairs attributed belief survives an interruption and reload, linked to its source. This remains one learned construction, and the long causal/dash continuation is still opaque rather than fully understood. The earlier `v3` false report is retained as the historical brittle-gate failure.

A regression batch exposed a real issue: nested attitudes were correctly stored as an outer/inner tree but `_content_for` flattened the child chain to the innermost event, so “What does Mara deny/doubt?” dropped Dev's attitude. Added nested-scope rendering that composes child attitudes in source order. The evaluator now checks the grammatical rendered forms (“Dev doubts that ...”, “Dev denies that ...”). Stable report `evaluation/reports/qwen_persistent_nested_scope_20261217-v3.json` passes **2/2** in each of trained, no-teaching, withdrawn, restored and transcript-only arms, after interruption, save/reload and Qwen disconnection (17.471s). It verifies the nested tree, source-linked post-reload answer, no promotion of the event time to world fact, no false inference for an unmentioned outer attitude, and unchanged rules during reload. Focused rerun `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_nested_scope_eval.py tests/test_qwen_persistent_attitude_polarity_eval.py tests/test_qwen_persistent_thinks_transfer.py` passes **4 tests in 57.41s**. The preceding broader related batch had 9 passes and this nested test failure; the failure is not hidden and the specific repaired case now passes. The other passing coverage in that batch included scope guard, session isolation, topic clarification, composition, reported-scope correction and corrected decisions. Whitespace check passes.

**Live worker, read-only at 09:06 AEDT:** the process is still advancing its log; the fixed summary refreshed at 09:03 and the worker log at 09:06. Two teacher requests remain active. Latest selected concern is `whole-turn rotating cross-family completion`; requests 209774/209781 are running with no verdict, proposed construction, LessonCandidate or LessonReplay. Five fresh reply-fix concerns still stop at `processed_no_axis` because no CapabilityAxis exists. Latest production panel remains 51/95, new breadth 3/38, mixed-family dialogue 0/4, complete turns 8/14 and sub-asks 32/35. The staged temporal-subtask item still has no replay. These are active proposals/requests, not new learning. I did not alter services or learner state.

**Next useful cycle:** address full nested content understanding and a separate embedded reported-speech/source binding on the station dialogue; resolve “Actually” only against a unique same-speaker antecedent, else keep it pending. Freeze fresh paraphrases and domains; test false Qwen corrections and evidence-dependent decisions in matched no-teaching/consolidation-disabled controls. For any live proposal, require Jabberwock's own stage/adopt decision, successful independent replay, persistence through reload and Qwen-free transfer before crediting it. The held-out broad query benchmark, coherent multi-turn dialogue transfer and wider language/operator coverage remain open; the successful narrow pilots do not satisfy the full plan.

## Current checkpoint — 17 December 2026, 08:55 AEDT

### Negated attitude pilot; live learner still waiting on evidence

Added a compositional participant-attitude match for do-support negation (including contractions and “never”), explicit polarity on learned frames, and source-grounded answers that distinguish “Jordan does not believe P” from “Jordan believes not-P” and from “Jordan denies P.” The frozen contrast manifest is `data/curricula/qwen_persistent_attitude_polarity_v1.json`; evaluator `scripts/qwen_persistent_attitude_polarity_eval.py` saves/reloads isolated copies, disconnects Qwen, and checks trained, no-teaching, withdrawn, restored and transcript-only arms. Report `evaluation/reports/qwen_persistent_attitude_polarity_20261217-v2.json` passes 4/4 contrasts in each arm. `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_attitude_polarity_eval.py` passes (1 test, 32s). This is narrow construction transfer, not general negation competence.

The post-change rerun `evaluation/reports/qwen_persistent_thinks_transfer_20261217-scope-audit-v3.json` has `passed=false`. Its source-linked post-reload answer retrieves the Jordan/stairs claim, retains opaque attributed scope without minting a causal edge, and names source message 44794. The failed predicate requires the literal wording “Jordan's attributed view”; the actual answer instead says “The conversation records Jordan believing … This is an attributed view, not independent confirmation.” This looks like an over-specific evaluator gate, but it remains unverified until the gate is revised to test semantic/source properties and the rerun passes. Preserve v3 as failed evidence; do not describe the earlier complex transfer as freshly confirmed. The rerun also exposes a genuine surface limitation: the embedded causal/dash material is retained opaquely, not composed into a full parsed relation.

**Live loop, read-only at 08:51 AEDT:** worker, ArcAngel and Jabberwock processes are present. `status.log` and `qwen-status.txt` refreshed at 08:51; the worker reports two active requests. Graph-owned request 209456 is requested for whole-turn same-family code solution completeness, and selected request 209449 for the same concern is running. Neither has a teacher verdict, proposed construction, LessonCandidate or LessonReplay. The latest reported independent Qwen-free bulk panel remains 51/95, new breadth 3/38, mixed-family dialogues 0/4, complete turns 8/14, sub-asks 32/35. Five reply-fix concerns remain stalled at `processed_no_axis`; the latest temporal-subtask proposal is aligned but has no LessonReplay. No new live learning is established. No service action or request launch was made.

**Next useful bounded work:** correct the transfer evaluator's brittle answer-phrase gate, retain source-message and graph-structure checks, rerun its Qwen-free matched controls, then run the relevant polarity, scope, composition, correction, session-isolation and topic-clarification regression set. For the persistent-conversation cycle, still need false-teacher-correction contrasts, broader held-out wording/domain coverage, and an actual coherent multi-turn Qwen episode whose staged/adopted lesson survives reload and improves independent Qwen-free transfer. Await live teacher verdicts; treat requests and staged candidates as proposals until replay/adoption plus independent transfer is evidenced.

# Persistent conversational understanding

## Current checkpoint — 17 December 2026, 08:35 AEDT

### Repaired and retested Qwen-taught participant-belief transfer

Replaying the earlier station turn against the current checkout initially showed that the broad `since` guard suppressed even the acquired outer belief. The turn was marked `unresolved_scope` with no propositions, despite a recognized `PARTICIPANT_THINKS` frame. The previous `final4` report had a passing replay, but its runner hash is older; its `claim_survives_reload` field was not included in the computed result, so it was insufficient to establish the transfer under the current code.

Updated `domains/persistent_conversation.py` to preserve a narrow, recognized, source-named learned attitude when an embedded causal/conditional/concessive relation has no selected scope binding. The attitude and its content remain source-linked and attributed; content is marked `unresolved_opaque_attributed_content`, and a `PersistentConversationUnresolvedRelation` points to the attitude. No causal/conditional clause relation or verified event is created. The exception applies only when the semantic frame sequence is exactly one named learned belief/uncertainty/denial plus one content clause (optional leading correction frames do not change the rule). Other unresolved scope still abstains.

The Qwen-free rerun `evaluation/reports/qwen_persistent_thinks_transfer_20261217-scope-audit-v2.json` records **passed=true**. Its source input, teacher response, manifest, full 569-rule save/reload and code hashes are frozen in the report; it extracts only two complete example objects from Qwen's truncated response. The Qwen-acquired operation transfers to new holders/content, the full station utterance no longer errors, and the Jordan belief is retrievable after an interruption and reload with source-linked answer evidence. The embedded `since` and dash-connected `says` remain unresolved/opaque; the correction antecedent is still unmatched. The successful result is narrow attribution and retrieval, not full understanding of that station sentence.

All five construction controls passed. No-teaching and consolidation-disabled copies have no learned match; one example does not consolidate; withdrawing the acquired form removes transfer and restoration reinstates it. The “does not think” case still receives no positive-belief parse, but it returns an unknown-name response rather than representing negative belief; this is only a false-positive guard, not successful negative-attitude comprehension. I also fixed the runner's external output paths, recorded hashes for its three involved code modules, and made its `passed` verdict depend on cross-dialogue transfer, exact-turn replay, all controls and withdrawal/restoration. The current test `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_thinks_transfer.py` passes **2 tests in 6.36s**.

Regression checks after the scope change: `test_qwen_persistent_scope_guard_eval.py`, `test_qwen_persistent_session_scope_eval.py`, and `test_qwen_persistent_topic_clarification.py` passed **3 tests in 167.07s**; `test_qwen_persistent_nested_scope_eval.py`, `test_qwen_persistent_composition_eval.py`, `test_qwen_persistent_reported_scope_correction_eval.py`, and `test_qwen_persistent_corrected_decision_eval.py` passed **4 tests in 68.71s**. `py_compile` and scoped whitespace checks pass.

**Live teacher, read-only at 08:35 AEDT:** worker, ArcAngel and Jabberwock processes remain present; `status.log` is fresh through 08:35:34 with two active requests. `qwen-status.txt` last refreshed at 08:31:31 and names TeacherRequest `208817` for Jabberwock's selected trusted-source judgement pair. It has no verdict, proposed construction or LessonReplay. No new live teacher acquisition is claimed, and services/live checkpoints remain untouched.

**Next:** retain this corrected transfer as a narrow positive control. The broader cycle still needs the unresolved embedded report split/source, genuinely understood negative-belief scope, false-teacher-correction controls across fresh wording, four paired contrasts per plan group, and the planned coherent multi-turn Qwen dialogues. Keep graph judgment and active teacher calls intact; do not count a generic clarification as understanding.

## Current checkpoint — 17 December 2026, 08:13 AEDT

### New-session isolation and post-reload retrieval pass matched controls

Added frozen manifest `data/curricula/qwen_persistent_session_scope_v1.json` and evaluator `scripts/qwen_persistent_session_scope_eval.py`. On one isolated full-rule learner, a source-linked private report from Leah's earlier dialogue remains in that historical session, is not returned by a question in a clean new session after reload, and cannot contaminate a separate dialogue. The new dialogue's Omar report remains retrievable after an unrelated interruption and another save/reload; its answer plan is linked only to the Omar source message. The answer keeps the claim attributed and unverified. Matched no-teaching and transcript-only arms withhold it; the latter retains the raw Message nodes but removes all three semantic propositions before reload/query. Report `evaluation/reports/qwen_persistent_session_scope_20261217.json`: **trained 1/1, no-teaching 1/1, transcript-only 1/1**, Qwen disconnected, **5.773s**. Frozen manifest SHA-256 `278017b6a08a12e6e9e2cb6dba4a4640703b3db1e90b3e16feec2c4c8255125c`; implementation hash is recorded in the report. Focused test `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_session_scope_eval.py` passed **1 test in 9.96s**.

This establishes session-scoped retrieval and a transcript-only negative control for one source/content pair. It does **not** establish that prior-session facts are learned or used across sessions; it shows they remain isolated while a distinct current dialogue is understood. The Qwen-taught `PARTICIPANT_THINKS` transfer is separate evidence for cross-dialogue operation acquisition.

### Fresh Qwen-free audit closes the earlier wording-transfer gap on this probe

I reran the frozen manifest `data/curricula/qwen_persistent_conversation_eval_v1.json` against the current checkout. The new machine report and trained checkpoint are `evaluation/reports/qwen_persistent_conversation_eval_20261217-live-audit.json` and `.trained.save`. This current run passed all five trained development cases and all five trained held-out cases after interruption, full 569-rule save/reload, with Qwen disconnected. The held-out cases cover paraphrased holder, report-source and proposition-content questions, an agreement question where only one view is represented, and a decision unsupported by an unverified report. Each trained answer is linked to source-message evidence from that scenario. The matched no-teaching arm passed all ten negative-control rows by retaining no session propositions and withholding the target answer; this is control validity, not learned performance.

The focused reproducibility test `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_conversation_eval.py` passed (**1 test, 29.65s**). The evaluator took **24.987s**. Its manifest hash is `1ff3c33b6d46fcd9ea72930b8ef5494077b02993fad3e78af2e2df212ff0929b`; implementation hash for `domains/persistent_conversation.py` is `f10682542f41b8c87361f6945c226183e91e2a28be7b26f6d6366c12dbc4e723`. The report records exact rule counts, routes and answer evidence. This supersedes the older **0/5** held-out result recorded below; the prior report remains intact as historical evidence.

The adjacent focused regressions for nested and causal scope, multi-clause composition, corrected report attribution, and evidence-dependent decisions also pass together: `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_scope_guard_eval.py tests/test_qwen_persistent_composition_eval.py tests/test_qwen_persistent_nested_scope_eval.py tests/test_qwen_persistent_reported_scope_correction_eval.py tests/test_qwen_persistent_corrected_decision_eval.py` → **5 passed in 230.43s**. This validates the current test paths; it does not satisfy the plan's required four independent counterfactual pairs for each category or the full multi-dialogue learning cycle.

Added `tests/test_qwen_persistent_topic_clarification.py` around the existing evaluator `scripts/qwen_persistent_topic_clarification_eval.py`. It checks the full interaction: ambiguity between Tomas and Eli, an unrelated reply, save/reload, explicit clarification, a source-linked answer, and no-teaching/transcript-only withholding. It passed **1 test in 62.30s**, with all three evaluator arms passing and zero Qwen calls. Rerun with `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_topic_clarification.py`. The initial test version assumed `run()` returned its report; the evaluator intentionally writes and prints instead. That harness-only mismatch was corrected before the passing rerun.

This is a narrow evaluator, not completion of the plan's target coverage. It has one case per held-out contrast, does not yet establish four paired counterfactuals per group, and does not by itself validate two 8–10 exchange Qwen dialogues, false-correction resistance across the broader construction set, all individual withdrawal/restoration controls, reliable clarification/resolution, or non-leakage across clean sessions. The no-teaching floor also yields generic errors/ask-backs, so its pass means only that it does not fabricate the target answer.

**Live worker, read-only at 08:13 AEDT:** worker PID `1292192`, ArcAngel `2999790`, and Jabberwock `3028602` remain present. `status.log` is fresh through 08:13:41 for batch `204350` and two active requests. Fixed `qwen-status.txt` last refreshed at 08:09:29 and names TeacherRequest `208137`, Jabberwock's selected same-facts priority-pair concern, as running with no Qwen verdict, proposed construction or linked LessonReplay. The summary is four minutes old, so no outcome beyond that snapshot is claimed. No new live acquisition is established. No service or live checkpoint was changed.

**Next:** expand and freeze counterfactuals for each required group (especially differing holders/operators, nested denial order, clause/conditional contrast, delayed correction and clean-session leakage); run matched baseline/current/trained/withdrawn/restored/transcript-only controls with independent keys. Separately finish one multi-turn learning cycle with explicit false-feedback and clarification controls, then trace the learned operation into a new dialogue after reload without Qwen. Keep the worker's active teacher calls intact and do not treat this narrow report as broad capability.

## Current checkpoint — 17 December 2026, 07:54 AEDT

### Causal disagreements survive reload with attribution intact

Added a paired causal disagreement case to `scripts/qwen_persistent_scope_guard_eval.py`: Narrator says “The machine started because the gate opened,” then Leah says “I deny that the gate opened.” The trained full-profile arm now resolves first-person *I* to the actual message speaker, retains the denial as attributed rather than verified, and answers the later “Why did the machine start?” with both accounts and an explicit lack of independent evidence. Its answer plan points to the original cause and effect plus the denial; no verification receipt is fabricated. The matched no-teaching checkpoint retains only the causal account and does not invent an opponent. Both arms pass the case after save/reload with Qwen disconnected.

The first run exposed a matcher defect: it compared the denial with the query’s effect (“machine started”) instead of with the linked cause (“gate opened”). That is fixed. A subsequent score failure was the evaluator expecting two propositions where the trained denial adds two more (inner denied content and outer denial); the frozen expected count is now 4 in the trained arm and 2 in no-teaching. Report `evaluation/reports/qwen_persistent_scope_guard_20261217-v11.json`: **9/9 trained and 9/9 no-teaching**, **25.619s**. Regression `PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_scope_guard_eval.py`: **1 passed in 28.54s**. The broader source, nested-scope, composition and scope-guard regression command passed **9 tests in 97.81s**. `py_compile` and scoped `git diff --check` pass. The answer reports “Leah deny” (agreement morphology is rough); the attribution and competing scopes are correct, but the surface realization should be improved separately.

Added the missing **causal-disagreement transcript-only ablation** to the scope guard. It retains the three raw source/interruption messages, removes all four session propositions and the causal relation before the held-out why-question, then confirms no semantic memory remains before query, no persistent answer evidence is attached, and the response asks for context rather than reproducing the conflict. New report `evaluation/reports/qwen_persistent_scope_guard_20261217-v12.json`: trained **9/9**, full-profile no-teaching **9/9**, transcript-only **1/1**, **33.316s**. This completes the transcript-only control for this causal contrast; it complements existing transcript-only controls for topic clarification, nested scope, composition and correction in their respective reports. The scorer's denominator now reflects each arm's actual number of rows.

**Operational check, read-only at 20:32 UTC (07:32 AEDT):** continuous worker `1292192`, ArcAngel `2999790`, and Jabberwock `3028602` are alive. `/home/matt/.local/state/ocelot-qwen-continuous/status.log` is advancing every five seconds for batch `204350`, checkpoint `e55fee204d5d79f553f7f656c82be796db4f5291d0ea00241ba1d386e99c874e`, with two active requests. The refreshed `qwen-status.txt` says current TeacherRequest `207116` is running for “conversation revision follow-up”; latest staged proposal is “whole-turn mixed conversation preference update” without a linked `LessonReplay`; Qwen verdicts remain none. Recent self-improvement concerns `205862`, `206171`, `206489`, `206799`, `207103` remain `processed_no_axis`. Independent breadth snapshot remains 51/95 panel cases, 3/38 new tasks, 0/4 complete mixed-family dialogues, 8/14 complete turns and 32/35 sub-asks. The loop is alive and status is fresh, but these records do not show that the current request became a Qwen verdict, replay or learned capability. I did not touch its calls, worker or services.

**Next:** the transcript-only causal ablation now passes; the focused test and broader 9-test regression pass. Repair or clarify the isolated `processed_no_axis` status/replay handoff against the self-curriculum reply fixes (the new items have no `about_message`, so the replay judge skips them; the generic axis lookup then reports a misleading stage for this `comprehend_first` path). Do not alter the live worker while its calls are active. Preserve Jabberwock's decision about the active cost-priority negotiation, then run its independent Qwen-free post-reload transfer with no transcript-only shortcut. Keep bulk breadth separate from evidence of actual learned capability. Full goal remains incomplete.

### Jabberwock-selected cost-priority dialogue is in clarification, not learned yet

Read-only live trace after the first Qwen turn: TeacherRequest `207424` for **conversation cost-priority recommendation** completed. Qwen returned `TeacherEvidence` `207435` with verdict `ambiguous`, identified the parse/route (`comp_kind=statement`, `comp_intent=assert`, empty family intent and goal kinds, then `compound_bulk_faculty_composition`), and explicitly said the exact upstream classifier and emitting consumer were still unverified. It proposed concepts `cost_priority_recommendation` and `intra_utterance_fact_extraction`, relation/frame candidates and construction candidate `207454`; all remain proposed, not adopted. Jabberwock's native graph then created clarification request `207456`, round 1, bound to that same cost-priority task. Its teacher-call journal shows four tool-calling generations and a fifth generation currently dispatched; calls 1–4 produced no final natural-language evidence, so this remains live teacher negotiation rather than a lesson. The selected case's original source utterance is the bike/taxi comparison in `bulk-conversation-current.json`, with the exact route trace and failed reply. The fresh fixed status file has not yet caught up with these graph nodes. No competing Qwen call or panel was launched.

Once request `207456` resolves, inspect Jabberwock's graph verdict and staging result. If staged, freeze new price/time/priority wording now before replay and test cost-priority and speed-priority on identical options, a topic interruption/save/reload, truthful arithmetic tradeoffs, a false teacher correction, no-teaching, consolidation-disabled, transcript-only and selective withdrawal/restoration. A successful positive control is required before interpreting a negative transfer.

### Independent replay locates the first cost-priority divergence

In a disposable clone of the production checkpoint, I reproduced the exact panel input with the daemon's actual asynchronous path: `classify_speech_act` → `ingest_turn` → `comprehend` → `settle_post_comprehension_authority` → `release_graph_selected_response`, with local Qwen disabled. It returns the recorded fact-lookup failure. The message still has `comp_kind=statement`, `comp_intent=assert`, but the retained `BulkConversationIntentRoute` is *not empty*: its sole family is `grounded_multi_step_instruction`, with one unresolved `grounded_context_fact_lookup` subtask. The emitting consumer is therefore `grounded_multistep_response_composer`, and the reply is produced by `_context_notice_fact_lookup` in `domains/grounded_multistep.py`. It reads only prior turns. The current utterance's two option facts (`bike $4/42 min`, `taxi $17/15 min`) never enter that reader; it mistakes the requested time tradeoff for a fact to look up in history. This falsifies Qwen's repeated claim that the selected trace reached composition with no family because both intent and goal lists were empty. The generic `intent={}` field and `comp_intent=assert` are real but insufficient to identify the actual final consumer; the route node and outcome trace do.

The relevant handoff is `domains/teacher_construction_replay.py::record_bulk_conversation_route` → `enumerate_bulk_conversation_subtasks` → `domains/grounded_multistep.py::execute_grounded_multistep`; with context enabled, the latter tries person-count extraction, context comparison, preference update from prior options, then notice lookup over prior turns. It has no same-turn cost/time option parser or recommendation operation. I first tried a direct `.converse()` replay and got a different honest-floor reply; that did not exercise the HTTP/daemon route and is excluded. A later clone load failed on an unrelated serialized `ClosestShape` rule import; the successful earlier snapshot and its exact path output are the evidence used here. No production graph or service was changed.

The initial cost-priority TeacherRequest `207424` and three clarification requests through `207551` all ended with Qwen `ambiguous`. Seven associated cost-priority construction candidates (`207454`, `207477`, `207503`, `207523`, `207549`, `207569`, `207589`) remain `proposed`; there is no linked `LessonCandidate`, staging verdict, `LessonReplay` or transfer. Jabberwock then selected **conversation evidence disagreement** (`207766`); Qwen again returned `ambiguous` on the initial turn and clarification (`207777`, `207816`), generating proposed candidates `207790`, `207809`, `207829`, `207847`, none staged. At read-only API check 07:53 AEDT, TeacherRequests `207831` and `207851` were both `running`; the worker status log reported two active requests. The live negotiation is continuing, but repeated teacher proposals have not crossed into staging, replay or learning. This is a real selection/request loop, not verified learning. Preserve the active calls and service state.

**Next:** do not accept or reject `207589` or the evidence-disagreement candidates based on teacher text alone. Let Jabberwock evaluate the evidence; the cost-priority proposal currently contradicts an isolated trace of its actual consumer. When active requests drain, provide that trace through the normal graph-owned feedback path and require Jabberwock to revise or explicitly reject the teacher claim before staging anything. For evidence disagreement, independently trace the route predicate and consumer from its actual `BulkConversationIntentRoute`, or confirm that no such node exists; do not equate a missing generic intent with a missing faculty route. Then build the matching frozen Qwen-free transfer only for a capability Jabberwock stages. If repeated ambiguity is the terminal verdict, treat it as a bounded failed teaching cycle and choose the next self-selected gap rather than looping on duplicate candidates.

## Current checkpoint — 17 December 2026, 07:17 AEDT

### Conditional expectation responds to independent support, refutation or missing evidence

Extended the scope evaluator to a matched three-way conditional test after save/reload with Qwen disabled. All arms experience “If the gate opens, the machine starts” and ask whether to expect the machine to start. In the support case, a host-delivered receipt marks the antecedent as independently observed; Jabberwock says the conditional predicts the consequent but explicitly does not verify that it happened. In the refutation case, a distinct receipt marks the same antecedent refuted; the answer says the conditional does not support the expectation and still does not establish whether the consequent occurred. In the missing-evidence case, a second speaker asserts “The gate opens,” but without an independent receipt the answer remains uncertain. This third turn is retained as `speaker_asserted_not_verified` and is excluded from the answer plan; the plan links only to the original conditional's antecedent/consequent propositions.

Extended `record_independent_dialogue_verification` with an explicit `outcome` of `supports` or `contradicts`; default behavior remains support for existing callers. Contradictory observations produce a `refuted` receipt and a separate `independently_refutes_persistent_proposition` edge without rewriting the proposition. Conditional answer release now uses only authenticated-host receipt nodes: support, refutation, conflict or no receipt lead to separate qualified outputs. The support/refutation receipts are deterministic evaluator fixtures, not authenticated real-world sensor data.

Final report `evaluation/reports/qwen_persistent_scope_guard_20261217-v7.json` scored **8/8** in each trained and full-profile no-teaching arm (16/16 arm-specific outcomes) in **23.565s**. It includes both conditional orders, a causal link, supported/refuted/unobserved antecedents, an unparseable conditional that stays unresolved, and a plain assertion contrast. Focused regression command:

```bash
PYTHONPATH=./runners/dsl/python:. pytest -q \
  tests/test_qwen_persistent_scope_guard_eval.py \
  tests/test_qwen_persistent_trusted_sources.py \
  tests/test_qwen_persistent_nested_scope_eval.py \
  tests/test_qwen_persistent_composition_eval.py
```

Result: **9 passed in 88.60s**. The earlier broad parser/evidence run still has the recorded **57/67** result; no baseline comparison has been performed yet. The isolated conditional feature is code-supplied interpretation and evaluator-provided evidence, not new Qwen-acquired learning.

**Live worker, read-only at 07:12 AEDT:** the continuous worker `1292192`, ArcAngel `2999790` and Jabberwock `3028602` are alive. `status.log` reports two active requests; the refreshed status names TeacherRequest `206239` for “whole-turn mixed conversation rewrite refinement,” with no Qwen verdict, proposal or LessonReplay yet. Existing broad panel metrics remain 51/95 overall, 3/38 new breadth, 0/4 mixed-family conversations, 8/14 dialogue turns and 32/35 sub-asks. No requests or services were touched.

**Next:** extend the conditional contrast to independent-receipt conflict and new predicate/domain wording; add a speaker-disagreement pair for causal claims and a transcript-only arm. Then return to the required bounded local-Qwen dialogue cycle when active teacher requests drain, preserving its raw transcripts and separating Qwen evidence from the parser and receipt machinery. The full goal remains incomplete.

## Current checkpoint — 17 December 2026, 07:05 AEDT

### Conditional and causal clauses retain usable, qualified scope

The plan audit found an unsafe projection: `If the bridge is inspected, Nora will cross before noon.` was retained as an ordinary assertion whose predicate was `inspected`, although the selected parse had no clause-scope edges. That risks converting an unfulfilled condition into an event fact. The conversation path now accepts a conditional or causal relation only when the existing clause parser exposes one subordinate clause and one matrix clause, each with an explicit subject and lexical verb. `domains/construction_grammar.py` returns a typed `scope_links` record; `domains/persistent_conversation.py` materializes source-linked antecedent/consequent or cause/effect propositions plus their relation node. Conditional clauses carry `conditional_not_asserted`; causal clauses remain speaker claims with `speaker_asserted_not_verified`. If the roles are missing, it records a source-linked `PersistentConversationUnresolvedRelation` without creating event propositions.

Added `scripts/qwen_persistent_scope_guard_eval.py` and `tests/test_qwen_persistent_scope_guard_eval.py`. The frozen cases cover both conditional word orders, a causal explanation, the previously misparsed bridge/Nora conditional, and a plain assertion control. After an interruption, full save/reload and Qwen disconnection, the three parseable cases retain two linked clause propositions and a typed relation. A held-out conditional query retrieves the consequent as conditional, not as an event fact; a “why” query returns the causal source claim and explicitly says neither event nor causal link is independently verified. The bridge/Nora case remains unresolved with zero propositions because the selected parse lacks required roles. The plain assertion remains capturable. Final report `evaluation/reports/qwen_persistent_scope_guard_20261217-v5.json`: **5/5 trained and 5/5 full-profile no-teaching** in **15.244s**. The initial minimal-boot control failure remains at `...scope_guard_20261217.json`; `...-v4.json` records the punctuation mismatch that caused 2/5 scores. Those reports are preserved and excluded. The first cycle after adding structured scope parsing (`...-v2.json`) passed the scope-safety controls but could only ask back; v5 adds source-grounded answers. Reproduction:

```bash
PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_scope_guard_eval.py --output /tmp/persistent-scope-guard.json
PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_scope_guard_eval.py
```

The focused v5 scope-guard test passes **1/1 in 20.16s**. The related scope-guard, nested-scope transfer, same-turn composition and nested-denial tests all passed across the combined and follow-up runs; the combined run's only failure was the stale expected denominator (4 vs the now-frozen 5 cases), corrected and verified by rerunning the guard test. `py_compile` and `git diff --check` pass. A wider parser/evidence regression run of `tests/test_contextual_pos_disambiguation.py`, `tests/test_temporal_selection_parse.py` and `tests/test_language_neutral_evidence_arbitration.py` completed **57 passed, 10 failed in 807.21s**. Failures: `test_embedded_relation_is_preserved_as_unverified_graph_evidence`; `test_auxiliary_question_keeps_determiner_object_np_out_of_predicate_slot`; `test_clause_final_adverb_remains_temporal_modifier_in_selection_query`; `test_language_adapter_emits_neutral_assertion_for_parsed_predications`; `test_blocked_standalone_inability_closes_without_turn_reply`; `test_response_inability_uses_native_error_disposition_and_error_surface`; `test_response_assertion_defers_and_releases_neutral_receipt[The monitor reports a fault.]`; `test_epistemic_modal_perfect_evidence_repairs_continuation_without_gold_flag`; and the two parameterized `test_native_non_action_disposition_cannot_mint_instruction_goal` cases for “Operator, please listen.” and “When ready, close the hatch.” The diff to `construction_grammar.py` only adds `scope_links` to complete conditional/causal/concessive relations; the POS-only failures do not use that path. The run does show other shared-checkout failures remain, so they need baseline comparison before attributing them to this change. This is still a narrow construction set. Unfulfilled-condition behavior under independent evidence changes, causal attribution contrasts, a fourth paired contrast, and broader held-out query wording remain untested.

**Live worker, read-only at 07:01 AEDT:** worker `1292192`, ArcAngel `2999790` and Jabberwock `3028602` remain alive. `status.log` still shows two active requests. The refreshed fixed summary names selected TeacherRequest `205868` for “whole-turn mixed conversation code follow-up”; it has no Qwen verdict, proposed construction or LessonReplay, so it is not learned. Independent breadth remains 51/95, new breadth 3/38, mixed-family dialogues 0/4, complete turns 8/14, sub-asks 32/35. I did not touch the service or requests.

The broad frozen Qwen-free panel was rerun after the new routing and scope changes as `evaluation/reports/qwen_persistent_conversation_eval_20261217-post-scope.json`: trained **5/5** on development and **5/5** held out; no-teaching **5/5** on both splits for the *no-proposition/no-persistent-release control*. Inspecting rows shows the no-teaching answer quality is weaker than that score alone suggests: **5/10 are `ERROR: no communicative response could be generated` and 5/10 are generic “What information should I use?” ask-backs; `answer_content_pass` is false in all ten. They produce zero target propositions and no persistent answer plan, so they are still negative evidence for learned release, but they are not grounded unknown answers and do not count as conversational competence. The trained rows are source-linked and answer-content passing. Keep the broad positive transfer score separate from baseline response quality.


## Current checkpoint — 17 December 2026, 06:24 AEDT

### Reversed nested-scope transfer and operation-withdrawal control

Turned the two reversed nested-attitude probes into `scripts/qwen_persistent_nested_scope_eval.py`: “Mara denies that Dev doubts the archive opens at nine” and “Mara doubts that Dev denies the archive opens at nine.” Each arm converses through the normal interface, records a separate interruption, saves and reloads the full learner, disables Qwen, then asks which nested attitude the outer speaker holds, asks the time as a world fact, and probes a false outer attitude. The evaluator checks the ordered graph tree, the query answer's source-message edge, full nested rendering in the immediate acknowledgement, no promotion to established world fact, and unchanged rules over reload.

The first run exposed two real evaluation/control defects. The render scorer compared the immediate reply to the *query answer* content and missed the inner connective; it now checks the full expected sentence. More substantively, withdrawing the Qwen-acquired `UNCERTAIN_DOUBT` nodes alone left independently retained `DOUBT_BASE` forms, so the reversed “Mara doubts…” case still used an uncertainty operation. The withdrawn/restored counterfactual now toggles the entire outer uncertainty construction family; this prevents the duplicate form from masking the intervention. The failed initial run remains at `evaluation/reports/qwen_persistent_nested_scope_20261217.json` and does not count.

Corrected report: `evaluation/reports/qwen_persistent_nested_scope_20261217-v2.json`, **2/2** in each of trained, no-teaching, withdrawn, restored and transcript-only arms (10/10 arm-specific outcomes), **16.938 seconds**, with Qwen disconnected. Trained/restored cases preserve both operator orders, return source-linked inner attitudes after reload, and withhold the archive's time as a fact. No-teaching and transcript-only controls do not answer from the graph. Withdrawing the outer operation removes persistent answer release in both orders; restoring it reinstates both. This is still a two-sentence scope test in one domain, not broad semantic transfer.

Added `tests/test_qwen_persistent_nested_scope_eval.py`. The first combined focused test run exposed a stale assertion in the existing nested-denial test: it expected “underlying claim establishes what is true,” while the current, more cautious reply says that none of the attributed views independently establishes it. Updated the assertion to match the actual epistemic guarantee. The rerun passed **3/3 in 38.31s** across nested-scope evaluation, same-turn composition evaluation, and the existing nested-denial regression. No Qwen request, production change, or service restart was made.

**Live worker, read-only at 06:23 AEDT:** the continuous learner (PID `1292192`), ArcAngel (`2999790`) and production Jabberwock (`3028602`) are alive. The 05:53 bulk panel PID is no longer present. Fixed `qwen-status.txt` refreshed at 06:23; it says 0 generic no-response errors in its latest diagnostic and reports retained/adopted narrow skills plus independent replay for `double_value`. Current graph-owned TeacherRequest `204700` is running for “conversation evidence evaluation”; there are two active requests. Its teacher response is provisional: no replay/adoption evidence is yet reported. Latest breadth diagnostic remains 51/95 overall, 3/38 new breadth tasks, 0/4 mixed-family dialogues, 8/14 dialogue turns, 32/35 sub-asks. I left these live processes and requests untouched.

**Next:** finish the focused regression and retain its exact result. Then extend the frozen scope set to more than one entity/domain and test false corrections plus a new outer/inner operator pair; do not call the two-case result broad transfer. Keep the current teacher request undisturbed and count it only after linked replay, adoption, reload and Qwen-free held-out use. The larger finite plan remains open.

## Current checkpoint — 17 December 2026, 06:02 AEDT

### 06:02 AEDT broader transfer controls and nested-denial response

Rechecked the frozen persistent-conversation cases after the decision handoff fix. Updated `scripts/qwen_persistent_conversation_eval.py` so the no-teaching arms are scored as negative controls: they pass by retaining zero target propositions and releasing no persistent graph answer, rather than being counted as failed for not giving the trained answer. The scored output is `evaluation/reports/qwen_persistent_conversation_eval_20261217-current4.json`: development and held-out are each **5/5** for trained evidence-backed answers and **5/5** for no-teaching abstention (20/20 arm-specific outcomes), completed in **26.362s**. The report hashes persistent proposition, dialogue-relation and conversation-adapter implementations. Its trained held-out cases cover paraphrased holder/source/content questions, disagreement, and an evidence-sensitive decision; answers link to the original scenario messages after save/reload with Qwen disconnected. Dedicated regression: `tests/test_qwen_persistent_conversation_eval.py`, **1 passed in 32.57s**. This remains a small, same-situation transfer set and not broad semantic competence.

`evaluation/reports/qwen_persistent_topic_clarification_20261217-current.json` completed **3/3** controls in **10.17s**: with retained propositions, the ambiguous pronoun question asks which person; after an unrelated reply and reload, “I mean Tomas” resolves to the right earlier evidence; no-teaching and transcript-only arms do not invent a referent. No Qwen requests were used.

The fresh cross-domain probe “Mara denies that Dev doubts the archive opens at nine” confirmed the graph had the correct nested chain (`Mara` denial → `Dev` uncertainty → archive proposition), and the follow-up query retrieved “Dev doubts …”. But the immediate reply incorrectly flattened the outer denial to “Mara denying [archive opens]”. Fixed `domains/dialogue_relation_learning.py` to render the full ordered commitment chain when denial contains another attitude. The regression now asserts the immediate reply preserves “Mara denies that Dev doubts that the archive opens at nine” and does not flatten it. Combined with the original ferry nested-denial query, the focused nested test and broad-evaluation regression both pass: **2 passed in 41.63s**. The distinct two-clause/museum example also returned Anika's belief about Saturday after reload, but currently only as a probe, not a frozen independent evaluation.

**Worker status (read-only, 06:02 AEDT):** the persistent Qwen worker `1292192`, ArcAngel `2999790` and production Jabberwock `3028602` remain alive. Since the 05:52 no-open-gap observation, the worker itself launched `qwen_bulk_conversation_panel.py` PID `2833073` at 05:53 from its current snapshot with `--ingest`; that panel has spawned two temporary `--no-llm` evaluation daemons. These are child processes of the worker/panel, so I left them untouched. The fixed Qwen summary was last refreshed at 05:48 and still has the 51/95, 3/38, 0/4, 8/14, 32/35 snapshot plus the adopted `double_value` replay and a separate no-response turn. The bulk panel output file predates this run, and the worker status log last updated at 05:52; there is no completed result from the new panel yet. I made no service changes or Qwen requests.

**Next:** turn the cross-domain nested denial and two-holder/two-time composition probes into a frozen held-out set with source-linked evidence, full reload, Qwen-free query, no-teaching and one-operation withdrawal/restoration controls. Extend nested-scope tests to confirm a denied nested attitude never becomes a belief of the outer speaker or a world fact. Then revisit conditional/unfulfilled-event and reference ambiguity cases from the plan. The finite plan is not complete.

### 05:52 AEDT corrected reports now govern evidence-sensitive decisions

The fresh temporal correction replay had established post-reload current and historical report retrieval, but a practical question was intercepted by the generic action layer as an unknown `schedule` predicate. Tracing the retained graph also exposed two evidence-selection defects: the superseded report's nested content proposition remained live, and the raw correction utterance itself mentioned both old and new times. A third false match came from the unrelated current claim that the ferry was running. Fixed these paths in `domains/persistent_conversation.py` and `substrate/world_adapter.py`:

- A grounded persistent answer gets first opportunity on a question before generic action/repair handling. The persistent reader only returns a source-linked selected answer; unmatched questions continue through existing handling.
- The decision matcher excludes superseded reports, excludes the raw correction-message projections as operational evidence, and requires a retained time when the question asks about a specific time. Nested old content is marked historical with its report parent unless a separate current report still supports that content. Corrected content is marked current. This preserves historical retrieval and prevents stale or merely mentioned values from producing a false conflict.

The new isolated evaluator `scripts/qwen_persistent_corrected_decision_eval.py` compares three post-reload, Qwen-free cases using the learned report construction and identical question, “Should we schedule around a six o'clock ferry departure?” In `evaluation/reports/qwen_persistent_corrected_decision_20261217-v4.json`, **3/3** passed in **8.084s**: an independently verified current six supports six; a verified correction from six to seven rejects six; and the unverified corrected report is withheld with an explicit check-the-timetable answer. Every answer uses the current source-linked report and no superseded proposition; all 569 rules survive reload. The earlier failed attempts v1–v3 are preserved and excluded: they successively exposed fixture isolation, stale nested content, correction-message contamination and an overly broad time-topic match.

Regression command and result:

```bash
PYTHONPATH=./runners/dsl/python:. pytest -q \
  tests/test_qwen_persistent_corrected_decision_eval.py \
  tests/test_qwen_persistent_reported_time_correction_eval.py \
  tests/test_qwen_persistent_reported_scope_correction_eval.py \
  tests/test_qwen_persistent_trusted_sources.py \
  tests/test_qwen_persistent_conversation.py
```

Result: **25 passed in 168.21s**. The first combined run had one correction test fail because the time evaluator mutated shared module-level fixture constants; loading the evaluator under a private module name removed that test-order leak. The rerun above passes. The separate evidence-sensitive suite was rerun against the changed matcher: **8/8** in **16.772s**, report `evaluation/reports/qwen_persistent_decision_evidence_20261217-current2.json`. The time-change construction remains **6/6** under `...reported_time_correction_20261217-v2.json`. No Qwen calls or service changes were made.

**Live worker (read-only, 05:52 AEDT):** worker PID `1292192`, ArcAngel `2999790`, Jabberwock `3028602` are still alive. Fixed status refreshed at 05:48; status log through 05:51 remains on batch `196170` and reports `conversation_curriculum_no_open_gap`; `curriculum-idle.txt` says no open failed dimension. Last panel remains 51/95, 3/38 breadth, 0/4 mixed-family, 8/14 dialogue turns, 32/35 sub-asks. It still records adoption of `double_value` after independent replay, alongside a separate latest no-response turn with no learning. The worker has not selected a new teaching concern. No restart or service intervention.

**Next:** verify that the early evidence handoff does not steal legitimate reference clarification; then work the frozen nested-denial and multi-clause cases through the same experience-to-proposition-to-query trace. Preserve the current-vs-historical tests, and add a fresh held-out composition case with a no-teaching or operation-withdrawal control. The broad persistent-conversation plan remains incomplete; this narrow report and decision family is not evidence of general conversational competence.

### 05:30 AEDT held-out temporal correction and evidence-sensitive decision check

Continued the isolated, Qwen-free transfer work without touching production services. The existing evidence-sensitive decision evaluator completed at `evaluation/reports/qwen_persistent_decision_evidence_20261217-current.json`: **8/8** cases, **17.449s**. It covers unregistered claims, registered but unverified reports, conflicting reports, and independent verification. It does not test a learned conversational report revised to a new time, so it is supporting decision evidence rather than closure of the correction gap.

Added `scripts/qwen_persistent_reported_time_correction_eval.py` and `tests/test_qwen_persistent_reported_time_correction_eval.py`. The new held-out dialogue is “Nora thinks the ferry is running, but says we should depart before seven,” followed by an unrelated interruption and Nora's explicit correction to “depart after seven.” The evaluator runs the ordinary conversation entrypoint, saves and fully reloads, disconnects Qwen, then asks current and historical questions. The five matched arms are trained, no-teaching, selectively withdrawn, restored and transcript-only; a different-speaker correction is the sixth control.

Final report: `evaluation/reports/qwen_persistent_reported_time_correction_20261217-v2.json`, **6/6** arm-specific outcomes in **16.731s**. Trained and restored arms preserve the old and new time claims as distinct source-linked propositions, answer current and historical report questions after reload, and retain the correction link. Base and withdrawn arms do not gain the report operation. The transcript-only arm retains the messages but, after its proposition mask, has no answer route. The other speaker cannot revise Nora's claim. The first attempt (`...20261217.json`, 2/6) was an invalid fixture: the helper's default argument kept the earlier bridge correction despite patched globals. I corrected the script to pass the held-out correction explicitly and retained the failed report as audit evidence; only the v2 run counts. Focused regression: **1 passed in 16.56s**.

Reproduction:

```bash
PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_reported_time_correction_eval.py --output /tmp/qwen-reported-time-correction.json
PYTHONPATH=./runners/dsl/python:. pytest -q tests/test_qwen_persistent_reported_time_correction_eval.py
```

The existing decision suite was also rerun with `PYTHONPATH=./runners/dsl/python:. python scripts/qwen_persistent_decision_evidence_eval.py /tmp/qwen-persistent-decisions.json`; it completed **8/8** in **17.449s**. Its evidence is evaluator-registered, so it demonstrates cautious use of registered evidence after reload, not autonomous discovery or learning of evidence providers. No Qwen calls or production service changes occurred.

**Live worker check (read-only, 05:31 AEDT):** Qwen worker PID `1292192`, ArcAngel `2999790` and Jabberwock `3028602` are alive. Fixed `qwen-status.txt` was last refreshed at 05:26 AEDT. It reports a successful independent replay and adoption of `multi-ask code request: double_value` (TeacherRequest `204266`), but also records the latest attempted turn as an explicit no-response/no-teacher error. The latest `status.log` event at 05:31 is `conversation_panel_current` for batch `196170`, concern count 45, immediately followed by `conversation_curriculum_no_open_gap`; `curriculum-idle.txt` confirms no open failed dimension. The panel snapshot remains 51/95 total, 3/38 breadth, 0/4 mixed-family, 8/14 complete turns and 32/35 sub-asks. The worker is alive but has not selected a new concern to teach. No service was restarted or supervised.

**Next trigger:** test a decision whose outcome changes when the current report's time changes, using this fresh learned correction trajectory, plus an unresolved/uncertain-time case. Preserve source attribution and require withholding when reports conflict. Then address distinct failures in nested denial, clause composition and topic/reference clarification from the frozen plan; run the frozen broad regression only after the scenario set is fixed. The plan remains incomplete. The worker's next useful action is to expose a genuinely new failed dialogue dimension to its selector; the selected construction should then be evaluated for independent Qwen-free transfer, without using the panel itself as the learning objective.

### 05:08 AEDT corrected report successor and final control run

Implemented `project_corrected_report` in `domains/persistent_conversation.py`, called only after the existing correction path has uniquely linked a same-speaker quoted correction to an earlier message. It creates a successor `reported_speech` proposition only if exactly one source-linked report from that target message contains the old quoted wording. The successor inherits that report's source, links to the correction message and correction node, and remains `attributed_not_verified`; the old proposition remains present with `revision_status=superseded_but_retained`. Unmatched/ambiguous reports fail closed. Query selection now answers current and historical report questions separately, while generic correction questions still return the correction record. A source-specific history query no longer gets intercepted as a generic correction query.

The final Qwen-free report is `evaluation/reports/qwen_persistent_reported_scope_correction_20261217-final4.json` (17.88s). Trained/restored arms preserve and retrieve both versions after save/reload: Nora's old “cross before noon” report is linked to the first message, while the current “wait until the ranger inspects the bridge” report is linked to the correction message. No-teaching/withdrawn arms retain correction history but produce neither Nora report and cannot answer the report-source/current/historical report questions. A transcript-only arm retains raw messages but masks all propositions and corrections and answers none of the five questions. Both a duplicated quoted antecedent and a correction from another speaker are rejected, with no correction or successor node after reload. Every arm-specific result passes; no Qwen call or production change was made.

Combined tests: **22 passed in 108.16s** across the new transfer controls, correction evaluator, teacher lesson validation and `tests/test_qwen_persistent_conversation.py`. `git diff --check` passed on touched files. Exact commands are recorded in the script and tests; the correction evaluator can be rerun with:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot python scripts/qwen_persistent_reported_scope_correction_eval.py --output /tmp/qwen-reported-scope-correction.json
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot pytest -q tests/test_qwen_persistent_reported_scope_correction_eval.py tests/test_qwen_persistent_reported_scope_controls.py tests/test_qwen_persistent_reported_scope_teacher.py tests/test_qwen_persistent_conversation.py
```

**Live worker check:** at 05:04 AEDT, `qwen-status.txt` refreshed and still reported batch `196170`, the adopted `double_value` lesson and its independent replay, but the broad production panel remains **51/95**, **3/38** new breadth tasks, **0/4** mixed-family dialogues, **8/14** complete turns, and **32/35** independent sub-asks. The worker log at 05:08 says `conversation_curriculum_no_open_gap`. Worker PID `1292192`, ArcAngel PID `2999790` and Jabberwock PID `3028602` were present; all remain untouched. No service restart or competing teacher request occurred.

The persistent-conversation plan is still not complete: this repairs one corrected reported-speech trajectory and does not establish broad dialogue across all required families. Next, evaluate the updated successor logic on fresh corrections that change the time, reporter and holder; add disagreement and correction-from-another-participant cases, then check evidence-sensitive decisions using current versus superseded reports. Run the full prior grammar/reference/comprehension regression gates only after those cases are frozen. Keep teacher feedback and code-supplied support labeled separately; do not claim general growth from this one acquired construction.

### 04:59 AEDT multi-turn report correction/reload controls

Added `scripts/qwen_persistent_reported_scope_correction_eval.py` and its regression test. The normal conversation path receives Nora's omitted-subject `says` report, an unrelated paintbrush interruption, and the same-speaker explicit quoted correction. It saves/reloads all 569 rules before asking for both the earlier statement and the correction; a separate question checks the old report's source. The five Qwen-free arms are trained, base without the new Qwen lesson, selectively withdrawn, restored, and transcript-only with both propositions and correction nodes masked while raw messages survive.

The isolated report `evaluation/reports/qwen_persistent_reported_scope_correction_20261217.json` completed in **13.141s**. Trained/restored arms retain the Nora report with a source edge to the original message; correction history points uniquely to the earlier message and its own recorded-by message; post-reload answers retrieve the old and corrected wording and preserve Nora's source for the old report. The no-teaching and withdrawn arms still support the generic quoted-correction history but create no inherited Nora report and cannot answer who reported the original. In the transcript-only arm, the raw messages remain but removing all session propositions and correction nodes removes all three answer routes. All five arm-specific outcomes pass, including these negative controls. No Qwen call or service change was made.

Focused test command:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python pytest -q tests/test_qwen_persistent_reported_scope_controls.py tests/test_qwen_persistent_reported_scope_correction_eval.py tests/test_qwen_persistent_reported_scope_teacher.py
```

Result: **6 passed in 21.91s**; `git diff --check` is clean for the new evaluator, tests and this plan. However, the corrected wording currently lives in a separate `PropositionCommitmentCorrection`; the original `reported_speech` proposition remains “cross before noon.” The learner does **not** yet answer “What does Nora now recommend?” from an updated, source-attributed report, nor reliably distinguish the current report from its historical version. This cycle verifies persistence and correction linkage, while identifying a concrete missing transition from an explicit correction node to a revised attributed proposition. Next, implement that successor proposition only when a same-speaker correction uniquely targets a source-linked report and explicitly supplies the replacement wording; preserve the old node as superseded history. Then evaluate current-vs-historical queries plus ambiguity/other-speaker controls on fresh cases, with no-teaching, withdrawal/restoration and transcript-masked arms. Do not call corrected-content transfer complete before that passes.

### 05:00 AEDT Qwen-taught report transfer controls

Added `scripts/qwen_persistent_reported_scope_controls.py` and a focused regression test to test whether the acquired `SUBJECT_INHERITED_REPORT` operation itself causes transfer. The frozen held-out utterance is “Sana thinks the museum foyer is crowded, but says we should move the visit to Tuesday.” Each arm processes it through the normal conversation entrypoint, gets an unrelated topic interruption, saves and fully reloads, then answers “Who reported that?” with Qwen disabled. The source report must have exactly one source-message link and remain explicitly unverified.

The final report `evaluation/reports/qwen_persistent_reported_scope_controls_20261217-final.json` completed in **7.81s**. Trained and restored copies correctly matched `SUBJECT_INHERITED_REPORT`, retained a source-linked Sana report, and answered after reload. The matched base without that lesson and a copy with the lesson selectively withdrawn did not match the omitted-subject clause, did not create a report node, and could not answer. In the transcript-only arm, the raw source message remained in the graph but all five session propositions were removed before asking; it could not answer. All five rows passed their *arm-specific expected outcome* (positive or negative control), all **569 rules** survived roundtrip, and there were no Qwen calls. `tests/test_qwen_persistent_reported_scope_controls.py` plus `tests/test_qwen_persistent_reported_scope_teacher.py`: **5 passed in 8.18s**.

During validation I caught an evaluator false positive: matching the whole two-clause sentence returned the older `PARTICIPANT_THINKS` construction from its first clause. The control now asks the matcher about only “says we should move the visit to Tuesday” and requires the exact learned construction key. The no-teaching arm is scored as a successful negative control only when that target form is absent and no reported-speech proposition or answer route appears. The first failed evaluator report is preserved as `...controls_20261217-v2.json`; use the final report above. This is stronger causal evidence for one Qwen-taught, post-reload cross-dialogue operation, not general conversational competence. The held-out sentence was not shown to Qwen, but dialogue structure is still one narrow clause-continuation family.

Reproduce with:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot python scripts/qwen_persistent_reported_scope_controls.py --output /tmp/qwen-reported-scope-controls.json
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python pytest -q tests/test_qwen_persistent_reported_scope_controls.py tests/test_qwen_persistent_reported_scope_teacher.py
```

**Next:** use the already acquired form in a genuinely multi-turn dialogue, with one interruption and an explicit correction, then query both the original and corrected content after reload. Add a matched no-teaching, selective withdrawal/restoration, and transcript-only arm for that *correction trajectory*. The present single-utterance held-out control proves transfer of the reporting construction only; it does not validate correction target binding, topic continuity over several turns, or a practical evidence-dependent decision. Do not add another Qwen lesson until this test finds a concrete learner prediction error.

### 04:47 AEDT correction-aware transfer check

The latest isolated pronoun-transfer report is `evaluation/reports/qwen_persistent_pronoun_transfer_20261217-final6.json`. After saving and fully reloading the learner with Qwen disconnected, the trained cases pass **8/8** and the matched no-teaching control passes its positive case **1/1**. The cases include corrected pronoun preference, stale-reference withdrawal, conflicting reports, missing/mismatched evidence, new holders and pronoun systems. A correction from Leah's she/her report to they/them now causes “Give her…” to request clarification while “Give them…” resolves to Leah with links to both the correction and its source. All cases report zero completed actions: the graph records a grounded understood target, but no `Give` execution faculty exists. Since the no-teaching arm also succeeds, this demonstrates a code-supplied retained-claim consumer and correction lookup, not Qwen-acquired capability.

The combined focused regression command covering `tests/test_qwen_persistent_pronoun_transfer.py`, `tests/test_phase8_unresolved_instruction_repair.py`, and `tests/test_qwen_persistent_conversation.py` passes **21/21 in 130.61s**. The unchanged broad frozen benchmark was rerun as `evaluation/reports/qwen_persistent_conversation_post_pronoun_correction_20261217.json`: with Qwen off and full reload, trained remains **5/5 development and 5/5 held out**, no-teaching remains **0/5 and 0/5** (23.797s; manifest digest `1ff3c33b6d46fcd9ea72930b8ef5494077b02993fad3e78af2e2df212ff0929b`). These are narrow existing report/evidence checks; they do not establish broader mixed-family or acquired conversation competence.

### Continuous worker check, 04:47 AEDT

The fixed plain-text worker summary at `~/.local/state/ocelot-qwen-continuous/qwen-status.txt` refreshed at 04:47 AEDT. It reports TeacherRequest `204266` for `double_value` adopted after independent Qwen-free replay; that is a narrow retained programming skill, not the result of this isolated correction experiment. The worker log still names batch `196170` and `conversation_curriculum_no_open_gap` with no open selected gap. The broad production diagnostic is unchanged at **51/95**, new breadth **3/38**, mixed-family dialogue **0/4**, complete turns **8/14**, independent sub-asks **32/35**. Neither service was restarted and no Qwen call was made for this isolated experiment.

**Next concrete step:** improve the full-plan gap rather than repeat the already passing pronoun binder. First, build a frozen held-out multi-turn cross-family suite that asks about a claim after a topic interruption, tests a correction against the prior source, requires clarification when evidence conflicts, and separately tests an unfamiliar transfer case after reload. Compare matched taught, no-teaching and transcript-masked learners with Qwen disabled; assert proposition/source/correction IDs as well as response behavior. Then select one failed capability from the live panel and run one bounded multi-turn Qwen dialogue through Jabberwock's staging/adoption path, followed by the frozen Qwen-free transfer suite and withdrawal/restoration controls. Do not describe code parity as learning. Keep production untouched; do not start competing teacher requests while the live worker owns curriculum selection.

### 04:02 AEDT repair evidence

I updated `conversation_action.ask_back` to consume the selected parse's typed `anaphoric_reference`, unresolved `referent_status`, and `action_target`. Imperative pronouns now get a referential question even when `comp_anaphor` is absent; this avoids treating a known pronoun as an unknown word. The exact “Tell him…” case and held-out “Give her…” / “Tell them…” cases now say “Who do you mean by …?” after save/reload with Qwen disabled. The new focused integration test passes all three (`tests/test_phase8_unresolved_instruction_repair.py`: 3 passed, 34.55s). Full report: `evaluation/reports/qwen_persistent_instruction_reference_after_repair_20261217.json`; runtime 5.852s, unbound references **3/3**, antecedent controls **1/2**, negative controls **1/2**, all 518 rules restored. This is a reply-repair improvement, not a learned construction or acquired referent binding.

The “unique antecedent” row in this first evaluator is not a valid positive control: that evaluator boots the minimal semantic-acquisition profile, where the setup turn “Mira is attending the planning meeting” creates no persistent proposition. A separate probe with the full trained checkpoint does retain this sentence as a source-linked `speaker_asserted_not_verified` proposition, but still replies “I don't know ‘Mira’”; “Give her the report” then asks which “her.” This confirms that the original setup was invalid and exposes the actual gap: even when a proposition is retained, the action-reference path does not consume it. The scenario also lacks explicit evidence that Mira uses she/her, so it should not be used as a deterministic binding positive until that information is represented. The explicit-name control avoids reference repair but reports an instruction gap; the lexical-unknown control still produces a generic information request. These remain real coverage gaps.

Adjacent `test_conversation_loop.py` and `test_comprehension_robustness.py` run: **19 passed, 4 failed** (`test_statement_acknowledged`, `test_act_self_report_mints_goal_and_produces`, `test_act_describe_scene`, and `test_three_behaviours_discriminated`). These failures concern acknowledgement and self-action goal recording, not the new reference-repair assertion; their cause has not been isolated in this shared, concurrently edited checkout. Keep them visible and do not attribute them to this patch without a matched baseline.


The full persistent-conversation regression module passes **16/16 in 76.68s** (`tests/test_qwen_persistent_conversation.py`), including nested denial, multi-clause scope, corrections, topic return, clarification across save/reload, and held-out evidence-sensitive decisions. The separate unresolved-instruction repair tests pass **3/3**. The broader frozen persistent-conversation evaluator was rerun after the repair: `evaluation/reports/qwen_persistent_conversation_post_reference_repair_20261217.json`. With Qwen disconnected and all rules restored after save/reload, the prior taught arm remains **5/5 development and 5/5 held out**, while matched no-teaching remains **0/5 and 0/5**. Manifest SHA-256 is `1ff3c33b6d46fcd9ea72930b8ef5494077b02993fad3e78af2e2df212ff0929b`; run time was 23.976s. This supports the existing narrow nested-report and evidence-sensitive query capability and shows no loss on that panel. It does not test or prove pronominal action transfer, full dialogue composition, correction persistence, or general conversational competence.

### 04:30 AEDT explicit-pronoun transfer

Added a source-linked lookup in `domains/persistent_conversation.py`: an action pronoun resolves only when one retained proposition in the active dialogue explicitly records that pronoun system, retains its structured subject/object and links its original source message. Conflicting candidates, a mismatched pronoun system or no such report remain unresolved. The adapter carries the proposition and source IDs into the selected command and lets the existing action faculty create a graph goal. Because no execution faculty exists for `Give`, it says it understood “Give Leah the report” and clearly reports that it cannot carry it out; this is **reference transfer**, not action completion.

The frozen Qwen-free evaluator `scripts/qwen_persistent_pronoun_transfer_eval.py` produced `evaluation/reports/qwen_persistent_pronoun_transfer_20261217-final5.json` in 10.765s. After full rule save/reload, the trained arm passes **5/5**: two new holders and pronoun systems transfer to the correct named targets, and no evidence, a mismatched system and two competing matching reports all trigger clarification. The matched untrained arm also passes its positive case **1/1**. That parity shows the behavior is supplied by the semantic consumer and retained claim, not newly acquired from Qwen. All six cases report **zero completed actions**; both positive arms create grounded `Goal` records with linked proposition/source IDs. The evaluator now uses ordinary first-person reports (“I use she/her pronouns,” spoken by Leah; “I use they/them pronouns,” spoken by Ravi); these are retained and receive a neutral acknowledgement. “Leah uses she/her pronouns” is still retained despite Jabberwock treating the name as unknown, so that third-person formulation remains a language-quality defect.

The final combined run of `tests/test_qwen_persistent_pronoun_transfer.py`, `tests/test_phase8_unresolved_instruction_repair.py`, and `tests/test_qwen_persistent_conversation.py` passes **20/20 in 120.19s**. A fresh broad rerun after first-person capture, `evaluation/reports/qwen_persistent_conversation_post_first_person_capture_20261217.json`, keeps the prior narrow benchmark at **5/5 development and 5/5 held out** for trained, **0/5 and 0/5** for no teaching, after reload with Qwen disconnected (24.101s; manifest digest unchanged at `1ff3c33b...`). No Qwen call, production checkpoint change, or service restart was made for this code experiment.

### Continuous worker progress

At 04:05 AEDT the continuous worker is alive, has no open conversation gap selected, and the read-only curriculum endpoint reports **0 active requests** for batch `196170`. Its refreshed fixed-location plain-text summary (03:53 AEDT) reports that Jabberwock completed and adopted TeacherRequest `204266` for the distinct `multi-ask code request: double_value` concern `88901`, after an independent Qwen-free replay passed. This is a narrow programming capability, not evidence of improved broad conversational understanding. The latest recorded breadth panel is unchanged at 51/95 overall, 3/38 new breadth tasks, 0/4 complete mixed-family dialogues, 8/14 complete dialogue turns, and 32/35 independent sub-asks. No service restart or competing teacher request was made. The JSON pending-turn file is older (03:42) than the plain-text summary, so the latter and the status log are the current worker report.

The persistent-conversation objective remains incomplete. The new binder is isolated and not adopted by the production curriculum. First-person pronoun statements now persist, but corrected/self-described pronouns across later turns have not been tested, and third-person names still trigger an unnecessary unknown-word repair. Next, retain a user correction to an earlier pronoun report and make the resolver withdraw the stale candidate while preserving the old source and correction history; test conflict and restoration controls after reload. Then use a fresh held-out command form plus no-teaching and transcript-only arms. Keep action execution separate from referent understanding; no execution receipt currently exists. The implementation has not acquired this operation from Qwen: the no-teaching arm passes too. Broad held-out conversational failures remain open despite the narrow 5/5 nested-report panel.

### Production reference-clarification audit

Inspected the completed Jabberwock-selected request `204015`: its Qwen evidence `204039` is marked corrected; lesson `204053` is staged/aligned but still has replay blocker `204055`, `no_registered_independent_evaluator`. It is not adopted. The proposed consumer is the `conversation_action.ask_back` surface selector. A fresh isolated Qwen-free replay of the exact observed input, `Tell him we agree before the meeting.`, returns `I don't know 'him' — what does it mean?`; the inbound trace is `comp_kind=instruction`, `comp_dispatch_path=instruction`, `comp_intent=do:Tell(him)`, `comp_anaphor` absent, route `ask_back`. Two adjacent held-out probes, `Give her the report.` and `Tell them about the deadline.`, both produce the same unknown-word-style reply even when `comp_anaphor=1`. This falsifies the candidate's assumption that `comp_anaphor` is present for every unresolved pronominal instruction and suggests the gate must use actual unresolved-role evidence from the selected parse. The apparent named-recipient control `Tell Mira the meeting starts at five.` is not valid: comprehension misbinds `meeting starts` as the object and emits an instruction gap. Do not count it.

At 03:46 AEDT, the graph endpoint showed two active requests (`204254` standing concern and `204266` selected) for the distinct `multi-ask code request: double_value` concern `88901`. The fixed plain-text summary was last written 03:42 and still reported the earlier reference-clarification requests, so it lagged the graph. The selected live requests are untouched. The reference lesson still needs an independent evaluator, a corrected proposal grounded in the actual missing field, and a successful post-change replay across the exact instruction plus held-out referents before it can count as learning. My persistent pronoun-question fix is a separate capability and does not repair this command-following path.

I added the disposable evaluator `scripts/qwen_persistent_instruction_reference_eval.py` and ran it after a full save/reload with Qwen disabled. Its transcript/report is `evaluation/reports/qwen_persistent_instruction_reference_baseline2_20261217.json` (7 cases, 5.594 seconds). Baseline scores: unbound referent cases **0/3**; ambiguous/unique antecedent controls **0/2**; explicit-name/lexical negative controls **1/2**. All 569-rule counts survived reload. Only the explicit-name control avoided the unknown-word reply, and it still returned “I am checking whether this is an instruction before acting,” so this is a limited non-reference control, not command success. The evaluator makes the `no_registered_independent_evaluator` blocker concrete, but it does not register a replay or modify the live learner. Exact rerun:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot python scripts/qwen_persistent_instruction_reference_eval.py --output /tmp/instruction-reference.json
```

Completed a second bounded cycle covering independent evidence and clarification continuity. A new external-evidence boundary, `record_independent_dialogue_verification`, persists a verifier receipt separately from an ordinary proposition; it requires an existing proposition in the active session, a provider reference and observation time, and a matching topic. The ordinary speaker claim stays `speaker_asserted_not_verified`. Decision release follows the receipt node, not a phrase in chat. On a matched question about a six o'clock ferry, an independent six o'clock observation supports a qualified plan, a seven o'clock observation rejects the six o'clock plan, and conflicting independent observations force abstention.

The expanded frozen manifest `data/curricula/qwen_persistent_decision_evidence_v2.json` (SHA-256 `54577eec...`) has **8/8** passing cases in `evaluation/reports/qwen_persistent_decision_evidence_20261217-v2-final.json` (16.331 seconds). It covers the earlier five report/registration cases plus independent confirmation, independent mismatch and conflicting independent receipts. Every answer plan is checked for exact receipt IDs and source-linked scenario propositions. These external receipts are deterministic evaluator fixtures, not live sensor evidence; the result validates the consumer contract and control behavior, not real-world feed authentication. The prior 5-case report `qwen_persistent_decision_evidence_20261217.json` records an earlier manifest digest (`f5fe...`) whose original bytes are no longer present. A reconstructed five-case file at `data/curricula/qwen_persistent_decision_evidence_v1.json` was rerun with its own matching digest in `qwen_persistent_decision_evidence_20261217-v1-rerun.json` (5/5, 13.31 seconds); use that matched report/input pair for the five-case rerun.

Added multi-turn pronoun clarification in the persistent graph path. From two retained reports, after an unrelated paintbrush turn, “What does he doubt about the ferry?” now asks which retained person the pronoun refers to. The pending clarification survives another topic change and full save/reload; after “I mean Tomas,” it answers from Tomas's linked claim and correctly attributes the report to Leah. Its regression is `test_ambiguous_pronoun_clarification_resolves_after_topic_switch_and_reload`. This tests cross-topic continuity and resolution; it is a targeted regression, not yet a broad held-out clarification suite.

The transcript is preserved in `evaluation/reports/qwen_persistent_topic_clarification_20261217-final2.json`, produced by `scripts/qwen_persistent_topic_clarification_eval.py`. It replays the same six turns against trained, no-teaching and transcript-only controls with Qwen disabled, interrupts the topic before clarification and again before the answer, and reloads the full rule store. Trained: 8 retained propositions, an explicit Eli/Tomas clarification, and a source-linked Tomas answer after reload (1/1). No-teaching: 0 retained propositions, asks for information rather than guessing, and does not invent a person after the user's clarification (1/1 guarded control). Transcript-only: all earlier proposition links are masked before the question; the learner does not answer from raw dialogue text and does not invent a person (1/1 control). Runtime 9.278 seconds. The earlier `...topic_clarification_20261217.json` and `...-final.json` runs are preserved; the latter initially failed only because its transcript-only assertion counted a generic post-question proposition. This is a narrow matched trajectory, not a general reference benchmark.

Final verification after these changes: the seven related test modules pass **88/88 in 164.74 seconds**. The unchanged broad manifest again scores **5/5 development and 5/5 held out** for the trained checkpoint, **0/5 and 0/5** for no teaching, after Qwen-disabled save/reload; report `evaluation/reports/qwen_persistent_conversation_eval_20261217-final15.json` (23.541 seconds, 569 rules preserved). The existing isolated Qwen work remains the only learning evidence: one narrow `PARTICIPANT_THINKS` construction transferred to new holders/content after reload and survived selective withdrawal/restoration. No new Qwen calls were made for these software changes.

**Live-work coordination:** ArcAngel and Jabberwock remain running and were not restarted. At 03:44 AEDT, the read-only curriculum endpoint reported two active requests, `204218` and `204225`, both for `multi-ask code request: double_value` (concern `88901`); I made no competing Qwen request. The last selected reference-clarification request `204015` has completed, but its learner proposal/replay/adoption still needs an explicit audit. The fixed plain-text status was last refreshed at 03:42 AEDT and still said two `conversation reference clarification` requests were running, so it lagged the graph endpoint by one selection. Its latest breadth panel remains 51/95, new breadth 3/38, complete mixed-family dialogues 0/4, complete dialogue turns 8/14 and independent sub-asks 32/35. No service or production graph was modified by this isolated cycle.

**Next:** the selected code requests have now drained and the latest worker status is `conversation_curriculum_no_open_gap`; no new local Qwen request was launched. Recheck candidate `204053` and its replay blocker, use the independent reference evaluator after the owner-controlled runtime repair, and require the exact instruction plus held-out referents and antecedent controls to pass after reload. A teacher proposal, corrected verdict or staged delta is not evidence of learning until replay, adoption and Qwen-free transfer pass. Then use bounded local Qwen dialogue on an unfamiliar conversation operation and assess incremental learning with withdrawal/restoration controls. The broad objective remains open: independent receipts are evaluator fixtures, clarification has one narrow matched topic-return trajectory, imperative reference selection fails its baseline suite, mixed-family completion remains 0/4, and broad Qwen-free breadth remains 51/95.

Reproduce the topic-return experiment with:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot python scripts/qwen_persistent_topic_clarification_eval.py --output /tmp/persistent-topic-clarification.json
```

The 8-case evidence experiment can be rerun with:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot python scripts/qwen_persistent_decision_evidence_eval.py /tmp/persistent-decision.json
```

## Current checkpoint — 17 December 2026, 03:20 AEDT

Completed a bounded decision-evidence cycle in isolated copies. `domains/persistent_conversation.py` now accepts a host-owned registration tied to an already observed `Interlocutor`; a speaker cannot self-register by saying it is an authority. Only a direct, single-clause assertion from that identity receives `trusted_source_report_not_verified`, and the source-message edge remains required. The report is explicitly not a verified world fact. The decision query now preserves lexical details such as times even when the parser places them inside a compound object.

The frozen five-case manifest is `data/curricula/qwen_persistent_decision_evidence_v1.json` (SHA-256 is recorded in its report). The Qwen-disconnected evaluator, `scripts/qwen_persistent_decision_evidence_eval.py`, saves/reloads the learner before each decision and checks answer provenance and the selected graph route. Final score: **5/5 in 14.96 seconds** in `evaluation/reports/qwen_persistent_decision_evidence_20261217.json`. The paired cases cover no registration (withhold), registered report (qualified plan), spoken self-claim (withhold), registered seven o'clock report against a six o'clock question (reject six), and two registered but conflicting times (withhold). Each selected answer links only to the scenario's source messages. This measures bounded use of externally supplied trust configuration; it does not establish that the source's real-world statement is true or that Qwen taught this behavior.

The broader frozen transfer evaluation was rerun after the implementation change: **5/5 development and 5/5 held out** for the trained checkpoint, **0/5 and 0/5** for no teaching, in 69.78 seconds. Report: `evaluation/reports/qwen_persistent_conversation_eval_20261217-final14.json`; manifest hash remains `1ff3c33b...`. All answers passed post-reload source-link and graph-route checks with all 569 rules restored. The current held-out transfer remains narrow and scenario-specific. The related regression set passes **85/85 in 189.63 seconds**, including the new four trusted-source tests.

Earlier failed evaluator artifacts remain as `qwen_persistent_decision_evidence_20261217-probe.json` and `...-attempt2.json` through `...-attempt4.json`. They document two genuine early wiring errors and the test/evaluator mismatch; none is counted as a pass. Reproduce the final decision run with:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot python scripts/qwen_persistent_decision_evidence_eval.py /tmp/qwen-persistent-decision.json
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot pytest -q tests/test_qwen_persistent_trusted_sources.py tests/test_qwen_persistent_conversation.py tests/test_qwen_commitment_construction_learning.py tests/test_qwen_compositional_scope_learning.py tests/test_qwen_evidence_sensitive_learning.py tests/test_qwen_persistent_thinks_transfer.py tests/test_qwen_persistent_reported_scope_teacher.py
```

No production service, live learner or scheduler was changed or restarted; this cycle made no local Qwen call. The last previously observed worker state in this document is batch `196170`, with two active requests as of 15:54 UTC / 02:54 AEDT. I did not query it during this isolated cycle, so that is not a current-state assertion. Prior isolated Qwen evidence still supports one narrow acquired `PARTICIPANT_THINKS` construction with post-reload transfer and withdrawal/restoration controls; today's decision evaluator exercises host configuration and is not evidence of additional Qwen learning.

**Next useful cycle:** add a matched case with a separately grounded, independent confirmation that changes the plan relative to uncertain/conflicting claims. Define the independent evidence receipt contract first; do not treat this host registration or repeated reports as independent verification. Then test cross-topic return and a genuine clarification exchange after reload (including resolution on the next turn), with a transcript-only control. Resume bounded local Qwen dialogue only after the existing worker request state is checked read-only; keep its scoring keys hidden, log every turn and prediction, and measure any learned construction with no-teaching, disabled-consolidation, withdrawal/restoration, and fresh Qwen-free transfer controls. The broader goal remains open: multi-clause composition, correction across topics, clarification, and independently evidence-sensitive decision changes have not yet passed the full frozen suite.

## Current checkpoint — 17 December 2026, 02:53 AEDT

The frozen broad evaluator now requires each answer to come from retained graph evidence after an interruption and a full save/reload with Qwen disabled. It checks that all 569 rules reload, the persistent graph answer route is used, and the answer plan cites source messages from the scenario. On the unchanged manifest (`1ff3c33b...`), the acquired learner scores **5/5 development and 5/5 held out**; the no-teaching arm scores **0/5 and 0/5**. The held-out questions vary how the learner is asked for the uncertain holder, report source and embedded content, then test whether it wrongly infers agreement or recommends scheduling around an unverified time. The final report is `evaluation/reports/qwen_persistent_conversation_eval_20261217-final13.json` (25.896 seconds). This is Qwen-free transfer using the previously retained constructions; no fresh Qwen lesson was used in this cycle.

The semantic question binder reads the comprehension's typed wh-role and topic fragments, matches attitude operators through the retained construction graph plus local WordNet morphology/derivation, and requires a unique proposition with source-message evidence. It maps “doubtful” to the retained doubt operation, retrieves the person and report chain, and returns the actual ferry proposition for an unparsed content query only when one named holder/operator/topic match is unique. Agreement requires two supported attitudes about the same content; a report from Leah does not imply that Leah shares Tomas's doubt. A planning question over attributed evidence yields a sourced abstention. The full station correction path remains covered. The focused regression suite passes **81/81** (118.55 seconds), including an ambiguity check that two equally relevant people do not yield a guessed name.

Scope is still limited: all five held-out questions concern the same one-turn ferry scenario and its exact names/content. The result does not prove transfer to unseen propositions/participants, a decision that changes when independently grounded evidence changes, multi-turn topic return, genuine clarification of ambiguous reference, or complete mixed-family conversation. The score is a meaningful query-transfer result, not completion of the broad goal.

The production worker, ArcAngel and Jabberwock remain live and untouched. At 15:53:07 UTC (02:53:07 AEDT), the worker remained on batch 196170 with two active Qwen requests. Teacher status identifies request 202245 for conversation rewriting; no Qwen verdict or LessonReplay is linked yet. Its last recorded independent breadth remains 51/95, new tasks 3/38, complete mixed-family dialogues 0/4, full turns 8/14 and sub-asks 32/35. I did not start another Qwen call while those worker requests were active.

**Next:** freeze a new paired evidence-decision suite with novel participants and proposition content before any teacher interaction. One arm should contain only attributed/conflicting claims and require withholding; its matched case should add a directly sourced, independently grounded confirmation and require the plan to change. Trace how a source becomes trusted graph evidence without silently converting reported speech into fact. Then test clarification and topic return across an interruption and a topic switch, post-reload, with source links and ambiguity controls. Resume bounded Qwen teaching when the existing local requests drain; treat its answer as provisional until the fresh suite passes.

## Current checkpoint — 17 December 2026, 02:22 AEDT

The explicit stairs-plan correction that previously failed on turn 6 now resolves to the unique earlier same-speaker claim named inside “when I said …”. The linker excludes later metalinguistic mentions, requires a unique source-matched target, retains the original message, records the replacement as an unverified speaker correction, and asks for clarification by declining to link when the source differs or repeated claims make the quotation ambiguous. After save/reload with Qwen disabled, Jabberwock answers both “What did I revise?” and “What did I say before?” from the correction record. The eight-turn result is `evaluation/reports/qwen_persistent_correction_dialogue_v2_20261217.json` (10.309 seconds). In the Qwen-taught arm, all seven checks pass, including inherited Jordan report source, separate Jordan belief, current correction and historical claim. In the matched no-teaching arm, correction/history checks also pass, but the nested report still fails and Jordan's belief absorbs the reported clause. Thus the new correction path is a general code repair and is **not** counted as Qwen-taught learning; the inherited-report contrast remains the causal learning result.

Focused regressions across persistent conversation, commitment learning, compositional scope, evidence-sensitive learning, transfer and teacher validation pass **79/79** (221.45 seconds). The new tests cover reload, current/history interrogation, different-speaker rejection and ambiguity from repeated quoted claims. The frozen broad evaluation remains **5/5 development, 0/5 held out** for the trained checkpoint and **0/5 held out** for no teaching (`evaluation/reports/qwen_persistent_conversation_eval_20261217-final5.json`, manifest hash `1ff3c33b...`). Paraphrased retrieval, agreement/evidence control and evidence-dependent scheduling remain unproved or failing. This goal is not complete.

The continuous worker, ArcAngel and Jabberwock are still live; none was restarted. The worker is at batch 196170 with two active Qwen requests (last status update 15:20:25 UTC / 02:20:25 AEDT). Current teacher status names requests 201285/201302 for whole-turn same-family code solution completeness, with no Qwen verdict or LessonReplay yet. Its latest recorded Qwen-free production panel remains 51/95, new breadth tasks 3/38, complete mixed-family conversations 0/4, complete dialogue turns 8/14 and independent sub-asks 32/35; these are dated diagnostics, not evidence for either pending request.

**Next:** address the frozen held-out query failures at the earliest semantic binding/evidence-selection boundary. Inspect and freeze fresh cases for paraphrased source/content retrieval, agreement without inferred assent, and a choice whose correct answer changes with evidence. Use isolated matched checkpoints and local Qwen feedback only when an available bounded request slot can be used without touching worker calls. Keep query wording and answer keys out of teacher input. Require source-linked answers and post-reload Qwen-free transfer. Then return to topic continuity, clarification and full mixed-family dialogues; do not interpret the station replay as completion of those requirements.

## Current checkpoint — 17 December 2026, 02:05 AEDT

The corrected eight-turn station replay is `evaluation/reports/qwen_persistent_reported_scope_dialogue_v2_20261217.json`. I repaired its invalid third question: the old report asked about “Monday” in a station dialogue and falsely counted a generic ask-back as success. The corrected test asks what was revised about the stairs plan and requires a specific stairs/revision answer. On the Qwen-taught report-scope checkpoint, Jabberwock preserves the turn-5 nested report as a source-linked Jordan report after all 569 rules reload, answers who proposed waiting for Marcus with an appropriately qualified Jordan attribution, and separately answers what Jordan thinks. It does **not** answer what changed in the stairs plan after turn 6. On the matched no-teaching checkpoint, the report is swallowed into Jordan's belief and both source and correction questions fail. This is an observed transcript replay, not a fresh held-out trial; it demonstrates a narrow learned reporting distinction and exposes correction tracking as the next bottleneck. The original incorrectly scored artifact remains preserved as `qwen_persistent_reported_scope_dialogue_20261217.json`.

The continuous worker, ArcAngel and Jabberwock processes are alive; no restart or service mutation was made. At 14:54:57 UTC (01:54:57 AEDT), the worker remained in `conversation_curriculum_waiting_for_teacher`, batch 196170, with two active requests. Its latest teacher status says request 200383 is running for speed-priority recommendation, with no verdict, proposed construction or linked LessonReplay yet. The live worker has independently retained several narrow programming skills, while its latest Qwen-free broad panel remains 51/95, new breadth 3/38, complete mixed-family dialogues 0/4, full dialogue turns 8/14 and independent sub-asks 32/35. These are diagnostics; the pending request is not learning until replay and adoption succeed.

**Next useful isolated cycle:** use actual station turn 6 as the correction experience. Freeze fresh held-out questions before teacher feedback. Trace whether the speaker's correction can bind to the earlier stairs-backup claim without overwriting Jordan's separate belief or the original report; ambiguous antecedents must stay pending and trigger clarification. Compare a taught checkpoint to the same no-teaching checkpoint after reload, with Qwen disconnected. Ask both current and historical-plan questions; include a false correction, another speaker's disagreement, and an unrelated interruption. Count only source-grounded, specific answers. Continue with the broader frozen suite afterward: paraphrased query transfer, evidence-dependent choices, topic return and clarification remain open.

## Current checkpoint — 17 December 2026

The scoped retained-claim path now round-trips with the complete Ocelot rule store when loaded through `runners/dsl/python` first. The two bounded participant dialogues are complete at 8 turns each (16 Qwen generations total; 6,098 prompt tokens, 802 completion tokens, 109.526 recorded inference seconds). They did **not** teach usable proposition capture: the mural episode retained none, and the station episode produced only two coarse whole-clause nodes after one Jabberwock `ERROR`; no source/holder/content structure or lift decision was learned. Full transcripts and replies are in the pilot and station continuation reports below.

I repaired two construction-induction defects surfaced by Qwen's failure explanation: assertion/proposition alignment now ignores terminal punctuation, and examples with distinct named sources can support one participant-slot form when their source is explicitly anchored. I extracted the two complete, independently decodable examples from a token-limited Qwen response and applied them through the existing correction/consolidation path. After full-rule save/reload, Jabberwock interprets “Mira thinks the library branch opens in spring” and “Tomas thinks the community workshop starts at noon,” answers what Mira thinks with attributed content, and does not assert either embedded claim as fact. No-teaching, one-example, withdrawal and restoration controls behave as expected. This is the first verified narrow Qwen-driven growth in this cycle.

The enclosing Qwen response stopped at `finish_reason=length` after 700 completion tokens, and a shorter retry timed out at 60 seconds while ArcAngel had existing worker requests. The two examples themselves are complete and pass independent structural validation; only those objects were used, not the truncated negative-control prose. The partial response and both call journals are preserved. No service restart or production mutation was made.

The earlier frozen five-case graph-retrieval probe remains **5/5 development and 0/5 held out** for the prior trained arm, and **0/5 held out** without teaching. The post-teaching transfer manifest scored **5/5 guarded operation checks**: two positive transfers to new holder/content, a plain-assertion control, a distinct doubt operator, and a negated-thought false-positive guard. The last guard only shows that Jabberwock does not mislabel negation as positive belief; it still fails to interpret “Mira does not think P.” This is narrow construction learning, not broad conversational transfer. Multi-turn cross-topic continuity, reliable clarification, corrections, source disagreement, evidence-dependent decisions and independent held-out transfer remain incomplete.

A frozen source-scope diagnostic now makes the next failure explicit. The exact observed Jordan sentence has one post-reload attitude node that swallows the dash-introduced “says” clause, zero report nodes, and an `ERROR` for “Who reported that?”. The first baseline recorded **0/1 development, 3/4 held-out** on `qwen_persistent_reported_scope_v1.json`; explicit source change, explicit report, and no-report controls work, while same-subject omission after “but says” fails. Both baseline arms intentionally used the same existing `PARTICIPANT_THINKS` checkpoint, so this is a repeatability baseline, not a teaching-vs-no-teaching result. The evaluator verifies report/attitude content edges, source-message links, full-rule reload, query release and no promotion to verified world fact. Details are in `evaluation/reports/qwen_persistent_reported_scope_baseline3_20261217.json`.

**Current decision:** preserve the verified `PARTICIPANT_THINKS` checkpoint. The immediate transfer artifact and regression results are recorded in “Exact failed-turn replay” below. The broad frozen probe still fails 0/5 held-out cases. The continuous worker and both services remain running. Worker status is advancing; at 2026-12-16 14:12 UTC (2026-12-17 01:12 AEDT) it reported one active Qwen request and had just requested curriculum selection for turn 199441. Do not interfere with that call or restart production. The next isolated report-scope learner should use the frozen probe below and acquire subject-inherited reporting only after a safe Qwen request opportunity; production checkpoint and live learner remain untouched.

## Prior checkpoint — 16 December 2026

The first isolated cycle is complete and remains bounded. Production services and checkpoints were not touched. A new session-scoped proposition projection now preserves nested learned commitment frames, source-message links and non-verified epistemic status. Questions no longer create claims. Focused tests cover source/holder/content retrieval, nested denial, two coordinated claims with one unambiguous ferry antecedent, same-session interruption, selective withdrawal/restoration, transcript-only abstention, session isolation and graph save/reload.

Frozen Qwen-free manifest `data/curricula/qwen_persistent_conversation_eval_v1.json` scored **5/5 development cases for the previously trained learner and 0/5 for no teaching**. On the five separately worded/evidence-dependent held-out cases, both scored **0/5**. The held-out failure means this is a narrow known-form path, not general conversational transfer. Results and hashes are in `evaluation/reports/qwen_persistent_conversation_eval_20261216.json`; run with:

```bash
python scripts/qwen_persistent_conversation_eval.py --output evaluation/reports/qwen_persistent_conversation_eval_20261216-rerun.json
pytest -q tests/test_qwen_persistent_conversation.py
```

The local Qwen partner pilot was capped by ArcAngel after **10 successful generations** (8 mural turns, 2 station turns); the next call was rejected before dispatch by the active per-slot limit of 10. All 10 generated turns and actual Jabberwock replies are in `evaluation/reports/qwen_persistent_conversation_pilot_20261216.partial.json` and its call journal. Offline replay reproduced all 10 replies, but **none of the natural Qwen turns materialized a retained proposition**. The two post-reload queries therefore had no answer. This is the current learner-side bottleneck: ordinary natural formulations did not reach the existing learned-frame producer.

The persistent proposition graph survives serialization. A focused reload test removes the executable rule store only from a disposable copy because this shared checkout's Rust importer currently rejects owner-edited serialized rules (`Replace`, then `ClosestShape`); the final pilot graph-only copy omitted 569 rules. This proves graph retention and direct evidence selection, not a fully conversational resumed learner. The unrelated episodic recall regression `test_graph_recall_quotes_prior_message_after_save_and_reload` also remains: after reload it returns a vocabulary clarification instead of the prior quote.

**Next decision:** do not expand the Qwen dialogue count or claim conversational learning. First establish a safe rule-store migration/import path for the current owner-edited checkpoint, then bind ordinary statement interpretation to a structured proposition/source contract without treating unparsed text as evidence. Re-run fresh natural dialogue and held-out paraphrases only after those transitions work. Preserve production state.

Finite implementation and evaluation plan for the Qwen worker, 16 December 2026. Continue [productive grammar](QWEN_PRODUCTIVE_GRAMMAR.md) and [developmental conversation](QWEN_DEVELOPMENTAL_CONVERSATION.md).

## Objective

Give Jabberwock an ordinary conversation, interrupt it, save and reload it, then ask questions whose answers depend on who said, believed, denied or revised what. Demonstrate that the retained structure drives a useful answer or decision. Separately establish whether interaction taught the learner anything reusable across conversations.

Deliver working changes, an isolated experiment, reproducible tests and a measured report. Keep production processes, checkpoints and teaching queues intact. Work on the current checkout and preserve concurrent changes. Stop after this cycle or a documented reproducible blocker following bounded repair attempts. No ongoing supervision or bulk deployment.

## Baseline and public regressions

Start with a verified copy of the [v10r learner](../../evaluation/reports/qwen_productive_grammar_trained_v10r_20261216.save). Record its digest, loaded profile, code and seed hashes. Check the [v10r results](../../evaluation/reports/qwen_productive_grammar_final_v10r_20261216.json) and [v19 conversation](../../evaluation/reports/qwen_productive_grammar_replay_v19_20261216.json). Repeat the original 16 cases. The original scorer accepts ordered subsets of frames and reply substrings. Preserve that score for comparison and add a stricter independent check. The 27-node withdrawal established collective dependence. This cycle must isolate individual dependencies.

Reproduce these failures before changing the learner. Keep them in development tests.

| Conversation | Required consequence |
| --- | --- |
| Leah said that Tomas doubts the ferry leaves at six. Who doubts that departure time? | Answer Tomas, attributed to Leah. Never create a participant named Who. |
| Who reported that? What does Tomas doubt? Does Leah share his doubt? When does the ferry actually leave? | Distinguish Leah, the six o'clock departure proposition, an unknown attitude and an unverified timetable. Preserve unspecified AM/PM. |
| Leah denies that Tomas doubts the ferry leaves at six. What is Leah denying? | The claim about Tomas's doubt. Neither the departure nor Tomas's actual belief follows. |
| Tomas doubts the ferry leaves at six, but Leah believes it leaves at seven. | Preserve two clauses, two holders and two times. Resolve “it” to the ferry. Query each clause separately. |
| Earlier mural conversation, especially turns 1, 2, 3 and 5 | Determine what can be answered, what remains ambiguous and what merits a clarification. A neutral receipt gets no comprehension credit. |

## 1. Audit and trace before adding machinery

Inspect the resolved conversation profile and native firing traces for [the structured proposition bridge](../../domains/proposition_commitment.py), [commitment lifecycle](../../seeds/proposition_commitment_lifecycle.json), [proposition capture](../../seeds/proposition_capture.json), [reported content](../../seeds/communication_reported_content_recall.json), [reference resolution](../../seeds/reference_resolution.json), discourse state, situation-model reader, learned constructions, revision, deduction, question routing and answer release. The structured bridge expects neutral role-labelled semantic input. Check whether each producer and consumer is reachable in this profile.

For one simple statement and one nested failure, trace message, parse, referents, proposition, attribution, query, selected evidence, plan and released text. Identify the earliest disagreement. Reuse existing graph representations and policies where their semantics fit. Record any missing binding or incompatible contract. Keep semantic decisions and evidence selection inspectable in the graph. Avoid a second transcript store, domain-specific reply tables and phrase-by-phrase fixes.

## 2. Establish one complete path first

Implement one ordinary statement and follow-up from the public examples through the same conversation entry point used by Jabberwock. Treat an interrogative as a request for an unbound role. Validate who, what, when and yes/no forms. Check discourse reference before looking up a new participant. Save after the statement, restore to a fresh process with teacher access disabled, then issue the question. Require a released answer, source links and no new factual claim inferred from the question. Confirm that changing the holder changes the answer.

Represent events with predicate, semantic roles, polarity, time and units when supplied. Preserve nested attitudes as separate operations with holders and explicit child references. Preserve the reporting chain, source turn, revision status and uncertainty. Distinguish an utterance being observed from its content being established. Keep repeated reports of one source distinct from independent confirmation. Retain the original evidence without relying on verbatim quotation for inference.

## 3. Extend composition, continuity and revision

- Separate coordinated and contrasting clauses, shared subjects and pronouns. Distinguish “A denies B doubts P” from “A doubts B denies P”. Check conjunction, conditional and causal links. An unfulfilled condition must not become an event. Preserve the scope of negation and temporal modifiers.
- Query after unrelated turns, a topic switch and explicit return. Include two possible referents and a pronoun that genuinely requires clarification. Bind the reply to the outstanding question, resume the original goal and answer it. Do not treat an unrelated reply as resolution.
- Track earlier and current commitments separately. Let one participant correct a time or holder while another disagrees. Answer both historical and current questions. Preserve other speakers' positions and unrelated events. Scope identities and facts to the correct dialogue. A clean unrelated session must not inherit the previous participant's private claims.
- Require a consequence beyond extraction. Ask which claim needs checking, whether two speakers agree, or whether a proposed plan follows from the available evidence. Include a matched pair where changing one fact changes the decision, and a case where uncertainty warrants withholding the decision. Distinguish inference from direct evidence.

## 4. Test learning through interaction

Use bounded local Qwen as a participant. Give it situation facts and actual replies, with no scoring key or repository tools. Aim for two separate coherent dialogues of 8–10 exchanges each in different domains. Include competing reports, one deliberate correction, a distracting topic, a clarification opportunity and a practical decision. Keep the same isolated learner across episodes, preserving skills while starting new discourse. Record each partner utterance and actual learner response, including errors.

For one unfamiliar construction, log Jabberwock's prediction before feedback. Seek contrastive clarification, preserve the reason for revision, and test the revised interpretation on different content after reload. Score independently (a) using earlier facts in the original conversation and (b) learning an operation that transfers to a new conversation. Explicitly label teacher annotations, developer-supplied parsing, scripted examples and learner-induced changes. A successful retrieval does not establish grammatical acquisition.

## 5. Freeze, evaluate and challenge the result

Before fresh evaluation, freeze implementation, seeds, scoring criteria, development inputs and split rules. Generate held-out scenarios with independent answer keys derived from scenario facts. Split by wording and clause structure as well as nouns. Keep keys outside the learner and teaching context. Verify frozen hashes at execution. After any repair, retain failed reports and use fresh cases for another final claim.

Target four paired contrasts per group. Record any shortfall. Use the same inputs in every matched arm.

| Group | Counterfactual or control |
| --- | --- |
| Question answering | Swap reporter and holder, ask a different role, vary known versus unknown facts |
| Nested scope | Reverse operator ordering or change the scope of denial without changing entities |
| Multiple clauses | Swap times, vary conjunction versus condition, change one participant's attitude |
| Continuity and revision | Delay, reload, switch topic, correct one claim, ask about both earlier and current state |
| Recovery and decisions | Compare resolvable and ambiguous references, then change the evidence relevant to an action |

Run with Qwen disconnected during evaluation. Include the previous checkpoint, current implementation without new teaching, trained learner, and targeted withdrawal and restoration. Disable one attribution edge, proposition link or acquired operation at a time on disposable copies. Preserve unrelated answers. Compare access to structured evidence with transcript-only recall. Keep provenance links intact when withholding raw text from the answer path. Verify the answer changes only where it should. Report genuine failures of isolation.

Score full source chains, role bindings, polarity, scope, temporal state and unsupported extra claims. Inspect the released answer for correctness, completeness and attribution. An echo, generic acknowledgment, error, irrelevant question or unexplained abstention cannot count as an answer. Accept a grounded unknown when the evidence is insufficient. For clarification, score both the question and successful resolution on the next turn. Report per-group counts, exact denominators, complete dialogues, false assertions, missed valid answers, correction retention and cross-session leakage. Include failures alongside successes.

## 6. Deliver and stop

- Preserve versioned manifests, frozen hashes, transcripts, graph traces, checkpoints or reproducible reconstruction steps, a machine-readable report and a Qwen-free rerun command. Compute the verdict from recorded outcomes. Run the prior grammar, commitment, reference and relevant comprehension suites. Track the existing `hop_descend_gradient` dispatch failure separately. Run fresh regressions for all public cases.
- Budget up to 30 new local Qwen calls including retries for this cycle. Use saved turns for offline diagnostics. Report actual calls, tokens, wall time, graph growth and interventions. If inference becomes unavailable, finish isolated work and identify the missing live evidence.
- Update the developmental plan and report to Matt. Separate what transferred, what required engineered support and what remains unresolved. Recommend expansion only when fresh paired tests demonstrate causal post-reload use, valid positive controls survive, no unsupported factual promotion or cross-session leakage appears, and real conversations show useful continuation. Otherwise give the smallest failing example and next targeted intervention.

## Cycle result and artifact map — 16 December 2026

Implementation and Qwen-free experiment artifacts:

- `domains/persistent_conversation.py`: isolated projection from already learned nested frames into linked `Proposition`/`PropositionEvidence` nodes; session scoping; explicit source and holder retrieval; conservative fact abstention.
- `tests/test_qwen_persistent_conversation.py`: 7 passing focused tests. The current checkout also ran the prior related 72-test group: 71 passed and one unrelated episodic recall assertion failed as named above.
- `scripts/qwen_persistent_conversation_pilot.py`: bounded two-episode Qwen participant, actual Jabberwock turns, per-turn journal and replayable partial artifact. `--replay-partial` reconstructs from recorded turns without any Qwen request.
- `scripts/qwen_persistent_conversation_eval.py` plus `data/curricula/qwen_persistent_conversation_eval_v1.json`: frozen Qwen-free paired scoring. Development is the known-form wiring check; the held-out split deliberately changes query wording and asks an evidence-dependent decision.
- `evaluation/reports/qwen_persistent_conversation_final_20261216.json`: final replay/cost report. Ten successful calls, 3,381 prompt tokens, 487 completion tokens and 15.786 seconds recorded inference. One over-budget attempt was refused before dispatch. All 10 dialogue turns replayed to the same Jabberwock response; dialogue-derived persistent proposition count was zero.
- `evaluation/reports/qwen_persistent_conversation_eval_20261216.json`: 5/5 vs 0/5 development, 0/5 vs 0/5 held-out, previously trained vs no-teaching. The trained arm uses prior acquired construction machinery; this cycle's 10 partner turns caused no new construction acquisition.

### What the evidence supports

For a deliberately supplied, already recognized nested frame, the graph can retain reporter, holder, content and source message without asserting that the embedded event is true. After a neutral interruption, the learner can answer the targeted holder/source/content questions. A nested denial returns the denied attitude, and the two-clause ferry example retains the two holders and times. Removing the target proposition from the session graph makes the answer unavailable; restoring the link restores it. A transcript-only copy and a new session do not answer from that graph. The exact input and outputs are in the focused tests and frozen report.

### What remains unproved or failed

The Qwen-generated mural and station utterances were ordinary, varied language. The existing frame classifier did not turn them into retained propositions, and the Jabberwock responses were mostly acknowledgements, vocabulary clarifications or requests for more information. No cross-dialogue acquisition from those turns occurred. The five held-out wording/decision questions all failed; current query release has explicit narrow wh-patterns and is not a general semantic parser. Corrections, competing factual sources, genuine ambiguous-reference clarification and evidence-sensitive action choice have not passed an independent held-out test. The graph-only reload workaround strips the executable rule store, so post-reload normal conversation remains blocked pending a compatible rule migration. No evidence justifies bulk rollout or a claim of broad conversational growth.

### First missing transition

The first missing transition is from a natural incoming utterance to a grounded proposition contract with explicit predicate, role bindings, scope, speaker/source and uncertainty. The current code only projects frames already produced by the acquired construction classifier. The ten actual Qwen turns produced zero such frames/nodes. The smallest reproducible examples and actual replies are in the partial transcript. Next work should solve that upstream binding on isolated inputs and test it without inserting raw surface text as a proposition. Separately, checkpoint import needs to accept the owner's current serialized rule terms or provide a safe isolated migration; do not drop rules in any production checkpoint.

## Operational update — 17 December 2026

The full-rule import issue was resolved for the isolated work by putting the Ocelot wrapper first on `PYTHONPATH`; all rules now survive a save/reload of the training checkpoint. The two dialogue artifacts are complete at 8 turns each. Their costs are 16 new local Qwen generations, 6,098 prompt tokens, 802 completion tokens and 109.526 recorded inference seconds. This demonstrates conversational exposure, not learning: the mural episode retained no propositions; the station episode retained two coarse nodes from one complex turn, including an explicit Jabberwock error, and no actionable source chain.

The next target was the turn-5 `Jordan thinks P` failure. Qwen feedback attempt one stopped at its 700-token limit; attempt two timed out after 60 seconds while the continuous worker still had one active ArcAngel request. The two call journals are preserved. A separate Qwen-free regression exposed and fixed two induction defects (punctuation-sensitive assertion alignment and failure to group explicitly source-anchored participant slots across different names). `test_participant_thinks_construction_transfers_after_reload_and_is_withdrawable` passed: test-fixture contrasts from Nadia and Omar supported transfer to a new Mira proposition after graph reload, with attributed-only answer release, rejection of “does not think,” and targeted withdrawal/restoration. This is a learner-mechanism regression only; it is not counted as acquisition from Qwen feedback.

Re-running the frozen five-case suite after the changes reproduced the narrow result: **5/5 development, 0/5 held-out** for the trained arm; **0/5, 0/5** for no teaching. The output is `evaluation/reports/qwen_persistent_conversation_eval_20261217.json`. The machine-readable current-cycle report, including Qwen-call failures and experiment limits, is `evaluation/reports/qwen_persistent_thinks_transfer_20261217.json`.

**Current next action:** after the continuous worker's pending request drains, obtain one complete, bounded Qwen contrastive correction from the actual failed turn. Feed only validated examples through the existing graph acquisition path, bind them to source dialogue messages, save/reload the isolated learner, then test new holders and new content plus plain assertion, doubt, and denied-thought controls. Keep the original no-teaching arm, test withdrawal/restoration, and evaluate Qwen-free with frozen keys. Broader goal delivery remains open: the current evidence does not establish natural statement retention, reliable topic return or clarification, correction tracking, competing-source resolution, decision quality, or broad held-out transfer.

**Continuous-worker snapshot at 2026-12-16 13:33 UTC:** the process remains active in `conversation_curriculum_waiting_for_teacher` with one teacher request outstanding. Latest status names request `197570` for whole-turn mixed-conversation preference update; it has no Qwen verdict, proposed construction, or linked LessonReplay. The latest teacher status also records an unhandled no-response turn, no learning from it, and several blocked self-improvement items. Its current independent breadth snapshot is 51/95 panel cases, 3/38 new breadth tasks, 0/4 complete mixed-family conversations, 8/14 complete dialogue turns, and 32/35 independent sub-asks. These are current diagnostics, not evidence that the pending proposal has been learned. The operational snapshot is copied into the machine report.

After fixing the source-name preservation edge, the complete targeted regression set passed **71/71** across persistent conversation, commitment constructions, compositional scope and evidence-sensitive learning. The focused persistence suite alone passed **10/10**. Exact rerun commands and implementation hashes are recorded in the machine report.

## Qwen-taught transfer follow-up — 17 December 2026

The previous checkpoint's Qwen feedback was truncated overall, but its saved response contains two complete example objects. `scripts/qwen_persistent_thinks_transfer.py` independently decodes and validates only those objects, records the truncation provenance, and applies them through `apply_construction_correction`; it does not use the incomplete negative-control prose. From Qwen's Nadia/Omar pairs, the isolated learner retained one `PARTICIPANT_THINKS` participant-slot form. The source error message is linked to the correction node. Jabberwock's pre-teaching prediction on new content was plain assertion.

After saving and reloading all 569 rules, Jabberwock interpreted two new holder/content pairs (Mira/library branch and Tomas/community workshop), retained separate attributed belief/content propositions, and answered “What does Mira think?” with the proposition and an explicit statement that it was not independently confirmed. The five frozen checks passed: two positive transfers, plain assertion not promoted to belief, doubt kept as uncertainty, and negated thought not falsely labeled positive belief. The negated-thought case still failed to produce the correct interpretation and received a generic unknown-name clarification; the guard only rejects overgeneralization. One Qwen example was insufficient to consolidate; the no-teaching and one-example arms had no match; withdrawing the acquired form removed the match and restoring it returned the match.

The Qwen response used 307 prompt and 700 completion tokens in 11.479 seconds and ended with `finish_reason=length`; a second attempt timed out after 60 seconds. No Qwen was used during transfer/control evaluation. The reproducible command and all graph evidence are in `evaluation/reports/qwen_persistent_thinks_transfer_20261217-final.json`; use its `rerun_command` for an isolated reconstruction. The extraction regression is `tests/test_qwen_persistent_thinks_transfer.py`. The retained construction is **verified narrow growth**, but not broad conversational understanding: topic return, repair after ambiguity, corrected claims, competing sources, evidence-sensitive decisions, and held-out paraphrase decisions remain open.

**Continuous-worker snapshot at 2026-12-16 13:42 UTC:** its process is live and continues advancing curriculum requests, but it is waiting on one Qwen call. The latest request is `198135` for whole-turn mixed-conversation rewrite refinement; no Qwen verdict or replayable lesson is linked to that request yet. This worker progress is separate from the isolated `PARTICIPANT_THINKS` acquisition above. The machine report records the state and rerun details.

### Exact failed-turn replay — 17 December 2026

Transfer to sentence-initial names was not enough: replaying the original station turn still produced the old `ERROR`, because the learned participant/operator sequence occurred inside “my partner Jordan thinks ...”. I extended the generic participant-slot matcher to find an explicitly anchored learned operator after an introductory phrase and adjusted frame composition to extract the proposition after that matched span. This does not name or special-case “my partner”; it uses the acquired slot and operator, and requires a proper-name participant for that slot.

On replay of the exact failed utterance, Jabberwock now says it understands Jordan as holding the view, explicitly marks it unverified, and asks which earlier statement the word “Actually” should revise. It stores separate, source-linked `attitude:belief` and content propositions. After a neutral interruption and full-rule save/reload, “What does Jordan think?” returns the stairs claim as Jordan's attributed view. The original `ERROR` is gone and the retained proposition survives the interruption/reload. The correction target remains unresolved, and the long clause after “thinks” is still retained as one content string: the embedded “says we should wait until Marcus confirms ...” is not independently represented, its source chain is not disentangled, and no accessibility decision is made. Do not count that as full station-dialogue understanding.

The rerunnable artifact is `evaluation/reports/qwen_persistent_thinks_transfer_20261217-final4.json`, with the trained and source-retest checkpoints beside it. `tests/test_qwen_persistent_conversation.py::test_participant_thinks_construction_transfers_after_reload_and_is_withdrawable` now includes this embedded form, interruption, save/reload, holder query, and no-question-claim check. The broader composition/commitment/evidence regression set passed **72/72** after the generalized matcher and correction-reply fixes:

```bash
PYTHONPATH=/home/matt/ozma/ocelot/runners/dsl/python:/home/matt/ozma/ocelot pytest -q tests/test_qwen_persistent_conversation.py tests/test_qwen_commitment_construction_learning.py tests/test_qwen_compositional_scope_learning.py tests/test_qwen_evidence_sensitive_learning.py tests/test_qwen_persistent_thinks_transfer.py
```

The final4 report records source message 42982, Qwen's truncated response and extraction of only two complete examples, the pre-teaching assertion prediction, the retained construction, all 569 rules before and after reload, Qwen-disconnected transfer, original-turn replay, interruption/reload retrieval, and controls. This rerun completed in 6.223 seconds. The exact failed turn now produces an attributed-belief response and asks which earlier claim “Actually” should revise; after interruption and full save/reload, a direct holder query retrieves the claim. Five narrow guarded transfer checks pass. No-teaching, one-example and consolidation-disabled copies have no match; selective withdrawal removes the match and restoration reinstates it. These establish one acquired `PARTICIPANT_THINKS` operation. They do not establish broad semantics: the nested “says we should wait ...” remains inside the same content string, the antecedent for the correction is unresolved, and the negative-belief guard does not understand “does not think.”

The frozen broad Qwen-free evaluator rerun is `evaluation/reports/qwen_persistent_conversation_eval_20261217-final.json`: **5/5 development and 0/5 held-out** for the graph-trained arm, **0/5 and 0/5** for no-teaching. The five held-out failures are paraphrased holder retrieval, report-source paraphrase, content paraphrase, agreement/evidence control, and evidence-dependent scheduling. The report notes that query dispatch uses explicit wh-patterns. Thus, the narrow transfer result and broad held-out failures are compatible: the former tests an acquired operation on new participants/content; general conversational query interpretation remains a blocker.

**Live worker status check (17 December 2026, local):** the Qwen curriculum worker (PID 1292192), ArcAngel (2999790), and Jabberwock daemon (3028602) are still present; none was restarted. Status advanced through **2026-12-16 14:12 UTC** (01:12 AEDT), batch 196170, checkpoint digest `1841ac...`; one Qwen request was active and next curriculum selection 199441 had just been requested. Latest teacher-call journal `teacher-199615-...jsonl` shows call 2 dispatched; preserve it. The worker's status still reports 51/95 panel cases, 3/38 breadth tasks, 0/4 full mixed-family dialogues, 8/14 complete dialogue turns, and 32/35 independent sub-asks; the staged candidate has no LessonReplay. The live learner remains incomplete. These worker metrics are distinct from the isolated graph-learning experiments. No service restart or production checkpoint mutation occurred.

**Frozen report-scope diagnostic — 17 December 2026:** `data/curricula/qwen_persistent_reported_scope_v1.json` and `scripts/qwen_persistent_reported_scope_eval.py` define the new pre-teaching probe. It includes the exact Jordan failure, same-subject report ellipsis on new content, an explicitly changed reporter, explicit report and no-report controls. The evaluator saves and reloads a full 569-rule checkpoint after a neutral interruption, then checks graph scope/content edges, original-message provenance, attributed epistemic status, answers and false factual promotion. Frozen hashes are in baseline report `evaluation/reports/qwen_persistent_reported_scope_baseline3_20261217.json`. At baseline the exact observed turn failed both the distinct-report and answer checks; the attitude child still contains the dash clause. Same-subject “Mira ... but says” failed. Explicit “Omar says” and top-level “Tomas says” were correctly attributed after reload, and the no-report control stayed report-free. Both baseline arms used the identical final4 checkpoint by design, so the **0/1 development and 3/4 held-out** scores establish the base behavior only, not causal teacher learning. Its ~54-second cost includes ten complete graph/save/reload cases. Next, request Qwen contrastive examples for *subject-inherited report continuation*, preserving a separate explicit-reporter negative contrast; then apply only structurally complete examples through graph acquisition and rerun the same frozen manifest against the identical base checkpoint.

**Next bounded learning cycle:** use the replayed Jordan utterance as observed experience and target nested reported speech/source binding. First make the “Actually” path resolve an earlier claim where possible, otherwise leave the target explicitly pending without overwriting claims. Then train the independent `says ...` operator with contrastive source/scope examples; freeze new holders, verbs and propositions before teacher contact. Require the embedded Marcus report to become a separately source-linked proposition, then replay “Who says the lift is working?”, “What does Jordan think?”, and an evidence-dependent stairs/lift choice after reload with Qwen disabled. Match no-teaching and consolidation-disabled arms, include a false Qwen correction, and withdraw/restore only the newly acquired form. Preserve `PARTICIPANT_THINKS` to test cumulative learning. Do not expand bulk dialogue until paraphrased held-out questions and the decision control pass without phrase-keyed dispatch.
