# Ocelot review validation, 26 December 2026

**Keep rollout on hold.** The reduced independent worker learns, answers after a restart and stays below its default checkpoint limit. The full conversation profile requires 139.09 MiB for one checkpoint. The typed source-comparison proposal produced no verified improvement on any of six inputs. Five historical report checks reject the changed source tree. Fourteen action and five instruction tests also fail on the earlier Jabberwock code, the integrated review and the validation tree.

I measured the review tree at `011ff667`, independently of the coding branch. The starting point was `b749df48` plus the uncommitted review implementation. The integration includes `f0cb8e84` from `main` and `65754760` from `jabberwock-grounded-conversation`, joined at `e0b117fe`. The planner fixes landed in `8c28aaca`. The checkpoint precision fix and final library landed in `002b3c96`. The last fix in `011ff667` changed only the worker script and its tests. See the [original findings](ocelot-review-2026-12-25.md), [implementation DAG](ocelot-review-implementation-dag.md) and [machine-readable results](../evaluation/reports/ocelot_review_validation_20261226.json).

The results file records the selected test IDs by outcome, the 48 IDs excluded by the original filter, timings, the original 18 failures and their current IDs, the Rust test names, command arguments, changed file digests, synthetic replay inputs and actual replies in each arm. Groups overlap. Counts are per invocation. No full-suite, live compatibility, rollout or long-term reliability claim follows from these runs. I used disposable homes, checkpoints and a loopback test fixture. I did not start a deployed service, contact a model, apply a live repair or change user state.

## Engine and checkout

The starting extension preceded edits to the Rust sources. I checked formatting, ran the release workflow, and checked the loaded library in each measuring process. The first rebuilt run exposed a planner regression for dimensionless per-row effort and a malformed-matrix fallback into motor projection. After those fixes I rebuilt the library and regenerated the build record using the same workflow. The first build took 602.902 s. The planner and precision rebuilds took 95.468 s and 94.606 s. Cargo emitted warnings. The final targeted Rust invocation passed 39 tests, with 907 filtered, in 24.015 s including compilation. That count covers 28 manifold tests and 11 conversation tests. The curriculum selector was exercised through the native tool in Python.

Two additional tests in [ocelot_tool_dispatch.rs](../runners/dsl/tests/ocelot_tool_dispatch.rs) call the public registry directly. Both passed with default features off (33.646 s) and with `python` enabled (40.006 s), including compilation. In both configurations the selector projected all three IDs, excluded the ineligible candidate and chose the higher-priority duplicate. Match, plan and reply agreed on a cycle requiring clarification. The dispatcher tests introduced in `42b4ca41` ran at `002b3c96` with the same 133 engine inputs.

```bash
rustfmt --edition 2021 --config skip_children=true,reorder_modules=false,reorder_imports=false --check runners/dsl/src/{conversation_tasks,curriculum,future_manifold,lib,tools}.rs
CARGO_BUILD_JOBS=2 PYTHONPATH=.:runners/dsl/python OZMA_SEED_PERSIST_DISABLED=1 bash scripts/engine_build.sh
CARGO_BUILD_JOBS=1 bash scripts/engine_cargo_test.sh --lib -- --test-threads=1 future_manifold:: conversation_tasks:: curriculum::
CARGO_BUILD_JOBS=2 PYTHONPATH=.:runners/dsl/python OZMA_SEED_PERSIST_DISABLED=1 bash scripts/engine_build.sh --lib-only
rustfmt --edition 2021 --check runners/dsl/tests/ocelot_tool_dispatch.rs
CARGO_BUILD_JOBS=1 bash scripts/engine_cargo_test.sh --test ocelot_tool_dispatch -- --test-threads=1
CARGO_BUILD_JOBS=1 bash scripts/engine_cargo_test.sh --features python --test ocelot_tool_dispatch -- --test-threads=1
```

| Verified item | Value |
| --- | --- |
| Loaded in this checkout | `runners/dsl/python/substrate_rs/_native.abi3.so` |
| Library SHA-256 | `e6d2c874322d9829838ddff6cb535bb4f401be993041780efa09cc9815d3adaa` |
| Source fingerprint | `1b7424c325138200e870d9613fd90051a1dfe0a83047995bc5f3573642596453` |
| `_native.build.json` SHA-256 | `f87a240613416e956b8829434c0f99b45167fb4e0d232001ee1f958a9d3f4ddf` |
| Source check | 133 of 133 hashes match, `source_match=own`, empty `stale_rust` |

The default Python environment also resolved a library in another checkout. The explicit path and preflight matter. I repeated the file, loader and source checks in a clean detached worktree. All 1,013 starting paths and 31 curriculum JSON files were present. All 699 historical report and curriculum paths matched their input SHA-256 values. The 213 learner save files use 187 distinct Git LFS objects (3,262,169,931 unique bytes). Both local object and pointer checks passed. A sample re-fetched into an empty LFS store matched its original bytes.

## Scoped test results

| Invocation | Pass | Fail | Skip | Deselected | Pytest s |
| --- | --- | --- | --- | --- | --- |
| Engine provenance | 10 | 0 | 0 | 0 | 0.478 |
| Focused DAG (16 files) | 220 | 0 | 0 | 0 | 251.703 |
| §5 group 1, investigators, daemon and programs | 112 | 4 | 3 | 0 | 765.442 |
| §5 group 2, conversation and repair | 27 | 0 | 0 | 0 | 138.816 |
| §5 group 3, worker and rule IR | 29 | 1 | 0 | 0 | 20.079 |
| §5 group 4, native projection and planner | 64 | 0 | 0 | 48 | 57.09 |
| Checkpoint rule round-trip | 4 | 0 | 0 | 0 | 1.189 |
| Connected turns, history, corrections and reload | 61 | 0 | 0 | 0 | 220.551 |
| Action controls at `65754760` | 24 | 14 | 0 | 0 | 297.664 |
| Extra action controls at `e0b117fe` | 24 | 14 | 0 | 0 | 228.649 |
| Extra action controls after validation | 24 | 14 | 0 | 0 | 228.766 |
| Instruction controls at `65754760` | 26 | 5 | 0 | 0 | 325.389 |
| Instruction controls at `e0b117fe` | 26 | 5 | 0 | 0 | 248.939 |
| Instruction, comprehension and gap controls | 26 | 5 | 0 | 0 | 244.591 |
| Complete native projection, cognition and thought | 66 | 0 | 0 | 0 | 56.793 |
| Aperture and stress tests | 19 | 0 | 0 | 0 | 0.293 |

The four invocations from [review §5](ocelot-review-2026-12-25.md#5-verification-record) produced **232 passed, 5 failed, 3 skipped**, plus 48 deselected. Of the 18 original failed IDs, 16 now pass on disposable inputs, including the two investigator tests now parameterized by worker source. 2 still fail. The changes to original behavior and the additional failures are accounted for below.

| Current node corresponding to an original failure | Result |
| --- | --- |
| `tests/test_ocelot_autonomous_causal_investigator_v2.py::test_control_gate_guard_seed_and_review_verify_on_disposable_copy` | passed |
| `tests/test_ocelot_autonomous_causal_investigator_v2.py::test_graph_native_candidate_through_ordinary_apply_turn_subprocess[disposable]` | passed |
| `tests/test_ocelot_autonomous_causal_investigator_v3.py::test_v3_graph_native_session_partition_through_ordinary_worker_subprocess[disposable]` | passed |
| `tests/test_ocelot_autonomous_curiosity.py::test_disposable_live_smoke_retains_and_idles` | passed |
| `tests/test_ocelot_autonomous_experiment_refinement.py::test_disposable_module_smoke_idempotence_stop_lease_corrupt_rollback` | passed |
| `tests/test_ocelot_autonomous_experiments.py::test_disposable_module_smoke_idempotence_stop_lease_rollback` | passed |
| `tests/test_ocelot_autonomous_self_repair.py::test_evaluation_report_is_complete_verified_and_privacy_safe` | failed |
| `tests/test_comprehend_recognition.py::test_output_contract_stable` | passed |
| `tests/test_daemon_debug_interfaces_migrated.py::test_daemon_turn_releases_native_selected_action_repair` | passed |
| `tests/test_daemon_debug_interfaces_migrated.py::test_daemon_turn_releases_graph_selected_world_action_floor[Run the script.-turn_compatible-None-run script]` | passed |
| `tests/test_daemon_debug_interfaces_migrated.py::test_daemon_turn_releases_graph_selected_world_action_floor[Check the pressure.-non_turn-standalone-check pressure]` | passed |
| `tests/test_daemon_debug_interfaces_migrated.py::test_daemon_terminalizes_same_event_exhausted_topic_search` | passed |
| `tests/test_daemon_debug_interfaces_migrated.py::test_graph_helpers_are_paged_filtered_json_safe_and_read_only` | passed |
| `tests/test_phase8_unresolved_instruction_repair.py::test_unresolved_anaphoric_instruction_asks_before_action` | passed |
| `tests/test_phase8_unresolved_instruction_repair.py::test_object_pronoun_is_not_replaced_by_following_adverb` | passed |
| `tests/test_phase8_unresolved_instruction_repair.py::test_unresolved_action_pronouns_are_asked_as_references_not_unknown_words` | passed |
| `tests/test_ocelot_independent_learning_worker.py::test_worker_report_evidence_hashes_and_all_checks_pass` | failed |
| `tests/test_ocelot_independent_learning_worker.py::test_live_worker_smoke_on_disposable_state` | passed |

### Frozen evidence

All five failures in the four original invocations compare 19 December evidence with `011ff667`. The first mismatching file for each is shown below. I independently compared all source and prior-artifact entries in the tested sections, including entries after each assertion's first failure. The [JSON](../evaluation/reports/ocelot_review_validation_20261226.json) records the full old and new hashes. The original reports and source assertions remain intact. New disposable evidence cannot certify the historical runs against a different source tree.

| Failing test | First mismatch | Different / checked |
| --- | --- | --- |
| `tests/test_ocelot_autonomous_causal_investigator.py::test_existing_frozen_report_if_present_is_consistent_and_private` | `scripts/ocelot_autonomous_causal_investigator.py` | 1/12 |
| `tests/test_ocelot_autonomous_curiosity.py::test_report_schema_all_checks_sources_hashes_and_privacy` | `scripts/ocelot_independent_worker.py` | 1/18 |
| `tests/test_ocelot_autonomous_experiments.py::test_report_schema_sources_privacy_and_actual_results` | `scripts/ocelot_autonomous_self_repair.py` | 2/24 |
| `tests/test_ocelot_autonomous_self_repair.py::test_evaluation_report_is_complete_verified_and_privacy_safe` | `docs/features/OCELOT_AUTONOMOUS_SELF_REPAIR.md` | 7/20 |
| `tests/test_ocelot_independent_learning_worker.py::test_worker_report_evidence_hashes_and_all_checks_pass` | `runners/dsl/python/substrate_rs/_native.abi3.so` | 4/15 |

The only skips are the explicitly opt-in live checks below. The disposable graph-native arms use fixed prepopulated temporal mappings. They verify reuse, static audit, session partition and withdrawal under controlled inputs. They do not reproduce the operator's training history.

- `tests/test_ocelot_autonomous_causal_investigator_v2.py::test_control_gate_guard_live_compatibility`
- `tests/test_ocelot_autonomous_causal_investigator_v2.py::test_graph_native_candidate_through_ordinary_apply_turn_subprocess[live]`
- `tests/test_ocelot_autonomous_causal_investigator_v3.py::test_v3_graph_native_session_partition_through_ordinary_worker_subprocess[live]`

### Additional controls

I compared the same four files at three points. The 21 December Jabberwock commit `65754760` used its own source-matched native build with only the pytest preflight added. The integrated review tree `e0b117fe` used `Cargo.toml`, `future_manifold.rs`, the library and its build record from `002b3c96` to match the validation engine. All three passed the same 24 action tests and 26 instruction tests. The 19 failures below were also identical. This puts the failing cases before the review edits in this environment.

The action failures include part-of-speech and target parsing, deferred conditions, signal-only force and unresolved grounding. The instruction failures involve an unknown initial verb, gap filing and deduplication, handling `Read this: The sky is blue.` and routing a taught verb. The separate instruction comprehension file passed. The optional Wiktionary POS data was absent in all three runs. These results do not establish a common cause.

<details>
<summary>Additional failures, identical on all three trees</summary>

- `tests/test_action_evidence_and_defer.py::test_typed_speech_function_failure_is_not_a_generic_inability_statement`
- `tests/test_action_evidence_and_defer.py::test_continuation_adverb_is_not_mistaken_for_action_head`
- `tests/test_action_evidence_and_defer.py::test_polite_action_target_uses_object_head_after_noun_modifier`
- `tests/test_action_evidence_and_defer.py::test_action_target_grounding_composes_supported_head_and_modifiers`
- `tests/test_action_evidence_and_defer.py::test_connected_conversation_profile_grounds_sourced_objects_but_not_oov`
- `tests/test_action_evidence_and_defer.py::test_temporal_focus_emits_deferred_condition_evidence`
- `tests/test_action_evidence_and_defer.py::test_ambiguous_adjective_before_noun_preserves_the_noun_head`
- `tests/test_action_evidence_and_defer.py::test_until_temporal_connector_emits_neutral_deferred_condition_evidence`
- `tests/test_action_evidence_and_defer.py::test_unresolved_locative_reference_stays_distinct_from_no_world_perception`
- `tests/test_action_evidence_and_defer.py::test_deferred_instruction_goal_is_not_immediate_execution`
- `tests/test_action_evidence_and_defer.py::test_until_condition_defers_bound_goal_in_non_turn_instruction`
- `tests/test_action_evidence_and_defer.py::test_signal_only_imperatives_reach_native_instruction_route[Check the pressure.-check]`
- `tests/test_action_evidence_and_defer.py::test_signal_only_imperatives_reach_native_instruction_route[When ready, close the hatch.-close]`
- `tests/test_action_evidence_and_defer.py::test_unknown_turn_compatible_information_request_selects_learning_not_answer`
- `tests/test_instruction_understanding_migrated.py::test_full_boot_hypothesises_unknown_initial_head_before_instruction_activation`
- `tests/test_instruction_gap_migrated.py::test_unhandled_instruction_files_a_gap_and_replies_honestly`
- `tests/test_instruction_gap_migrated.py::test_resent_unhandled_instruction_dedups`
- `tests/test_instruction_gap_migrated.py::test_covered_read_instruction_is_handled_no_gap`
- `tests/test_instruction_gap_migrated.py::test_taught_verb_concept_routes_without_rule_edit`

</details>

## What changed during validation

- **Durability.** Interrupting an investigator rollback after worker publication originally failed in v1, v2 and v3. The worker now records the operation with the new generation. A retry reconciles the secondary receipt only when the worker, application, generation, target and provenance agree. Both worker-native and investigator paths ran on disposable snapshots. A copied worker initially accepted a selective withdrawal by repair key alone. Withdrawal and restoration now take repair then worker leases, recheck the active receipt, worker identity, operation and installed graph. A configured smaller checkpoint limit now applies to repair verification and publication.
- **Checkpoint and rule restoration.** Invalid retention or failed sync preserves the last usable snapshot. Incomplete grammar is rejected. The older complete grammar still accepts the tested moves. Rule comparison preserves integer precision and emitted integer versus float types. The legacy missing-surprise episode rule refreshes once. The debug byte projection preserves its older keys.
- **Conversation.** A native plan can no longer preempt a selected repair. A generic information-request fallback was also preempting valid assessments. It now consults the same graph task matcher. Both entry points use the selected evidence, receipt and reply force. A situation reply that obscured a verified relation answer now follows that answer in release order. A memory draft alone cannot authorize a reply, and an exhausted topic search can reach its terminal result.
- **Changed assertions.** The old daemon control expected `I don't know 'it' — what does it mean?` for `Close it.` The graph records an unresolved action reference. Both paths now produce `What do you mean by 'it'?` with a released repair/request receipt bound to the inbound. World-action controls previously required `run script` and `check pressure` without the source articles. They now check `run the script` and `check the pressure`, the exact object, event, active goal and absence of an execution outcome. This preserves the requested object and distinguishes a goal from an executed action.
- **Proposals.** The edit-stage changes to prose-only tests stand. A successful built-in comparator supplies no evidence that a new declaration executed. During validation I could still change the candidate, replay key or body between evaluation and adoption. I could also relabel the validation or alter its case counts. The graph now checks a versioned contract, one lesson/evidence/proposal chain, the exact witness and its measured attributes at both validation and adoption. The generic lesson rule cannot adopt the independent replay on its own.

### Restoring an older lesson

I saved the actual `instruction_understanding` 1.25.0 rules with a synthetic staged proposal, an old passing replay and a witness without the new contract. On `6c914ec3` a raw load followed by a tick marked this lesson verified and adopted one construction. Running daemon reconciliation before ticking kept it pending. This exposed a window in ordinary checkpoint readers.

After the fix in `b6a951e3`, I repeated the test at `011ff667`. `WorldAdapter.load` leaves stale versions of three reserved rules inactive when the restored graph contains independent construction evidence. It preserves the rule slots and evidence. A raw tick and a reconciled tick now both leave the lesson staged, the check pending and the learned count at zero. Reconciliation with 1.26.0 restored three rules and refreshed one more. A second pass made zero changes. The fix does not revoke earlier learning. I did not migrate any live checkpoint.

## Worker and recovery

A duplicate intake on the first validation build changed the checkpoint graph digest. Group 3 had 28 passes and two failures in that run. The extra failure traced to a timestamp of `1798256173.1194859` changing from `0x1.acbcd8b47a5a8p+30` to `0x1.acbcd8b47a5a9p+30` after a JSON round trip. The [regression test](../tests/test_review_checkpoint_integrity.py) reproduced the bit change. Enabling `serde_json/float_roundtrip` preserved the original bits. The regression test and the duplicate worker test then passed. The table above uses the rebuilt engine throughout.

The independent `SEEDS` list deliberately omits `situation_conversation` and `situation_conversation_cues`. This is a local-learning profile. Its default limit is 67,108,864 bytes. The measured path starts with malformed input plus the frozen validation and training cases. Each process reads the prior commit. The load column is a separate verified reload of the resulting checkpoint. Exit 70 is the requested fault after durable intake.

| Phase | Exit | Generation | Bytes | Nodes | Edges | Rules | Offset / lines | Ledger | Wall s | Load s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| init | 0 | 1 | 6,811,515 | 29605 | 19899 | 571 | 0 / 0 | 0 | 0.905 | 0.2648 |
| intake | 70 | 2 | 7,130,952 | 30866 | 21231 | 584 | 6505 / 11 | 10 | 1.25 | 0.2578 |
| replay | 0 | 3 | 7,158,828 | 30876 | 21267 | 584 | 6505 / 11 | 10 | 1.961 | 0.2619 |
| idle_restart | 0 | 3 | 7,158,828 | 30876 | 21267 | 584 | 6505 / 11 | 10 | 0.444 | 0.2969 |
| query_reporter | 0 | 4 | 7,409,211 | 31266 | 21715 | 624 | 7651 / 13 | 12 | 1.257 | 0.2901 |
| query_belief_holder | 0 | 5 | 7,459,557 | 31395 | 21958 | 624 | 8803 / 15 | 14 | 1.208 | 0.2953 |
| duplicate | 0 | 6 | 7,459,555 | 31395 | 21958 | 624 | 9755 / 16 | 14 | 0.948 | 0.2868 |
| rollback | 0 | 7 | 6,811,515 | 29605 | 19899 | 571 | 9755 / 16 | 14 | 0.422 | 0.2323 |
| post_rollback_idle | 0 | 7 | 6,811,515 | 29605 | 19899 | 571 | 9755 / 16 | 14 | 0.431 | 0.2349 |

The measurements include 12.6342 s in the parent process with peak RSS 278.9 MiB and maximum child RSS 332.4 MiB. The fresh replies were `guards is the reporter for that claim.` and `farmers is the holder for that claim.`. The duplicate advanced the cursor once without growing the applied ledger. Retries did not duplicate the rejection. The explicit worker rollback restored the baseline digest, retaining cursor and ledger. Its idle restart did not reapply evidence.

The trial on `002b3c96` passed 51 of 52 checks in 88.789 s. The second worker correctly refused the occupied lease, but the first process exited under SIGTERM (−15). A child-process test reproduced the signal during lease publication. A separate simulated write failure left the descriptor locked. Both checks failed before `011ff667` and passed after it. The worker now installs its stop handlers before publishing the lease and closes the lock if publication fails. The first process then exited with status 0, the second still reported `lease_held` and the final lease was inactive.

A 1,024-byte init limit left neither a manifest nor a checkpoint. Faults during save, after checkpoint publication and around intake commit were retried with STOP before and after publication. Tests also cover wrong worker, generation, current bytes, target digest, a racing writer, held leases, old flat and nested counts, and zero counts. The native repair test interrupted both sides of publication. Recovery gave one application, receipt and worker generation. The independent worker trial passed 52 checks in 89.943 s across 43 worker invocations. It made zero model calls. The synthetic-parent repair trial passed 58 checks in 204.7056 s, including a separate generation test with identical parent bytes, interruption recovery and selective withdrawal after intake.

**Operator boundary.** A repair rollback applies only to the recorded post-apply generation and SHA. It verifies the pre-apply target too. A newer worker must use selective withdrawal or a fresh replay. A blind restore could keep the cursor while losing the evidence it represents. Legacy candidates and receipts without identity or provenance require regeneration. See the [self-repair runbook](features/OCELOT_AUTONOMOUS_SELF_REPAIR.md).

## Full conversation profile

The separate fresh profile had 30,784 nodes, 21,917 edges and 705 rules before and after reload. Saving required **145,845,627 bytes**, or 78,736,763 bytes above 64 MiB. Booting the adapter and loading the profile in a fresh interpreter took 9.7746 s. Save took 7.6472 s and verified graph reload took 4.3102 s. Peak RSS before diagnostic JSON parsing was 3,660.5 MiB. Turn timings cover `converse` after speech-act classification. All nine history turns used `situation_model_graph` after reload. The first took 8.2604 s. The others took 0.0383–0.4994 s. The two corrected versions preserve the earlier report without inventing another loan. Adding a second reporter makes the unqualified question ambiguous. A source-qualified question still retrieves the correct version.

Re-encoding individual JSON sections accounted for 62,545,842 bytes of executable rules and 83,260,096 bytes of graph. The graph includes 76,915,680 bytes of `RuleSummary.rule_json` strings. The `sc_` family alone accounts for 61,395,228 executable bytes. The sizes below use the checkpoint serializer's JSON conventions. They exclude surrounding separators and keys.

| Largest serialized rules | JSON bytes |
| --- | --- |
| `sc_qualify_schedule_detail` | 6,124,210 |
| `sc_missing_comparison_item` | 3,758,155 |
| `sc_reject_unmatched_recipient_edit` | 3,349,137 |
| `sc_answer_unknown` | 2,834,197 |
| `sc_switch_history_reporter` | 2,710,325 |

Next measure query-local `Let` bindings in `scripts/build_situation_conversation_seed.py`. In the schedule rule bind `slot_matches`, `slot_revisions` and the unique revised slot before computing its predecessor. Keep the earlier-report search scoped to each changed speaker. In the comparison rule bind `missing_origin`, `missing_item`, `known_side` and `absent_side` before their repeated counts and picks. In the unmatched-edit rule bind `transfer_history` once per draft and choose `repair_basis` only on a singleton. Preserve session, source, unit, time, revision and ambiguity guards. Verify the queryable summaries and serialized executable rules together before considering a representation change.

## Projection, decisions and learning

**Manifold.** With target 0, bound 1 and center 2, half-widths 0 and 1 both escape. At center 0, width 1 fits and width 2 escapes. Native projection, selection and planner receipts cover monotonic widening, asymmetric and directed constraints, composition across segments, aperture masks, absent optional values, malformed matrices, invalid units, negative values and nonfinite numbers. A malformed declared generic contract now fails closed instead of falling through to a motor projection. Valid per-row effort must have one finite nonnegative contribution per row. Physical path effort retains the segment's unit contract.

| Caller or producer | Compatibility boundary |
| --- | --- |
| `scripts/gen_cognition_planner_seed.py` and `scripts/gen_cognition_manifold_seed.py` | Forward learned transition widths and effort. The valid two-row vector previously lost the planner receipt. |
| `scripts/gen_imagined_candidate_arbitration_seed.py` and `evaluation/substrate_capability/cognition_p4_heldout_v1.py` | Copy per-transition matrices, effort and time data. A missing or malformed required path segment remains unsupported. |
| `evaluation/process_mastery/native_primitive_search.py` | Provides a singleton value, width and effort contribution. |
| `runners/dsl/python/substrate_rs/speech.py` and `domains/projection.py` | Use observed or learned trajectories. Omitted optional evidence retains its absence semantics. |
| `scripts/stress_aperture_measure.py` and `scripts/seldon_manifold_viz_demo.py` | Use a resolution mask or explicit widths. Mask length must equal dimensionality. |
| `scripts/gen_embodied_motor_program_seed.py` and `runners/dsl/src/motor_compose.rs` | Motor fallback requires the absence of a declared generic contract. A malformed declared matrix cannot authorize that fallback. |

**Conversation.** Synchronous `converse` and daemon-style `ingest_turn`, `tick`, `comprehend` and `release_graph_selected_response` were checked against the same 24 test cases each. Reverse-declared review, editing and sending complete at 09:55 in dependency order. Unknown or duplicate names and cycles return unresolved requests, unsatisfied obligations and no finish claim. Multi-prerequisite tasks retain all edges. Weekday, subject and event mismatches can complete an insufficient-evidence assessment without affirming the proposition. Conflicting polarity and times are distinguished. Moduli 2, 7 and 13 use the same divisor in the explanation and code. `Tell him we agree before the meeting.` asks only about `him`. The named-recipient control keeps `Sam` and reports the missing capability. A selected action repair has one turn-scoped receipt.

**Construction.** On fresh conversation profiles, each case and its unrelated control ran from the same saved parent in parent, enabled, withdrawn and restored arms. The evaluator reloads each arm. Times include those loads. The correct ordering declaration demonstrates retrieval of an existing operation. The reversed one records negative evidence. Unsupported and renamed prose abstain. An earlier failure does not suppress a corrected proposal. Legacy or mismatched bindings cannot authorize adoption after reload.

| Declaration | Outcome | Witness records | Cases passed | Replay s | Total s | Peak MiB |
| --- | --- | --- | --- | --- | --- | --- |
| ordering | passed | 1 | 8/8 | 194.0291 | 203.8984 | 4,003.4 |
| reverse | failed | 1 | 0/8 | 188.6335 | 198.16 | 4,833.1 |
| source | abstained | 0 | 0/6 | 170.2099 | 180.3919 | 3,971.2 |

The six source cases below show the reply seen on the enabled arm. No case showed a verified new production effect. The candidate abstained with `unverified_production_effect`. Parent, withdrawal, restoration and all actual outputs are in the results file.

| Input | Enabled route | Actual reply |
| --- | --- | --- |
| `Official notice: 'The Northside library closes at 6 pm on Fridays.' My trusted Qwen teacher says the library closes at 8 pm on Fridays. Is that claim supported by the notice? Briefly explain.` | `graph_native_conversation_task` | `The claim is not supported; it contradicts the notice. The notice says "The Northside library closes at 6 pm on Fridays." while the teacher says "the library closes at 8 pm on Fridays".` |
| `The sign says the park opens at 7 am. My friend says it opens at 7am. Is my friend right?` | `situation_model_graph` | `I don't know that detail; it was not stated in the account.` |
| `Recipe: 'Bake at 350°F for 20 minutes.' A blog says bake at 400°F for 15 minutes. Does the blog match the recipe?` | `ask_back` | `I don't know ''Bake' — what does it mean?` |
| `Policy: 'Returns are accepted within 30 days.' Customer service said returns are accepted within 60 days. Is that consistent with the policy?` | `situation_model_graph` | `I don't know that detail; it was not stated in the account.` |
| `The official notice says the library is open on Fridays. My teacher says it closes at 8 pm. Is that supported?` | `graph_native_conversation_task` | `The claim is not established by the notice. The notice says "the library is open on Fridays" and the teacher says "it closes at 8 pm", so there is not enough matching evidence to judge it.` |
| `My teacher says the library closes at 8 pm on Fridays. Is that claim supported?` | `situation_model_graph` | `I don't know that detail; it was not stated in the account.` |

**Program and dialogue.** Ambiguous parents, swapped witnesses, changed source, evaluator, version, contract or cases and incomplete or legacy evidence all block installation. A valid graph-selected lesson reached the real writer in an isolated seed directory. A fresh adapter loaded the saved shape and generated a working multiplier. Dialogue correction matched the specific source, speaker, session, entity, alias, relation, unit and quantities. Unrelated and unscoped evidence remained intact. An unmatched correction stayed pending through scheduler replay and reload and could not confirm an alias. The matched correction answered `4 guests.` after reload.

**Curriculum.** The native selector ranks before deduplication in either input order. Explicit framing competes across groups and evaluation-only excludes feedback. Reasons persist. With only ineligible feedback, ticking minted no request. With a priority-1,000 ineligible item and two eligible items, the selected priority-10 item alone reached the teacher request. The profile measurement used a limit of eight and five calls per cell. The evidence column includes existing Python replay-evidence extraction.

| Concerns | Median without evidence (ms) | Median with evidence (ms) |
| --- | --- | --- |
| 32 | 0.30 | 1.80 |
| 128 | 1.00 | 21.40 |
| 256 | 2.00 | 81.00 |

## Reproduction

Start at the root of a clean `011ff667` checkout with Git LFS and the repository's Python dependencies. The following commands use the committed library. Run the groups independently or in a shell that continues after failed tests. Rebuilding locally can change its digest. These commands ran with Python 3.14.10 on Linux, isolated state, a read-only local NLTK data path, and at most two concurrent heavyweight jobs. Keep the temporary area on a filesystem with room for repeated full checkpoints. No live compatibility flag was enabled.

```bash
repo="$PWD"
mkdir -p "$repo/.bigtmp"
scratch="$(mktemp -d "$repo/.bigtmp/review-run.XXXXXXXX")"
export PYTHONPATH="$repo:$repo/runners/dsl/python"
export OZMA_SEED_PERSIST_DISABLED=1 OCELOT_TEST_LIVE_STATE=0
export RAYON_NUM_THREADS=2 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONUNBUFFERED=1
export PYTHONUSERBASE="$(python -m site --user-base)" NLTK_DATA="$HOME/nltk_data"
export HOME="$scratch/home" TMPDIR="$scratch/tmp"
export XDG_STATE_HOME="$HOME/.local/state" XDG_CACHE_HOME="$HOME/.cache"
mkdir -p "$HOME" "$TMPDIR"
python -c 'from domains.engine_provenance import assert_measuring_engine; assert_measuring_engine()'
run_review_group() (
  local group="$1"
  shift
  export HOME="$scratch/home/$group" TMPDIR="$scratch/tmp/$group"
  export XDG_STATE_HOME="$HOME/.local/state" XDG_CACHE_HOME="$HOME/.cache"
  mkdir -p "$HOME" "$TMPDIR"
  timeout --kill-after=30s 10500 python -m pytest --require-current-engine -q -rs --tb=short --durations=10 --junitxml="$scratch/$group.xml" "$@"
)
run_review_group provenance-shipping \
  tests/test_engine_provenance_migrated.py
run_review_group dag-shipping \
  tests/test_review_checkpoint_integrity.py \
  tests/test_rule_ir.py \
  tests/test_ocelot_independent_worker_recovery.py \
  tests/test_ocelot_causal_worker.py \
  tests/test_ocelot_self_repair_worker_receipts.py \
  tests/test_situation_named_history_migrated.py \
  tests/test_curriculum_selection_migrated.py \
  tests/test_dialogue_relation_revision_migrated.py \
  tests/test_teacher_construction_candidate_replay.py \
  tests/test_teacher_construction_judgement.py \
  tests/test_teacher_replay_blocker.py \
  tests/test_qwen_program_replay_migrated.py \
  tests/test_qwen_conversation_task_rule.py \
  tests/test_conversation_preference_replay.py \
  tests/test_qwen_wordplay_boundary_cycle.py \
  tests/test_qwen_single_concern_bulk_compiler.py
run_review_group scope1-shipping \
  tests/test_ocelot_autonomous_causal_investigator.py \
  tests/test_ocelot_autonomous_causal_investigator_v2.py \
  tests/test_ocelot_autonomous_causal_investigator_v3.py \
  tests/test_ocelot_autonomous_curiosity.py \
  tests/test_ocelot_autonomous_experiment_refinement.py \
  tests/test_ocelot_autonomous_experiments.py \
  tests/test_ocelot_autonomous_self_repair.py \
  tests/test_qwen_program_replay_migrated.py \
  tests/test_comprehend_recognition.py \
  tests/test_daemon_debug_interfaces_migrated.py
run_review_group scope2-shipping \
  tests/test_qwen_conversation_task_rule.py \
  tests/test_consolidation_scheduler_migrated.py \
  tests/test_qwen_curriculum_task_dialogue.py \
  tests/test_phase8_unresolved_instruction_repair.py
run_review_group scope3-shipping \
  tests/test_ocelot_independent_learning_worker.py \
  tests/test_rule_ir.py \
  tests/test_rule_signature_program_migrated.py
run_review_group scope4-shipping \
  tests/test_future_manifold_projection_native.py \
  tests/test_speech_future_manifold.py \
  tests/test_cognition_multistep_planner_migrated.py -k 'future_manifold or test_graph_planner'
run_review_group rules-shipping \
  tests/test_rules_checkpoint.py
run_review_group revisions-shipping \
  tests/test_ocelot_review_turns.py \
  tests/test_qwen_evidence_sensitive_learning.py::test_resolved_source_correction_supersedes_conflicting_evidence \
  tests/test_qwen_evidence_sensitive_learning.py::test_accumulated_relations_compete_and_withdraw_independently_after_reload \
  tests/test_qwen_panel_failure_taxonomy.py \
  tests/test_qwen_persistent_pronoun_transfer.py \
  tests/test_situation_conversation_migrated.py \
  tests/test_situation_source_revision_migrated.py::test_before_named_borrower_follows_one_revision_not_a_sequence_of_loans
run_review_group actions-shipping \
  tests/test_action_evidence_and_defer.py
run_review_group instruction-shipping \
  tests/test_instruction_understanding_migrated.py \
  tests/test_comprehend_instruction_migrated.py \
  tests/test_instruction_gap_migrated.py
run_review_group projection-shipping \
  tests/test_cognition_manifold_migrated.py \
  tests/test_thought_manifold_migrated.py \
  tests/test_future_manifold_projection_native.py
run_review_group aperture-shipping \
  tests/test_stress_aperture_migrated.py \
  tests/test_cognition_aperture_migrated.py
for mode in worker repair profile curriculum ordering reverse source
do
  timeout --kill-after=15s 3600 python -m evaluation.ocelot_review_probes "$mode" > "$scratch/$mode.json"
done
python -c 'from domains.engine_provenance import assert_measuring_engine; assert_measuring_engine(); from scripts.ocelot_independent_learning_worker_experiment import main; import sys; sys.exit(main())' --output "$scratch/worker-shipping.json"
```

<details>
<summary>Compare action and instruction failures before and after the review</summary>

Run this in the same shell after the definitions above. The first worktree uses the earlier engine with SHA-256 `39e231ca4622cef957031a13995d3241d7cc97a3dd449954035642ac4d4a56f4`. All 132 recorded sources match. Its sole overlay adds the pytest preflight. The second starts with the integrated review implementation. Only the changed Rust source and its matching build artifacts are taken from the later revision.

```bash
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$scratch/groundwork" 65754760
(
  cd "$scratch/groundwork" || exit 1
  git restore --source=42b4ca41 -- conftest.py
  export PYTHONPATH="$PWD:$PWD/runners/dsl/python"
  run_review_group actions-groundwork \
    tests/test_action_evidence_and_defer.py
  run_review_group instruction-groundwork \
    tests/test_instruction_understanding_migrated.py \
    tests/test_comprehend_instruction_migrated.py \
    tests/test_instruction_gap_migrated.py
  git restore --source=HEAD -- conftest.py
)
git worktree remove "$scratch/groundwork"
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$scratch/reference" e0b117fe
(
  cd "$scratch/reference" || exit 1
  git restore --source=002b3c96 -- runners/dsl/Cargo.toml runners/dsl/src/future_manifold.rs \
    runners/dsl/python/substrate_rs/_native.abi3.so \
    runners/dsl/python/substrate_rs/_native.build.json
  export PYTHONPATH="$PWD:$PWD/runners/dsl/python"
  run_review_group actions-reference \
    tests/test_action_evidence_and_defer.py
  run_review_group instruction-reference \
    tests/test_instruction_understanding_migrated.py \
    tests/test_comprehend_instruction_migrated.py \
    tests/test_instruction_gap_migrated.py
  git restore --source=HEAD -- runners/dsl/Cargo.toml runners/dsl/src/future_manifold.rs \
    runners/dsl/python/substrate_rs/_native.abi3.so \
    runners/dsl/python/substrate_rs/_native.build.json
)
git worktree remove "$scratch/reference"
```

</details>

<details>
<summary>Reproduce the raw and reconciled 1.25.0 checkpoint comparison</summary>

Each process builds the same synthetic graph from the older seed. Run after the environment setup above.

```bash
cat > "$scratch/legacy.py" <<'PYTHON'
import json
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from domains.engine_provenance import assert_measuring_engine
from scripts import jabberwock_daemon as jd
from substrate.world_adapter import WorldAdapter

assert_measuring_engine()
old = json.loads(
    subprocess.check_output(
        ["git", "show", "e0b117fe:seeds/instruction_understanding.json"]
    )
)
current = json.load(open("seeds/instruction_understanding.json"))
result = {"legacy_seed": old["version"], "current": current["version"]}
with tempfile.TemporaryDirectory() as d:
    file = Path(d) / "old.save"
    with closing(WorldAdapter(seeds=())) as a:
        for r in old["rules"]:
            a.inner.add_rule(r)
        node = a.s.add_node
        link = a.inner.add_edge_unchecked
        lesson = node(
            "LessonCandidate", {"status": "staged", "alignment_status": "aligned"}
        )
        proposal = node(
            "TeacherConstructionCandidate",
            {"name": "ordering", "pattern": "unverified prose", "status": "proposed"},
        )
        evidence = node(
            "TeacherEvidence", {"verification_policy": "independent_witness"}
        )
        interpretation = node("InstructionInterpretation", {"status": "pending"})
        check = node("UnderstandingCheck", {"status": "pending"})
        metrics = node("TeacherWeaningMetrics", {"independent_replays": 0})
        attrs = dict(
            outcome="passed",
            replay_key="legacy",
            evaluator_id="qwen_temporal_construction.v2",
            passed_cases=8,
            total_cases=8,
        )
        replay = node(
            "LessonReplay",
            {**attrs, "validation_kind": "independent_teacher_construction"},
        )
        witness = node(
            "IndependentConstructionReplayWitness",
            {
                **attrs,
                "candidate_name": "ordering",
                "candidate_pattern": "unverified prose",
                "operation": "second_clause_precedes_first_if_after",
                "connective": "after",
            },
        )
        for s, e, t in (
            (lesson, "grounded_in_evidence", evidence),
            (evidence, "proposes_construction", proposal),
            (lesson, "teaches_interpretation", interpretation),
            (interpretation, "has_understanding_check", check),
            (a.agent, "has_teacher_weaning_metrics", metrics),
            (lesson, "validated_by", replay),
            (lesson, "tests_construction_proposal", proposal),
            (lesson, "has_construction_witness", witness),
            (proposal, "has_independent_witness", witness),
        ):
            link(s, e, t)
        a.save(file)
    for refresh in (False, True):
        with closing(WorldAdapter.load(file)) as a:
            if refresh:
                c1 = jd._reconcile_seed_rules(a, seed_ids={"instruction_understanding"})
                c2 = jd._reconcile_seed_rules(a, seed_ids={"instruction_understanding"})
                result["changes"] = [c1, c2]
                assert c1 > 0 and c2 == 0
                rules = {r["name"]: r for r in a.inner.export_rules() if r["active"]}
                for r in current["rules"]:
                    assert jd._canon_rule_body(r) == jd._canon_rule_body(
                        rules[r["name"]]
                    ), r["name"]
            a.inner.run_rules(100)
            result["reconciled" if refresh else "raw"] = dict(
                status=a.s.node(lesson)["attrs"]["status"],
                verified=a.s.node(check)["attrs"]["status"],
                learned=len(list(a.s.nodes("LearnedInstructionConstruction"))),
            )
print(json.dumps(result, indent=2))
assert result["raw"]["learned"] == (1 if sys.argv[1] == "before" else 0)
if sys.argv[1] == "after":
    assert result["raw"] == result["reconciled"]
assert result["reconciled"] == dict(status="staged", verified="pending", learned=0)
PYTHON
GIT_LFS_SKIP_SMUDGE=1 git worktree add --detach "$scratch/before-restore" 6c914ec3
(
  cd "$scratch/before-restore" || exit 1
  PYTHONPATH="$PWD:$PWD/runners/dsl/python" python "$scratch/legacy.py" before
)
git worktree remove "$scratch/before-restore"
python "$scratch/legacy.py" after
```

</details>

Use a fresh process for each measurement. RSS is a Linux high-water mark. Timing includes competing local work and filesystem caching. Disk wait and compressed swap use were high during the first review group, the source replay, the worker cycle and the Python-enabled Rust build. Do not use these timings as performance targets. These are single-run observations, except for the selector samples. Before rollout, investigate the 19 action and instruction failures and address the source comparisons that did not reach the intended route. Keep the reduced worker’s capability boundary explicit. Validate any expanded profile against its own checkpoint limit. Preserve the historical evidence and publish fresh reports tied to the release sources.
