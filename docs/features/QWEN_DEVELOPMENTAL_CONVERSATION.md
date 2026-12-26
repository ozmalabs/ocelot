> **Current checkpoint — 18 December 2026 (wordplay-boundary cycle: NO-GO, honest null):**
> linked `CommunicationInterpretation` provenance (node 39081) is now attached to
> `concern_replayable_evidence` and TeacherRequest evidence; a strict bounded
> self-curriculum/wordplay boundary contract/evaluator
> (`route_self_curriculum_selection_before_wordplay`,
> `qwen_self_curriculum_wordplay_boundary.v1`, 10 independent replay cases) is
> wired into the compiler/replay/adoption path. One bounded live cycle targeted
> concern 136018 with 2 requests / 10 model calls / 103,734 prompt + 4,313
> completion tokens / 278.479 s wall; Qwen returned 2 proposals and the graph
> staged LessonCandidate 215738, but both were rejected by the strict contract:
> candidate 215703 omitted the exact failed-turn phrase and candidate 215721 used
> `own_name` rather than genuine wordplay/coinage as its negative contrast.
> `IndependentConstructionReplayBlocker` 215740 was recorded; 0 LessonReplay,
> 0 adoption. STOP restored; worker inactive; daemon active on 215,718 nodes /
> 1,161 rules; no pending HostAction. Focused suite: 61 passed. Costed evidence:
> `evaluation/reports/qwen_wordplay_boundary_cycle_20261218-cost.json`. Smallest
> next fix: require the explicit genuine-wordplay/coinage negative-contrast
> wording in the teacher prompt; do not loosen the strict contract.

# Learning through extended conversation

> **Next bounded plan — 18 December 2026, 17:30 AEDT:** exact failed-turn
> evidence is attached but the last live cycle was an honest null because the
> TeacherRequest omitted linked `CommunicationInterpretation` provenance
> (node 39081: wordplay/instruction conflict, declarative force), Qwen had no
> accepted validated contract for the self-curriculum-vs-wordplay boundary
> (only bulk-capability and code-clause contracts exist), and target 136018
> already has adopted construction 136172 / replay 136170. Next: attach the
> linked `CommunicationInterpretation` provenance; add one strictly validated
> bounded self-curriculum/wordplay contract/evaluator (or select a concern
> matching an existing contract) with positive/negative contrasts and
> independent replay; resolve duplicate-lesson ambiguity; then rerun ONE
> bounded live cycle through the queen SSH-forwarded Qwen under the same caps
> (≤12 TeacherRequests, ≤2 h, hard stop, restore `STOP`) requiring offer →
> teacher → compiler → `LessonCandidate` → `LessonReplay` pass → adoption →
> save/reload → Qwen-free transfer + matched controls; re-verify 95/95 + all
> controls; run a 1–2 h soak only if adoption passes; go/no-go (leave worker
> enabled only if every gate passes, else restore `STOP` and report exact
> blocker). See
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#next-bounded-plan--18-december-2026-1730-aedt).
> Local ArcAngel is stopped; Qwen traffic uses the SSH forward to queen.

> **Current checkpoint — 18 December 2026 (evidence-grounded cycle: NO-GO):**
> exact failed-turn evidence (Message 39012 utterance/trace + LessonReplay
> 136170 / witness 136169) is now attached to the selected curriculum
> TeacherRequest; concerns without complete evidence are skipped. Legacy rule
> 789 was retired with `RuleRetirement` 215020, reply-fix standing rules
> 516/725/750/751 were guarded against curriculum wrappers, and replay rule 989
> now admits `qwen_bulk_conversation.v3`. Final bounded live cycle targeted
> 136018 with 4 evidence-carrying requests / 11 model calls / 112,757 prompt +
> 6,818 completion tokens / 324.038 s wall and produced 0 constructions, 0
> LessonCandidate, 0 replay and 0 adoption (all verdicts corrected/ambiguous).
> Blocker: accepted contracts do not cover the self-curriculum-vs-wordplay
> boundary, and the linked `CommunicationInterpretation` 39081 provenance
> (`dispatch_path=wordplay`, `native_kind=instruction`, `kind_conflict=1`) was
> not included in the request evidence. STOP restored; worker inactive; daemon
> active on 215,509 nodes / 1,160 rules; no pending HostAction. No isolated Qwen
> calls used (1 remains). Evidence:
> `evaluation/reports/qwen_evidence_cycle_20261218-cost.json`.

> **Next bounded plan — 18 December 2026, 16:05 AEDT:** single-concern targeting
> and the bulk-capability compiler contract passed, but the bounded live cycle
> was an honest null because target concern 136018 is a `self_curriculum`
> wrapper whose TeacherRequest carried no exact failed utterance, parse/
> dispatch trace or evaluation case (Qwen answered all rounds ambiguous), and a
> legacy active rule minted duplicate `standing_concern` requests with
> conflicting predicate naming. Next: attach the exact replayable failed-turn
> evidence (utterance + trace + evaluation case) to the selected concern's
> teacher request or select a concern with replayable evidence; retire/guard
> `iu_request_qwen_for_selected_self_curriculum_gap_v2_single_dimension`; then
> rerun ONE bounded live cycle under the same caps (≤12 TeacherRequests, ≤2 h,
> hard stop, restore `STOP`) requiring offer → teacher → validation/compiler →
> `LessonCandidate` → `LessonReplay` pass → adoption → save/reload →
> Qwen-free transfer + matched controls; re-verify 95/95 + all controls; run a
> 1–2 h soak only if adoption passes; go/no-go (leave worker enabled only if
> every gate passes, otherwise restore `STOP` and report the exact blocker).
> See
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#next-bounded-plan--18-december-2026-1605-aedt).

> **Current checkpoint — 18 December 2026 (single-concern cycle: NO-GO):**
> single-concern graph-owned selection targeted concern 136018
> (`selected_concern_ids: [136018]`), old failed bundle selection 214361 /
> wrapper 214362 and staged lessons 214460/214513 were superseded with
> provenance, and the bounded code-clause-boundary compiler/evaluator plus
> teacher contract were repaired and tested (10 tests). One bounded live cycle
> used 7 TeacherRequests / 31 model calls / 263,000 prompt + 12,381 completion
> tokens / 430.708 s wall; all 7 TeacherEvidence were ambiguous with 0
> constructions, 0 LessonCandidate, 0 LessonReplay and 0 adoption. STOP was
> restored; worker inactive; daemon active on 214,997 nodes / 1,155 rules with
> task rule active and 0 pending HostAction. Blocker: concern 136018 carries no
> exact failed utterance/trace and a legacy v2 standing-concern rule minted
> duplicate bulk-predicate requests. No isolated Qwen calls used (1 remains).
> Evidence: `evaluation/reports/qwen_single_concern_cycle_20261218-cost.json`.

> **Next bounded plan — 18 December 2026, 14:55 AEDT:** stale independent
> concern selection is fixed, but the last bounded live cycle produced **0
> adoption** because selection bundled 8 concerns into one TeacherRequest and
> Qwen's two staged bulk-capability proposals did not match the registered
> replay compiler contract. Next: fix single-concern targeting (one genuine
> gap per request with provenance), align/validate the bulk-capability
> `LessonCandidate` compiler contract without weakening rejection of invalid
> lessons, then rerun ONE bounded live cycle under the same caps (≤12
> TeacherRequests, ≤2 h, hard stop, restore `STOP`) requiring offer →
> teacher → validation/compiler → `LessonCandidate` → `LessonReplay` pass →
> adoption → save/reload → Qwen-free transfer + matched controls; re-verify
> 95/95 + all controls, run a 1–2 h soak only if adoption passes, and go/no-go
> (leave worker enabled only if every gate passes; otherwise restore `STOP`
> and report the exact blocker). See
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#next-bounded-plan--18-december-2026-1455-aedt).

> **Current checkpoint — 18 December 2026 (continuation cycle: NO-GO):**
> fresh 95/95 panel ingestion resolved stale independent concerns 212647 and
> 154416 with `ConcernResolutionEvidence` (idempotent; 1154 rules preserved);
> selector now chooses genuine remaining gap 136018 from the 178. One bounded
> live cycle minted 7 TeacherRequests, 7 TeacherEvidence and 2 staged
> LessonCandidates, but **0 LessonReplay / 0 adoption** because the
> multi-concern TeacherRequest produced construction proposals that did not
> match a registered replay compiler (`IndependentConstructionReplayBlocker`).
> STOP restored; worker inactive; daemon active on 214506 nodes / 1155 rules
> with task rule active. Post-cycle gates and soak not run; NO-GO. Evidence:
> `evaluation/reports/qwen_continuation_cycle_20261218-cost.json`.

> **Continuation plan — 18 December 2026, 13:36 AEDT:** the bounded live cycle
> was an honest null because selection opened a stale independent-evaluation
> concern (`212647`) whose case is fixed in the fresh 95/95 panel. Next: ingest
> the fresh panel / add graph-native resolution so stale independent-evaluation
> concerns (`212647`, `154416`) resolve through the normal provenance path
> (raw records preserved) and selection picks a genuine remaining gap; then
> rerun ONE bounded live cycle under the same caps (≤12 TeacherRequests, ≤2 h,
> hard supervisor stop, restore `STOP`) requiring offer → teacher →
> validation → `LessonCandidate` → `LessonReplay` pass → adoption →
> save/reload → Qwen-free transfer + matched controls; re-verify 95/95 and all
> positive controls; then run a 1–2 h bounded soak and go/no-go (leave worker
> enabled only if every gate passes, otherwise restore `STOP` and report the
> exact blocker). See
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#continuation-plan--18-december-2026-1336-aedt).

> **Current checkpoint — 18 December 2026 (NO-GO):** the final live-learning
> and soak plan ran bounded and honestly. Triage resolved **377/555**
> demonstrated stale `reply_fix_unhandled` concerns through
> `ConcernResolutionEvidence` + normal resolved status (raw records preserved),
> keeping **178 genuine remaining gaps**; the bounded driver targeted the live
> 1151-rule daemon graph (stale `learner.graph` never used) with frozen caps
> ≤12 TeacherRequests / ≤7200 s / hard supervisor stop / restore STOP. One
> graph-owned live cycle selected stale concern 212647 (`conversation
> preference update`), minted 3 TeacherRequests (213990/214020 completed,
> 214037 unavailable), and received ambiguous/ambiguous/unavailable Qwen
> evidence: **no LessonCandidate, no LessonReplay, no adoption** — an honest
> null (18 dispatched/16 received model calls, 153,077 prompt + 5,541
> completion tokens, 167.468 s inference; 0 isolated Qwen calls; STOP
> restored). Post-cycle save/reload preserved 214021 nodes / 1154 rules and the
> active task rule; Qwen-free gates stayed green: panel **95/95**, baseline
> **5/5+5/5 on both splits**, orchard **8/8 + 7/7**, generalization **9/9 six
> arms**, dialogue **7/7 + 6/6 + withdrawn**, and a new pre-frozen v2 breadth
> manifest **24/24 in five positive arms + 2/2 negatives + withdrawn control**.
> Because no live adoption cycle occurred, no soak was run: **NO-GO**, STOP
> present, worker inactive, daemon active on the verified checkpoint. Blocker:
> stale open independent-evaluation concerns (212647, then 154416) remain
> because the fresh 95/95 panel was not ingested to resolve them; selector asks
> Qwen to teach a stale failure — its evidence is correctly ambiguous. See
> [persistent-conversation checkpoint](QWEN_PERSISTENT_CONVERSATION.md#current-checkpoint--18-december-2026-final-gono-go-no-go-live-cycle-honest-null)
> and the costed report
> `evaluation/reports/qwen_final_live_soak_cycle_20261218-cost.json`.

> **Final live-learning and soak plan — 18 December 2026, 07:00 AEDT:** the
> task-family improvement is live (**95/95**) but the unattended learning loop
> is not yet proven live: the continuous worker is inactive with `STOP`, its
> state still points at a stale Dec-13 `learner.graph`, and live
> self-improvement holds **555 `reply_fix_unhandled`** concerns. The next
> ordered plan is to triage/refresh those concerns, verify/rebind the bounded
> driver to the promoted 1151-rule profile, temporarily lift `STOP` under hard
> caps (≤12 teacher requests, ≤2 h) for **one complete live learning cycle**
> (offer → teacher → validation → `LessonCandidate` → `LessonReplay` pass →
> adoption → save/reload → Qwen-free transfer with matched controls),
> re-verify 95/95 + all positive controls, pre-freeze 20–30 fresh cases beyond
> the current families plus a short bounded soak, and leave the worker enabled
> only if every gate passes — otherwise restore `STOP` and report the exact
> blocker. See
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#final-live-learning-and-soak-plan--18-december-2026-0700-aedt).

> **Current checkpoint — 17 December 2026, 23:55 AEDT:** the investigation and
> improvement plan is complete. Failure taxonomy separated **7 evaluator
> false negatives (57/95 diagnostic, zero capability credit)** from **38
> genuine gaps**. Evaluator `v17_semantic_gate_hygiene` fixed the four
> over-strict gates (57/95 diagnostic, zero regressions, old report retained).
> A graph-native Rust/seed task-operation subsystem
> (`graph_native_conversation_task_outcome` + `ConversationTaskOperationPlan`)
> binds current-turn notes/options/durations/code and linked `follows_turn`
> prior evidence and releases via the normal production boundary; fresh
> pre-frozen tests scored **18/18** in trained/no-teaching/restored/
> transcript-only/consolidation-disabled arms with negative controls 2/2 and
> **withdrawn control passed**. The final frozen panel on the promoted
> live-equivalent checkpoint is **95/95**, complete turns **14/14**, sub-asks
> **35/35**, mixed **4/4**, no-response **0**, **0 baseline regressions**.
> Self-improvement stages now report unhandled `reply_fix` honestly, adoption
> install requires passed `IndependentProgramReplayWitness` + `LessonReplay`,
> and the live-checkpoint audit shows 16 adopted lessons with 0 closure
> violations (45 abstained / 44 inconclusive / 13 refuted / 5 failed
> experiments logged). Baseline **5/5 + controls**, orchard **8/8 + 7/7**,
> generalization **9/9 six arms**, and dialogue **7/7 + 6/6 + withdrawn**
> re-measure green. Live promotion completed with backup, **213416 nodes /
> 1151 rules**, task rule active, **0 new Qwen calls**, worker still stopped by
> `STOP`. Full evidence and costs in
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md) and
> `evaluation/reports/qwen_task_family_cycle_20261217-cost.json`.

> **Investigation and improvement plan — 17 December 2026, 20:10 AEDT:** the
> live panel is **50/95** because **7 failures are evaluator false negatives**
> (over-strict code/order/clarification/option-name gates) and **38 are genuine
> capability gaps**: 18 misapplied "earlier messages" context lookups for
> current-turn data, 11 echo receipts, 8 generic `understood` acks and one
> whole-turn cascade. The 398 live bulk routes dispatch to only 8 consumers
> (no working summarization/comparison/planning/JSON/rewriting/debugging/
> social/evidence consumers), and the self-improvement pipeline records 612
> items but closes almost none: 352 `fixed_pipeline_processed`, 205
> `installing_rules` with 0 rules/replays/experiments, 38 experiments (20
> inconclusive, 12 abstained, 6 refuted). The ordered plan (evaluator hygiene →
> current-turn grounding → task-family consumers → composition contract →
> self-improvement closure → re-measure with gates) is in
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#investigation-and-improvement-plan--17-december-2026-2010-aedt).

> **Current checkpoint — 17 December 2026, 19:50 AEDT:** the lossless
> profile-aware migration is **verified and promoted live**. Starting from the
> live **138-seed / 1149-rule** graph, `scripts/qwen_persistent_profile_migration.py`
> added only the verified subsystem (**107 nodes / 180 edges**: 28 proposition
> constructions, 1 quoted-repair construction, demonstrations/modifiers/
> predictions/corrections and one required enabled `DialogueRelationLearningPolicy`),
> preserving all live rules, profile state, 7 learned instruction constructions,
> 915/708 concerns and existing graph core; a second run added 0/0 with byte-
> identical output. Isolated live-equivalent validation passed baseline 5/5 +
> controls, orchard 8/8 observed + 7/7 fresh across arms, generalization 9/9
> across six arms, dialogue retrieval 7/7 + transfer 6/6 + withdrawn control,
> and the pre panel **51/95** (baseline 50/95). The migrated snapshot was
> installed atomically with backup/STOP gate and the daemon restarted
> (**213415 nodes, 1149 rules, 28+1 constructions visible, 7 learned
> instructions, 915/708 concerns, no pending teacher requests**); the pinned
> after-promotion independent panel is **50/95**, complete turns **8/14**,
> sub-asks **32/35**, mixed **0/4**, no-response **0** — baseline parity.
> Continuous worker remains stopped by `STOP`; **0 new Qwen calls** were used.
> See [persistent-conversation checkpoint](QWEN_PERSISTENT_CONVERSATION.md) and
> [final migration report](../../evaluation/reports/qwen_persistent_profile_migration_final_20261217.json).

> **Completed plan — 17 December 2026, 14:15 AEDT:** the first live promotion
> was safely rolled back after the minimal 10-seed/569-rule checkpoint
> collapsed the live panel from **50/95 to 3/95**; the lossless
> profile-aware migration preserved the live 138-seed/1149-rule state while
> adding only the verified proposition-construction subsystem, passed every
> isolated gate and the pinned live after-panel (50/95, 8/14 turns, 32/35
> sub-asks, mixed 0/4, no-response 0), and was promoted with backup and STOP.
> See [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md).

> **Previous plan — 17 December 2026, 12:54 AEDT:** **not yet ready for useful
> unattended conversational learning.** The orchard paraphrase result is a
> verified isolated positive control, but the live loop is still at 50/95
> panel, 2/38 breadth, 0/4 mixed-family conversations, and waiting on two
> teacher requests with no replay. The ordered next plan is in
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md#active-plan--17-december-2026-1254-aedt):
> safely promote the verified checkpoint to the live profile; prove one
> complete live learning cycle with adoption, Qwen-free post-reload transfer
> and matched controls; close generalization with fresh pre-frozen
> paraphrases and paired contrasts; run one live 8–10 exchange dialogue cycle;
> and fix the two stale tests plus storage/budget gates before any scale-up.

> **Current checkpoint — 17 December 2026, 14:10 AEDT:** live promotion of the
> verified trained checkpoint was attempted after isolated strict-profile boot,
> baseline 5/5, orchard 8/7, fresh paraphrase generalization 9/9 in six matched
> arms, and a ten-exchange dialogue cycle (retrieval 7/7, transfer 6/6;
> withdrawn control passed). The live daemon exposed the three retained
> constructions, but the independent live panel collapsed to **3/95** from
> **50/95** because the minimal 10-seed/569-rule checkpoint lacks the live
> 138-seed/profile and learned-instruction state. Merging live rules with the
> trained constructions failed baseline **0/5**, so promotion was rejected and
> the live service safely rolled back to its pre-promotion backup; worker
> `STOP` remains, 0 new manual Qwen calls were made, and the repaired
> concern-dispatch/replay/status path reports **0 processed_no_axis**.
> See [persistent-conversation checkpoint](QWEN_PERSISTENT_CONVERSATION.md) and
> [live promotion report](../../evaluation/reports/qwen_persistent_live_promotion_20261217.json).

> **Current checkpoint — 17 December 2026, 11:05 AEDT:** the natural orchard
> paraphrase is acquired and verified Qwen-free after full 569-rule reload.
> Prediction on isolated copy logged the `pretty` alias misparse and 0 quoted
> corrections; one bounded Qwen call (29/30; 1385 prompt / 2322 completion tokens,
> 27.674 s) supplied validated contrasts; graph adoption added
> `POSSESSIVE_CERTAINTY`, `PRONOUN_INHERITED_REPORT` and a gated
> `QUOTED_SAME_SPEAKER_REPAIR` construction. Observed dialogue passes 8/8 arms
> (trained/no-teaching/withdrawn/restored/transcript-only plus three selective
> withdrawal arms); 7/7 fresh greenhouse/observatory/grain-barn cases pass in every
> matched arm, including unique-repair, repeated-quote and different-speaker
> abstention. The frozen broad baseline remains **5/5 dev + 5/5 heldout** for the
> trained arm and 5/5 withholding controls for no-teaching. See
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md),
> [evaluation report](../../evaluation/reports/qwen_persistent_orchard_paraphrase_20261217-eval.json)
> and [costed cycle report](../../evaluation/reports/qwen_persistent_cycle_20261217-orchard_paraphrase.json).
> **Next trigger:** fresh pre-frozen paraphrases with other certainty/operator and
> quote forms; 1 call remains unused and live production was untouched.

> **Current checkpoint — 17 December 2026, 10:10 AEDT:** the persistent-conversation
> cycle's fresh-domain, misleading-correction, evidence-decision and
> cross-dialogue checks are recorded in
> [`QWEN_PERSISTENT_CONVERSATION.md`](QWEN_PERSISTENT_CONVERSATION.md). The station
> inherited source binding and unique-antecedent correction verified after full-rule
> reload; trained/restored fresh-domain and synthetic cross-dialogue transfer pass
> matched no-teaching/withdrawn/explicit/transcript-only controls; the broad held-out
> baseline remains **5/5**. One bounded eight-exchange local-Qwen fresh-domain dialogue
> (calls 21–28; 28/30 cycle calls total) exposed the next generalization blocker:
> natural paraphrases such as “Tessa's pretty sure the north store is safe, but she
> says we should hold off…” did not trigger the acquired surface construction, left an
> unresolved `holder="she"` report and missed the natural quoted self-repair. **Next
> trigger:** bounded contrastive correction for that form and its pronoun source
> binding, with prediction logged and graph adoption + Qwen-free post-reload transfer
> required. See the [costed cycle report](../../evaluation/reports/qwen_persistent_cycle_20261217.json),
> [plan-gaps report](../../evaluation/reports/qwen_persistent_plan_gaps_20261217.json),
> and [cross-dialogue replay](../../evaluation/reports/qwen_persistent_cross_dialogue_20261217-replay.json).

> **Current checkpoint — 16 December 2026:** the exact `wug` false mapping was
> reproduced from uncertainty and denial turns and is now blocked by the
> evidence-sensitive parser; 32 focused tests pass. On a fresh five-generation
> adaptive Qwen run, Jabberwock made two useful clarifications, two errors and
> one unrelated reply. The parser retained one attributed quantity, no alias
> mapping, and no Qwen-free transfer. **Next trigger:** repair conversational
> response grounding and elicit a second independently sourced, unambiguous
> relation example; preserve the denial, ambiguity and competing-relation
> controls. See the [evidence-sensitive run report](../../evaluation/reports/qwen_evidence_sensitive_adaptive_fixed_20261216.json)
> and [actual transcript](../../evaluation/reports/qwen_evidence_sensitive_adaptive_fixed_20261216.transcript.json).

## Current bounded-pilot result — 16 December 2026

The semantic acquisition experiment now passes direct Qwen-free transfer,
targeted withdrawal/restoration and the gated quantitative composition checks.
See the runnable driver and measured [report](../../evaluation/reports/qwen_semantic_acquisition_20261216.json).
The execution used nine isolated graph adapters and took 6.3 seconds, with no
Qwen calls or tokens. It induced one relation from two distinct replayed,
attributed examples; after save/reload the mapping answered unseen entities
with independently varied numbers. Counterbalanced examples learned a
different relation. No-teaching and consolidation-disabled controls did not
answer, and the known-word control passed.

The learned mapping's targeted withdrawal removed transfer; reloading the
restored copy reinstated it. All released plans link the mapping and current
quantity evidence, with zero conversation recall receipts. Only after transfer
passed, shortage, exact-fit and spare-capacity outcomes were composed. Missing
capacity evidence remained unanswered. Misleading conflicting claims stayed
attributed and disputed.

The alias-selection defect was a DSL shape error: filtered counts were encoded
as `Count` fields that native evaluation ignores. Replacing them with
`Count(Filter(...))` fixed the uniqueness guards. Focused tests and the exact
rerun command are recorded in the [local teaching plan](LOCAL_QWEN_TEACHING_PLAN.md).
This completes the bounded semantic pilot; the broader dialogue strands and
repeated transfer review remain future work. No production service or
checkpoint was restarted or modified.

## Review and next experiment — 16 December 2026

**Decision. Keep the next run isolated and Qwen-free until one learned relationship changes an answer.** The completed experiment establishes a replay selection problem in a small graph. Its five seeds do not include the full conversational response path. The separate saved conversation profile lacked the scheduler. Neither arm alone tests an integrated learner. The three demonstrations also omit any example of reasoning about a shortage, while the open-ended transfer question requires that additional skill.

### Reproduced diagnosis

Run `python3 -m scripts.qwen_replay_priority_probe` from the repository root. The [runner](../../scripts/qwen_replay_priority_probe.py) uses fresh graphs, 64 idle epochs, and save/reload for each arm. The [nine-arm report](../../evaluation/reports/qwen_replay_priority_20261216.json) preserves the unmodified result and every combination of zero-filling missing legacy ranking attributes.

| Intervention on legacy episodes | Typed replays | Legacy replays | Support after reload |
| --- | ---: | ---: | --- |
| No change, or only value and/or replay count | 0 | 16 | None |
| Fill missing surprise with zero, with or without the other defaults | 13 | 3 | One utterance schema, three distinct witnesses |
| Fill surprise and add the conflicting utterance | 12 | 4 | Same schema, four distinct witnesses |

All nine held-out replies failed. The observed effect identifies a ranking input. It does not establish a universal default for unknown surprise. [Legacy admission](../../seeds/memory_core.json#L217) omits this field, while [the replay rule](../../seeds/episodic_working_memory_core.json#L351) weights it twice. [Conversation admission](../../substrate/world_adapter.py#L1987) assigns all utterances the same schema. The 13 updates against three episodes describe replay frequency. They cannot establish 13 independent observations or support for any capacity claim.

### Next bounded goal

Implement and test a minimal path from attributed statements to a reusable relation on isolated copies. Keep the previous experiment as a reproducible baseline. Stop with either the first causal transfer evidence or a precise failed transition and its regression test.

1. **Make replay eligibility explicit.** Test missing versus explicit zero surprise in native ranking. Apply a local fallback for missing legacy values or separate duplicate message representations at selection. Preserve measured surprise and genuine legacy-only memories. Cover new messages and old snapshots, mixed episode ordering, equal scores and a high-surprise control. Require typed replay without manually editing learner state. Verify the scheduler fires on an isolated conversation profile with the intended policy enabled.
2. **Separate attribution from meaning.** Reuse existing parsing and binding to record a provisional relation with entity, quantity, unit, speaker, source and revision links. Keep the utterance receipt. Count distinct source evidence separately from replay frequency. Replaying one message repeatedly must never resolve a disputed quantity. A conflicting unsupported correction should leave uncertainty visible. Test a supported revision separately.
3. **Test one learnable mapping before composition.** Use grounded examples pairing an unfamiliar expression with a known capacity relation. Counterbalance the expression across runs with another numeric relation, such as occupancy, and vary the numbers independently. Ask for the mapped quantity on unseen entities alongside distractors. Include a known-word positive control proving that the same response path can already answer a direct capacity question. If it fails, repair or isolate that prerequisite before interpreting transfer scores.
4. **Verify causal use.** Compare matched copies with no teaching, teaching with consolidation disabled, and teaching with consolidation enabled. After reload, disable Qwen and start fresh discourse. Trace the selected relation to the released answer. Withdraw only that relationship on a copy, then restore it. Require the answer to track the taught mapping and withdrawal, with the known-word control preserved. Reject transcript quotes and answers baked into the parser.
5. **Add composition only after direct transfer.** Test shortage, exact fit, spare capacity and missing quantities with unfamiliar wording. Score the number and explanation separately. Preserve the original cabin question as an additional breadth check. Report distinct witnesses, replay distribution, responses, provenance, regressions and cost. Resume extended dialogue only after the matched experiment succeeds.

## Bounded semantic-consolidation result — 2026-12-16

The isolated four-arm dialogue probe completed without demonstrating semantic
transfer. Ordinary conversation produced typed attributed-utterance episodes,
but over 64 idle epochs the selector replayed 16 legacy message episodes and
none of the three typed dialogue episodes. No semantic support was created.
After save/reload, all Qwen-free held-out probes returned the no-response error.
The misleading correction stayed attributed as speech, not verified world fact;
the experiment did not parse or adjudicate its capacity claim. A read-only
conversation-checkpoint probe also returned no response and no recall receipt.
Its graph had 372 legacy episodes and 49 typed utterance events but no
consolidation scheduler or semantic support. Full controls, timings, snapshot
digest and rerun command are in the [run report](../../evaluation/reports/qwen_semantic_consolidation_probe_20261216.json).

The measured blocker is typed dialogue episode -> replay selection. Even after
that edge is repaired, semantic support currently has no relation-aware
conversation consumer. Address both with provenance and contradiction controls
before another transfer claim or a larger dialogue run. Focused verification:
`pytest -q tests/test_qwen_semantic_consolidation_probe.py tests/test_consolidation_scheduler_migrated.py::test_idle_samples_mint_cooldown_paced_offline_cycles_and_semantic_support tests/test_conversation_episodic_recall_migrated.py::test_ordinary_inbound_turn_binds_attributed_typed_episode_once tests/test_conversation_episodic_recall_migrated.py::test_graph_recall_quotes_prior_message_after_save_and_reload`

## Adaptive local-Qwen dialogue stage — 2026-12-16

The bounded driver ran one ten-exchange conversation, a second ten-exchange
conversation, then an eight-exchange targeted continuation. Two transport
failures counted toward the cap; totals were 30 generations, 14,202 prompt
tokens and 2,075 completion tokens. The final continuation used an
author-directed opening prompt asking Qwen to mention the group's term and one
example. Qwen generated varied dialogue, including an unrelated lookup detour,
headcount questions, a hearsay correction and repeated reports that Jabberwock
was not responding. The unrelated lookup detour exposed an existing answer
path failure; this stage did not repair it.

The initial parser recognized neither the third dialogue's elliptical opening
nor its relation. After that run, a general parser pattern for the
utterance frame “how many [alias] each [item] has — [entity]'s [number]” was
added and exercised against the actual Qwen utterance on an isolated copy.
It creates attributed provisional `count:glim` evidence for Kora, Mira and
Pavo. It does not infer sleeping capacity: the generated utterance never says
that “glim” means guest capacity. All three rows link to the same source
message. The native consolidation rule requires two distinct replayed source
messages, so the isolated graph correctly creates no reusable mapping.

On replay, Jabberwock now says it has provisional attributed notes and asks
for another example with a different item. This is the first useful dialogue
handoff, but the recorded transcript contains no such second example. After
save/reload, adding `Zeta has seven glims` and asking `What is Zeta's glim?`
returns the no-response error. This is the correct negative transfer result.
The matched no-teaching and consolidation-disabled controls also fail to
answer; the deterministic four-case mixed-fact matrix remains green. The
held-out capacity transfer and withdrawal/restoration check do not pass for
this learner, and the report verdict is `incomplete_or_failed`.

Separately, replay of the first actual ten-turn Qwen transcript through the
repaired parser yielded seven attributed evidence rows from five distinct
source messages and one capacity mapping supported by two distinct replayed
sources. The mapping survived save/reload. With the same Zeta query and both
guest/door facts in either order, it returned `7 guests.`. Three paraphrased
queries, a delayed named reference after unrelated turns, unknown-alias
rejection, disputed misleading correction, and same-input withdrawal and
restoration all passed. The no-teaching and consolidation-disabled copies did
not answer. This is measured acquisition and Qwen-free transfer from actual
Qwen-generated dialogue, using an author-supplied explicit parser. The local
parser supplies attributed interpretations; native replay, mapping selection,
answer plans and transfer checks supply the acquisition evidence. Full detail
is in the [replay audit](../../evaluation/reports/qwen_adaptive_conversation_replay_audit_20261216.json).
The audit took 15.4 seconds and made zero Qwen calls; it evaluated the recorded
ten-turn dialogue (5,570 prompt and 864 completion tokens) on fresh isolated
graphs.

The later fresh conversations did not reproduce that result. In particular,
the new possessive-count pattern retained three `count:glim` examples from one
message but consolidation made no mapping, and held-out use failed. This is an
appropriate distinct-source guard, not another positive acquisition result.
The repair-and-replay regression tests pass for (a) wrapped coordinated
capacity facts without inventing an alias, (b) the earlier coordinated,
elliptical and disputed examples, and (c) refusing transfer from multiple
examples in one source message. Run:

```sh
pytest -q tests/test_qwen_adaptive_conversation_stage.py
```

The complete latest transcript, replay receipts, source-linked evidence,
controls, held-out probes and cumulative costs are in the [final report](../../evaluation/reports/qwen_adaptive_conversation_stage_final_20261216.json).
Reproduce the bounded run with:

```sh
python scripts/qwen_adaptive_conversation_stage.py --output evaluation/reports/qwen_adaptive_conversation_stage_final_20261216.json --prior-report evaluation/reports/qwen_adaptive_conversation_stage_targeted_20261216.json
```

The successful Qwen-free replay audit can be reproduced without contacting
Qwen:

```sh
python scripts/qwen_adaptive_conversation_stage.py --output evaluation/reports/qwen_adaptive_conversation_replay_audit_20261216.json --prior-report evaluation/reports/qwen_adaptive_conversation_stage_20261216.json --replay-only
```

The adaptive budget is already exhausted. The next useful cycle should begin
from the learner's provisional request, obtain one genuinely separate example
in an ordinary subsequent turn, then test whether two different source
messages consolidate to `count:glim`. Only after that should it test whether a
separate utterance grounds a capacity interpretation. Keep the
count-versus-capacity distinction, misleading-correction controls, matched
controls and Qwen-free post-reload transfer checks. Do not treat parser
coverage or the green fixed matrix as acquired capability.

Execution plan, 15 December 2026. Start with the pilot below. The target is better independent conversation per hour of local compute. The existing [investigation loop](LOCAL_QWEN_TEACHING_PLAN.md) remains available for persistent gaps. Use the [acceleration review](QWEN_CONVERSATION_ACCELERATION.md) for costs and replay limitations.

## First implementation task

Build and run one small, reproducible experiment. Deliver a runnable curriculum manifest, dialogue driver, focused tests, saved run report and exact rerun command. Keep the production learner and its checkpoint lineage intact. Use isolated copies, separate writable directories and the existing local Qwen service within its resource limits. Verify the copied snapshot digest and daemon resume receipt. Keep a rollback copy. No ongoing Codex supervision or automatic promotion.

**First prove that an ordinary exchange can change later behaviour.** Trace a real production turn from comprehension through stored experience, a learning or consolidation rule, and a later consumer. Inventory the resolved conversation profile and enabled policies. Inspect [boot profiles](../../substrate/boot_profiles.py), the episodic memory, sleep, consolidation scheduler and persistent consolidation seeds. Several belong to cognition-on and have independent policy gates. Check actual firing and persistence. A stored transcript, a policy name or growing node count alone proves nothing.

Run a tiny deterministic dialogue through this path first. If a connection is missing, implement and test the smallest reusable binding supported by existing graph machinery on the isolated profile. Preserve judgement and independent adoption checks. If the path still stops, finish the driver and diagnostic test, record the exact missing producer, edge or consumer and end the trial before spending on volume. Do not implement answers keyed to curriculum wording.

## Curriculum shape

Prepare a versioned bank of situations before teaching. Each entry gives a relationship, starting world facts, possible changes, role, prerequisites, difficulty, source and a turn budget. Keep expected outcomes and held-out variants outside the learner and teacher. The graph chooses among offered experiences, can revisit prerequisites, ask questions, reject corrections or change direction. Log who made each choice. Label any scripted selection as an experimental intervention.

| Strand | Experience | Observable independent behaviour |
| --- | --- | --- |
| Shared reference | Identify objects and properties in a jointly described scene | Bind a renamed object and identify missing information |
| Continuity | Track participants through topic shifts and pronouns | Return to the correct referent or clarify ambiguity |
| Information exchange | Ask, explain, answer and summarize a supplied account | Preserve facts and distinguish unknown details |
| Intent and agency | Negotiate requests, offers and commitments | Distinguish a statement from a request and track unfinished work |
| Composition | Coordinate several constraints or dependent tasks | Satisfy every compatible part and flag conflicts |
| Revision | Correct a fact or change a preference | Revise affected conclusions and preserve unrelated commitments |
| Reasoning | Explain causes, alternatives and counterfactuals | Predict consequences and explain a changed conclusion |
| Social perspective | Contrast what two participants know or prefer | Attribute beliefs separately and adapt the reply |
| Abstraction | Reuse relationships in unfamiliar settings | Transfer a procedure across roles, vocabulary and domains |
| Independent inquiry | Challenge a claim and seek evidence | Identify uncertainty, test a claim and revise when warranted |

Interleave strands. Revisit an earlier relationship after a delay in a new setting. Increase complexity only when independent probes support it. Include both reliable and mistaken teachers, equally plausible alternatives, absent facts and legitimately conflicting preferences. Reward evidence and calibrated uncertainty.

## Pilot protocol

1. Freeze one snapshot and record code revision, profile, model, budget, seeds and elapsed-time limits. Prepare separate training, development and sealed evaluation situations. Run baseline probes on a disposable clone. Reuse [the panel's verified clone approach](../../scripts/qwen_bulk_conversation_panel.py). The previous 56/95 and 1/4 mixed score are historical context only.
2. Start with three linked conversations of 10 exchanges each. One exchange means one partner utterance and Jabberwock's actual response. Begin with a group trip and tent capacity, then a delayed correction about attendance and privacy, then a workshop with rooms and incompatible constraints. Allow natural follow-ups, questions, disagreement and explanations. Include one unsupported correction. Preserve continuity within a dialogue. Start a clean discourse context between independent scenarios while retaining the same learner.
3. Use local Qwen as a conversational partner. Supply a short situation brief and the ongoing transcript. Ask for one natural next utterance adapted to the actual response. Reuse context where supported. No repository tools, implementation diagnosis or simulated learner replies during teaching. Cap the initial live pilot at 30 partner turns and 30 local model generations. Record timeouts, partial runs and actual token costs. Run a smaller end-to-end smoke test first if capacity is constrained.
4. Before feedback, record any supported learner prediction about the referent, missing information, next consequence or expected outcome. Compare it with subsequent evidence. Mark unavailable predictions explicitly. Store feedback as provisional experience with speaker, source, confidence and dependencies. Never grant teacher statements automatic authority.
5. Consolidate after the three conversations using the verified graph pathway. Trace recurring relationships, contradictions, proposed constructions, eligibility, replay and retained changes. Keep dialogue moving between consolidation points. Route recurring unresolved mechanisms to bounded investigation separately.
6. Save, reload and start fresh conversations with Qwen unavailable and teacher transport disabled. Use unfamiliar objects, different quantities, changed roles, a false correction, missing information and an unrelated regression control. Test complete dialogues. Check that the learner can explain a revision. Trace which retained operation changed the response. Exclude transcript retrieval, prompt leakage and teacher-written answers from acquisition claims.

## Controls and decision

Compare matched copies with no teaching, the same experiences with the candidate learning mechanism disabled, and teaching with consolidation. Reuse the same recorded partner utterances for paired diagnostic replay and flag any that cease to make sense after replies diverge. Keep interactive evaluation distinct. Isolate pre-test state from teaching. Report raw paired outcomes, regressions, learner choices, retained artifacts, elapsed time, model calls, tokens, memory and graph growth. Attribute gains only when the new behaviour survives reload and a targeted withdrawal supports the claimed mechanism. A single success is preliminary.

For the first run, prioritize one complete live episode and a clean post-reload comparison over filling the budget. Stop at the first reproducible blocker or completed pilot. Report the exact evidence and next decision. Do not wait on repeated status checks.

## Expansion after a verified pilot

Repeat on unfamiliar task families. Compare the existing bounded loop, extended conversations and a hybrid under equal elapsed time and compute. Measure independently transferred gains per hour, complete mixed dialogues, correction quality, retention and regressions. Charge consolidation, failed attempts and evaluation to each arm.

Once repeated transfer and affordable throughput are demonstrated, expand in measured batches toward 1,000 conversations of 10–30 exchanges. Initial time allocation is 40% guided dialogue, 20% collaborative problem solving, 15% observation, 10% corrective practice, 10% independent exploration and 5% formal evaluation. Use pre-generated dialogues for observation, keeping simulated turns distinct from experience. Add learner-generated practice only when its predictions can be checked independently. Adjust the allocation from observed learning and costs.

Long runs belong in a resumable local worker with checkpoint recovery, bounded storage, a stop signal and an end-of-run report. Start no unattended scale run during this first task.

## Evidence-sensitive semantic-learning stage — 2026-12-16

The exact false-mapping regression used two turns:

```text
Kora sleeps four, but I have no idea what "wug" meant to the group.
Pavo sleeps three, but I have no idea what "wug" meant to the group.
```

and, separately:

```text
Kora sleeps four, but nobody said "wug" means sleeping capacity.
Pavo sleeps three, but nobody said "wug" means sleeping capacity.
```

The pre-fix baseline created `wug -> capacity:guest`; after save/reload,
`What is Zeta's wug?` incorrectly answered `7 guests.` Both variants now retain
the sleeping-capacity facts without an alias, and post-reload answers ask a
useful clarification rather than return that false number. The baseline is
preserved in the [reproduction report](../../evaluation/reports/qwen_evidence_sensitive_baseline_20261216.json).

The parser classifies assertion, question, denial, uncertainty, hypothesis,
correction and reported speech, and records reported source attribution.
Focused regressions also cover explicit teaching as a positive control,
different relations accumulated by one learner (`wug` capacity and `dax`
door-count), unrelated quantities competing in held-out questions, targeted
withdrawal/restoration, and a source-verified correction that supersedes a
conflicting earlier quantity. Only the verified correction resolves the
dispute. Post-reload transfer was checked with Qwen disconnected. Useful
clarifications and errors are counted separately. The three focused suites
passed: 32 tests in 25.20 seconds.

The fixed adaptive Qwen trial used five generations (1,804 prompt and 359
completion tokens; 30.795 seconds wall time). Its transcript is saved at
[`qwen_evidence_sensitive_adaptive_fixed_20261216.transcript.json`](../../evaluation/reports/qwen_evidence_sensitive_adaptive_fixed_20261216.transcript.json).
Qwen discussed the meaning of `glim`, but the five exchanges yielded only one
parseable attributed quantity; the learner formed no mapping. Held-out probes
produced zero answers and eight useful clarifications. The matched no-teaching
and consolidation-disabled controls also withheld unsupported answers. The
run is a **learning failure**, not an acquisition result. It exposes two next
gaps: the reply path sometimes emits a generation error or unrelated
instruction-check response, and the dialogue did not supply a second distinct
example from which a relation could be induced.

An earlier ten-generation attempt saved its isolated learner but crashed in
the report's native message-ID audit. Its transcript was lost, so it is not
used as dialogue evidence. Qwen-free inspection of that checkpoint found one
provisional quantity, no mapping and no transfer. That attempt cost 4,806
prompt tokens, 531 completion tokens and 161.8 seconds of summed generation
time, plus one timed-out request. Its limitation and saved-checkpoint result
are recorded in the [salvage report](../../evaluation/reports/qwen_evidence_sensitive_adaptive_salvage_20261216.json).

Reproduce the tests and the fixed adaptive trial with:

```sh
pytest -q tests/test_qwen_evidence_sensitive_learning.py tests/test_qwen_adaptive_conversation_stage.py tests/test_qwen_semantic_acquisition_experiment.py
python scripts/qwen_adaptive_conversation_stage.py --output evaluation/reports/qwen_evidence_sensitive_adaptive_fixed_20261216.json
```

The parser was frozen at SHA-256
`cd7e89cf143e07ed62faa5ba095f269583791a3a3cdc3827d2d03b2f1568a0d7` for the
adaptive evaluation. No production learner or service was modified or
restarted.

### Operational checkpoint — 2026-12-16

**Last evidence.** Reproduced the adaptive transcript's second-example
exchange in an isolated learner. When Jabberwock had asked for another
independent item, Qwen's reply “the notes also say Mira sleeps six guests and
Pavo sleeps three … as a second example” now links one distinct item to the
pending alias request. The other quantity remains a reported note without an
alias link, so one source turn cannot create duplicate mappings. The learner
consolidated `glim -> capacity:guest`, saved and reloaded, then answered an
unfamiliar entity's `glim` query from a current quantity fact with Qwen
disconnected. No recall receipt was used. Exact replay, negative controls and
the focused suite passed (43 tests, 35.53 seconds). Parser SHA-256:
`6b1613d45980affb8f5f087ee9966d1d967150e57eff3e5f8f5c044790de73e7`.

**Adaptive Qwen outcome.** The confirmatory run before this repair used 10
generations (5,688 prompt tokens, 681 completion tokens, 166.461 seconds) and
the repair-follow-up used another 10 (4,649 prompt tokens, 737 completion
tokens, 162.196 seconds). Both stayed on isolated graphs, produced zero
relation mappings and were correctly marked `incomplete_or_failed`. In the
confirmatory transcript, the useful first turn was followed by the exact
second-example reply, but Jabberwock answered “I am checking whether this is an
instruction before acting.” The Qwen-free regression now verifies that exact
turn sequence takes the learning route. In the post-repair adaptive run, Qwen
opened with a different phrase (“Kora's a four-glim place”) which received a
generation error; subsequent turns accumulated errors and unrelated
instruction checks, so the run did not reach the repaired example-request
transition. The two full transcripts and cost/audit reports are preserved at
[`confirmatory transcript`](../../evaluation/reports/qwen_evidence_sensitive_adaptive_confirmatory_20261216.transcript.json),
[`confirmatory report`](../../evaluation/reports/qwen_evidence_sensitive_adaptive_confirmatory_20261216.json),
[`post-repair transcript`](../../evaluation/reports/qwen_evidence_sensitive_adaptive_postrepair_20261216.transcript.json),
and [`post-repair report`](../../evaluation/reports/qwen_evidence_sensitive_adaptive_postrepair_20261216.json).

**Next blocker.** Semantic learning now works through a specific, explicitly
requested second-example exchange and transfers after reload without Qwen.
Natural adaptive dialogue remains blocked earlier: the live worker does not
reliably turn Qwen's “four-glim place” or conversational repairs into a
communicative response; generic instruction-check/error routes interrupt the
teacher before the supported relation example can be consolidated. The next
useful bounded cycle is to repair and test that dialogue continuation path,
then rerun the same capped adaptive exchange and Qwen-free transfer controls.
Keep this experiment isolated; no production service or checkpoint was
restarted.

Reproduce the completed verification with:

```sh
pytest -q tests/test_qwen_evidence_sensitive_learning.py tests/test_qwen_adaptive_conversation_stage.py tests/test_qwen_semantic_acquisition_experiment.py
python scripts/qwen_adaptive_conversation_stage.py --output evaluation/reports/qwen_evidence_sensitive_adaptive_postrepair_20261216.json
```

## Contrastive proposition-commitment constructions — 2026-12-16

### Audit and design

The false acquisition entered at the language-adapter/semantic-learning seam.
`classify_relation_claim` previously recognized several explicit lexical
markers but defaulted these four scoped claims to assertion: “I doubt that
P,” “It is false that P,” “I cannot confirm that P,” and “We ruled out the
idea that P.” With two entity/value examples per construction, the no-teaching
parser therefore treated each as positive `zorp` capacity evidence. The new
regression reproduces a false mapping separately for each construction.

Ocelot already has graph concepts for negation, modality, belief/knowledge and
truth value in `communication_concepts.json`. `comprehend_text` emits neutral
evidence for direct `not` and some modal frames; `communication_intent_arbitration`
uses graph propositions and polarity for confirmation questions; and
`communication_reported_content_recall` preserves speaker/source attribution.
But the selected construction frames in these examples did not expose a
usable embedded proposition: the complementizer `that` was typed as a
pronoun, and the acquisition adapter did not compose an outer commitment with
the nested claim. The existing relation-learning seed correctly requires an
asserted alias link before it can induce a reusable mapping. The repair joins
these layers by recording learned outer scope as neutral claim/alias-link
stance evidence with construction and teacher provenance. Existing graph
rules still decide whether the claim can support acquisition. Uncertainty and
denial use the existing clarification-plan path; for propositions with no
relation alias, that path now asks about evidence or attribution instead of
falling through to a generic error.

The matcher contains no branches for A/B/C/D. From Qwen's contrastive pairs, a
generic alignment operation stores prefix/suffix proposition-slot forms as
graph nodes. Each retained form requires two distinct proposition examples
with a consistent commitment label. Qwen's parenthesized “(that)” notation
did not provide two witnesses for the no-complementizer variant, so only “I
doubt that P” was retained. Qwen labeled A/C uncertain and B/D denial; D also
retains the group source `we`. This is a deliberately bounded acquisition of
four demonstrated constructions, not evidence that their synonyms or all
English embedding patterns have been learned.

### Frozen held-out result

The final implementation was frozen before the held-out Qwen request. The
recorded hashes are in the [final experiment report](../../evaluation/reports/qwen_commitment_construction_postrepair_20261216.json).
Qwen generated eight new propositions, with no overlap with training: one
capacity claim and one unrelated everyday claim per construction. After
reload, the graph matcher classified all eight correctly (8/8), retained
source attribution for “we,” and returned a useful clarification for all
eight. There were zero reply errors. The learned arm formed zero `zorp`
mappings from the scoped claims. Its Qwen-free, post-reload `Zeta` query with
guest and door distractors selected no answer plan, returned a useful
clarification and created no recall receipt.

The matched no-teaching arm received the same Qwen-generated capacity claims.
It treated the scopes as assertions and formed one false `zorp` mapping. The
dedicated baseline regression also verifies that each of the four constructions
independently forms a false mapping without the learned construction. The
explicit positive control learned one mapping and transferred `7 guests`
after reload; the explicit denial control learned none and clarified. Targeted
withdrawal withheld the answer; restoration returned the correct answer for a
new subject. The report separates useful clarifications from errors in both
arms, including two errors in the no-teaching control on capacity wording
outside its current quantity grammar.

Qwen cost was two generations total: the training call used 338 prompt and 906
completion tokens (11.058 seconds); the fresh held-out call used 327 prompt
and 303 completion tokens (4.251 seconds). Total: 665 prompt tokens, 1,209
completion tokens and 15.309 seconds of Qwen generation. All consolidation,
reload, transfer, no-teaching, positive, denial, withdrawal and restoration
checks ran Qwen-free on isolated graphs. No production learner, checkpoint or
service was changed.

The focused suites passed: 43 tests. Reproduce the tests and final measured
pilot with:

```sh
pytest -q tests/test_qwen_commitment_construction_learning.py tests/test_qwen_evidence_sensitive_learning.py
python scripts/qwen_commitment_construction_experiment.py --output evaluation/reports/qwen_commitment_construction_postrepair_20261216.json
```

The earlier held-out attempt is preserved separately at
[`initial held-out report`](../../evaluation/reports/qwen_commitment_construction_heldout_20261216.json).
It correctly exposed the generic clarification gap; after fixing that route,
the implementation was frozen again and evaluated on fresh wording in the
post-repair report above.

### Next decision

The demonstrated scope-slot learning and Qwen-free evidence handling now work
for the four trained constructions. A useful next finite study would test
whether Ocelot can acquire semantically related but lexically different
operators from new contrastive evidence, and whether the language adapter can
produce nested proposition structure instead of relying on a learned surface
prefix. Do not count the current result as broad synonym or cross-language
construction learning.

## Compositional commitment pilot — 2026-12-16

The next isolated pilot extended this work to three Qwen-taught families:
uncertainty with “I doubt,” denial with “It is untrue,” and uncertainty with
“I can't confirm.” Qwen supplied 18 contrastive rows, including bare and
that-complements, “Honestly” as a separate introductory modifier, the curly
“It’s” contraction, and that/whether complements. The learner retained eight
scope forms plus the separately annotated introductory modifier. Apostrophe
normalization supports ASCII and curly spellings. Source anchoring distinguishes
first-person scope from an impersonal commitment inherited from a reported
speaker.

The implementation hashes were frozen before the final held-out request. After
reload, all four known/composed cases passed, including “I doubt whether,”
“Honestly, I can't confirm whether,” and the ASCII contraction. Both nested
cases preserved their layer order and source distinction: Rina's report,
first-person uncertainty, and Rina's embedded denial. The new, untrained
“Frankly” lead-in stayed unresolved and produced a useful clarification; it was
not adopted as a construction. No false `zorp` mapping formed in the trained
arm; the matched no-teaching arm formed one. The explicit positive mapping
answered `7 guests` after reload, explicit denial formed no mapping, targeted
withdrawal removed the doubt family while leaving untrue intact, and all three
earlier families remained available after correction and reload.

Jabberwock predicted unresolved uncertainty for the held-out “It is not the
case that P” frame. Qwen's preserved correction identified denial and supplied
two aligned examples. Jabberwock received both example sentences as ordinary
dialogue, then consolidated the corrected graph form. After reload, it
classified both examples and the fresh held-out proposition as denial. The
first Qwen correction response had malformed contrastive assertions; its
repair response is preserved and used. A later ArcAngel correction retry hit
the slot-call budget, so the valid saved correction was replayed rather than
requesting more generations. This reuse is explicit in the report.

The full outcome, generated wording, graph controls, frozen hashes, call
journals, and rerun command are in the [final compositional report](../../evaluation/reports/qwen_compositional_scope_final_20261216.json).
Across successful and failed attempts plus the setup probe, Qwen used 9,615
prompt tokens, 17,567 completion tokens, and 201.849 seconds over 25 completed
calls. The focused suites pass 27 tests. Dialogue outcomes include seven
useful clarifications, one generic reply error on “It is not the case that the
bus departs at noon,” and one nonanswer asking what “Rina” means. Nested
structure parses correctly, but the reply route still needs source grounding;
the unrelated denial sentence also needs a normal conversational response.
These are the next useful fixes. No production learner, checkpoint, or service
was changed.

Re-run the Qwen-free finalization from the saved, hash-verified transcripts with:

```sh
pytest -q tests/test_qwen_compositional_scope_learning.py tests/test_qwen_commitment_construction_learning.py
python scripts/qwen_compositional_scope_finalize_saved.py
```
