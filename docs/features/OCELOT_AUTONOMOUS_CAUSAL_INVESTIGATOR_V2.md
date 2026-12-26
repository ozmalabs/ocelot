# Ocelot autonomous causal investigator v2 (graph-native deployment repair)

Additive v2 closes the v1 deployment blocker: v1's 4/4 emerged only when its
fork harness injected a Python `CausalParseCandidate` (`project_parse=True`).
The unmodified ordinary worker `scripts/ocelot_independent_worker.py`
`_apply_turn` never supplies that node. V2 installs graph rules into a
standalone candidate checkpoint so the ordinary worker tick derives the
missing parse facts from the graph-resident `Message.text` itself.

V1 files, reports, seeds and evidence are preserved unchanged. V2 owns only
`~/.local/state/ocelot-autonomous-causal-investigator-v2` (0700/0600). It reads
worker, curiosity and experiments states read-only; no live state change,
daemon contact, network, teacher/model call or auto-promotion exists. No
Python runtime semantic decision, answer injection, projection hook,
monkeypatch or privileged preparse is used; unknown order cues never default
to "earlier" (guards reject fail-closed).

## Engineered vs learned

Engineered graph data (v2 seed, 10 rules):

- `ci_v2_parse_detect`, `ci_v2_parse_extract_spans`, `ci_v2_parse_left_lb1`,
  `ci_v2_parse_left_lb2`, `ci_v2_parse_left_finalize`,
  `ci_v2_parse_clean_clauses`, `ci_v2_parse_signals`, `ci_v2_parse_decide`,
  `ci_v2_parse_emit_observation` — structural clause extraction around
  `before`/`after` from `Message.text`, reporting-clause cleanup, explicit
  query-order cue selection, scope/negation/ambiguity/non-order/compound
  guards, and `TemporalOrderingObservation` emission.
- `ci_v2_temporal_observation_arbitration_guard` — clears a competing
  `ConversationTaskOperationPlan` reply only after a temporal observation is
  answered, so the existing temporal release wins on colon shapes that also
  trigger the bounded conversation-task matcher.

Learned/reused existing worker graph data (untouched by v2):

- adopted `DerivedAnswerMapping` nodes `map:before` (`earlier_attr=clause_a`)
  and `map:after` (`earlier_attr=clause_b`), provenance
  `graph_contrast_antiunify`;
- existing worker rule `asr_consumer_derived`, which consumes an answered
  `TemporalOrderingObservation` plus the adopted mapping and mints the reply.
  V2 adds no rule that mints a reply or injects answer text.

The candidate manifest explicitly records the engineered rule list and hashes,
the learned mapping rows and witness/consumer hashes, and separate booleans for
static audit, added-rules-only, learned-mapping preservation, reload proof and
ordinary-worker verification.

## Files

- `seeds/autonomous_causal_investigator_v2.json` +
  `tools/build_autonomous_causal_investigator_v2_seed.py` — v2 graph seed:
  templates (parser bundle, guard, sham marker) and audit/quarantine/
  attribution/adoption/control rules.
- `tools/build_causal_investigator_v2_manifests.py` +
  `evaluation/reports/ocelot_autonomous_causal_investigator_v2_validation_cases_20261219.json`
  + `..._sealed_cases_20261219.json` — frozen placeholder-only manifests
  (fresh wording families, guards, controls, session/temporal/target/source/
  safety regressions; sealed manifest is never read by the service).
- `domains/autonomous_causal_investigator_v2.py` — mechanical projections and
  privacy-safe readback only; no reasoning/decision logic.
- `scripts/ocelot_causal_v2_worker_probe.py` — fresh-subprocess helper that
  imports the unmodified ordinary worker module and calls its `_apply_turn`
  only; it imports no investigator module, injects nothing, mutates no
  checkpoint file, and reports imported investigator modules (must be empty).
- `scripts/ocelot_autonomous_causal_investigator_v2.py` — bounded service:
  exclusive lease, fail-closed STOP (own + worker/curiosity/experiments),
  read-only upstream verification, candidate build from the seed template,
  fresh-subprocess validation across parent/no-repair/candidate/sham/withdrawn/
  restored/guard-withdrawn/mapping-withdrawn arms, graph adoption/quarantine/
  attribution/control, guarded `verify-candidate`/`apply-worker` (real
  ordinary-worker verification pre-apply, fail closed exit 6),
  `rollback-worker`, own-state `rollback`, `status`.
- `scripts/ocelot_autonomous_causal_investigator_v2_experiment.py` — isolated
  trial on disposable copies and new source-hashed report
  (`evaluation/reports/ocelot_autonomous_causal_investigator_v2_20261219.json`).
- `seeds/experiments_control_gate_guard.json` +
  `tools/build_experiments_control_gate_guard_seed.py` +
  `scripts/ocelot_experiments_control_gate_guard.py` — additive upstream
  control-gate fix: fail-closed `review` (exit 7 on untrusted confident
  diagnoses), read-only `verify` (quarantines six prior deficient verdicts and
  proves a synthetic future failed-control outcome cannot become trusted),
  guarded `apply --confirm-reviewed` with pre-apply verification and retained
  pre-apply snapshot, and `rollback` preserving cursor/ledger/counters.
- `deploy/ocelot-autonomous-causal-investigator-v2.service` + `.timer` and
  `deploy/ocelot-experiments-control-gate-guard.service` + `.timer` — additive
  user units (not enabled by this work).
- `tests/test_ocelot_autonomous_causal_investigator_v2.py` — scoped gates.

## Audit, quarantine and boundaries

- All six prior `confirmed_gap` verdicts from the experiments state (whose
  matched controls were 1/2 or 0/1) are projected read-only and quarantined:
  `trusted=0`, `quarantine=1`, `corrected_verdict=deferred_unknown`,
  `quarantine_status=quarantined_control_gate_incomplete`; failed prior
  controls are recorded and quarantined as not diagnoses.
- Attributed causes (`graph_native_parse_gap`, `competing_plan_arbitration`)
  exist in graph data only from independent fresh ordinary-worker trials
  (`prior_findings_used=0`, `evidence_basis=independent_fresh_ordinary_worker_only`).
- Source-fact lookup is explicitly `explicit_non_claim` (no source answer and
  no abstention-consumer repair is claimed).
- Contextless tests are explicitly `explicit_non_claim` (never proof of live
  context loss; no answer guessed/injected).
- Upstream control-gate defect is audited as read-only source facts: the
  confirmed-gap and handoff rules do not compare `control_passes` /
  `control_total` in their `where` gates. The additive guard fixes this
  fail-closed for future failed controls; it creates no trusted diagnosis.

## Operator runbook — exact commands (review before deployment)

```bash
STATE="$HOME/.local/state/ocelot-autonomous-causal-investigator-v2"
WORKER="$HOME/.local/state/ocelot-independent-worker"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
EXP="$HOME/.local/state/ocelot-autonomous-experiments"
GUARD_STATE="$HOME/.local/state/ocelot-experiments-control-gate-guard"
REPO="$HOME/ozma/ocelot"
cd "$REPO"

# 0. Scoped gates (fresh-subprocess ordinary-worker parser smoke + rules):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 -m pytest -q tests/test_ocelot_autonomous_causal_investigator_v2.py

# 1. Reproducibility (no diff expected):
python3 tools/build_autonomous_causal_investigator_v2_seed.py
python3 tools/build_causal_investigator_v2_manifests.py
python3 tools/build_experiments_control_gate_guard_seed.py
git diff -- seeds/autonomous_causal_investigator_v2.json \
  evaluation/reports/ocelot_autonomous_causal_investigator_v2_validation_cases_20261219.json \
  evaluation/reports/ocelot_autonomous_causal_investigator_v2_sealed_cases_20261219.json \
  seeds/experiments_control_gate_guard.json

# 2. Read-only control-gate review (fail closed exit 7 while six untrusted):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_experiments_control_gate_guard.py review \
  --experiments-state "$EXP" --fail-on-untrusted
# Disposable verify (does not modify experiments):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_experiments_control_gate_guard.py verify \
  --experiments-state "$EXP"

# 3. Init v2 own protected state:
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator_v2.py init \
  --state "$STATE"

# 4. One bounded cycle (read-only upstream; fresh-subprocess probes; own state):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator_v2.py run \
  --state "$STATE" --worker-state "$WORKER" --curiosity-state "$CUR" \
  --experiments-state "$EXP" --source-root "$REPO" --once

# 5. Privacy-safe status / verified load:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v2.py status \
  --state "$STATE" --worker-state "$WORKER" --curiosity-state "$CUR" \
  --experiments-state "$EXP" --source-root "$REPO" --verify-load
cat "$STATE/health.json" "$STATE/last_run.json"

# 6. Fail-closed STOP (own + upstream STOP flags):
touch "$STATE/STOP"   # rm -f "$STATE/STOP" for explicit resume

# 7. Pre-apply real ordinary-worker verification (fail closed exit 6):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator_v2.py \
  verify-candidate --state "$STATE" --worker-state "$WORKER" \
  --curiosity-state "$CUR" --experiments-state "$EXP" --source-root "$REPO"

# 8. Selective withdrawal / restoration of candidate policy:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v2.py control \
  --state "$STATE" --action withdraw \
  --repair-key repair:graph_native_parser_v1 --reason "reviewed"
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v2.py control \
  --state "$STATE" --action restore \
  --repair-key repair:graph_native_parser_v1 --reason "reviewed"

# 9. Explicit reviewed worker apply (ONLY after stopping worker / deliberate
#    rollout decision; stale base exits 6; pre-apply ordinary-worker gate is
#    automatic and fail-closed):
systemctl --user stop ocelot-independent-worker
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v2.py apply-worker \
  --state "$STATE" --worker-state "$WORKER" \
  --repair-key repair:graph_native_parser_v1 --reason "reviewed rollout"
# Reversible worker rollback preserving new worker evidence cursor/ledger:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v2.py rollback-worker \
  --state "$STATE" --worker-state "$WORKER" --reason "reviewed rollback"

# 10. Verified own-state rollback (candidate removed when restored graph has
#     no adopted candidate):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator_v2.py rollback \
  --state "$STATE" --to-generation <N> --reason "reviewed rollback"

# 11. Separately deployable guarded control-gate upgrade (disposable/copy
#     first; I handle live services — run only after review):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_experiments_control_gate_guard.py apply \
  --experiments-state "$EXP" --state "$GUARD_STATE" --confirm-reviewed \
  --reason "reviewed upgrade"
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_experiments_control_gate_guard.py rollback \
  --experiments-state "$EXP" --state "$GUARD_STATE" --reason "reviewed rollback"

# 12. Reproduce isolated trial/report (new report file only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_causal_investigator_v2_experiment.py \
  --output evaluation/reports/ocelot_autonomous_causal_investigator_v2_20261219.json

# 13. Install timers ONLY after explicit review (NOT enabled by this work):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-causal-investigator-v2.service \
   deploy/ocelot-autonomous-causal-investigator-v2.timer \
   deploy/ocelot-experiments-control-gate-guard.service \
   deploy/ocelot-experiments-control-gate-guard.timer \
   ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now \
  ocelot-autonomous-causal-investigator-v2.timer
systemctl --user list-timers \
  ocelot-autonomous-causal-investigator-v2.timer
```

## Verification and report

`evaluation/reports/ocelot_autonomous_causal_investigator_v2_20261219.json`
records: seed/manifest reproducibility; v1 preservation/read-only live hashes;
v2 validation and sealed fresh wording families through fresh probe
subprocesses with empty investigator imports; parent vs candidate, sham,
no-repair, mapping-withdrawn (learned mapping required), guard-withdrawn
(arbitration required), selective withdrawal and restoration; unrelated
temporal/target/source/session/safety regressions; real unmodified worker CLI
`run --once` with a candidate checkpoint and inbox event; guarded
verify/apply/stale/rollback on disposable copies; own-state rollback;
STOP/lease/corrupt/bounds failure semantics; control-gate guard review/verify/
apply/rollback; source hashes and privacy checks. Exact source hashes in that
report are authoritative for the reviewed snapshot.

## Known limits

- The structural parser is bounded to English single-space unquoted relation
  surfaces with an explicit before/after connective and explicit first/later
  order cue; unsupported surfaces, ambiguity, negation, compounds and scope
  leaks fail closed and preserve matched unchanged-worker behavior.
- Source-fact lookup and contextless follow-ups remain explicit non-claims; no
  source repair via abstention and no contextless proof of live context loss
  is made.
- Prior six untrusted verdicts remain quarantined; attribution rests only on
  independent fresh ordinary-worker evidence.
- No live deployment, timer enablement, promotion or service change is
  performed here.
