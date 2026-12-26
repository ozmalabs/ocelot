# Ocelot autonomous experiment refinement — live method reuse v2

Additive v2 closes the two v1 deployment gaps while preserving v1 files,
existing reports, existing executables, units, timers and the live gen-2
state (which is still UNMIGRATED; no live edit was made here).

v1 could only guide a held-out or leave-one-request-out replay: its matcher
depended on global `experiments_sha256` equality and globally gated every
fresh real design.  A genuinely new supported request advances the experiments
checkpoint (and can advance the worker checkpoint), so the base seed's global
`arf_check_method_lineage` rule marks the retained method `stale_lineage`
before v1 can use it; and with no method v1's gate prevents the ordinary
discovery probes from ever running.

v2 adds a scoped relevant-lineage validation on the Rust graph, gates fresh
real temporal designs only while a valid relevant-lineage method exists,
falls back to the original bounded discovery path otherwise, releases
alternatives after a failed method, and closes diagnosis explicitly when
method-selected candidates intentionally remain unmeasured.  No held-out key
is used, no operation/family/answer literal is in the seed, and no handoff or
task-success claim is produced from diagnostic gain.

## Files (new only)

- `seeds/autonomous_experiment_refinement_live_reuse_v2.json` +
  `tools/build_autonomous_experiment_refinement_live_reuse_v2_seed.py` —
  rules-only additive seed (`arlr2_*`, 18 Rust graph rules; no nodes, edges,
  productions, held-out key, operation names, family names or answers).
- `scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py` — guarded,
  idempotent, copy-safe migration on the unmigrated gen-2 state.  Refuses the
  default live state without `--allow-live-state` (exit 3), active writer lease
  (exit 2), STOP flag (exit 4), corrupt/partial state or v1 rules present
  (exit 3), bound breach (exit 5).  Replay is an idle no-op.  Existing rollback
  command restores the previous generation.
- `domains/experiment_refinement_live_reuse_v2.py` — mechanical readback only.
- `scripts/ocelot_experiment_refinement_live_reuse_v2_experiment.py` —
  disposable-copy forward proof and source-hashed report generator.
- `tests/test_ocelot_experiment_refinement_live_reuse_v2.py` — scoped static and
  source-hash gates.
- `evaluation/reports/ocelot_experiment_refinement_live_reuse_v2_20261219.json`
  — measured forward proof and controls (source hashes, commands, results).

## What the v2 rules decide

1. **Scoped validation.** A method is reusable only when its OWN evidence
   designs, operation/form capability records, calibration control/reversal
   probes, five guard probes, scoring lineage and current worker checkpoint
   are consistent with the current source worker.  Unrelated experiments
   checkpoint advances are recorded as an ignored delta; the base global
   `stale_lineage`/`lineage_current=0` guard is NOT rewritten or bypassed.
   Relevant changes (evidence design, operation/rules, guard, calibration or
   worker checkpoint) invalidate reuse with an explicit reason.
2. **Pre-measurement choice.** When a validated relevant-lineage method exists
   on a fresh real temporal problem, gated designs are matched against the
   method template after calibration/guard/scoring; the lexicographically
   first covered unmeasured design is selected before any design response is
   measured, and unselected candidates are explicitly deferred unmeasured.
3. **No deadlock / no frozen discovery.** With no valid method, a withdrawn
   method or an inapplicable method, rules do not gate designs: the original
   bounded discovery path measures all candidates and finalizes diagnosis.
4. **Failed method refines alternatives.** If the method-selected design is
   judged non-discriminating, the method-failed fallback decision is recorded
   and the remaining gated candidates are released for ordinary alternative
   refinement; repeat runs are idle (no spin/freeze).
5. **Diagnosis lifecycle.** After a successful method-guided choice, the
   diagnosis is closed as explicit `unidentifiable_deferred` with
   `testability_established=0`, `feedback_eligible=0`,
   `original_failure_preserved=1`, and no handoff/outbox record.  Diagnostic
   gain is recorded with `reuse2_task_success_inferred=0`; no task success is
   inferred and no unsupported capability verdict is produced.
6. **Controls.** Existing operator `withdraw`/`restore`/`activate` events are
   mirrored into v2 state so a base `stale_lineage` rewrite cannot erase
   operator intent; old applied events are synced once and never replayed.

## Measured forward-only proof (disposable copies only)

`scripts/ocelot_experiment_refinement_live_reuse_v2_experiment.py` performs:

- migration of a copy of the actual unmigrated gen-2 live refinement state
  (53 → 71 rules, gen 2 → 3), idempotent replay, guarded STOP/lease/default
  live refusal, rollback to 53 rules and remigration;
- one genuinely new distinct supported request originated in a copy of the
  actual curiosity state (all 12 prior request/evidence nodes preserved), then
  the **actual experiments module** produces a NEW plan and NEW checkpoint;
- the **actual production refinement command parsed from unmodified
  `live.conf`** (NO `--heldout-key`) on a disposable copy: the retained method
  selects the lexicographically first covered candidate before any candidate
  response (1 of 6 designs measured; 17 problem probes + 3 baseline-refresh
  forks = 20 forks), despite the experiments checkpoint advancing from
  `d0d78c18…` to a new sha (base method remains `stale_lineage`, v2 scoped
  validation is valid);
- strict evidence disjointness (target problem/subject/design vs both evidence
  designs/problems/subjects) and relevant-lineage checks from evidence,
  capability/operations, all five guards, calibration control/reversal and
  scoring lineage;
- controls on separate disposable copies: no-method (original path, 25 forks,
  all 6 designs judged, no v2 decision), withdrawn (original path),
  restored (method selects again, 20 forks), wrong-method activated (selects
  its failure-encoded design before response, then releases the other 5
  alternatives for refinement, repeat idle), four relevant invalidations
  (evidence, operation/rules, guard, calibration), changed worker fail closed
  and newly reverified method after actual learning under the changed worker
  (third fresh request selects the new method before response), own/worker/
  curiosity/experiments STOP flags (exit 4, no state change), idle repeat,
  privacy scan, prior report/outcome/quarantine preservation and live state
  snapshot unchanged.

Exact measured details are in the JSON report.

## Operator runbook (supervised deployment only; not executed here)

```bash
EXP="$HOME/.local/state/ocelot-autonomous-experiment-refinement"
WORK="$HOME/.local/state/ocelot-independent-worker"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
EXPS="$HOME/.local/state/ocelot-autonomous-experiments"
REPO="$HOME/ozma/ocelot"
cd "$REPO"

# 0. Reproduce seed, scoped gates and report (copies only):
python3 tools/build_autonomous_experiment_refinement_live_reuse_v2_seed.py
git diff -- seeds/autonomous_experiment_refinement_live_reuse_v2.json
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  pytest -q tests/test_ocelot_experiment_refinement_live_reuse_v2.py
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_v2_experiment.py \
  --output evaluation/reports/ocelot_experiment_refinement_live_reuse_v2_20261219.json

# 1. Review migration on a disposable COPY first (default live state refused):
COPY="$(mktemp -d)"
cp -a "$EXP" "$COPY/refinement"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py migrate \
    --state "$COPY/refinement"
# Replay must report status=idle, committed=false, same generation/sha.
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py migrate \
    --state "$COPY/refinement"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py status \
    --state "$COPY/refinement"

# 2. Verify rollback on the COPY (existing rollback command unchanged):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py rollback \
    --state "$COPY/refinement" --to-generation 2 \
    --reason "reviewed rollback pre-v2-migration"

# 3. Optional exact production unit command on COPY (NO --heldout-key):
PYTHONPATH="$REPO/runners/dsl/python:$REPO" OZMA_SEED_PERSIST_DISABLED=1 \
  /usr/bin/python3 scripts/ocelot_autonomous_experiment_refinement.py run \
    --state "$COPY/refinement" \
    --worker-state "$WORK" --curiosity-state "$CUR" \
    --experiments-state "$EXPS" --source-root "$REPO" \
    --max-forks-per-run 128 --once

# 4. Supervised live rollout (operator only): stop the service, migrate the
#    stopped live state with explicit acknowledgement, restart the UNCHANGED
#    existing unit/timer:
systemctl --user stop ocelot-autonomous-experiment-refinement.service
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_v2_migrate.py migrate \
    --state "$EXP" --allow-live-state
systemctl --user start ocelot-autonomous-experiment-refinement.service

# Rollback if needed (existing rollback command; use previous_generation from
# the migrate output, 2 for the current gen-2 live state):
systemctl --user stop ocelot-autonomous-experiment-refinement.service
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py rollback \
    --state "$EXP" --to-generation 2 --reason "reviewed rollback"
systemctl --user start ocelot-autonomous-experiment-refinement.service
```

## Honest limits

- All proof runs are on disposable copies; this work did not deploy, restart
  a service, edit a unit/timer, write live state, call network/teacher or
  handoff/outbox.
- The forward request is synthetic, distinct and supported; it is injected
  into a curiosity copy as external intake while preserving all existing
  nodes.  The experiments module and production refinement command are the
  unmodified actual modules.
- The changed-worker reverification control isolates pre-existing pending
  requests by status (no node deletion) so the actual experiments module can
  produce fresh plans under the changed worker without reprojecting all prior
  subjects; the main forward proof does not isolate or alter any prior
  request.
- Unselected method candidates are intentionally never executed; the diagnosis
  is therefore explicit deferral, not a supported capability verdict and not
  a handoff.
- Source hashes in the report are point-in-time; regenerate the report after
  any source edit.
