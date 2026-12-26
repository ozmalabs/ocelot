# Ocelot autonomous experiment refinement — live method reuse

Additive production integration that closes the gap where the retained
`MethodShape` could only guide a held-out problem (`prob.scope == "heldout"`).
The deployed second generation state has one adopted method (`derived_correct`)
and one rejected competing method; `deploy/.../live.conf` intentionally runs
the production unit without `--heldout-key`.  This module makes future
eligible fresh/revised **real** designs use the retained method first.

It is implemented in NEW files only; no existing running script, seed, model,
state, unit, timer, live checkpoint, prior report or STOP flag is edited.

## Files

- `seeds/autonomous_experiment_refinement_live_reuse.json` +
  `tools/build_autonomous_experiment_refinement_live_reuse_seed.py` — rules-only
  additive seed: 9 Rust graph rules, no nodes/edges/productions, no held-out
  literal, no operation names, no family names and no answer strings.
- `scripts/ocelot_experiment_refinement_live_reuse_migrate.py` — guarded,
  idempotent, copy-safe migration that appends the rules to a stopped
  refinement state checkpoint through the unmodified commit machinery
  (rollback snapshot retained).  Refuses the default live state without
  `--allow-live-state`, an active writer lease (exit 2), a STOP flag (exit 4),
  corrupt/partial state (exit 3).  Replay is a no-op (`idle`).
- `domains/experiment_refinement_live_reuse.py` — mechanical readback only.
- `scripts/ocelot_experiment_refinement_live_reuse_experiment.py` — isolated
  source-hashed trial on disposable copies of the reviewed live state
  (worker gen4, curiosity gen17, experiments gen4 read-only) executing the
  exact production unit command from `live.conf` (no `--heldout-key`).
- `tests/test_ocelot_experiment_refinement_live_reuse.py` — scoped gates.
- `evaluation/reports/ocelot_experiment_refinement_live_reuse_20261219.json`
  — source-hashed report and checks.

## What the added graph rules do

1. `arlr_gate_real_design_execution` — pauses every unmeasured real design
   candidate before the ordinary worker can measure its response.
2. `arlr_mark_real_design_method_match` — matches an adopted,
   lineage-current method shape against the fresh design's calibrated
   signature (`Covers(template, signature)`), requiring evidence designs
   that were judged and whose `problem_key`/`subject_key` are strictly
   disjoint from the target problem/subject and from the target design.
3. `arlr_select_real_design_by_method` — chooses the lexicographically first
   covered unmeasured design **only when no design observation exists**, sets
   `method_match`/`matched_method_key`/`selected`/`selected_design_key` and
   writes a `LiveReuseDecision` ledger node recording disjoint evidence,
   pre-measurement phase, zero design observations at selection, calibration
   cost (10 probes), guard cost (5) and scoring cost (1).
4. `arlr_defer_real_no_method`, `arlr_defer_real_guards_failed`,
   `arlr_defer_real_no_covered_design` — honest deferral with no measurement.
5. `arlr_reopen_real_on_method` — reopen only when a current method is
   restored.
6. `arlr_finalize_real_selected` — finalize only after the chosen design is
   judged (`live_reuse_gain = design.discriminating`).
7. `arlr_defer_unselected_real_designs` — the other candidates stay unmeasured
   and are marked `deferred_unselected_by_method`.

The rules never use a held-out key, operation name, family-specific answer or
benchmark, never set `feedback_eligible`, never emit handoffs, and preserve
existing quarantined outcomes and diagnoses.

## Operator runbook (supervised deployment after review)

```bash
EXP="$HOME/.local/state/ocelot-autonomous-experiment-refinement"
WORK="$HOME/.local/state/ocelot-independent-worker"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
EXPS="$HOME/.local/state/ocelot-autonomous-experiments"
REPO="$HOME/ozma/ocelot"
cd "$REPO"

# 0. Reproduce seed + gates + report (copies only):
python3 tools/build_autonomous_experiment_refinement_live_reuse_seed.py
git diff -- seeds/autonomous_experiment_refinement_live_reuse.json
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  pytest -q tests/test_ocelot_experiment_refinement_live_reuse.py
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_experiment.py \
  --output evaluation/reports/ocelot_experiment_refinement_live_reuse_20261219.json

# 1. Review migration on a disposable COPY first (default live state refused):
COPY="$(mktemp -d)"
cp -a "$EXP" "$COPY/refinement"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_migrate.py migrate \
    --state "$COPY/refinement"
# Replay must report status=idle, committed=false, same generation/sha.
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_migrate.py migrate \
    --state "$COPY/refinement"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_live_reuse_migrate.py status \
    --state "$COPY/refinement"

# 2. Verify rollback on the COPY (existing rollback command unchanged):
#    use previous_generation from the migrate output (2 for gen2 live state).
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py rollback \
    --state "$COPY/refinement" --to-generation 2 \
    --reason "reviewed rollback pre-migration"

# 3. Exact production unit command from live.conf, on the COPY (NO --heldout-key):
PYTHONPATH="$REPO/runners/dsl/python:$REPO" OZMA_SEED_PERSIST_DISABLED=1 \
  /usr/bin/python3 scripts/ocelot_autonomous_experiment_refinement.py run \
    --state "$COPY/refinement" \
    --worker-state "$WORK" --curiosity-state "$CUR" \
    --experiments-state "$EXPS" --source-root "$REPO" \
    --max-forks-per-run 128 --once

# 4. Supervised live rollout (operator only): stop the existing service,
#    migrate the stopped live state with explicit acknowledgement, then
#    restart the UNCHANGED existing unit/timer:
# systemctl --user stop ocelot-autonomous-experiment-refinement.service
# python3 scripts/ocelot_experiment_refinement_live_reuse_migrate.py migrate \
#   --state "$EXP" --allow-live-state
# systemctl --user start ocelot-autonomous-experiment-refinement.service
# Rollback if needed using the previous_generation in migrate output:
# python3 scripts/ocelot_autonomous_experiment_refinement.py rollback \
#   --state "$EXP" --to-generation <PREV> --reason "reviewed rollback"
```

## Measured trial and limits

The trial executes the exact production unit command (parsed from the
unmodified `live.conf`, no `--heldout-key`) on copies of the reviewed live
state: migration gen2→gen3 (53→62 rules), idempotent replay, rollback to 53
rules, live-copy idle with zero forks, a genuine real-mode
leave-one-request-out replay selecting the retained method's design before
any design observation (only 1 of 6 candidates measured), no-method deferral,
wrong-method activation (gain 0), withdraw/restore (defer then 1-fork reopen),
stale-worker invalidation, STOP flags (exit 4), restart/ledger preservation,
zero-fork repeat and prior quarantine preservation.  Exact per-check results
are in the report.

Explicit limitations: the fresh contrast is a real-mode leave-one-request-out
replay on copies, not a newly arrived user request; stale-worker guards may
fail before method selection; unselected candidates are intentionally not
measured so existing all-designs-judged diagnosis finalization does not
advance for the replayed problem; no live deployment, unit/timer change,
service restart, outbox emission or curiosity handoff is performed.
