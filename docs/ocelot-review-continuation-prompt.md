# Continuation prompt — Ocelot review implementation validation

Copy the block below into a new session rooted at `/home/matt/ozma/ocelot`.

---

Continue work on the Ocelot review changes in `/home/matt/ozma/ocelot`. Today is 26 December 2026. The previous session reviewed the checkout, wrote the report and implemented the edit-stage work through parallel subagents. You are starting the **deferred validation stage**, not the original review and not another broad redesign.

## Read first

1. `docs/ocelot-review-2026-12-25.md` — findings, counterexamples, scope and the original 18 failing node IDs.
2. `docs/ocelot-review-implementation-dag.md` — writers, interfaces, edit-stage handoff and later-stage validation plan.
3. `CLAUDE.md` — the architecture rule and repository-specific lessons. The agent is Rust/graph-resident; Python is a world adapter or mechanical graph builder. Do not create a new Python decision layer.

This work is on top of the existing dirty working tree at base `b749df48`, including substantial pre-existing tracked and untracked work. Do not revert, overwrite, stage, commit, stash or clean files you did not create without checking ownership. The implementation from the previous session has **not been committed**.

## What is already implemented

The edit stage added or changed these areas:

- **Independent worker:** `SEEDS` is an explicit reduced local-learning closure, omitting `situation_conversation` and `situation_conversation_cues`. Initialization uses normal size/node checks. Rejections are atomic and idempotent per inbox stream/offset/hash. `snapshot_counts()` accepts old flat and new nested count formats, including legitimate zeroes. `rollback_state` accepts three expected-value guards for current generation/SHA and target SHA.
- **Self-repair:** durable repair intent/receipt recovery; worker identity, provenance and expected generations checked under repair-then-worker leases; interruption retry reconstructs receipts. Advanced workers still require explicit withdrawal/replay, not blind rollback. Old candidates and receipts without the new identity/provenance fields fail closed.
- **Causal investigator v1/v2/v3:** shared publication through `scripts/ocelot_causal_worker.py` using worker snapshot and lease primitives. Apply and rollback recover interrupted publication. New candidate manifests must explicitly record `worker_state`; legacy candidates without it need regeneration. Rollback checks active application and exact post-apply identity.
- **Situation seed:** `sc_answer_before_named_recipient` uses query-local DSL `Let` bindings. The largest rule fell from ~38.8 MB to ~196 KB and the whole seed from ~92.8 MB to ~54.1 MB. Ambiguous/unique history behavior and unrelated-source controls are tested. The remaining seed is still large; do not assume it now fits every checkpoint budget.
- **Future manifold:** Rust projection enforces worst-endpoint tube containment for symmetric and directed bounds, rejects malformed provided evidence (matrix shapes, path widths, nonfinite/negative values, effort sentinels, aperture mask length), and adds Rust tests. Missing valid optional widths/effort retain their explicit semantics. **The native extension has not been rebuilt, so none of the changed native behavior has run in this tree.**
- **Conversation tasks:** dependency planning resolves all declarations, preserves multiple prerequisites, detects unknown/ambiguous references and cycles. Evidence comparison checks subject/event/polarity/day/time. Debug fixes and explanations share the same divisor. Removed the fallback blanket pronoun clarification. Plan JSON includes `status`, `reply_force`, commitments in `obligations`, and structured `issue`; blocked turns are `unresolved` and request clarification, not completed.
- **Conversation graph release:** `seeds/conversation_reply.json` was updated to 1.2.0 and registry to match. It reads `reply_force`, requires completed/inform or unresolved/request to release, and adds `defer_conversation_task_to_selected_repair` so a later `cognitive_disposition=repair` takes priority. The pre-edit native engine does not supply the new status/reply-force fields; these paths need the rebuilt engine.
- **Curriculum selection:** `runners/dsl/src/curriculum.rs` owns selection, registered as `curriculum_select` in both `tools.rs` call paths and declared in `lib.rs`. `domains/conversation_action.py` projects graph records, invokes it, and persists reasons. Deterministic ranking happens before deduplication, feedback competes with one evaluation dimension, framing works across groups, `evaluation_only` is explicit. Existing evidence-replay extraction remains Python and the projection/performance cost is unmeasured.
- **Dialogue relation revisions:** explicit correction fields and session identity projected in `domains/dialogue_relation_learning.py`; graph rules select unique earlier evidence matching source identity, session, entity, relation, unit, provenance, compatible alias and quantities. Unmatched/ambiguous corrections remain pending; unrelated evidence is preserved. No cross-session supersession without an identity bridge. Legacy evidence lacking session metadata cannot be superseded.
- **Teacher construction verification:** `domains/teacher_construction_replay.py` no longer uses global duplicate suppression or certifies free-form prose from unrelated built-in tests. Declared bounded candidates replay parent, enabled, withdrawn and restored on the real production route, record parent/candidate/contract/case digests and case outcomes, and classify success honestly as `existing_operation_retrieval`, not acquired behavior. Contrary/renamed/unsupported proposals abstain with blockers. Existing `instruction_understanding` retention rules require matching witness/replay-key/proposal evidence. Prose-only families now abstain until executable contracts exist. This is an intentional tightening, not a test regression. Full snapshot replay latency is unmeasured.
- **Program adoption:** `domains/qwen_program_replay.py` requires a single request/evidence/proposal/lesson/program lineage, matching witness on both lesson and program, exact source digest, evaluator/version/contract/case fingerprint. The writer receives verified inputs. Old witnesses without fingerprints require fresh replay. Production path still needs full validation.
- **Daemon/checkpoint integrity:** `--keep` must be a positive integer and is checked before writes; checkpoint save uses fsync before publication and does not prune on failed sync; invalid/missing grammar production lists raise `CheckpointGrammarError`; boot refuses fresh fallback after grammar restore failure. The debug bytes projection adds `kind`/`payload` while retaining old keys. `episodic_working_memory_core` is refreshable so the legacy missing-surprise guard updates on resume.
- **Rule IR:** `substrate/rule_ir.py` preserves exact integer precision and emitted Int/Float type. Only direct comparison operands normalize equivalent exact integer/float numbers. Existing canonicalization consumers should be checked for compatibility.
- **Investigator tests:** new `tests/causal_investigator_fixtures.py` supplies disposable seed-booted checkpoints and fixed prepopulated mappings. Live-state compatibility is opt-in with `OCELOT_TEST_LIVE_STATE=1`. Fixtures do not reproduce the original training history.
- **Test preflight:** root `conftest.py` adds `--require-current-engine`, using `assert_measuring_engine` in the measuring process. It correctly refused the stale extension after Rust edits. Without it the existing specialized provenance tests still run.

## What has actually been checked — and what has not

Light edit-stage checks only:

- 86 lightweight tests passed in a combined coordinator slice (checkpoint integrity, rule IR, repair precedence, self-repair receipt filesystem tests, reduced seed history, dialogue revision, selected program replay tests), with one deployed-profile integration test deselected.
- 7 construction judgement/candidate/blocker tests passed.
- 4 revised prose-abstention tests passed.
- 11 conversation task Rust unit tests passed with an isolated transport shim, not a rebuilt extension.
- Subagent checks included curriculum selection using an isolated compiled harness, 6 worker recovery tests, investigator interruption tests, 15 self-repair tests, situation tests, program lineage tests, and dialogue tests.

Do not turn these into a full-suite or deployment claim. No integrated rebuilt run, production-state test, live apply, or full performance run happened. The existing engine is source-stale. The previous review's 18 failures are historical observations, not an accepted failure baseline.

## Your objective

Execute the validation stage from `docs/ocelot-review-implementation-dag.md`, fix demonstrated regressions in the edited work, and report what the rebuilt system actually does. Preserve unrelated user work. Do not broaden into new features before the safety-critical validation is complete.

### 1. Inspect, then build once

- Inspect `git status --short` and `git diff --stat`; preserve the full set of edited/untracked producers and tests. Own any follow-up writers concurrently only if disjoint.
- Check Rust formatting/syntax before building. Use the repository's `bash scripts/engine_build.sh` release workflow. Inspect rather than overwrite generated build metadata blindly. Verify `_native.build.json`, source fingerprints and loaded artifact with `domains.engine_provenance`.
- Run measurement/tests with:
  ```bash
  PYTHONPATH=.:runners/dsl/python OZMA_SEED_PERSIST_DISABLED=1 \
    python -m pytest --require-current-engine -q <scoped paths>
  ```
  Use absolute or explicit path setup where needed. The default environment previously resolved another checkout; this tree's path must win.

### 2. Run the scoped first validation slice

Start with the focused additions listed in the implementation DAG, plus the four original scoped invocations from review §5. Run bounded background jobs for expensive commands. Do not run a full 8,000-test `-k migrated` sweep or `-n auto`; the repository documents OOM risk. Use small, named test files/IDs and bounded parallelism.

Watch specifically for:

- New native tests and prior tests whose expectations depended on overlap, buggy cycle completion, pronoun interception, or lenient grammar restoration.
- Existing tests that expected prose-only construction witnesses or legacy candidate manifests without explicit worker identity. The previous session updated four such assertions to require honest blockers; do not silently weaken validation to restore green.
- Any new registration mismatch for `curriculum_select` or `conversation_task_*`, e.g. feature-gated Rust builds or absent tool dispatch.
- Backward compatibility for old checkpoint grammar, snapshot, witness and candidate formats.

Distinguish an intended stricter contract from a regression using explicit behavioral checks. If an assertion must change, document the previous behavior, the new evidence and why it was wrong.

### 3. Worker and recovery validation

- Run the deliberately omitted deployed-profile test `test_deployed_defaults_recover_replay_restart_duplicate_rollback`.
- Measure fresh worker init, intake, replay, restart, duplicate replay, rollback and idle restart with default 64 MiB budget. Record initial/checkpoint bytes, node/edge/rule counts, load time, elapsed time and peak memory if practical.
- Exercise an undersized budget, interrupted checkpoint publication, interrupted commit/manifest publication, malformed inbox input, duplicate evidence and STOP before/after publication. Check cursors/ledgers and rejection files do not grow on retries.
- Test wrong worker root, wrong generation, changed current graph, changed target digest, active lease and advanced intake. A wrong root or stale rollback must not modify anything. An advanced worker should require a separate evidence-preserving operation.
- Confirm worker omissions (`situation_conversation`, cues) are intentional and documented. Test independent learning and fresh answer after reload on the reduced profile. Do **not** silently add anchors back to make situational parity pass; if situational reasoning must enter this worker, make that an explicit capability/budget decision and test its graph representation.
- Confirm recovery after an interrupted self-repair apply produces one receipt and one native generation, and that failed repairs cannot leave a false active application. Test actual adapter graphs too, not only tiny substitutes.
- Verify rollback of snapshots produced by each investigator and by the worker works through both worker-native and investigator rollback paths.

### 4. Measure the full situation seed separately

Factor reduced the largest rule, but the full seed remains tens of megabytes. Measure serialized checkpoint bytes, cold boot/load time, peak memory and evaluation of history rules on a full conversation profile. Do not claim the 64 MiB budget problem is resolved on the full profile merely because the reduced worker passes. If still over budget, identify concrete remaining expressions and propose scoped bindings; preserve ambiguity/provenance and avoid over-compressing executable data without measured benefit.

### 5. Validate decision and conversation semantics through real paths

- Re-run the manifold probes: target 0/bound 1/prediction 2 at width 0 and 1 must reject both; widening with a fixed contract cannot become acceptable. Cover asymmetric bounds, directional dimensions, centered overwide predictions, path composition, missing optional fields, malformed present values, aperture masks and NaN/Inf. Exercise native `evaluate`, `feasible_selection` and the planner path. Inventory callers whose payloads previously passed invalid values silently.
- Run synchronous `converse` and daemon-style `ingest_turn`/`tick`/`release_graph_selected_response` on reverse-declared dependency schedules, cycles, unknown names, multiple prerequisites, conflicting weekday/time/polarity claims and modulus cases. Check structured obligations, issues, status and reply intent. Verify every satisfied/unsatisfied flag matches the rendered text and no invalid plan closes as completed.
- Verify unresolved reference instructions use the existing repair lifecycle, maintain any valid repair receipt and ask the specific missing antecedent rather than a list like `him or we or meeting`. Do not restore the Rust blanket clarification.
- Verify evidence-insufficient answers are not claims the proposition is true; verify when an insufficient-evidence assessment legitimately completes.
- Run the source-claim evidence path through the rebuilt route. A corpus comparator pass is not enough: check the exact production route that fired and what reply the user receives.

### 6. Validate learning and selection causally

- For construction replay, test reversed, renamed, unsupported and correct declarations. Run real seed boot/production routes where feasible: a reverse proposal must abstain/fail, not pass. Test a failed candidate followed by a corrected candidate does not starve. Measure the parent/enabled/withdrawn/restored snapshot cost on realistic graph sizes.
- Verify adoption rules cannot retain a witness whose replay key, body or candidate does not match the current proposal. Check old witnesses lacking new fields fail closed or are explicitly quiesced; no silent historical claim.
- Verify program adoption rejects mixed witnesses, changed evaluator/case/contract, changed source and ambiguous parents; verify a valid adoption actually installs through the writer and survives reload. Use the real writer with temporary seeds dirs.
- Verify curriculum selection: higher priority outranks old lower-priority equal content regardless of insertion order; explicit framing influences ranking across evidence groups; evaluation-only cannot fall back to feedback; reasons are persisted; replay-evidence ineligibility cannot leak into a teacher request. Measure selector cost on a realistic graph.
- Verify dialogue corrections affect only the explicitly referenced compatible evidence; unrelated sessions/entities/persons and legacy metadata are preserved. Unmatched corrections remain pending with no false alias confirmation. Test reload and subsequent answers.

### 7. Finish with evidence and caution

- Record exact commands, commit/base, artifact provenance, pass/fail IDs, timings/sizes and any skipped cases in a new result note under `docs/` rather than rewriting the original review's observations. A new source tree requires fresh evidence; do not update historical evaluation report digests to make a gate pass.
- Fix only demonstrated issues in edited work. Do not deploy services, restart user daemons, apply repairs to live state, or modify real `~/.local/state` without explicit authorization. Default tests use temporary directories; `OCELOT_TEST_LIVE_STATE=1` is opt-in for separately authorized compatibility checks.
- Leave changes uncommitted unless the user explicitly requests a commit and review. Report the practical rollout recommendation and remaining limitations, with no claim that light checks or an unmeasured pass establish deploy readiness.

---
