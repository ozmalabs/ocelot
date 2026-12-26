# Ocelot autonomous experiment refinement and reusable method shape

Additive standalone module that inspects the actual gen4 autonomous-experiment
failures (24 deferred outcomes across 12 plans, 12 failed-control outcomes
quarantined) and the 12 pending curiosity requests (gen17) **read-only**,
reproduces the stored baseline cases on disposable worker snapshots through
the ordinary unmodified worker `_apply_turn` in fresh subprocesses, composes
competing single-axis experimental designs from held graph operations, learns
a persistent method shape from contrastive observed outcomes with
`AntiUnifyWitness`/`Covers`/`FixedCount`, applies it to a disjoint held-out
problem, and emits provenance-bound feedback to curiosity only for fully
validated capability verdicts.

It owns only `~/.local/state/ocelot-autonomous-experiment-refinement` (mode
`0700`, files `0600`). It reads worker/curiosity/experiments state read-only
(commit and checkpoint hashes verified; STOP flags respected), copies worker
snapshots into disposable forks inside its own state, and never writes
daemon/Qwen/worker/curiosity/experiments state, live checkpoints, prior
reports or STOP flags. No network, teacher/model, daemon contact, host action
or supplied code execution exists.

## Files

- `seeds/autonomous_experiment_refinement.json` +
  `tools/build_autonomous_experiment_refinement_seed.py` — modular graph seed:
  53 Rust rules, 34 Γ productions (including the load-bearing single-axis
  `uses_operation` gate), held probe-form templates, 8 held design operations,
  guard/calibration/scoring specs and reply cues. No raw request text, no
  expected answers and no per-case selector.
- `domains/autonomous_experiment_refinement.py` — mechanical
  projection/readback only (requests, source plans/outcomes/cases, trace/AST
  oracle facts, raw probe facts, control events, privacy-safe readback).
- `scripts/ocelot_experiment_refinement_worker_probe.py` — fresh-subprocess
  ordinary-worker probe; imports only unmodified
  `scripts/ocelot_independent_worker.py`, calls `_apply_turn` on a disposable
  checkpoint, imports no refinement module, injects nothing, saves nothing.
- `scripts/ocelot_autonomous_experiment_refinement.py` — standalone bounded
  service: exclusive lease, STOP/upstream STOP fail-closed, verified upstream
  archives, disposable forks, independent trace/AST oracle execution,
  bounded probe execution, atomic commit, history/rollback, health/status,
  graph-native method controls (`withdraw`/`restore`/`activate`), privacy-safe
  readback and provenance-bound outbox.
- `seeds/autonomous_experiment_refinement_verified_handoff.json` +
  `tools/build_autonomous_experiment_refinement_handoff_seed.py` +
  `domains/experiment_refinement_verified_handoff.py` +
  `scripts/ocelot_experiment_refinement_verified_handoff_migrate.py` —
  additive guarded consumer for a **copy** of curiosity state: accepts only
  audited, fully validated refinement verdicts from this producer with current
  worker lineage; rejects generic/spoofed/partial/stale records; preserves
  prior quarantines and unrelated knowledge; idempotent replay.
- `scripts/ocelot_autonomous_experiment_refinement_experiment.py` — isolated
  source-hashed trial on disposable copies producing
  `evaluation/reports/ocelot_autonomous_experiment_refinement_20261219.json`.
- `deploy/ocelot-autonomous-experiment-refinement.service` +
  `.service.d/isolation.conf` + `.timer` — user units (not enabled here).
- `tests/test_ocelot_autonomous_experiment_refinement.py` — scoped gates and a
  fast disposable source-fact smoke.

## What the graph knows and does

- **Baseline reproduction (headline preserved).** All 32 stored cases are
  replayed on their recorded worker generations (gen3 snapshots for old plans,
  gen4 for current plans). All 32 reproduce their stored reply hash/outcome;
  the 12 quarantined outcomes remain the headline. The new 12-request report
  is separate from the 24 source outcomes.
- **Diagnosis per actual request.** Four temporal requests are localized:
  `quoted_later` control/reversal calibration fails on both orders while
  matched `quoted_first`, `plain_later`, `tell_first` and
  `prior_question_later` controls pass both orders; order-swap of the failed
  form still fails; the context design with a prior answered question passes;
  sham/absence/cross-session/negative/scope guards all pass; and the echo probe
  shows token containment would falsely pass a refusal reply (exact answer
  scoring rejects it). Two source-fact requests and six deferred shapes remain
  deferred with precise missing oracle/context reasons.
- **Competing designs from held operations.** Rules create one-axis designs
  from held forms/operations, link only admissible single-axis designs through
  Γ, then run exact-answer/aspect scoring. The unchanged repeat is never
  admissible/selected; its observed failure is a negative control.
- **Persistent learned method shape.** The graph selects the smallest
  discriminating form design and a context design from a different real
  problem, takes `AntiUnifyWitness` (retaining template + witness), requires
  coverage of both evidence designs, `FixedCount >= 8`, no coverage of any
  observed failed design, and matching worker/experiments lineage. A competing
  failure-derived shape (quoting the failed `quoted_later` form) is minted and
  explicitly rejected. The adopted shape persists as a native Dict template in
  the protected checkpoint and is reused after reload.
- **Held-out effect.** On a disjoint fresh trace/content problem, the learned
  shape selects `op:plain_later_form` and yields gain 1; no method defers;
  activating the competing wrong method selects `op:order_swap_quoted_later`
  and yields gain 0; selective withdrawal defers then restoration reopens only
  the held-out selection and executes one probe (no real-problem re-run).
- **Feedback path.** No fully validated capability verdict is produced for the
  12 inconclusive live requests, so the real outbox has zero records and a
  curiosity copy migration is an unchanged no-op (12 pending remain). On a
  clearly labelled synthetic contract copy, the guarded consumer accepts one
  fully validated record, creates verified witness/conclusion/retained
  knowledge, is idempotent on replay, and rejects tampered/partial/wrong-worker
  records. No auto-promotion and no worker/curiosity live write.

## Operator runbook — exact commands

```bash
EXP="$HOME/.local/state/ocelot-autonomous-experiment-refinement"
WORK="$HOME/.local/state/ocelot-independent-worker"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
EXPS="$HOME/.local/state/ocelot-autonomous-experiments"
REPO="$HOME/ozma/ocelot"
cd "$REPO"

# 0. Reproducibility + scoped gates:
python3 tools/build_autonomous_experiment_refinement_seed.py
python3 tools/build_autonomous_experiment_refinement_handoff_seed.py
git diff -- seeds/autonomous_experiment_refinement.json \
  seeds/autonomous_experiment_refinement_verified_handoff.json
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  pytest -q tests/test_ocelot_autonomous_experiment_refinement.py

# 1. Initialize own protected state (or let the first run create it):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_experiment_refinement.py init --state "$EXP"

# 2. One bounded refinement/held-out cycle (upstream read-only; disposable forks):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_experiment_refinement.py run \
    --state "$EXP" --worker-state "$WORK" --curiosity-state "$CUR" \
    --experiments-state "$EXPS" --source-root "$REPO" \
    --heldout-key heldout:artifact_sequence_v1 \
    --max-forks-per-run 128 --once

# 3. Privacy-safe status / health / verified load:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py status \
    --state "$EXP" --worker-state "$WORK" --curiosity-state "$CUR" \
    --experiments-state "$EXPS" --verify-load
cat "$EXP/health.json" "$EXP/last_run.json"

# 4. Fail-closed STOP (own; worker/curiosity/experiments STOP also block):
touch "$EXP/STOP"
rm -f "$EXP/STOP"     # explicit operator resume

# 5. Reviewed method controls (graph events on own state):
#    (get a method key from status methods[].method_key)
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py control \
    --state "$EXP" --action withdraw --method-key <METHOD_KEY>
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py control \
    --state "$EXP" --action restore --method-key <METHOD_KEY>
#    control --action activate --method-key <WRONG_KEY> is a review/trial
#    control and deactivates other adopted methods.

# 6. Verified rollback to a retained snapshot generation:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiment_refinement.py rollback \
    --state "$EXP" --to-generation <N> --reason "reviewed rollback"

# 7. Provenance-bound curiosity consumer — ONLY on a stopped reviewed COPY:
systemctl --user stop ocelot-autonomous-curiosity.service  # only on rollout
COPY="$(mktemp -d)"
cp -a "$CUR" "$COPY/curiosity"
cp -a "$WORK" "$COPY/worker"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_experiment_refinement_verified_handoff_migrate.py migrate \
    --curiosity-state "$COPY/curiosity" \
    --observations "$EXP/outbox/curiosity_observations.jsonl" \
    --worker-state "$COPY/worker"
# Re-run: must report idle, duplicates = accepted, accepted 0 on replay.
# A live curiosity copy with zero outbox records stays unchanged (12 pending).

# 8. Install the user timer only after explicit human review (not enabled):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-experiment-refinement.service \
   deploy/ocelot-autonomous-experiment-refinement.timer \
   ~/.config/systemd/user/
cp -a deploy/ocelot-autonomous-experiment-refinement.service.d \
   ~/.config/systemd/user/ocelot-autonomous-experiment-refinement.service.d
systemctl --user daemon-reload
systemctl --user enable --now ocelot-autonomous-experiment-refinement.timer
systemctl --user list-timers ocelot-autonomous-experiment-refinement.timer
journalctl --user -u ocelot-autonomous-experiment-refinement.service -n 50

# 9. Reproduce the isolated source-hashed trial/report (copies only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_experiment_refinement_experiment.py \
  --output evaluation/reports/ocelot_autonomous_experiment_refinement_20261219.json
```

## Measured trial (2026-12-19, disposable copies of actual live states)

Command: item 9 above. Result: **37/37 checks passed**, 0 failures, live
services/state untouched, 0 network/teacher/model/host/daemon calls, no live
state writes, and 92 raw user/probe texts checked absent from the report.

- Real cycle: 126 forks (~54 s), generation 1→2; immediate rerun idle (0
  forks, same generation). Counts: 12 requests/12 diagnoses, 24 source
  outcomes, 12 plans, 32 stored baseline cases reproduced 32/32, 6 problems,
  28 designs, 40 calibration probes, 20 guard probes, 6 scoring probes, 126
  observations, 2 methods (1 adopted correct, 1 rejected competing), 0
  handoffs. Γ composition check: 20/20 real design-operation edges admissible,
  0 bad.
- Diagnoses: 4 temporal localized (`diagnostic_localized`, testability
  established, form/control and prior-context separated, order ruled out,
  scoring false-positive detected, guards passed), 8 deferred (2 source-fact
  missing independent oracle/context + 6 deferred shapes). Original failures
  remain preserved (`original_failure_preserved=1` on all 12).
- Learned method: `derived_correct` adopted with 13 fixed signature positions
  over form/context evidence from distinct problems; `derived_competing`
  rejected. Native template persists after checkpoint reload.
- Held-out arms (disjoint `heldout:artifact_sequence_v1`): learned gain 1
  (`op:plain_later_form`, 17 forks), no-method deferred (16 forks, no target),
  wrong-method gain 0 (`op:order_swap_quoted_later`, 17 forks),
  withdraw→deferred then restore→gain 1 with only 1 extra fork, learned idle
  rerun 0 forks/same generation. No unchanged repeat selected.
- Negative controls passed: own/worker/curiosity/experiments STOP exit 4,
  concurrent lease exit 2, bounds exit 5, corrupt checkpoint exit 3, injected
  fault before commit left previous generation intact, verified rollback to
  baseline removed methods and rollback to learned restored the adopted method.
- Feedback: real outbox 0 records; curiosity copy migration accepted 0 and
  left 12 pending/2 retained unchanged. Synthetic contract copy accepted 1
  then replay duplicate 1 idle; 3 bad records (tampered, partial, wrong worker)
  rejected with no commit. Worker checkpoint sha checked; daemon_contacted
  false; auto_promoted false.

Exact per-check, per-request, per-outcome and per-arm detail is in
`evaluation/reports/ocelot_autonomous_experiment_refinement_20261219.json`.

## Bounds, durability, STOP, lease, rollback and privacy

- Exclusive non-blocking `flock` on `refinement.lock`; second writer exits 2.
- Own STOP or worker/curiosity/experiments STOP exits 4 before writes/forks.
- Atomic checkpoint `.tmp` → fsync → rename → dir fsync → atomic `commit.json`;
  injected crash before rename leaves previous generation intact.
- Bounds (`--max-nodes`, `--max-checkpoint-bytes`,
  `--max-worker-checkpoint-bytes`, `--max-curiosity-checkpoint-bytes`,
  `--max-experiments-checkpoint-bytes`, `--max-subjects`,
  `--max-forks-per-run`, `--max-outbox-bytes`, `--max-snapshots`) exit 5
  without publish; per-run fork quota leaves remaining pending probes for a
  bounded later cycle.
- Corrupt commit/checkpoint hashes/sizes or ordinary-probe import/source/hash
  mismatch exit 3; verified rollback requires a retained snapshot and reloads.
- Idempotence/no-spin: unchanged upstream digest, completed probes, adopted
  method and completed held-out problem produce idle with 0 forks and no
  generation growth; restored method reopens only the deferred held-out
  selection; no unchanged repeat is selected.
- Privacy: status/health/last_run/report contain only hashes, counts,
  structural keys/enums and provenance metadata; no raw request text, probe
  turns or released reply text. Raw probe facts remain only in the module's
  own 0600 protected graph state; synthetic contract records are clearly
  labelled and disposable.

## Known limits

- Original gen4 failures remain the headline: localization of form/prior
  context and demonstrated testability are **not** a fix or a capability
  verdict for the 12 user requests.
- The two read-only source-fact requests remain unidentifiable without an
  independently executable source-grounded oracle/context; no teacher/network
  was used. The six unsupported shapes remain deferred by construction.
- Zero fully validated capability verdicts were emitted for live requests, so
  the real curiosity handoff is empty; the guarded consumer was demonstrated
  on a synthetic contract record on a disposable copy only.
- The held-out problem is a disjoint executed-trace content/form instance, not
  a new real user request; the timer is added but not enabled and all live
  rollout/apply steps remain explicit human review.
- Source AST extraction is over declared allowlisted files/symbols; source
  changes require a new cycle/worker revision.
