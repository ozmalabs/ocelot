# Ocelot independent learning — experiment and rollout plan

18 December 2026 · planning snapshot of OMP session `01a28160-a834-7739-97d9-fed48ea4e2b4`, through the 06:58 UTC goal and in-progress boundary work. Companion to [persistent conversation](QWEN_PERSISTENT_CONVERSATION.md). This plan starts on isolated copies; the running OMP trial owns its own deployment decision.

**First decision: can Ocelot derive a useful change from an observed error and independent evidence with the teacher disconnected before the error occurs?** Run that experiment before another teacher-driven expansion. A checkpoint that works after Qwen disconnects demonstrates retention. Independence also requires choosing the gap, proposing the change, testing it, adopting or rejecting it, and retaining the outcome without Qwen or a developer supplying the missing rule.

Qwen here is an inference service. The observed loop changes Ocelot's graph; there is no evidence of Qwen weight updates. Decouple the two by letting Ocelot run entirely offline and treating any later teacher input as optional, attributable evidence. Independent model training for Qwen would require a separate dataset and evaluation decision.

## What the current session establishes

- The [isolated participant transfer](../../evaluation/reports/qwen_persistent_thinks_transfer_20261217-final4.json) learned a participant slot from two Qwen examples and used it after reload. One example, no teaching and withdrawal failed to match. This is useful prior knowledge, with teacher lineage.
- OMP subsequently reported **95/95** on the frozen live panel, up from **50/95** including seven evaluator corrections. Keep this panel as a regression check. It cannot tell us who supplied the next repair.
- The [last completed pair of evidence cycles](../../evaluation/reports/qwen_evidence_cycle_20261218-cost.json) spent **9 TeacherRequests, 35 model calls, 357,344 prompt and 16,028 completion tokens** for **zero adoptions**. Concern `136018` already had construction `136172` and replay `136170`. Reopening it requires a demonstrable remaining failure. A passing witness, a new request and a new capability are distinct events.
- The active goal adds `CommunicationInterpretation` `39081` to message `39012` and a narrow self-curriculum/wordplay contract. In the inspected working tree `domains/teacher_construction_replay.py` supplies a Python phrase detector, and its meta-case evaluator calls that same detector. `domains/comprehend_text.py` checks an adopted operation to enable it. A pass there can show activation of an engineered behavior. It cannot establish induction of the distinction. Record the eventual OMP result separately.

## Break the coupling at the proposal, not just at evaluation

| Decision | Offline owner and evidence | Failure action |
|---|---|---|
| What needs work? | Existing graph concern selection, linked original turn, interpretation, released response, subsequent correction or observable outcome, prior adoption and replay | Reproduce on the current checkpoint. Retire stale duplicates with evidence; keep missing evidence pending. |
| What was wrong? | Compare predicted and observed role, action, scope and outcome relations. An interpretation conflict locates a discrepancy; it does not identify the correct side. | If both readings fit, ask a discriminating clarification or wait for a new observation. Never learn the model's own guess as truth. |
| What might fix it? | Retrieve structurally related successful episodes and nearby failures. Use `ShapeDecode` and its transform/infer/mint ladder for residuals; use `AntiUnifyWitness` and `Substitute` to propose a transferable binding across contrasts. Γ generates admissible operations. | If no supported operation expresses the change, file the missing capability with a minimal witness. No phrase-specific fallback. |
| Does it help? | Execute candidate and unchanged copies on separate evidence using the actual conversation path. Compare the released answer, graph effects and forbidden effects with an independently recorded outcome. | Reject regressions, unsupported assertions, self-confirming evidence and ties without distinguishing evidence. Keep competing explanations pending. |
| What persists? | Reuse `LessonCandidate` → `LessonReplay` → learner adoption, with explicit evidence origin and a replay witness bound to the candidate, base and evaluator versions. | Invalidate stale witnesses. Persist rejection and unresolved state so restart cannot trigger a repeat attempt on identical evidence. |

Implement decisions as modular seed rules and graph data in the Rust runtime. Inspect `seeds/qwen_program_learning.json`, `domains/qwen_program_replay.py` and `domains/teacher_construction_replay.py` for teacher-only joins and status assumptions. Trace one successful existing adoption before changing them. Share the verifier and adoption path across origins; do not synthesize a `TeacherRequest` or mark local evidence as Qwen-approved. Python handles external I/O, snapshotting and test assertions only. Preserve the current approval boundary for promotions and host actions.

## Work in order

### 0. Freeze a reproducible comparison

1. Record OMP's final checkpoint, rule/profile hashes, uncommitted source hashes, evaluator versions and prior teacher-derived constructions. Pin a pre-boundary snapshot as a historical comparison. Use matching runtime and graph versions for each comparison. Save/reload full rules and verify the existing task rule and prior acquisitions.
2. Start from isolated copies, with teacher transport denied and logged, empty request/response caches, no background worker, no live writes and no external actions. Count attempted requests as well as successful calls. Keep historical knowledge visible but exclude queued lessons, saved answers and teacher proposals for the target from new evidence. Audit transitive provenance; mark unknown origins unknown.
3. Replay `39012` unchanged. Record dispatch, resulting action or clarification, selected concern and user-visible reply. Check whether `136172` or the current OMP change already solves it. If so, use it as a retention control and select the next reproducible unresolved case. Do not manufacture a gap by deleting a working feature.

**Deliverable:** a frozen manifest, baseline trace, and a list of eligible and ineligible concerns with reasons. If none has independent evidence, the first task is evidence collection.

### 1. Prove the evidence loop before adding a learner

Record the prediction before showing any subsequent evidence. Link each episode to its source messages, speaker/session, predicted operation and arguments, actual outcome, correction or clarification, and the exact graph delta. Separate observation, inference, teacher feedback and evaluator labels. Use semantic identity over the failed relation, relevant construction version and evidence lineage to suppress repeats, including after reload. Reopen only on changed evidence or behavior.

For the routing example, distinguish **the requested operation** from **the topic it mentions**. Pair choosing a learning target about humor with actually producing a joke about learning. Include a quoted instruction, an ambiguous request and an unrelated selection. A user clarification can identify the intended action; a successful graph selection can confirm execution but cannot establish intent alone. Keep these development examples out of the sealed test set.

**Exit:** replay can reconstruct a real failure, a matched success and an unresolved ambiguity without a teacher. A missing outcome produces a pending gap, and re-ingesting the episode creates no second experiment.

### 2. Let the graph propose and falsify a repair

Start with a reversible binding among existing operations. Derive the differing relation from contrastive episodes, retain the witness and residual, and instantiate the proposed binding on a new episode. Store its applicability conditions, negative contrasts, dependencies and inverse delta. A generic graph consumer must read the learned binding itself. An operation flag that unlocks a hand-written detector fails this gate.

Run each admissible proposal in a disposable fork against the unchanged parent. Withhold independent validation outcomes until the proposal is frozen. Include a deliberately wrong role swap, a duplicate of an already adopted change and conflicting feedback. Require rejection or justified deferral. If alternatives remain indistinguishable, request the smallest observation that separates them. Never retry unchanged evidence or widen the grammar automatically to force adoption.

**Exit:** one locally derived proposal reaches a real replay verdict without a teacher-specific dependency. Record the first broken join if it cannot. A rejection proves the verifier path only.

### 3. Establish causality after reload

Freeze fresh speakers, domains, wording and complete dialogue families before learning. Split by source episode and construction family, not individual turns. Keep sealed evaluation unavailable to retrieval, proposal, replay and adoption. Run the same inputs on these sibling copies:

| Arm | What it isolates |
|---|---|
| Frozen parent; same new runtime with learning disabled | Existing capability versus effects of implementation changes |
| Identical experience with consolidation disabled; transcript only | Exposure, short-term recall and leakage |
| Offline learner, full save/reload in a fresh process | Durable autonomous change |
| Selective withdrawal, then restoration of just the new binding | Necessity and reversibility without disturbing unrelated answers |
| Shuffled outcomes or false correction | Whether the learner checks evidence rather than trusting a label |

Require a previously failing fresh case to improve only with the acquired binding, lose the gain on withdrawal and recover on restoration. Check genuine wordplay, unrelated requests, ambiguity handling, cross-session isolation, unsupported claims and actual selected actions. A correct route with an incorrect reply or effect is a failure. Run the frozen 95-case panel and the session's baseline, orchard, generalization, dialogue and fresh-v2 suites with their controls. Report exact failing IDs and matched gains/losses. Treat one causal transfer as a mechanism result only.

### 4. Demonstrate independence beyond one hand-built task

Freeze the learner, grammar and evaluators before a second family. Use a different relation, such as reporter versus belief holder across a correction and topic switch. Require a new gap, locally derived binding, independent verdict, reload and withdrawal/restoration without a new detector, contract, seed edit or developer-selected target between runs. Recheck the first family after the second. If a new consumer is needed, report the representational gap and restart with new sealed cases after engineering it.

Distinguish **teacher-free acquisition from ordinary user corrections** from **outcome-only learning**. Run a separate arm with no corrective labels, using an independently observable task result where available. Do not claim outcome-only learning for intentions that require clarification. For broader claims, size a fresh paired evaluation from the observed discordant cases and a declared useful effect before opening it; publish per-family uncertainty and complete-dialogue failures.

### 5. Optional assistance and rollout

Only after offline results are frozen, compare an assisted sibling from the same parent using archived teacher evidence, with explicit provenance and separate costs. Qwen may supply a contrast or counterexample for a recorded unresolved gap. It cannot adjudicate its own proposal. Missing service, timeout or exhausted budget leaves the local loop usable. Never merge assisted results into the independent arm.

Start with read-only shadow operation. Review the evidence ledger before any live promotion. On a disposable restart, verify no repeated proposals, unbounded duplicate graph growth, pending host actions or teacher traffic. Demonstrate rollback by restoring the parent and reproducing its answers. A live trial needs its own bounded manifest, backup and explicit deployment decision; this plan does not change `STOP` or service state.

## Report and next handoff

Produce `evaluation/reports/ocelot_independent_learning_<run>.json` plus an offline rerun command. Include hashes, episode lineage, proposal witness, adoption or rejection reason, before/after answers and effects per arm, exact regression IDs, attempted/dispatched teacher calls, tokens, wall time, checkpoint growth, human interventions and rollback result. Report opportunities → evidence-complete gaps → novel proposals → independently verified adoptions → retained transfers, including failures at each transition.

**First implementation ticket:** build the phase 0–1 offline trace for `39012` and one contrasting success. Identify the first graph transition that still requires a teacher record or lacks outcome evidence. Stop there with a reproducible failing test. That result determines whether the next change belongs in evidence capture, proposal generation, or replay eligibility.

## First offline trace — 18 December 2026

OMP finished **NO-GO** ([cost report](../../evaluation/reports/qwen_wordplay_boundary_cycle_20261218-cost.json)): two requests, ten model calls, one staged lesson, no replay or adoption. The inherited checkpoint contains the rejected proposals. The following is a diagnostic of that checkpoint, not a clean acquisition trial. No production promotion is implied.

Reproduce from repository root:

```bash
PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_independent_trace.py > /tmp/opencode/trace.json
PYTHONPATH=runners/dsl/python:. pytest -q tests/test_ocelot_independent_trace.py --runxfail
```

The second command deliberately exposes the unresolved assertion. The [frozen trace](../../evaluation/reports/ocelot_independent_learning_20261218.json) records sibling reloads with the local teacher disabled. Python network/process attempts are denied and recorded. No worker is started. All 1,161 rule slots (1,081 active) survived comparison of exported fields excluding runtime content hashes and match triple ordering. The report lists reorderings; equal triple sets do not prove identical execution.

**First loss: target binding.** Message `38638` requests selection. Message `39012` is a later instruction to improve understanding of that failure. These are different operations. Today `38638` routes to curriculum selection but releases a no-eligible-request reply. `39012` no longer selects wordplay: it produces `do:Improve(your)` and the resulting `SelfConcern` literally contains `your`. The new interpretation reports no kind conflict. A conflict-only trigger misses this failure. The coinage probe reaches wordplay but releases a clarification; the identity probe also releases a clarification. Neither is a positive answer control.

The minimal seedless probe `Improve your reasoning.` retains both `your` (function/pronoun) and `reasoning.` (content/noun) in `relation.objects`. `domains/comprehend_text.py` emits `action_target_head=your` and uses that action target in dispatch. Capture both nominal candidates and the observed correction as graph evidence before committing a referent. Compare against bare nouns, true pronoun objects, and competing referents. Use graph-native binding and clarification, not a Python pronoun exception. An observed utterance by itself is not proof of a successful correction.

**Separate staging dependency:** both active `add_node LessonCandidate` rules require `seeks_teacher` and `has_evidence`. The selected conversation rule additionally requires `proposes_construction` (see `seeds/self_curriculum_teacher_dispatch.json` and `seeds/instruction_understanding.json`). A locally observed correction cannot enter through those rule matches alone. After verifying target preservation, add a local evidence path with distinct lineage and independent outcomes. Do not reuse lesson `215738` as local evidence. Offline adoption, deduplication across restart, and held-out transfer remain untested.

## Phase A target preservation and teacher-free acquisition mechanism — 18 December 2026

Isolated implementation and evaluation complete. No live daemon, service, checkpoint, host action or teacher call was touched; all reports were produced from disposable agents with `OZMA_SEED_PERSIST_DISABLED=1` and a Python audit hook denying sockets and subprocesses.

### A. Semantic alternatives, graph-native binding, released reply and SelfConcern

`domains/comprehend_text.py` now:

- composes action-target evidence from the nominal head's phrase rather than the first content token (`your`), preserving prenominal modifiers (including `first` before `concern` when POS is sparse);
- binds a possessive determiner plus noun to the noun head (`Improve your reasoning.` → `reasoning`) while retaining **both** candidate surfaces (`your`, `reasoning`) in `action_target_candidates` with the selected candidate marked;
- keeps a true pronoun (`Improve it.`) as `object='it'`, `referent_status='unresolved'`, `anaphoric_reference=true` — no forced nominal and no SelfConcern;
- routes coordinated competing targets (`Improve reasoning and understanding.`) to `referent_status='unresolved'`, `repair_evidence='ambiguous_action_target'`, `object=null`, retaining both alternatives and their evidence; the clarification rule in `seeds/local_lesson_learning.json` is one-shot guarded and mints a reply naming the alternatives.

Verified on a copy of the frozen checkpoint (nodes `38638` and `39012` distinguished):

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_phase_a_verify.py \
  --output evaluation/reports/ocelot_phase_a_verify_20261218.json
```

The [phase-A report](../../evaluation/reports/ocelot_phase_a_verify_20261218.json) has all checks true: `38638` routes to `self_curriculum` and releases the no-eligible-request reply; `39012` routes to instruction `Improve(instruction understanding)`, releases a reply naming `'instruction understanding'` (not `'your'`), and attaches a real `SelfConcern` about the message with content `instruction understanding`; `Improve your reasoning.` releases a reply naming `'reasoning'` with a matching `SelfConcern`; candidates survive; zero new teacher/host records. Fresh-profile tests also cover bare noun, true pronoun and ambiguity clarification without concerns.

### B. Teacher-free local lesson origination, replay and adoption

Added `seeds/local_lesson_learning.json` (manifest loaded by `domains/local_lesson_learning.py`) and modular seed rules over the existing substrate shapes:

- **Observation/provenance:** predicted action target and released text are compared with later observed discrepancy/outcome evidence; local provenance is explicit (`source=local_observation`), never a fabricated `TeacherRequest` or `TeacherEvidence`.
- **Held shape machinery:** `AntiUnify` + `AntiUnifyWitness` across a discrepancy/correction contrast derives a role/position/rank binding template and witness. Seed rules stage a `LocalBindingProposal` and `LessonCandidate` and copy the verified selector into `LearnedInstructionConstruction`; Γ productions declare every evidence, lesson, construction and binding-message edge used. `domains/local_lesson_learning.py` is a mechanical projection/readback shim.
- **Graph-native consumer:** `ll_apply_learned_target_binding` in `seeds/local_lesson_learning.json` matches an adopted graph construction against preserved `LocalTargetCandidate` nodes with `Covers` (wildcards included), requires a unique match, and writes `comp_content`, selection attributes and `bound_by_learned_construction` onto the message. `substrate/world_adapter.py` only materializes candidates and mechanically drives the `local_binding` rule area; `comprehend_text` contains no selector branch (verified: direct parse leaves `Fix the error in your reasoning.` at `your`, while ingest's native rule binds `error`).
- **Independent replay:** `LessonReplay` executes a sealed family in disposable file-isolated forks against the unchanged parent; adoption requires all replay cases and no regression in controls. Bad evidence (rank-2 distractor) is rejected (`status=blocked`), not adopted.
- **Persistence and withdrawal:** adoption survives full save/reload; withdrawal tombstones only the learned binding and restoration reinstates it; repeated identical evidence is suppressed by provenance/witness identity across reload.

### C. Isolated acquisition experiment — results

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 scripts/ocelot_independent_learning_experiment.py \
  --output evaluation/reports/ocelot_independent_learning_acquisition_20261218.json
```

[Full report](../../evaluation/reports/ocelot_independent_learning_acquisition_20261218.json) · cost **20.19 s wall, 0 Qwen tokens, 0 Qwen teacher calls, 0 model calls, 0 blocked Python I/O, 58 isolated agent loads**. Teacher transport was explicitly disconnected for every arm.

| Measure | Result |
|---|---|
| Sealed parent controls (continuing user-supplied missing turn) | family 1 **0/3**, family 2 **0/3** |
| Learned binding on sealed fresh cases | family 1 **3/3**, family 2 **3/3** |
| Independent replay of local witness | **3/3 passed**, binding **adopted** with selector `content/noun/nominal_rank=1` |
| Withdrawal of adopted binding | **0/3**, **0/3** |
| Restoration after withdrawal | **3/3**, **3/3** |
| No-teaching arm | **0 origins, 0 lessons, 0 bindings** |
| Consolidation-disabled / transcript-only arms | observations and correction visible, **0 origins, 0 lessons, 0 bindings** |
| Shuffled/false evidence | origin and lesson minted, replay **failed**, lesson **blocked**, **0 bindings** |
| Repeat identical evidence after reload | **0 new origins/lessons/bindings**; counts remain 1/1/1 |
| Full save/reload + control cases | all pass; zero teacher/host/lesson deltas |

**Engineered support vs acquired behavior.** Engineered in this slice: candidate-preserving parse evidence, local observation projection, Γ-declared admissible edge productions, the `Covers`-based graph-native binding rule and mechanical rule-area drive, the replay runner, and the qualified consumer. Acquired in the experiment: one selector (`role=content`, `pos=noun`, `nominal_rank=1`, wildcarded surface) induced by `AntiUnify`/`AntiUnifyWitness` from the local contrast, independently replayed and adopted into `LearnedInstructionConstruction`, then applied by the graph rule on fresh postnominal-possessive and coordinated-target wording before withdrawal/restoration. The second family shares the nominal-target shape; **phase 4's independent relation family (reporter vs belief holder across correction/topic switch) remains unbuilt/unfrozen**, so this is a mechanism result, not broad independence.

**Limits and failures recorded.** The fresh-profile tests use the minimal seed profile and the checkpoint copy for `38638`/`39012` retains old inherited rule bodies for the ambiguity flag (fresh profile verifies updated clarification); the production daemon is untouched. The frozen 95-case panel and the broader baseline/orchard/generalization/dialogue/fresh-v2 suites were not rerun in this bounded slice. Three pre-existing POS-environment failures in `tests/test_action_evidence_and_defer.py` (`polite_action_target` statement promotion, `temporal_focus` predicate `ready`, `ambiguous_adjective` `first` tagged `adv`) remain; the related `Promote the first concern.` modifier failure was repaired by the target-phrase change, and new scoped tests are green.

Scoped checks run after the last code edit:

- Combined scoped run: `pytest -q tests/test_ocelot_independent_trace.py tests/test_ocelot_independent_learning.py tests/test_qwen_wordplay_boundary_cycle.py` plus selected instruction/self-concern tests (6 nodes) → **21 passed** (includes the full isolated control matrix and the graph-native binding test).
- `pytest -q tests/test_action_evidence_and_defer.py` target/modifier subset → **7 passed**.

Remaining work: freeze a genuinely different relation family (phase 4), add the full save/reload checkpoint of an adopted lesson to the live-escalation review, and decide whether the closure replay should stay in the minimal profile or run against a full checkpoint copy after the production profile's inherited rules are refreshed.

## Corrected measurement (v2) — 18 December 2026

The v1 report and case manifest are preserved unchanged at their original paths. The corrected, versioned experiment is:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_experiment_v2.py \
  --output evaluation/reports/ocelot_independent_learning_acquisition_v2_20261218.json
```

- Cases: `evaluation/reports/ocelot_independent_learning_cases_v2_20261218.json`.
- Report: `evaluation/reports/ocelot_independent_learning_acquisition_v2_20261218.json` (**33.256 s wall, 0 Qwen tokens/calls, 0 model calls, 0 blocked I/O, 168 isolated agent loads**).
- Evaluator: `local_target_binding_replay.v2` in `domains/local_lesson_learning.py`. It scores only the graph-released reply; a generic nonempty message is not a clarification; a clarification that merely echoes `frobulation` is not wordplay; route preservation (`route_preserved`) and actual answer quality (`answer_quality`) are recorded separately; effects and teacher/host/lesson deltas are checked.

**Behavior correction.** `domains/comprehend_text.py` now treats a coordinated pronoun as a competing target on either side of the conjunction (`Fix it and accuracy.`, `Fix accuracy and it.`) and preserves all nominal/pronominal alternatives in reading order. `seeds/local_lesson_learning.json::ll_apply_learned_target_binding` refuses to apply a learned selector when the parse carries `ambiguous_action_target`. Coordinated accuracy/clarity and coordinated unresolved pronouns therefore explicitly clarify both alternatives instead of silently dropping one.

**Corrected prior claims and actual nulls:**

- **Prior coordinated-family claim retracted.** v1 credited learned family-2 `3/3` by silently selecting one target. v2 requires both alternatives to be preserved and named; parent and learned states both pass coordinated controls (`3/3` coordinated targets, `2/2` coordinated pronouns) by explicit clarification, so the actual learned gain on those controls is **null**.
- **Prior wordplay control claim retracted.** v1 counted a clarification echoing `frobulation` as wordplay because every agent reply was concatenated. v2 records route preserved (`dispatch_path=wordplay`) but answer quality **false**: released reply is `I don't know 'What is frobulation' — what does it mean?`, not a shape-inferred gloss. This is a reported null, not a pass.
- **Wrong-first selector audit is a null.** `Fix the second error in your reasoning.` binds `second` (the first parsed nominal, rank 1), not `error`; the v2 evaluator marks it failed rather than hiding it. Reversed coordination (`Fix accuracy and clarity.` / `Fix clarity and accuracy.`) and reversed possessive (`Improve their answer's logic.`) pass; ambiguous coordination controls pass by preserving/asking.
- **Retained valid results:** independent validation replay **4/4**, adopted selector `content/noun/nominal_rank=1`, family-1 sealed cases parent `0/3` → learned `3/3` → withdrawn `0/3` → restored `3/3`; no-teaching, consolidation-disabled and transcript-only arms 0 origins/lessons/bindings; bad-evidence replay fails and binds nothing; repeat evidence after reload mints no new origins/lessons/bindings. Strict unresolved-pronoun clarification now passes.

## Phase 4 — independently acquired reporter vs belief-holder relation (18 December 2026)

Frozen manifest (`evaluation/reports/ocelot_independent_learning_phase4_cases_20261218.json`) freezes the learner/grammar, training turns, validation cases, disjoint sealed wording and controls before the trial. The seed `seeds/local_relation_learning.json` is emitted by `tools/build_local_relation_seed.py` (graph data only) and loaded with `domains/local_relation_learning.py`; the adapter only projects parsed attribution chains, questions and copula role labels mechanically (`substrate/world_adapter.py` hook). Every decision (gap minting, role correction, `AntiUnify`/`AntiUnifyWitness` binding derivation, replay witness, adoption, `Proposition` materialization, query answering/clarification) is a Rust graph rule. The release bridge `_release_local_relation_graph_reply` only transports a graph-rule-authored `Message`.

**Engineered plumbing (recorded separately before acquisition):** parse projection for ordered noun→verb attribution sources, query/statement tokens and subject-copula-object role labels; graph rules for gaps/corrections/proposals/replay/adoption/materialization/answers; Γ productions for the new edge types; and the graph-authored reply release bridge. **Acquired in the trial:** two structural source-role bindings (`source_rank=1` reporter, `source_rank=2` belief holder) induced from two independent local corrections per role and independently replayed. It reuses existing relation schema (`Proposition` with `predicate=reported_speech` / `attitude:belief`, `holder`, `content_surface`, `supported_by_source_message`) and existing local induction/adoption shapes (`AntiUnify`, `LessonCandidate` → `LessonReplay` → `LearnedInstructionConstruction`).

Reproduce:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_phase4_experiment.py \
  --output evaluation/reports/ocelot_independent_learning_phase4_acquisition_20261218.json
```

Report: `evaluation/reports/ocelot_independent_learning_phase4_acquisition_20261218.json` (**66.112 s wall, 0 Qwen tokens/calls, 0 model calls, 0 blocked I/O, 144 isolated agent loads, 0 human interventions**; no production/checkpoint/STOP changes).

| Check | Result |
|---|---|
| Graph-owned gaps / corrections / proposals / lessons before replay | **4 / 4 / 2 / 2** |
| Independent replay witnesses | reporter **2/2 passed**, belief holder **2/2 passed** |
| Adopted relation bindings | **2** (rank-1 reporter, rank-2 belief holder; wildcarded surfaces/cue surfaces) |
| Sealed positive relation cases after full reload | **4/4** (gate/lantern reporter + holder, fresh participants/topic switches) |
| Ambiguity control (two matching reporters for one topic) | **1/1** explicit clarification, no silent pick |
| Unmatched-topic control | **1/1** absent/no answer |
| First-family retention in same learned checkpoint | **2/2** target-binding cases pass; local lesson replay passed |
| Frozen parent / no-teaching / consolidation-disabled / transcript-only | **0** relation answers each; consolidation/transcript show 4 gaps + 4 corrections, **0 proposals/lessons/bindings** |
| False-evidence (swapped role corrections) | **2** proposals minted, replay **0/2 on both roles**, **0 bindings**; **0** sealed answers |
| Selective withdrawal | reporter withdrawn → reporter **0/2**, holder **2/2**; holder withdrawn → reporter **2/2**, holder **0/2**; both withdrawn → **0** answers |
| Restoration | **6/6** relation cases + **2/2** first-family cases |
| Repeat identical evidence after reload | new gaps/corrections/proposals/lessons/bindings **0**; local origins/lessons/bindings **0** |
| Full reload per case | rules before == after (`543` in each learned case); teacher/host/lesson/proposal deltas **0** |

**Limits.** This is a bounded two-source chain relation result on a frozen wording family (new participants/topics and verb variants such as `writes/suggests/expects/believes/knows/says`, not broad open-domain attribution). It does not establish general transfer beyond this grammar shape. The graph rules override a generic repair readback only through the graph-authored reply node; no production deployment, live checkpoint, Qwen service, or bulk run was touched.

Scoped tests after the last code/report edit:

- `pytest -q tests/test_ocelot_independent_learning_v2.py tests/test_ocelot_independent_learning_phase4.py tests/test_ocelot_independent_learning.py tests/test_ocelot_independent_trace.py` → **19 passed**.
- `pytest -q tests/test_qwen_wordplay_boundary_cycle.py` → **7 passed**.
- `pytest -q tests/test_action_evidence_and_defer.py -k 'target or modifier'` → **7 passed, 2 pre-existing POS-environment failures** (`language_evidence`, `action_target`); full `test_action_evidence_and_defer.py` and `test_wordplay.py` retain their pre-existing sparse-POS-slab failures (unrelated to this slice, not repaired).

## Role vs position rung — frozen diagnostic, then cue/scope induction (18 December 2026)

### First: frozen diagnostic on the unchanged phase4 learner

Before editing runtime, a new preregistered diagnostic froze scope/nested-claim semantics and 20 cases and replayed the unchanged reconstructed phase4 learner (same-order training -> rank-1 reporter / rank-2 belief-holder bindings). Manifest `evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_cases_20261218.json`; report `evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_20261218.json`; command:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_role_diagnostic.py \
  --output evaluation/reports/ocelot_independent_learning_phase4_role_diagnostic_20261218.json
```

Explicit semantics: an ordered noun-then-cue chain has outer rank-1 and inner rank-2 attribution sources scoping over one embedded content claim; reporter means the source whose own cue reports speech (`says` on the cross-role example), holder the source whose cue attributes a belief (`believes`); a knowledge cue alone does not entail speech; attributed propositions remain `attributed_not_verified`; sessions isolate queries. Every case includes interruption, topic switch, mid-case full save/reload, and checks actual released replies + linked proposition provenance.

Results (**21.793 s, 46 isolated agent loads, 0 Qwen tokens/calls, 0 blocked I/O**): **10 correct / 9 wrong / 1 missing / 0 ambiguous / 0 unsupported factual promotion**, and the position-only baseline agreed with observed behavior **20/20** cases. On `The pilot believes the ranger says the gate is open.` the phase4 learner answered reporter `pilot`, holder `ranger` (both **wrong**; semantically reporter=`ranger`, holder=`pilot`). Single-role `says` worked for reporter but `believes`-only missed the holder; `knows` alone wrongly produced a reporter attribution; session isolation answered across sessions (**wrong**); ambiguous and unrelated-topic controls passed. **First information loss:** the parse projection already preserved `cue_surface` (`says`/`believes`), but `lr_propose_source_role_binding_from_two_corrections` AntiUnified same-order corrections whose `source_rank` agreed and whose `cue_surface` differed, fixing `source_rank` and abstracting `cue_surface` to WILD; materialization/query then selected by rank. Fixing this required preserving cues/scope and inducing from contrasting experience.

### Then: graph-native cue/scope induction

Added `seeds/local_role_learning.json` (emitted by `tools/build_local_role_learning_seed.py`), loaded/observed by `domains/local_role_scope_learning.py` with only a mechanical `observe_turn` hook in `substrate/world_adapter.py`. The projection preserves `cue_surface` plus explicit `LocalAttributionCue` edges and structural `scope_depth`/`scopes_over` relations. Native Rust rules mint gaps/corrections, supersede an earlier mistaken correction when a later label arrives for the same source statement, derive **cue/scope hypotheses** (same role + same cue across contrasting positions/scopes) and **position/scope hypotheses** (same role + same rank/scope across differing cues) with `AntiUnify`/`AntiUnifyWitness`, independently replay each proposal in its own fork with positive + role-specific negative controls (including `knows`/opposite-cue abstention), and adopt only all-case witnesses. Cue bindings wildcard `source_rank`, `scope_depth`, and surface while fixing `cue_surface`; rank remains only as a replayed hypothesis. Materialization writes `Proposition` evidence with `epistemic_status=attributed_not_verified` and linked `from_statement`/`supported_by_source_message` edges; answers link `Message --answers_proposition--> Proposition`, filter by `session_id`, and clarify competing matches.

Engineered scaffolding vs acquisition: parse/projection rules, graph rules, Γ productions for every edge (`scopes_over`, `has_attribution_cue`, `supersedes`, `answers_proposition`, ...), replay runner, release bridge, and the external copula correction labels (`X is the reporter/holder`) are engineered. **Acquired:** four withheld cue/scope bindings (`says`/`writes` -> reporter, `believes`/`thinks` -> belief_holder) induced from reversed-position contrast pairs with delayed local labels, replayed and adopted; rank/scope wildcarding is derived by contrast, not hand-authored.

Frozen manifest v2 `evaluation/reports/ocelot_independent_learning_role_cases_v2_20261218.json`; report `evaluation/reports/ocelot_independent_learning_role_acquisition_v2_20261218.json`; command:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_role_experiment.py \
  --output evaluation/reports/ocelot_independent_learning_role_acquisition_v2_20261218.json
```

**v2 note (preserved v1):** v1 (`..._role_acquisition_20261218.json`, manifest `..._role_cases_20261218.json`) passed static sealed/controls but its bad-evidence control arm exposed a missing symmetric reporter negative control for the holder cue `thinks` (a swapped-label binding `thinks -> reporter` passed replay and answered 3 cases). v2 added only `role_val_neg_rep_thinks_only` to validation; training, learner, runtime, sealed cases and controls were unchanged and no sealed tuning was done. v1 manifest/report remain preserved as historical evidence.

Results (**303.783 s, 597 isolated agent loads, 0 Qwen tokens/calls, 0 blocked I/O, 0 human interventions**); all invariants clean:

| Check | Result |
|---|---|
| Graph-owned gaps / corrections / proposals / lessons | **8 / 8 / 8 / 8** (4 cue hypotheses + 4 position hypotheses) |
| Independent replay | cue: says **5/5**, writes **5/5**, believes **4/4**, thinks **4/4** all passed; position hypotheses **4/4 failed** (rejected) |
| Adopted bindings | **4 cue/scope bindings**, **0 position bindings**; templates fix `cue_surface` and wildcard `source_rank`/`scope_depth`/`surface` |
| Sealed positive cases after reload (fresh guard/chef/vault, priest/clerk/statue, both orders/roles) | **8/8** |
| Sealed controls (ambiguous 2/2, absent 3/3, absent-role 5/5, session isolation, no-report `knows`, no-belief, single-role, unseen-cue) | **13/13** |
| First-family retention in same learned checkpoint | **2/2** target-binding cases; local replay passed |
| Frozen parent / no-teaching / consolidation-disabled / transcript-only | **0** answered each; consolidation/transcript retain **8 gaps + 8 corrections, 0 proposals/lessons/bindings** |
| Swapped false evidence | **8 proposals, all replay failed, 0 bindings, 0 answered** |
| Selective withdrawal | reporter withdrawn -> reporter **0/5**, holder **6/6**; holder withdrawn -> reporter **5/5**, holder **0/6**; both -> **0** answered; withhold `says` only -> vault reporter **0/1** and reversed **0/1**, writes-based reporter **1/1**, holder **6/6** |
| Restoration | **21/21** relation cases + **2/2** first-family |
| Repeat identical evidence after reload | new gaps/corrections/proposals/lessons/bindings and local origins/lessons/bindings **0** |
| Delayed mistaken attribution | early mistaken labels observed (4), topic switch + full reload, delayed corrections supersede all 4 (4 observed / 4 superseded), replay says/thinks passed, original vault/statue attributions after reload **4/4** and fresh transfer **4/4** |
| Claim revision vs learning label | `The vault is open.` mints **0** role corrections, leaves bindings unchanged, preserves role answers (guard/chef) and keeps all attributed propositions `attributed_not_verified` |
| Original phase4 regression (preserved old seed) | **6/6** sealed/controls passed |

**Nulls and limits.** Unseen cue `suggests` abstains (`absent_role`) rather than generalizing lexically; `knows` alone never produces a reporter or holder attribution. This remains a bounded two-source attribution-chain result on a frozen grammar/wording family, not open-domain attribution; external copula correction labels and host parsing/projection are engineered scaffolding, while the cue/scope binding and rank/scope wildcarding are the acquired generalization. Position/scope hypotheses were fairly replayed and rejected, not silently dropped. No production checkpoint, service, Qwen process, STOP state or host action was touched.

Scoped checks after the last code/manifest/report edit:

- `pytest -q tests/test_ocelot_independent_learning_role_diagnostic.py tests/test_ocelot_independent_learning_role_scope.py tests/test_ocelot_independent_learning_phase4.py tests/test_ocelot_independent_learning_v2.py tests/test_ocelot_independent_learning.py tests/test_ocelot_independent_trace.py` -> **27 passed**.

## Cue-category induction from observed structure + outcome-grounded acquisition (19 December 2026)

The next rung after cue/scope role bindings: generalize attribution to unseen verb cues from observed relational structure (`lcc_induce_cue_category_from_structure`), while keeping abstention as the right answer where no identifying context exists; then acquire cue-category bindings from independent observable outcome events with no corrective labels. New artifacts: `seeds/local_cue_category_learning.json` (emitted by `tools/build_local_cue_category_seed.py`), `domains/local_cue_category_learning.py`, mechanical hook in `substrate/world_adapter.py`, `scripts/ocelot_independent_learning_cue_category_experiment.py`, `scripts/ocelot_independent_learning_cue_category_diagnostic.py`, `tests/test_ocelot_independent_learning_cue_category.py`, frozen manifests `evaluation/reports/ocelot_independent_learning_cue_category_{cases,diagnostic_cases}_v1_20261219.json`, diagnostic report `evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_v1_20261219.json`, and result `evaluation/reports/ocelot_independent_learning_cue_category_acquisition_v1_20261219.json`.

Reproduce:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_cue_category_diagnostic.py \
  --output evaluation/reports/ocelot_independent_learning_cue_category_diagnostic_v1_20261219.json
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_cue_category_experiment.py \
  --output evaluation/reports/ocelot_independent_learning_cue_category_acquisition_v1_20261219.json
```

**Frozen diagnostic on the unchanged prior learner** (`24.509 s`, 62 isolated loads, 0 Qwen tokens/calls, 0 blocked I/O). Known cue controls answered **2/2** (`says`/`believes`). Unseen-cue-with-context cases reported answered **2/2**, but **0/2 through the target cue's statement** — both answers came solely from the known-cue context statement (`unseen_cue_context_answered_via_known_context_only == 2`). Paired role reversal answered **0** (prior learner emitted `Multiple holder claims match that topic; which one do you mean?`, not a target attribution). The observable-outcome statement answered **0**, and `domains/local_role_scope_learning.py` has no `observe_outcome` projection. Prior cue replay passed **4/4** bindings and rejected **4/4** position hypotheses. First missing join: `seeds/local_role_learning.json` has no observed-outcome projection and no rule deriving a category from independent outcomes or an unseen cue's relational context; `lr_role_propose_cue_scope_binding` requires two explicit copula-like local corrections sharing `cue_surface` and role.

**Frozen manifest and holdout.** `evaluation/reports/ocelot_independent_learning_cue_category_cases_v1_20261219.json` freezes: known role cues (`says/writes/believes/thinks` from the prior frozen role manifest); outcome-observation cues (`assert/suspect`); zero-shot validation cues (`explains/expects`); sealed zero-shot lexical family (`indicates/reveals/describes/proves/implies/shows`); 4 independent outcome episodes; 4 shuffled-outcome episodes; 2 conflicting-outcome episodes; 12 validation cases (positive, opposite-role negative, unmatched-topic negative, negated/modal/qualifier controls); 3 zero-shot validation cases; 34 sealed cases (10 zero-shot positives including paired role reversals/order invariance/nested scope/negated claim, 8 zero-shot controls including unidentifiable cue, source/claim/session mismatch, conflicting context, qualifier/modal controls, 7 outcome-grounded positives including nested scope/claim negation, 9 outcome controls including wrong-role, unmatched topic, session isolation, negated/modal/qualifier, ambiguity, unobserved cue). Sealed zero-shot cues never appear in outcome episodes or validation; outcome cases use fresh participants/topics/wording.

**Graph-native implementation.** The adapter only projects parsed sources as `LocalCueStatement`/`LocalCueSource` with cue surface, claim content, `scope_depth`/`scopes_over` and mechanical marker flags (`cue_polarity`, `cue_negation_surface`, `cue_modality_surface`, `cue_qualifier_surface`, `claim_polarity`) plus token nodes and independent `LocalCueOutcome` events (`outcome_kind`, actor, claim, session). Native seed rules: mint graph gaps; match an outcome to the unique plain source occurrence it observes; propose a cue→category binding via `AntiUnify`/`AntiUnifyWitness` from **two independent outcome episodes** (different events/messages/sources/claims) while blocking conflicts and duplicates; independently replay via host-observed witnesses; adopt only all-case replay; derive contextual category links for unseen cues when another observed source in the **same session** shares source surface, claim content, plain polarity/modality/qualifier and scope-free context with a uniquely bound role (conflict guard suppresses ambiguous/conflicting context); materialize existing-schema `Proposition`s with `epistemic_status="attributed_not_verified"` (plain) or `"attributed_qualified_unverified"` (negated/modal/qualified; echoed in released qualification, never a categorical attribution); answer session-scoped role queries with linked proposition provenance, clarify ambiguity/qualification, and preserve commitment (`public_report`/`private_belief`) and scope depth. Γ productions declare every evidence/lesson/binding/answer edge. No lexical role list or expected answer is in the seed or projection; no Python agent decision selects a lesson or answer.

**Results** (`evaluation/reports/ocelot_independent_learning_cue_category_acquisition_v1_20261219.json`, **318.063 s, 607 isolated loads, 0 Qwen tokens/teacher calls, 0 model calls, 0 blocked I/O, 0 human interventions**; teacher transport denied; no live service/checkpoint/STOP touched):

| Check | Result |
|---|---|
| Diagnostic unchanged prior learner | cue bindings **4**, target-cue context answers **0/2**, outcome projection unavailable; see diagnostic report |
| `assert`/`suspect` outcome observations / proposals / lessons | **4 / 2 / 2** graph-owned; `assert→reporter`, `suspect→belief_holder` |
| Independent replay of outcome bindings | assert **6/6** passed, suspect **6/6** passed; bindings adopted |
| Learned all sealed cases after mid-case full reload | **34/34** (zero-shot **10/10**, zero-shot controls **8/8**, outcome positives **7/7**, outcome controls **9/9**) |
| Zero-shot validation | **3/3**; zero-shot-only arm (no outcome episodes) zero-shot **10/10**, outcome positives **0/3** (3-case slice), validation **3/3** |
| Frozen parent (no role bindings/outcomes) | **0/17** positive cases answered; controls abstain |
| No-outcome / observations-without-replay | zero-shot **10/10** (structural context only); outcome **0** bindings, **0/3** outcome positives; 4 observed roles + 2 proposals + 2 lessons remain staged |
| Outcome transcript-only (policy observe=0) | 0 statements/sources/outcomes/proposals/bindings; zero-shot **2/2** in control slice (role bindings present) |
| Missing outcome events | 0 observed roles/proposals/bindings; outcome positives **0/3** |
| Shuffled outcomes (actors swapped across cues) | 2 proposals minted, replay **failed 4/6** both (`suspect→reporter`, `assert→belief_holder`), **0 bindings**, outcome positives **0/3** |
| Conflicting outcomes (same cue opposite outcome kinds) | 2 observed roles, **0 proposals / 0 bindings**, outcome positives **0/3** |
| Selective outcome-binding withdrawal | assert withdrawn → outcome_grounded **3/7** pass (assert positives fail: `os_assert_reporter`, `os_assert_reporter_rope`, `os_assert_claim_negative`, `os_nested_reporter`; suspect cases/controls pass); suspect withdrawn → **4/7** (suspect positives fail: `os_suspect_holder`, `os_suspect_holder_rope`, `os_nested_holder`); both → **0** answered positives |
| Causal withdrawal of prior role bindings (zero-shot) | says withdrawn → zero-shot **6/10**; believes withdrawn → **6/10**; all role cues withdrawn → zero-shot **0/10**, outcome positives **2/2** unaffected; controls retained |
| Withdrawal checkpoint → restoration checkpoint | withdrawn: zero-shot **0/10** answered, outcome positives **0/7** answered; restored: zero-shot **10/10**, outcome **7/7**, controls **2/2**, total **21/21**; `changed=6` bindings each way |
| Repeat identical outcome evidence after reload | new outcomes/observed roles/proposals/lessons/bindings/gaps **0**; **residual**: 4 new statement/source projections (intake dedup is missing) |
| Prior role-binding regression | **21/21** sealed/controls pass on the learned checkpoint |
| Reload / effects / epistemics | rules before == after on every learned case; 0 lesson/proposal/outcome/teacher/host deltas; 0 factual promotions |

**Failures and limits recorded.** No learned case failed (`failures_and_limits: []`). Honest limits: (1) zero-shot transfer is **context-bound structural induction**, not lexical synonym knowledge — an unseen cue without same-session/source/claim plain context abstains (`zs_no_context_absent`, `zs_source_mismatch`, `zs_claim_mismatch`, `zs_session_mismatch`, `zs_conflicting_context` all pass by abstaining); (2) paired role reversals show the same novel cue takes reporter or holder according to identifying context, so this deliberately tests no lexical role list; (3) outcome acquisition requires two independent observable events and is rejected under shuffled/conflicting/missing outcomes; (4) the host parses/projects qualifiers via POS `negation`/`auxiliary`/`adv` (not semantic role mapping) and defines observable outcome kinds `public_delivery`/`belief_probe_reply` as role-category contract in seed taxonomy; outcome events are independent event records with actor+claim, not corrective labels or `TeacherEvidence`; (5) `oc_ambiguous` control only becomes applicable once binding exists, so baseline/withdrawn arms naturally cannot clarify; (6) statements/sources still grow when identical outcome evidence is replayed after reload (durable intake dedup missing); (7) this remains a bounded two-role attribution grammar, not open-domain attribution.

**Missing pieces for a teacher-free unattended worker (recorded in report):**

- **Durable evidence intake** — in-process projection only; no append-only intake log, idempotent cursor, fsync/crash-safe handoff, or evidence source hashes (crash between observation and graph save can lose/duplicate evidence; repeated intake adds statement/source nodes).
- **Graph-owned replay** — independent replay/mid-case reload/evidence collection is orchestrated by host Python spawning disposable loads; native substrate has no self-invoked replay term/scheduler that forks a checkpoint, runs frozen validation cases, and writes witnesses autonomously.
- **Restart safety** — full save/reload preserves rules/bindings, but no transactional write-ahead/checkpoint protocol, worker lease/lock, pending-lesson recovery policy, or graph-growth/compaction bound for an unattended daemon.
- **Rollback** — withdrawal/restoration works on fresh reloads; existing materialized Propositions/contextual links/released replies are not transitively retracted when a binding is withdrawn in a live worker (no dependency-tracked inverse delta or verified snapshot rollback).
- **Autonomous gap pursuit** — `LocalCueGap` nodes are minted but no unattended policy selects gaps, requests the smallest discriminating observation, or schedules outcome probing; the harness currently supplies episodes/validation manifests.

Scoped checks after final code/manifest/report edits:

- `pytest -q tests/test_ocelot_independent_learning_cue_category.py` -> **8 passed**.
- Prior scoped regression list (role diagnostic/scope/phase4/v2/learning/trace) is run in the final verification below.

## Unattended teacher-free worker readiness — 19 December 2026

The five missing pieces recorded above now have a bounded, isolated worker
implementation and a disposable-state readiness trial. **Nothing here is a
production rollout:** the Qwen worker STOP, the live daemon/checkpoints and
the existing uncommitted work are untouched, no service is installed or
enabled, and no teacher/model transport is imported or called.

### What is implemented

- **Standalone deployable worker** — `scripts/ocelot_independent_worker.py`
  (CLI: `init`, `run`, `status`/`health`, `rollback`) boots the real
  seed-booted Rust graph (`CORE_SEEDS` + conversation anchors + the local
  lesson/role/cue-category seeds + the new worker-control seed), sets only
  mechanical policy flags (cue-category learner observe/enabled; teacher and
  unrelated learning policies disabled), and runs only on its own loaded
  checkpoint in its own protected state directory. No Python rule engine,
  no Python agent decision, no Qwen import, no network/subprocess call.
- **Graph-native worker control** — `tools/build_local_cue_worker_seed.py`
  emits `seeds/local_cue_worker_control.json` (graph data only) with rules:
  `lcw_request_observation_for_gap` (open `LocalCueGap` → one
  `LocalCueObservationRequest` carrying the smallest discriminating
  independent-outcome observation fields),
  `lcw_fulfill_observation_request`,
  `lcw_record_conflicting_outcome_rejection` +
  `lcw_mark_observation_request_conflicting`,
  `lcw_request_replay_for_staged_lesson` (staged frozen lesson → one
  `LocalReplayRequest`), `lcw_resolve_replay_request_passed`/`_rejected`, and
  `lcw_recover_missing_replay_request`. Gap pursuit, replay request,
  adoption/rejection and pending recovery therefore run in Rust graph rules;
  the host only projects validated evidence, forks checkpoints, runs the
  validation world adapter, records observed witnesses and commits bytes.
- **Durable evidence input** — append-only JSONL at
  `<STATE>/inbox/evidence.jsonl` with explicit schema
  `ocelot.local_evidence.v1`, stable producer-supplied `event_key` (or a
  deterministic helper-derived key), and explicit provenance
  (`producer`, `source`, `observed_at`, optional `source_sha256` /
  `payload_sha256`). Accepted keys are tracked in the committed ledger;
  same-key/same-digest duplicates are skipped with **zero graph projection
  growth**, same-key/different-digest conflicts and malformed records are
  quarantined to `<STATE>/inbox/rejected.jsonl` and counted. A partial
  trailing line is deferred until newline-complete. Real local producers use
  `scripts/ocelot_local_evidence_append.py` (validates, fills missing
  provenance, computes a deterministically stable key when omitted, and
  appends with `fsync`) — the documented passive intake path.
- **Single-writer lease, atomic commit, bounds and STOP** — non-blocking
  `flock` on `<STATE>/worker.lock` prevents concurrent writers (second
  launch exits 2 `lease_held` without touching state). A batch commits one
  immutable checkpoint file (`checkpoints/gen-<N>.save`, written to temp,
  fsynced, renamed, directory-fsynced) plus a single atomically published
  `commit.json` carrying checkpoint sha256/bytes, cursor, ledger, validation
  cases, counters, graph stats and bounded snapshot list. The manifest
  publish is the transaction point: a crash before it leaves the previous
  cursor/checkpoint intact; restart cleans orphan temp files and resumes
  from the committed pair. Ceilings (`--max-nodes`,
  `--max-checkpoint-bytes`, `--max-inbox-bytes`, `--max-outbox-bytes`,
  `--max-rejected-bytes`, `--max-snapshots`, `--max-ledger-keys`,
  `--max-validation-cases`, `--max-receipts`) retain bounded storage; hitting
  one exits 5 `limit_exceeded` without committing. `<STATE>/STOP` is a
  persistent fail-closed operator halt (exit 4 `stopped_by_flag`, no
  checkpoint/cursor/outbox mutation, evidence not consumed). Corrupt commit
  or checkpoint hashes fail closed (exit 3 `corrupt_state`, no repair).
  `health.json` (atomic heartbeat/status/counters/pending counts) and
  `status --verify-load` expose health/counters; idle cycles commit nothing
  and add no nodes/edges/rules.
- **Verified snapshot rollback** — `rollback --to-generation <N>` acquires
  the lease, refuses under STOP, verifies the retained snapshot's recorded
  sha256 + graph counts + successful `WorldAdapter.load`, copies it to a new
  generation with the *current* intake cursor/ledger (so consumed evidence
  is not silently replayed), records a rollback receipt and prints a
  `ocelot.independent_worker_rollback.v1` result. Materialized bindings,
  Propositions and graph answers present only after the target snapshot are
  retracted. Append-only outbox/rejected logs retain historical emitted
  records by design; rollback target selection and restart should be done
  with the worker stopped/reviewed.
- **Supervised isolated readiness trial** — frozen manifest
  `evaluation/reports/ocelot_independent_learning_worker_cases_20261219.json`
  (disjoint independent validation outcomes, no expected surface/role labels
  or teacher corrections), experiment
  `scripts/ocelot_independent_learning_worker_experiment.py`, report
  `evaluation/reports/ocelot_independent_learning_worker_20261219.json`, and
  scoped tests `tests/test_ocelot_independent_learning_worker.py`. The trial
  runs every worker invocation as a child process on disposable state:
  gap → discriminating observation request → independent outcome
  fulfillment → two-outcome proposal/staged lesson → graph-minted replay
  request → disposable checkpoint fork validation from independent outcomes →
  adoption → materialized attributed Proposition/query reply → restart →
  fresh query; shuffled and conflicting evidence rejection; fault injection
  during intake, save, durable pending replay and replay-witness save;
  duplicate replay after restart with zero graph-projection growth;
  concurrent-launch exclusion; bounded idle and storage-limit fail-closed;
  STOP and corrupted-checkpoint/commit fail-closed; verified rollback of
  materialized effects; sealed cue-category outcome regression and frozen
  parent negative control. Zero TeacherRequest/TeacherEvidence/HostAction
  nodes and zero Qwen/model calls are recorded across the arms.

Reproduce the readiness trial and scoped checks:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_worker_experiment.py \
  --output evaluation/reports/ocelot_independent_learning_worker_20261219.json
PYTHONPATH=runners/dsl/python:. pytest -q \
  tests/test_ocelot_independent_learning_worker.py
```

The report carries full source hashes and per-scenario evidence; the scoped
tests verify the frozen manifest/seed/report hashes and run a compact live
worker smoke on a fresh disposable state. Prior cue-category report/manifest
hashes are recorded in the report and remain unchanged.

### Operator runbook (isolated state only)

The state directory is created/used as mode `0700` (subdirs `0700`, files
`0600`, all state writes with `UMask=077` in the unit). Default state path is
`${OCELOT_WORKER_STATE:-~/.local/state/ocelot-independent-worker}`; always
pass `--state` explicitly for supervised trials. **Never point `--state` at
the production daemon checkpoint directory or the Qwen worker state.**

```bash
STATE="$HOME/.local/state/ocelot-independent-worker-trial"

# 1. Initialize a disposable/supervised state (seed-booted Rust graph).
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_independent_worker.py init --state "$STATE"

# 2. Real passive intake path from a local producer (fsynced JSONL append):
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_local_evidence_append.py --state "$STATE" \
    --events local_evidence.jsonl \
    --producer local-dialogue-producer --source local-dialogue-log.v1

# 3. Bounded manual run (one durable batch) or supervised loop:
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_independent_worker.py run --state "$STATE" --once
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_independent_worker.py run --state "$STATE" --interval 5

# 4. Status/health (verifies commit hash and optionally checkpoint load):
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_independent_worker.py status --state "$STATE" --verify-load
# live heartbeat/status/counters: cat "$STATE/health.json"
# emitted requests/replies:     tail -f "$STATE/outbox/"*.jsonl

# 5. Fault-closed operator STOP and explicit resume:
touch "$STATE/STOP"
# worker now exits 4 stopped_by_flag and refuses all writes/consumption
rm -f "$STATE/STOP"

# 6. Verified rollback to a retained snapshot generation (lease required, no STOP):
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_independent_worker.py rollback --state "$STATE" \
    --to-generation 1 --reason "supervised rollback review"

# 7. User systemd unit (reviewed supervised soak only; NOT enabled here):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-independent-worker.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user start ocelot-independent-worker
systemctl --user status ocelot-independent-worker
journalctl --user -u ocelot-independent-worker -f
# stop gracefully (SIGTERM; existing commits are already atomic):
systemctl --user stop ocelot-independent-worker
```

State layout: `commit.json` (atomic cursor+checkpoint+ledger+counters
manifest), `checkpoints/gen-NNNNNN.save` (bounded retained snapshots),
`history/commit-gen-*.json` (bounded previous manifests), `inbox/evidence.jsonl`
+ `inbox/rejected.jsonl`, `outbox/observation_requests.jsonl` +
`outbox/replies.jsonl`, `worker.lock` / `lease.json`, `STOP`, `health.json`.
Example evidence record:

```json
{
  "schema": "ocelot.local_evidence.v1",
  "event_key": "worker_ev_out_worker_train_assert_1",
  "kind": "outcome",
  "provenance": {
    "producer": "local-observable-outcome-producer",
    "source": "local-observable-outcome-log.v1:worker_train_assert_1",
    "observed_at": "2026-12-19T10:00:00Z",
    "payload_sha256": "<sha256 of canonical payload>"
  },
  "payload": {
    "event_id": "train_oe_assert_1",
    "outcome_kind": "public_delivery",
    "actor_surface": "guards",
    "claim_content": "harbor calm",
    "session_id": "worker_train_assert_1"
  }
}
```

Kinds are `turn` (`text`, `speaker`, `session_id`), `outcome`
(`event_id`, `outcome_kind`, `actor_surface`, `claim_content`,
`session_id`), and `validation_case` (`case_id`, `target_cue`,
`session_id`, `statements`, `query`, `query_session_id`, `outcome`); no
expected answer label or teacher record is part of the validation schema.
Validation checks required fields, explicit provenance and supplied digests;
extra fields are ignored by the current schema check, so producers should
follow this fixed contract and not rely on ignored fields.

### Outstanding limitations and exact next steps for supervised soak

Known limits (also recorded in the report): the worker/seed covers the
cue-category attribution shape and its bounded wording family, not open
domain grammar; validation outcomes are producer-supplied independent
observable events, so a malicious producer can still fabricate an outcome;
ledger dedup retains the latest `--max-ledger-keys` (default 4096) and
snapshots retain `--max-snapshots` (default 8) — older replay or over-ceiling
size fails closed and needs operator rotation/review; outbox/rejected logs
are append-only history and are not rolled back; rolling back to a
pre-adoption snapshot that still contains pending graph work can resume that
pending work if restarted (use the baseline or keep STOP/review); the sealed
regression evaluated only the prior frozen cue-category outcome subset (16
cases) plus its frozen parent control, not the full 95-case panel or the
8,000+ migrated suite; crash tests use injected `os._exit` points and local
fsync/rename ordering, not hardware power-cut testing.

Exact next steps for a supervised soak (no production rollout in this
change):

1. Review the report `all_checks_pass`, every check detail and the source
   hashes; confirm the frozen 16-case outcome regression passed learned
   16/16 and the frozen parent answered 0 positives, and all fault/STOP/
   corruption/rollback checks are true.
2. On a disposable/supervised state path (`$STATE` above), connect one real
   local producer through `scripts/ocelot_local_evidence_append.py` using
   the fixed schema and explicit producer/source provenance; confirm a real
   local outcome event (not a test fixture) creates a graph gap request,
   fulfils the observation request, and produces a pending replay request.
3. With `--interval 5 --max-nodes ... --max-checkpoint-bytes ...` (keep the
   defaults unless reviewed), run a bounded soak (e.g. start the user unit or
   `run --max-cycles N`), checking `status --verify-load`, `health.json`,
   `outbox/observation_requests.jsonl`, `outbox/replies.jsonl`, and node/
   checkpoint size growth. Verify idle cycles add zero nodes and no commits.
4. Feed duplicate evidence, a shuffled outcome, a conflicting outcome and a
   STOP flag in the soak; verify counts, no binding on rejects, and no cursor
   move under STOP. Verify rollback to the baseline snapshot generation with
   `status`/`rollback` and that consumed evidence is not replayed after
   restart.
5. Only after human review: decide whether to copy/enable
   `deploy/ocelot-independent-worker.service` for the reviewed isolated state,
   and separately whether any production promotion is warranted. Keep the
   Qwen worker STOP and existing production checkpoints untouched until that
   separate decision.

## Local conversation/signal bridge and graph-native intake — 19 December 2026

This rung connects ongoing local conversations, explicit corrections,
independently observable action outcomes, failed predictions and unresolved
concerns to the independent learner through a deployable read-only bridge and
new graph-native seed rules. No live daemon, live worker state, service unit,
checkpoint or Qwen worker STOP was touched in development/testing.

### What is deployed (files)
- `scripts/ocelot_local_signal_bridge.py` — mechanical read-only bridge. It
  reads daemon atomic `~/.local/state/jabberwock-local-qwen/chat_history.json`
  (no restart), structured local signal files, and optionally loopback-only
  `GET http://127.0.0.1:8788/api/self_concerns`, then appends
  `ocelot.local_evidence.v1` rows to the worker inbox through the locked
  fsynced append helper. It never mutates daemon state/checkpoints/sockets and
  never reads worker replies/outbox back as evidence.
- `scripts/ocelot_local_evidence_append.py` — now serialises producers with
  `flock` on `<STATE>/inbox/append.lock` and refuses writes under
  `<STATE>/STOP`.
- `domains/local_signal_learning.py` — mechanical projection of validated
  evidence into substrate nodes (no decisions, no Python rule engine).
- `seeds/local_conversation_signal_learning.json` (emitted by
  `tools/build_local_conversation_signal_seed.py`) — graph-native rules:
  prediction minting from observations; correction→prediction residual;
  unlinked correction→unresolved concern; unresolved-concern pursuit;
  graph-issued `LocalDiscriminatingObservationRequest`; explicit-target
  independent-outcome confirmation vs failure residual; request fulfilment;
  missing observed value stays pending; semantic-key dedup; resolved/duplicate
  concern retirement; prior verification/acquisition controls unchanged.
- `scripts/ocelot_independent_worker.py` — new evidence kinds `correction` and
  `concern`, optional explicit target fields on `turn`/`outcome`, outbox
  `outbox/discriminating_requests.jsonl` (bounded by `--max-outbox-bytes`),
  bounded health/model counts, and an isolated `migrate` subcommand for clean
  gen1 state.
- `deploy/ocelot-local-signal-bridge.service` + `.timer` — user timer (10 s)
  running the one-shot bridge with `UMask=0077`, `NoNewPrivileges=yes`,
  cutoff `1797627239`, loopback daemon URL, and explicit read-only daemon
  state path.

### Producer interfaces
Evidence schema remains `ocelot.local_evidence.v1`; kinds are `turn`
(observation), `correction` (explicit structured correction), `concern`
(unresolved-concern snapshot), `outcome` (independently observable outcome),
and `validation_case` (held-out validation, stored separately and never
projected as observation/outcome/training).

Structured signal files use `ocelot.local_signal.v1` objects in `.json` or
`.jsonl` under `~/.local/state/jabberwock-local-qwen/local-signals/` (read-only
to the bridge):

```json
{
  "schema": "ocelot.local_signal.v1",
  "kind": "correction",
  "provenance": {
    "producer": "local-producer-id",
    "source": "producer-log:entry-42",
    "observed_at_epoch": 1797627250
  },
  "payload": {
    "correction_id": "corr:42",
    "correction_text": "explicit correction text",
    "session_id": "isolated-session-id",
    "explicit_source": "explicit_local_flag",
    "target_source_id": "chat_turn:<stable-turn-digest>"
  }
}
```

Required payload fields: `turn` = `text`, `speaker`, `session_id`; `correction`
= `correction_id`, `correction_text`, `session_id`, `explicit_source` (optional
`target_source_id`, `target_utterance`); `concern` = `concern_id`,
`concern_kind`, `content`, `status`, `session_id` (optional
`target_source_id`); `outcome` = `event_id`, `outcome_kind`, `actor_surface`,
`claim_content`, `session_id` (optional `target_source_id`,
`target_prediction_key`, `target_concern_key`, `observed_prediction_value`);
`validation_case` keeps the existing worker validation schema. Missing
observed values or missing explicit target keys leave a case pending; ordinary
chat text is never converted into truth or an outcome.

Cutoff is unix `1797627239` exclusive. Only `chat_history` turns with
`ts > 1797627239` are read; agent updates (`[self-improvement update]`,
`speaker=agent`, internal narration markers) are skipped; stable source
identity is sha256 of the daemon-preserved fields `(text, reply, heard, ts)`,
so rotation/merge dropping `turn_id`/`reply_from` cannot duplicate evidence.
Because `chat_history.json` has no reliable session id, every turn is isolated
as `chat_turn:<digest>` (no invented cross-session context). Daemon replies are
never ingested as evidence or ground truth. Structured signals require both an
explicit observation timestamp > cutoff and file mtime > cutoff (no stale
backfill). The daemon HTTP baseline prevents pre-existing unmatched concerns
from being backfilled; only fresh post-cutoff matched/new/changed/disappeared
concerns are emitted. The bridge ledger is bounded (`--max-ledger-keys`,
default 4096), writes state atomically in `<STATE>/bridge/state.json` without
raw text, respects `<STATE>/STOP`, and bounds events per run
(`--max-events-per-run`), text size (`--max-text-chars`), and inbox bytes.

### Exact deployment and migration steps
Run after reviewing the trial report; these steps are for the human deployment
decision (not executed during development):

```bash
STATE="$HOME/.local/state/ocelot-independent-worker"

# 1. Stop the enabled worker gracefully (commits are already atomic).
systemctl --user stop ocelot-independent-worker

# 2. Verify clean gen1 state (baseline checkpoint, empty cursor/ledger).
PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_independent_worker.py \
  status --state "$STATE" --verify-load

# 3. Isolated migration of clean gen1 state (idempotent; refuses non-clean
#    state without --allow-nonclean; preserves cursor/ledger/counters and
#    verifies the new checkpoint loads; refuses under STOP).
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_independent_worker.py migrate --state "$STATE"

# 4. Start the worker and verify migration.
systemctl --user start ocelot-independent-worker
PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_independent_worker.py \
  status --state "$STATE" --verify-load

# 5. Optional producer signal directory (read-only to the bridge).
mkdir -p ~/.local/state/jabberwock-local-qwen/local-signals

# 6. Install/start the read-only bridge timer.
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-local-signal-bridge.service \
   deploy/ocelot-local-signal-bridge.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ocelot-local-signal-bridge.timer
systemctl --user list-timers ocelot-local-signal-bridge.timer

# 7. Inspect one bounded bridge run / health / outbox.
PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_local_signal_bridge.py \
  run --worker-state "$STATE" \
  --daemon-state ~/.local/state/jabberwock-local-qwen \
  --signals-dir ~/.local/state/jabberwock-local-qwen/local-signals \
  --daemon-url http://127.0.0.1:8788 --cutoff 1797627239
tail -f "$STATE/outbox/discriminating_requests.jsonl"

# Fail-closed halt / resume and rollback remain the worker's own controls:
touch "$STATE/STOP"    # bridge and worker refuse writes/consumption
rm -f "$STATE/STOP"
PYTHONPATH=runners/dsl/python:. python3 scripts/ocelot_independent_worker.py \
  rollback --state "$STATE" --to-generation <N> --reason "reviewed rollback"
```

### Tests, scoped regressions and machine-readable evidence
Reproduce the isolated bridge/worker trial (disposable states and loopback
test HTTP server only; zero tokens/teacher/model/external-network calls):

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_independent_learning_local_signals_experiment.py \
  --output evaluation/reports/ocelot_independent_learning_local_signals_20261219.json
PYTHONPATH=runners/dsl/python:. pytest -q \
  tests/test_ocelot_independent_learning_local_signals.py
PYTHONPATH=runners/dsl/python:. pytest -q \
  tests/test_ocelot_independent_learning_worker.py \
  tests/test_ocelot_independent_learning_cue_category.py
```

The trial covers: disposable source + worker + bridge live append path; cutoff
exclusive/no backfill; agent-update skip; per-turn session isolation; privacy
(no raw text in summary/bridge state); rotation/merge/ID-drop overlap and
restart dedup; explicit correction→residual→discriminating request; independent
outcome confirmation/mismatch and missing-value pending; unlinked correction
concern; unresolved-concern dedup/retirement and targeted outcome fulfilment;
held-out validation stored separately; daemon read-only HTTP baseline,
matched/new/resolved/disappeared concerns and non-loopback refusal; clean gen1
migration; STOP; quotas; concurrent producer lock; source/unit audit.

Known limits: chat_history has no reliable session id (per-turn isolation, not
conversation continuity); daemon `/api/self_concerns` carries no creation
timestamp (baseline + post-cutoff turn matching is the no-backfill rule);
corrections/concerns never assert truth without an explicit targeted
independent outcome; a malicious local producer can still fabricate a labelled
outcome; bridge ledger pruning is bounded (worker event-key ledger is the
second dedup layer); only loopback `GET /api/self_concerns` is read from the
daemon, with no retry loop when the daemon is busy/unreachable; outbox logs are
append-only and not rolled back. No production rollout or live state change is
implied by this rung; prior worker readiness controls and bounded acquisition
remain unchanged.
