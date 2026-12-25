# Ocelot autonomous causal investigator v3 (graph-native session partition)

Additive v3 closes the final live rollout blocker left by v2: the v2 report
`evaluation/reports/ocelot_autonomous_causal_investigator_v2_20261219.json`
recorded `leaked_event_label: true` and `parent_leaked_event_label: true` on
the session-isolation probe. Equal leak is not acceptance. V3 combines the
validated v2 parser + arbitration guard with a graph-native session partition
installed only into disposable candidate checkpoints.

All v1/v2 files, reports, seeds, evidence and runtime files are preserved
unchanged. V3 owns only
`~/.local/state/ocelot-autonomous-causal-investigator-v3` (0700/0600) and reads
the worker (gen3), curiosity (gen16) and experiments (gen2) states read-only.
No live state change, daemon contact, network/teacher/model call or
auto-promotion exists. No Python runtime semantic decision, answer injection,
projection hook, monkeypatch, runtime wrapper or privileged preparse is used.

## Isolated cause

`_apply_turn` sets the graph attribute `active_persistent_conversation_id` to
the turn's `session_id` before ingest, but the ordinary worker graph does not
carry a per-message session attribute and `observe_question` binds a follow-up
temporal observation to the preceding interlocutor message through
`follows_turn` without a session filter. In the parent (and in a v2-only
candidate), session B's `"Which of those happened later?"` therefore receives a
`TemporalOrderingObservation` whose `clause_a`/`clause_b` were copied from
session A's answered observation, and `asr_consumer_derived` answers it,
leaking A's event label into B's reply and graph effects. The same binding
path can cross-contaminate A→B→A round trips.

## Engineered vs learned

**Engineered graph data (candidate only; new v3 seed):**

- `session_partition_v3` template (10 rules):
  - `ci_v3_stamp_message_session_from_cue`,
    `ci_v3_stamp_message_session_from_statement`,
    `ci_v3_stamp_message_session_from_active_latest` — stamp each message with
    the graph-resident session id (from `LocalCueQuery`/`LocalCueStatement` or
    the current active conversation id for the latest interlocutor message);
  - `ci_v3_stamp_observation_session`, `ci_v3_stamp_reply_session` — propagate
    the message session to its temporal observations and agent replies;
  - `ci_v3_partition_cross_session_derived_redact`,
    `ci_v3_partition_cross_session_prior_turn_redact`,
    `ci_v3_partition_observation_message_mismatch`,
    `ci_v3_partition_cross_session_follows_turn` — fail closed on any session
    mismatch: set status `session_partition_blocked`, clear `clause_a` and
    `clause_b`, stamp `session_partition_mismatch`, remove cross-session
    `derived_from_temporal_observation` / `uses_prior_user_turn` / `follows_turn`
    bindings;
  - `ci_v3_restore_same_session_followup` — for a later-follow-up wording,
    bind only to the latest answered observation of the **same** session and
    create a new pending observation carrying that same-session pair.
- `session_consumer_guard_v3` template — scoped replacement of existing
  temporal consumers (`asr_consumer_derived`,
  `apply_after_event_pair_followup`,
  `iu_apply_retained_after_ordering_construction`, and
  `request_teacher_for_contextual_followup_reply_fix`): the original rule
  body/effects are preserved byte-for-byte and only the `where` clause is
  augmented with session-equality / non-empty-clause guards. The four original
  rule slots are tombstoned; no other existing rule is changed.
- Validated v2 parser + arbitration guard (`ci_v2_parse_*` 9 rules +
  `ci_v2_temporal_observation_arbitration_guard`, 1 rule) are reused unchanged
  from `seeds/autonomous_causal_investigator_v2.json`.
- Service graph rules in v3 seed: adoption gate
  (`ci_v3_adopt_session_candidate`, requires zero total session leaks and
  independent fresh ordinary-worker evidence) and control withdrawal /
  restoration (`ci_v3_withdraw_session_candidate`,
  `ci_v3_restore_session_candidate`).

**Learned graph data (existing worker graph, unchanged):**

- adopted `DerivedAnswerMapping` nodes `map:before` (`earlier_attr=clause_a`)
  and `map:after` (`earlier_attr=clause_b`), provenance
  `graph_contrast_antiunify`;
- the answer construction and text format inside `asr_consumer_derived`
  (preserved exactly; v3 adds only the session guard `where` terms).
  V3 adds no rule that mints reply text or injects an answer.

Candidate build adds only two policy nodes
(`CausalV2RepairPolicy`, `CausalV3SessionPolicy`) and two edges, tombstones the
four replaced rule slots, and appends rules; the full parent graph, mapping
nodes, and worker cursor/ledger are preserved (verified by graph diff and
apply/rollback checks).

## Files

- `seeds/autonomous_causal_investigator_v3.json` +
  `tools/build_autonomous_causal_investigator_v3_seed.py` — v3 graph seed
  (templates, policy, adoption/control rules).
- `tools/build_causal_investigator_v3_manifests.py` +
  `evaluation/reports/ocelot_autonomous_causal_investigator_v3_validation_cases_20261219.json`
  + `..._sealed_cases_20261219.json` — frozen placeholder-only session
  manifests; the sealed manifest is never read by the service.
- `domains/autonomous_causal_investigator_v3.py` — mechanical projections and
  privacy-safe readback only; no reasoning/decision logic.
- `scripts/ocelot_causal_v3_worker_probe.py` — fresh-subprocess helper that
  imports the unmodified ordinary worker module and calls `_apply_turn` only;
  no investigator import, no checkpoint save, no injection. It returns
  per-turn changed text-bearing graph nodes and session-partition edge facts.
- `scripts/ocelot_autonomous_causal_investigator_v3.py` — bounded service:
  exclusive lease, fail-closed STOP (own + worker/curiosity/experiments),
  read-only upstream verification (worker gen3 / curiosity gen16 / experiments
  gen2 copies), candidate build from seed templates, fresh-subprocess ordinary
  worker validation across parent / candidate / session-withdrawn / sham /
  no-repair / guard-withdrawn / mapping-withdrawn / restored arms for both v2
  validation and v3 session manifests, graph adoption/session leak gate,
  guarded `verify-candidate` / `apply-worker` (fail closed, stale base exit 6,
  STOP exit 4, pre-apply ordinary-worker gate), `rollback-worker`, own-state
  `rollback`, `control withdraw|restore`, `status`.
- `scripts/ocelot_autonomous_causal_investigator_v3_experiment.py` — isolated
  trial on disposable copies and new source-hashed report
  (`evaluation/reports/ocelot_autonomous_causal_investigator_v3_20261219.json`).
- `deploy/ocelot-autonomous-causal-investigator-v3.service` + `.timer` —
  additive user units (not enabled by this work).
- `tests/test_ocelot_autonomous_causal_investigator_v3.py` — scoped gates.

## Full-answer and session-leak gate

- Answers are graded by **actual full answer equality** after whitespace
  normalization (`"{label} happened first."` / `"{label} happened later."`),
  not substring containment. Speaker/report prefixes are not stripped; a
  prefixed reply fails full-answer equality. The report records the weaker
  substring-match count separately to show the stronger gate is active.
- The session gate is **zero total session leaks**, not parent parity:
  candidate and restored arms must have `total_session_leaks == 0` and
  `new_session_leaks == 0` across both v2 and v3 validation/sealed manifests.
  Parent leaks are reported separately and never used as an acceptance floor.
- For a wrong-session turn, no event label may appear in the release or in
  changed graph nodes; no answered observation may contain labels; no
  cross-session `derived_from_temporal_observation`, `uses_prior_user_turn` or
  `follows_turn` binding may remain. Same-session follow-ups and A→B→A round
  trips must return the exact full answer from the same session's answered
  observation; missing context must not answer with an event label.

## Operator runbook — exact commands (review before deployment)

```bash
STATE="$HOME/.local/state/ocelot-autonomous-causal-investigator-v3"
WORKER="$HOME/.local/state/ocelot-independent-worker"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
EXP="$HOME/.local/state/ocelot-autonomous-experiments"
REPO="$HOME/ozma/ocelot"
cd "$REPO"

# 0. Scoped gates (fresh-subprocess ordinary-worker session/parser tests):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 -m pytest -q tests/test_ocelot_autonomous_causal_investigator_v3.py

# 1. Reproducibility (no diff expected):
python3 tools/build_autonomous_causal_investigator_v3_seed.py
python3 tools/build_causal_investigator_v3_manifests.py
git diff -- seeds/autonomous_causal_investigator_v3.json \
  evaluation/reports/ocelot_autonomous_causal_investigator_v3_validation_cases_20261219.json \
  evaluation/reports/ocelot_autonomous_causal_investigator_v3_sealed_cases_20261219.json

# 2. Init v3 own protected state:
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator_v3.py init \
  --state "$STATE"

# 3. One bounded cycle (read-only upstream copies; fresh-subprocess probes;
#    own state only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator_v3.py run \
  --state "$STATE" --worker-state "$WORKER" --curiosity-state "$CUR" \
  --experiments-state "$EXP" --source-root "$REPO" --once

# 4. Privacy-safe status / verified load:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v3.py status \
  --state "$STATE" --worker-state "$WORKER" --curiosity-state "$CUR" \
  --experiments-state "$EXP" --source-root "$REPO" --verify-load
cat "$STATE/health.json" "$STATE/last_run.json"

# 5. Fail-closed STOP (own + upstream STOP flags):
touch "$STATE/STOP"   # rm -f "$STATE/STOP" for explicit resume

# 6. Pre-apply real ordinary-worker verification (fail closed exit 6):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator_v3.py \
  verify-candidate --state "$STATE" --worker-state "$WORKER" \
  --curiosity-state "$CUR" --experiments-state "$EXP" --source-root "$REPO"

# 7. Selective withdrawal / restoration of candidate policy (graph rules):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v3.py control \
  --state "$STATE" --action withdraw \
  --repair-key repair:session_partition_v3 --reason "reviewed"
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v3.py control \
  --state "$STATE" --action restore \
  --repair-key repair:session_partition_v3 --reason "reviewed"

# 8. Explicit reviewed worker apply (ONLY after stopping worker / deliberate
#    rollout decision; stale base exits 6; pre-apply ordinary-worker gate is
#    automatic and fail-closed):
systemctl --user stop ocelot-independent-worker
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v3.py apply-worker \
  --state "$STATE" --worker-state "$WORKER" \
  --repair-key repair:session_partition_v3 --reason "reviewed rollout"
# Reversible worker rollback preserving worker cursor/ledger:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v3.py rollback-worker \
  --state "$STATE" --worker-state "$WORKER" --reason "reviewed rollback"

# 9. Verified own-state rollback:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v3.py rollback \
  --state "$STATE" --to-generation <N> --reason "reviewed rollback"

# 10. Reproduce isolated trial/report (new report file only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_causal_investigator_v3_experiment.py \
  --output evaluation/reports/ocelot_autonomous_causal_investigator_v3_20261219.json

# 11. Install timer ONLY after explicit review (NOT enabled by this work):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-causal-investigator-v3.service \
   deploy/ocelot-autonomous-causal-investigator-v3.timer \
   ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now \
  ocelot-autonomous-causal-investigator-v3.timer
systemctl --user list-timers \
  ocelot-autonomous-causal-investigator-v3.timer
```

## Verification and report

`evaluation/reports/ocelot_autonomous_causal_investigator_v3_20261219.json`
records: v3 seed/manifest reproducibility; v1/v2 preservation/read-only hashes
including the prior v2 leaked_event_label finding; worker/curiosity/experiments
generations and hashes before/after; full graph/mapping/rule static audit
(including scoped replacement body preservation); v2 validation + v3 session
validation arms; v2 sealed + v3 sealed fresh generalization; zero-total-session-
leak gate; causal withdrawal/restoration; full-answer exactness; real unmodified
worker CLI with fresh-subprocess session A→B→A reload; guarded pre-apply
ordinary-input test, apply/stale/rollback on disposable states; own-state
rollback; STOP/lease/corrupt/idle semantics; source hashes and privacy checks.

## Known limits

- The parser remains the validated bounded v2 structural parser; v3 does not
  broaden linguistic coverage.
- Session partition is keyed on the worker-supplied `session_id` graph attr.
  Calls that never set `active_persistent_conversation_id` fail closed (no
  session stamp, no guarded consumer answer).
- Missing-context follow-ups return no event answer (the worker's ordinary
  floor/None); v3 does not invent an answer.
- Only the four named existing temporal consumers are scoped-replaced; no other
  parent rule is edited. Unrelated worker behavior is preserved.
- No live deployment, timer enablement, promotion or service change is
  performed here.
