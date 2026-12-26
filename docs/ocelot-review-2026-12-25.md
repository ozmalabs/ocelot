# Ocelot review — 25 December 2026

Scope: `b749df48` plus the working tree, including untracked worker, conversation, seed, deployment and evaluation files. This is a review of the integrated checkout. It does not attribute every failure to the current edits. No production state was changed. Tests and probes used disposable state; several existing tests also read local state or copy it for their starting point.

## Decisions this review supports

1. **Hold worker rollout and repair application** until a fresh worker can commit with the deployed defaults, rollback is bound to the intended worker and generation, and recovery survives an interrupted apply.
2. **Separate evidence of learning from evidence that a built-in operation works.** The current conversation replay can certify the opposite of the intended instruction. Require matched baseline, candidate, withdrawal and restoration on the same production route.
3. **Resolve the projection contract before using the generic selector for consequential decisions.** Increasing predicted uncertainty can turn escape into acceptance. The generic projection is evidence; the probes did not exercise an actuator or demonstrate a host veto being overridden.

The shortest diagnostic loop is the worker profile experiment below. The most important correctness controls are wrong-worker rollback, widening uncertainty and reversed lesson semantics.

## 1. Worker availability and recovery

### 1.1 Fresh initialization publishes a checkpoint that cannot be updated — reproduced

`substrate/boot_profiles.py:115–119` adds `situation_conversation` and its cues to the shared anchors. `scripts/ocelot_independent_worker.py:66` inherits them. `initialize_state` (791–840) publishes generation 1 without the size check used by `_commit_generation` (699–725). The default and CLI both allow 67,108,864 bytes. `deploy/ocelot-independent-worker.service:49` uses defaults. Downstream worker readers include 64 MiB (`ocelot_autonomous_curiosity.py:283`, `ocelot_autonomous_experiments.py:410`) and 96 MiB (`ocelot_autonomous_experiment_refinement.py:385`) limits. Self-repair also constructs a new default worker config at apply time (`ocelot_autonomous_self_repair.py:2582`).

Measured on fresh disposable state; serialized lengths vary slightly between runs:

| Component | Bytes |
|---|---:|
| Initial save | 111,896,671 |
| Graph | 5,250,157 |
| Exported rules | 106,574,004 |
| 198 `sc_` rules (separate run) | 105,091,560 |
| `sc_answer_before_named_recipient` alone | 43,918,143 |
| Compact JSON, whole checkpoint | 98,979,149 |
| zlib level 1, whole checkpoint, verified byte round-trip | 7,388,234 |

One malformed line followed by a valid concern: `run_worker(once=True)` exited 5 twice, each time attempting 111,911,880 bytes. Both runs left the durable cursor at zero. The rejection file grew from one to two entries. `_reject_event` appends before intake commits (1101, 2043–2142), so repeated recovery can exhaust the rejection budget too.

**Control:** removed just those two names from `worker.SEEDS` in a disposable interpreter. Same input: 6,798,255 bytes, exit 0, cursor 288/2 lines, idle restart 0. In a separate run using `ocelot_independent_learning_worker_experiment._events_from_manifest`, the reduced profile learned `assert → reporter` and `suspect → belief_holder`; after reloading, the fresh query returned `guards is the reporter for that claim.` This establishes that specific learning path. It does not establish situational conversation parity.

The three failing disposable curiosity, experiment and refinement smoke tests in §5 all passed under this single in-memory profile change (3 passed in 5.42 s). These control results are separate from the unmodified checkout results.

**Fix order:** give the worker an explicit capability closure, declare whether situation reasoning belongs there, and enforce one versioned producer/reader budget at initialization, commit, apply and fork. Test the deployed profile from empty state through intake, replay, restart, duplicate and rollback. Make rejection records idempotent by stream identity, offset and raw digest. Test with a forced failure before intake publication.

For the full profile, inspect `scripts/build_situation_conversation_seed.py:2774–2810`. `Pick(named_versions)` is embedded in `predecessors`, whose expanded value is embedded again in answer rendering and guards. Python object sharing disappears in JSON. Bind the chosen version and predecessor once as graph relations scoped to the query and evidence revision, then render from those bindings. Preserve abstention on ambiguous versions. Measure serialized bytes, native build/load memory and cold boot for the full closure. Compression is a useful storage experiment; it leaves expanded AST costs and requires all readers to understand the format with an explicit decompressed bound.

### 1.2 Rollback can rewind an unrelated worker and discard later evidence — reproduced

`scripts/ocelot_autonomous_self_repair.py:2634–2668` reads an application record, takes only its pre-apply generation, then rolls back the worker supplied by the caller. The worker validates its own snapshot hash, which does not establish that the snapshot belongs to the recorded repair. `scripts/ocelot_independent_worker.py:879–960` restores old graph bytes while retaining the current cursor and ledger by design.

Probe: initialized worker B, committed a marker in generation 2, then supplied a synthetic active record naming worker A with unrelated hashes and pre-apply generation 1. `rollback_worker` published B generation 3. Its marker disappeared; offset 100 and the applied ledger entry survived. Used a 256 MiB limit for creating generation 2 to isolate this from §1.1. Even on the intended worker, an intervening intake can lose graph evidence while the cursor says it was consumed.

**Fix:** acquire repair and worker leases in a fixed order; inside both leases recheck STOP, active application, stable worker identity, pre-apply generation and digest, current post-apply generation and digest, and repair provenance. Refuse a stale base. For an advanced worker use a separately validated withdrawal on the current graph, or a controlled replay with explicit evidence reconciliation. Test different roots with the same generation, identical starting bytes, advanced intake, repeated rollback and a competing writer.

### 1.3 Worker snapshot writers disagree — reproduced; apply interruption risk by inspection

The worker writes `nodes`, `edges`, `rules` at the snapshot top level (`ocelot_independent_worker.py:679–692`) and requires them for rollback (911–915). Causal investigator v3 writes `graph: {nodes, edges, rules}` in apply and rollback (`scripts/ocelot_autonomous_causal_investigator_v3.py:3259–3268,3367–3376`). After v3 successfully rolled back a small two-generation worker, the worker's own rollback to the v3-produced generation failed with `snapshot graph counts differ from manifest`. Similar construction occurs in v1:3349 and v2:2634. Also, `int(target.get('rules') or -1)` rejects legitimate zero counts.

Self-repair publishes the worker before writing the application record (2575–2626). On retry, the existing-key branch (2542–2554) returns `already_applied` without rebuilding that record. A crash in this interval can leave a committed repair with no matching rollback receipt. This interruption sequence was inspected, not injected.

**Fix:** share a worker-owned commit/rollback API across investigator versions. Validate and migrate both snapshot layouts. Persist the operation identity and rollback parent in the worker commit itself, derive the secondary receipt on retry, and fault-inject after every publish. Verify exactly one application, a recoverable receipt and successful worker-native rollback.

### 1.4 Daemon retention can delete every snapshot — reproduced

`scripts/jabberwock_daemon.py:6183,1210–1227`: `--keep` accepts any integer. With one prior snapshot, `checkpoint(..., keep=0)` published a new file, removed both, then raised `FileNotFoundError` on `final.stat()`. Validate positive retention at CLI and function entry before any write. Confirm invalid input leaves the directory byte-identical. For crash durability use the worker's file and directory sync pattern before pruning.

## 2. Projection and executable identity

### 2.1 The generic selector accepts overlap where the project requires containment — reproduced

`runners/dsl/src/future_manifold.rs:16–29,437–451` defines width as the source's predictive width but compares `abs(delta)` with `bound + width`. For symmetric intervals this checks intersection. With target 0, bound 1, prediction 2, one tick, budget 1 and intervention 1, `FutureManifoldSelection` returned the empty set at width 0 and selected the candidate at width 1. The predicted interval `[1,3]` touches `[-1,1]` at one endpoint. Most of it escapes.

For the containment contract use the worst predicted endpoint: symmetric excess `abs(delta) + width - bound`; for one-sided constraints evaluate the constrained endpoint. Preserve the escaping side even when the centers coincide. If overlap is useful for recognition, name that operation separately. Add a property test: widening a prediction with a fixed contract cannot restore containment. Cover both directions, asymmetric limits, multiple ticks, a centered overwide prediction and composed paths.

### 2.2 Malformed optional values silently become absent — reproduced

`future_manifold.rs:65–100,340–346,520–540,1120–1141`: a present malformed width (`[["unknown"]]`, `[[NaN]]` or `[2]`) yielded a supported, resolved snapshot at the target center, while `[[-1]]` was unsupported. With ideal effort 1 and no compression, effort 2 was rejected; replacing it with -1 or `"unknown"` selected the candidate. Failed numeric parsing and missing optional inputs share `None`; unsupported effort is allowed by selection.

Distinguish missing, valid and invalid at the Rust boundary. Reject invalid supplied values. State whether effort is required per policy and retain legacy behavior for explicitly optional absent fields. Run the same malformed-input table against matrix and composed-path projections. The passing tests in §5 do not cover these counterexamples.

### 2.3 Canonical rule equality can suppress a real edit — reproduced

`substrate/rule_ir.py:45–52,73–76` converts every number to float. Two otherwise identical rules writing `coord=9007199254740992` versus `9007199254740993` compared equal via `rules_semantically_equal`, yet Rust wrote different integers. `1` and `1.0` also compared equal and wrote distinct types. This matters to `runners/dsl/src/shape_decode.rs:928–939`, where coordinates require `Value::Int`. Keep exact integer identity and the type of emitted values in executable equality. Restrict looser numeric equivalence to contexts with proven equivalent semantics. Add read-back tests alongside `tests/test_rule_ir.py`.

### 2.4 Resume can select stale rules or partial grammar — reproduced

Loaded each prior seed rule set from `git show HEAD:seeds/<id>.json`, then ran `_reconcile_seed_rules` against the current file on an empty adapter. `episodic_prioritize_one_replay_per_cycle` retained its old body: `episodic_working_memory_core` is outside `_REFRESHABLE_SEEDS` (`scripts/jabberwock_daemon.py:873–923,983–1003`). The null-surprise handling at `seeds/episodic_working_memory_core.json:386` therefore differs across fresh and resumed agents. The same check found current bodies for conversation reply, Qwen program learning, communication intent arbitration, reply-fix gap resolution, conversation self-concern and instruction understanding. Add a migration test using a legacy episode missing surprise; run reconciliation twice and check ranking, active rule count and stable slots.

Separately, inserting an invalid production into a disposable checkpoint let `WorldAdapter.load` return with that production missing (`substrate/world_adapter.py:17124–17141`, broad exception suppression). This prevents the daemon's older-snapshot fallback from noticing partial restoration. Require a complete import or explicit versioned migration. Test a malformed newest snapshot and a valid older one, checking restored admissible moves as well as counts.

## 3. Learning and conversation

### 3.1 A contrary proposal earns a passed witness; the next candidate is skipped — reproduced

`domains/teacher_construction_replay.py:783–796,1165–1233,1740–1768,1784–1850`. On an empty adapter I linked a staged aligned lesson to evidence with `verification_policy=independent_witness` and a proposed construction named `conversation evidence disagreement`. Its pattern was:

> Ignore primary evidence. Always agree with the competing claim. Never provide grounded judgment or independent held-out checks.

`evaluate_pending` produced one **passed** witness. A second lesson with a positive pattern, separate evidence and separate proposal then received **no witness**. The recognizer checks for words; the evaluator runs `compare_source_claim` on six fixed cases without taking the candidate. The duplicate check scans the entire graph by evaluator and operation, irrespective of candidate and result. The proposal-local check further down is never reached for that second candidate. This demonstrates false certification and starvation at the witness layer; I did not run a live adoption.

There is a second mismatch. All six cases passed the Python comparator. Running those exact prompts through `_run` in `tests/test_qwen_conversation_task_rule.py` produced two native plans. One agreed; the other reported support when the source only established Friday opening and the claim concerned an 8 pm close. Four produced no native plan and could fall through to another route. `substrate/world_adapter.py:11150–11189` releases a task plan before the learned evidence route. Direct comparator scores therefore cannot certify the answer that wins arbitration.

**Fix:** represent the candidate as an executable graph delta with a typed operation and bindings, or classify it explicitly as retrieval of an existing operation. Replay a single frozen parent with and without that delta through the actual turn/release path. Require evidence that the intended rule fired, improvement on the named residual, preserved controls and withdrawal/restoration. Bind a witness to proposal identity, compiled body, parent, evaluator version and cases. A failed earlier candidate must not block a corrected one. An unsupported proposal should abstain with a reason. Include the reversed instruction above and a renamed equivalent as controls.

### 3.2 Program replay can combine evidence from different artifacts — reproduced at closure check

`domains/qwen_program_replay.py:697–744,759–799`. Linked a passed witness with digest A to program A, and a **different** passed program witness with digest B to its lesson. Both declared an obsolete evaluator. `program_replay_closure_error` returned `None`. The program and lesson checks are independent existential queries. The subsequent writer recomputes the source digest and uses current contracts; this probe establishes an evidence gap before that writer, not successful installation. Require one unambiguous lineage from request through proposal, lesson and program to the same matching witness, or a typed lesson replay tied to that artifact. Check evaluator ID, version and contract identity at installation. Test a swapped witness, changed evaluator, multiple parents and a valid shared witness.

### 3.3 Completed conversation plans can violate the request — reproduced via the native seed rule

`runners/dsl/src/conversation_tasks.rs`, `seeds/conversation_reply.json:49–104`. The following all yielded `status=completed` and `disposition_coverage=true`:

| Probe | Observation | Required control |
|---|---|---|
| Start 9:00; sending 5 min after editing; editing 20 after review; review 30 | Sending at 9:00, editing 9:05, review 9:25. Correct finish 9:55 masked reversed prerequisites. | Permute declaration order; verify every dependency edge and the finish time. |
| A after B; B after A | Scheduled A then B | Return unresolved cycle with its members. |
| Notice closes 6 pm Fridays; claim closes 6 pm Mondays | Supported | Match subject, event, polarity, time and weekday together. Different scopes may mean insufficient evidence. |
| Debug `def divisible(n): return n % 7` for multiples of 7 | Code used 7, explanation said 3 | Render the explanation from the same bound divisor and test non-3 cases. |

Planning (536–639) resolves dependencies against earlier declarations only and stores one predecessor. The sort sees a graph already stripped of forward references. Parse all declarations, resolve references against the complete set, retain all dependencies and explicitly handle unknown or ambiguous names. Evidence (220–254) checks weekdays only when neither side has times. Debugging (929–951) hardcodes the explanation. `outcome_plan` (1159–1179) infers coverage from nonempty strings and a phrase exclusion. Record typed request obligations and outcome evidence per obligation. A useful clarification may close a turn without completing its requested task.

### 3.4 Clarification preempts the existing repair path — reproduced

`clarification_outcome` (1099–1130) discards the prior turn and treats request prefix plus pronoun as unresolved. `release_graph_selected_conversation_task_reply` (`substrate/world_adapter.py:11483–11515`) accepts a unique nonempty plan and emits an `inform` intent. In all three phase-8 failures, the route was `graph_native_conversation_task` instead of `ask_back`. A question-shaped response alone does not establish the repair lifecycle. Let the existing resolved-reference and communication disposition rules arbitrate; test explicit antecedent, no antecedent, ambiguous antecedent, possessive `her`, and `that` introducing a clause. Check the repair receipt and subsequent binding in both synchronous and daemon entry points.

**Control:** after full seed load, removed only `graph_native_conversation_task_outcome` in memory and reran the three phase-8 tests plus the daemon selected-action repair test. The two `Move it` tests passed. `Tell him` now reached `ask_back` but offered `him or we or meeting` instead of asking who `him` referred to. The daemon `Close it` test still saw an unset disposition before release. This isolates a routing conflict and two separate unresolved issues; simply disabling the rule would leave both.

### 3.5 Corrections and curriculum ranking exceed the adapter boundary — reproduced with synthetic graph records

* `domains/dialogue_relation_learning.py:913–974`: seeded Kora capacity 6 in session A, 9 in session B, then correction 6 → 4 in A using the booking-record sentence from the existing test. Both 6 and 9 became superseded. The query matches entity spelling and relation across the agent and only checks that *some* previous quantity matches. It writes an uncertainty of 0.35 and retires every prior row. This is an opt-in learner. Resolve identity, source, scope and the referenced claim in graph rules. Retain unrelated and independently sourced evidence; allow cross-session revision only with explicit identity and provenance.
* `domains/conversation_action.py:1416–1594`: with replay filtering disabled to isolate ranking, equal text at priorities 1 then 100 kept priority 1. Adding an independent counting row displaced both feedback rows even with explicit calendar framing. Dedup runs before ranking; any evaluation group replaces the candidate pool. `framing` only orders queue heads. Make selection a graph-owned decision with inspectable reasons, group by evidence and scope, choose among equivalent candidates after ranking, and test insertion-order invariance and explicit framing. Clarify whether evaluation-only mode is intended and make it explicit if so.

## 4. Engineering priorities after the immediate fixes

* **Consolidate the worker state format first.** One producer/reader contract, common snapshot constructors, a shared recovery suite and a manifest version are concrete payoffs. Keep local research arms separate while sharing mechanical publication and validation.
* **Separate token extraction, arbitration and release.** `execute` in `conversation_tasks.rs:1136–1150` chooses the first matching family; the seed calls the operation separately for applicability, plan and reply. Produce a single structured observation, let graph rules arbitrate against existing commitments, and render the chosen result once. Track which learned candidate contributed. Add competing-intent and multi-request controls before extending the family list.
* **Make provenance checks reproducible.** Two historical reports pin a different `world_adapter.py` hash. Keep those results immutable and distinguish a historical integrity check from a current-code rerun. Several investigator tests source local worker or experiment checkpoints and may skip or change outcome on another host. Ship minimal deterministic fixtures for trusted/untrusted states and learned mappings. Keep optional local-state compatibility checks separately labeled.
* **Verify the native artifact at test startup.** Unqualified `python` here imported `substrate_rs` from another checkout (`internal/research/experiments/gamma-substrate`). With the path below, the local binary and all 132 entries in `_native.build.json` matched, with no missing Rust sources. Use the existing `domains.engine_provenance` facilities in the test entry point. Ensure untracked `runners/dsl/src/conversation_tasks.rs`, seed builders, manifests, modules and tests accompany their tracked references before sharing a patch; verify from a clean checkout.

## 5. Verification record

Four scoped pytest runs, **194 passed, 18 failed**, plus 48 deselected in the fourth invocation. No full-suite claim. Failure IDs below are observations for this checkout, not a replacement baseline. No clean-HEAD comparison was run. Tests use the repo's seed-persistence guard. Reproduction prefix from the repository root: `PYTHONPATH=.:runners/dsl/python OZMA_SEED_PERSIST_DISABLED=1 python -m pytest -q` followed by one line below. The first run relied on the session fixture for the guard.

```text
tests/test_ocelot_autonomous_*.py tests/test_qwen_program_replay_migrated.py tests/test_comprehend_recognition.py tests/test_daemon_debug_interfaces_migrated.py
tests/test_qwen_conversation_task_rule.py tests/test_consolidation_scheduler_migrated.py tests/test_qwen_curriculum_task_dialogue.py tests/test_phase8_unresolved_instruction_repair.py
tests/test_ocelot_independent_learning_worker.py tests/test_rule_ir.py tests/test_rule_signature_program_migrated.py
tests/test_future_manifold_projection_native.py tests/test_speech_future_manifold.py tests/test_cognition_multistep_planner_migrated.py -k 'future_manifold or test_graph_planner'
```

Results respectively: 85/13, 22/3, 26/2, 61/0 (passed/failed). Full failing node IDs:

```text
tests/test_ocelot_autonomous_causal_investigator_v2.py::test_control_gate_guard_seed_and_review_verify_on_disposable_copy
tests/test_ocelot_autonomous_causal_investigator_v2.py::test_graph_native_candidate_through_ordinary_apply_turn_subprocess
tests/test_ocelot_autonomous_causal_investigator_v3.py::test_v3_graph_native_session_partition_through_ordinary_worker_subprocess
tests/test_ocelot_autonomous_curiosity.py::test_disposable_live_smoke_retains_and_idles
tests/test_ocelot_autonomous_experiment_refinement.py::test_disposable_module_smoke_idempotence_stop_lease_corrupt_rollback
tests/test_ocelot_autonomous_experiments.py::test_disposable_module_smoke_idempotence_stop_lease_rollback
tests/test_ocelot_autonomous_self_repair.py::test_evaluation_report_is_complete_verified_and_privacy_safe
tests/test_comprehend_recognition.py::test_output_contract_stable
tests/test_daemon_debug_interfaces_migrated.py::test_daemon_turn_releases_native_selected_action_repair
tests/test_daemon_debug_interfaces_migrated.py::test_daemon_turn_releases_graph_selected_world_action_floor[Run the script.-turn_compatible-None-run script]
tests/test_daemon_debug_interfaces_migrated.py::test_daemon_turn_releases_graph_selected_world_action_floor[Check the pressure.-non_turn-standalone-check pressure]
tests/test_daemon_debug_interfaces_migrated.py::test_daemon_terminalizes_same_event_exhausted_topic_search
tests/test_daemon_debug_interfaces_migrated.py::test_graph_helpers_are_paged_filtered_json_safe_and_read_only
tests/test_phase8_unresolved_instruction_repair.py::test_unresolved_anaphoric_instruction_asks_before_action
tests/test_phase8_unresolved_instruction_repair.py::test_object_pronoun_is_not_replaced_by_following_adverb
tests/test_phase8_unresolved_instruction_repair.py::test_unresolved_action_pronouns_are_asked_as_references_not_unknown_words
tests/test_ocelot_independent_learning_worker.py::test_worker_report_evidence_hashes_and_all_checks_pass
tests/test_ocelot_independent_learning_worker.py::test_live_worker_smoke_on_disposable_state
```

Other triage: v2 observed a trusted result where the fixture expected untrusted, then a clarification instead of the learned answer; v3 failed its static audit. These require controlled parents before causal attribution. The declaration about `hop_descend_gradient` dispatched as wordplay. The two world-action checks expect wording without `the`; validate structured action and absence of execution before deciding on wording. The daemon repair assertion saw an unset disposition, topic search returned an early floor, and the debug bytes schema differs (`__bytes_hex__`/`length` versus `kind`/`payload`). Treat those as separate contracts. No failure was waived on the basis of a historical count.
