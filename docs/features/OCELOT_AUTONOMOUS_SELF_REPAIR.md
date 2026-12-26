# Ocelot autonomous self-repair from retained diagnoses

Additive standalone module and protected state for repairing a capability
gap retained by the autonomous curiosity investigator.  It is separate from
the production conversation daemon, the independent worker and the Qwen
worker.  The module reads the curiosity state and independent-worker state
**read-only**, forks disposable worker copies inside its own protected state,
and persists only an isolated **candidate** checkpoint until an operator
explicitly applies it.  The service/timer files are included but are not
enabled by this work.

## Files

- `seeds/autonomous_self_repair.json` — graph data emitted by
  `tools/build_autonomous_self_repair_seed.py`: two seed nodes (policy and
  generic rule-shape template), Γ productions for all repair edge types, and
  **rules** that own diagnosis selection, causal reproduction judgement,
  trace-contrast derivation, `AntiUnify`/`AntiUnifyWitness`/`Covers` mapping
  derivation, competing-proposal construction, independent-validation
  scoring, adoption/rejection, withdrawal/restoration and deduplication.
- `domains/autonomous_self_repair.py` — mechanical projection/readback only:
  verified retained diagnoses, trace facts, hashed probe observations, frozen
  validation cases/results, operator control events and privacy-safe rows.
  No selection, derivation, scoring, adoption/rejection or lifecycle decision
  lives here.
- `scripts/ocelot_autonomous_self_repair.py` — standalone CLI and mechanical
  host harness: protected state, exclusive lease, atomic commit/history,
  verified rollback, STOP/worker-STOP fail-closed, read-only upstream
  verification, disposable worker forks, sandboxed local executed traces,
  frozen validation runner, candidate checkpoint build + reload proof, and
  explicit operator worker integration/rollback/control commands.
- `tools/build_self_repair_manifests.py` — deterministic generator of the
  frozen disjoint validation and sealed probe manifests.  Manifest cases
  contain wording/trace shapes but **no expected answer surfaces**: expected
  event surfaces are computed at run time from independently executed
  write/append traces.
- `evaluation/reports/ocelot_autonomous_self_repair_validation_cases_20261219.json`
  and `..._sealed_cases_20261219.json` — frozen manifests (validation is read
  by the module; sealed probes are read only by the experiment).
- `scripts/ocelot_autonomous_self_repair_experiment.py` — isolated trial on
  disposable copies of the real current retained findings and worker state,
  with parent/candidate/wrong/no-diagnosis/no-adoption/withdrawal/restoration/
  reload arms, sealed probes, operator apply/rollback/evidence-preservation
  checks, fault/STOP/lease/bounds/corruption checks and a privacy-safe report.
- `tests/test_ocelot_autonomous_self_repair.py` — scoped readiness gates and
  a compact graph-rule smoke test.
- `deploy/ocelot-autonomous-self-repair.service` +
  `.timer` — user units (not enabled; review the report first).

## What is engineered vs acquired

**Engineered scaffolding (explicitly not claimed as learned):**

- the mechanical observation-schema projection from the worker's existing
  `TemporalOrderingObservation` parser and its release bridge
  (`answers_temporal_ordering`, route `learned_temporal_construction`);
- the held generic `RuleShapeTemplate` (a consumer that binds observation
  attributes to a graph-resident mapping via `AttrByName`) and its
  instantiation by `Replace` from observed schema keys;
- the disposable fork/trace/validation harness and frozen manifests;
- the confirmation rule that recognizes the pending observation with no
  reply (the investigator's `mechanism_pending_unconsumed` diagnosis);
- answer-wording suffixes ("happened first"/"happened later") used for
  surface scoring.

**Acquired in the trial (decided by Rust graph rules from independent
evidence):**

- the `connective -> earlier_attr/later_attr` mapping.  A contrast probe
  executes two real write/append traces in crossed operation order and asks
  truthfully ordered `before`/`after` questions.  Graph rules hash-match the
  observation's event attrs against the independently executed first/second
  trace labels, mint `RepairContrastCase` nodes, and `AntiUnify` /
  `AntiUnifyWitness`/`Covers` derive an agreed per-connective mapping only
  when at least two independent cases agree and no conflicting case exists.
  The seed contains no `after`/`before` or `clause_a`/`clause_b` mapping.
- a competing **surface-order** mapping (lexically first attr = earlier) is
  generated from the same observations by a graph rule and independently
  validated as a wrong repair; the graph rejects it.
- a generated consumer rule is minted from the held rule shape + observed
  schema + derived mappings, then independently replayed on frozen validation
  cases in disposable forks.  Adoption requires demonstrated positive gain
  over the matched unchanged parent, zero regressions, all negative and
  unrelated/safety/prior-learning controls preserved, no forbidden effects
  beyond parent baseline, and exact rule-program preservation.  The adopted
  executable graph (rule + mapping nodes) is persisted in an isolated
  candidate checkpoint with reload proof before commit.

No Python selector, answer injection, prewritten activation flag, arbitrary
code execution, teacher/model/network call, or host action exists in the
module.  The graph-authored rule is checked against a small allowlist schema
before being installed into a disposable fork or candidate checkpoint.

## Operator runbook

```bash
REPAIR="$HOME/.local/state/ocelot-autonomous-self-repair"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
WORKER="$HOME/.local/state/ocelot-independent-worker"

# 0. Preview/verify disposable trial (writes only a report, no live state):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_self_repair_experiment.py \
  --output evaluation/reports/ocelot_autonomous_self_repair_20261219.json

# 1. Initialize the module's own protected state:
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_self_repair.py init --state "$REPAIR"

# 2. One bounded cycle (reads CUR and WORKER read-only; writes own state only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_self_repair.py run --state "$REPAIR" \
    --curiosity-state "$CUR" --worker-state "$WORKER" \
    --validation-manifest evaluation/reports/ocelot_autonomous_self_repair_validation_cases_20261219.json \
    --max-contrast-traces 2 --max-forks-per-cycle 128 --once

# 3. Privacy-safe status/health (hashes/counts/structural rows only):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py status --state "$REPAIR" --verify-load
# live heartbeat: cat "$REPAIR/health.json"; last run: "$REPAIR/last_run.json"

# 4. Verified rollback of the repair graph to a retained generation (keeps
#    counters; removes candidate files when target has no adopted repair):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py rollback --state "$REPAIR" \
    --to-generation <N> --reason "reviewed rollback"

# 5. Operator withdrawal / restoration of the adopted repair + candidate:
#    (rebuilds candidate checkpoint; withdrawn candidate keeps the rule but
#     mapping status is withdrawn, so ordinary turns return to parent behaviour)
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py control --state "$REPAIR" \
    --action withdraw --repair-key <REPAIR_KEY>
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py control --state "$REPAIR" \
    --action restore --repair-key <REPAIR_KEY>

# 6. Fail-closed STOP (own state; worker STOP also blocks forks/run/apply):
touch "$REPAIR/STOP"     # exits 4, no writes/forks/candidate rebuilds
rm -f "$REPAIR/STOP"     # explicit operator resume

# 7. Explicit review + guarded apply to a STOPPED independent worker:
#    (refuses under STOP, refuses stale base, takes worker writer lease,
#     preserves cursor/ledger/validation cases, records pre-apply generation)
systemctl --user stop ocelot-independent-worker   # only on reviewed rollout
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py apply-worker \
    --state "$REPAIR" --worker-state "$WORKER" \
    --repair-key <REPAIR_KEY> --reason "reviewed rollout"

# 8a. Immediate rollback is available only at the original applied generation.
#     It verifies both checkpoint hashes and publishes the parent as a new
#     generation. Skip this command when taking the selective path in 8b.
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py rollback-worker \
    --state "$REPAIR" --worker-state "$WORKER" --reason "reviewed rollback"

# 8b. After intake or other worker changes, selectively withdraw or restore
#     the mappings on the current graph. Each operation advances the worker.
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py worker-control \
    --state "$REPAIR" --worker-state "$WORKER" \
    --action withdraw --repair-key <REPAIR_KEY>
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_self_repair.py worker-control \
    --state "$REPAIR" --worker-state "$WORKER" \
    --action restore --repair-key <REPAIR_KEY>

# 9. Install the user timer only after review (not enabled here):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-self-repair.service \
   deploy/ocelot-autonomous-self-repair.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ocelot-autonomous-self-repair.timer
systemctl --user list-timers ocelot-autonomous-self-repair.timer
```

## State layout, durability, bounds and failure semantics

- Own state: `commit.json` (`ocelot.autonomous_self_repair_commit.v1`),
  `checkpoints/gen-NNNNNN.save`, bounded `history/`, `lease.json` +
  `repair.lock`, `health.json` (`ocelot.autonomous_self_repair_health.v1`),
  `last_run.json` (`ocelot.autonomous_self_repair_run.v1`), `STOP`,
  `forks/`, `sandbox/`, `candidate/{checkpoint.save,manifest.json,parent.snap,rule.json}`,
  `applied.json`.
- Atomic commit: checkpoint written to `.tmp-*`, fsynced, renamed, directory
  fsynced, then `commit.json` atomically published.  A crash before publish
  leaves the previous committed pair intact; restart cleans orphan temp files
  and re-derives idempotently (probe keys/run keys are deterministic).
- Exclusive non-blocking `flock` writer lease; a second concurrent writer
  exits `2`.
- Fail-closed STOP: own `STOP` or worker `STOP` exits `4` without writes,
  forks or candidate rebuilds.  Corrupt commit/checkpoint hash or load exits
  `3`.  Bounds (`--max-nodes`, `--max-checkpoint-bytes`, `--max-validation-cases`,
  `--max-forks-per-cycle`, `--max-snapshots`, `--max-contrast-traces`) exit
  `5` without publishing.  Stale worker base on `apply-worker` exits `6`.
- `apply-worker` verifies the worker root, parent generation, checkpoint
  digest and candidate provenance under the repair and worker writer leases,
  acquired in that order. Regenerate legacy candidates lacking identity.
- `rollback-worker` requires the applied generation and digest recorded in
  the active receipt, and verifies the target before publication. Once the
  worker advances, use `worker-control` to withdraw the receipt's mappings
  on the current graph or replay on a new base. This preserves new learning,
  cursor, ledger and validation cases. A copied worker needs its own
  validation. Repair-state `rollback` restores a retained repair generation
  and keeps counters. It leaves the worker unchanged.
- Duplicate suppression: deterministic input digest/run key, terminal run
  skip with zero forks/commits, graph-key dedup for diagnoses, observations,
  contrast cases, mappings, proposals, scores, adoptions and rejections.
- Privacy: status/health/last_run/proposals/reports expose only hashes,
  counts, structural enum/keys and provenance metadata; no raw concern text,
  released replies or observation values.  Internal graph result nodes keep
  bounded reply text only in the module's protected state for graph scoring;
  reports never copy it.

## Verification commands

```bash
# Scoped readiness gates + compact graph smoke (fast):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 pytest -q \
  tests/test_ocelot_autonomous_self_repair.py

# Frozen manifest reproducibility:
python3 tools/build_self_repair_manifests.py   # no diff expected
python3 tools/build_autonomous_self_repair_seed.py  # no diff expected
```

## Measured trial (2026-12-19, disposable copy of the live retained findings)

Command:

```bash
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_self_repair_experiment.py \
  --output evaluation/reports/ocelot_autonomous_self_repair_20261219.json
```

Result: **54/54 checks passed**, 0 failures, 0 teacher/model/network calls,
0 human interventions, 59 isolated worker forks in the main cycle (~25 s;
total trial ~140 s including all arms/controls/faults), no live state or
service touched.  On the real retained findings the graph selected a
`mechanism_pending_unconsumed` diagnosis, reproduced the pending
`TemporalOrderingObservation` with no released reply on a fresh fork, derived
`after -> (earlier=clause_b, later=clause_a)` and
`before -> (earlier=clause_a, later=clause_b)` from two crossed executed
write/append traces, minted the competing surface-order mapping, and adopted
the generated consumer rule only after independent validation:

- frozen validation: derived **6/6 positives, 12/12 controls/negatives,
  0 regressions**; matched unchanged parent **0/6 positives**; wrong
  competing surface-order repair **3/6 positives** (rejected).
- sealed probes (never read by the module): parent 0/5, candidate 5/5,
  wrong competing 2/5, withdrawn candidate 0/5, restored candidate 5/5, with
  all 4 controls preserved per arm.
- isolated candidate checkpoint persisted with verified provenance and
  reload proof (`checkpoint sha 0d85b799…`, rule sha `9ddeb5fb…`); explicit
  apply to a disposable worker copy produced the same checkpoint, ordinary
  turns answered, worker withdrawal/restoration and rollback-worker with
  new-evidence cursor/ledger preservation passed, and stale-base apply was
  refused.
- duplicate run was idle with zero forks/commits; own STOP and worker STOP
  exited 4; lease exclusion exited 2; bounds exited 5; corrupt checkpoint
  exited 3; injected crash before commit left generation 1 intact and a
  restart adopted cleanly; repair-state rollback to baseline removed the
  candidate.
- no-diagnosis and no-adoption/no-gain controls produced no repair and no
  candidate; all ten pre-existing control cases (unrelated conversation,
  safety, prior learning) were preserved byte-for-byte by reply/route hash.

Exact per-check detail, hashes and per-case keys are in the report.

## Known limits

- Scope is the observed two-clause quoted temporal-ordering observation
  schema (`after`/`before`, first and later follow-up).  It is not
  open-domain temporal reasoning.
- The upstream parser has no ambiguity signal for a quoted clause containing
  two connectives; the frozen validation ambiguity/missing-evidence cases use
  no-pair, unsupported-connective, missing-context, missing-event and
  degenerate-pair forms.  A multi-connective quoted clause remains a
  documented parser residual.
- A compound concern combining a temporal ask with an unrelated second
  request answers the temporal sub-question; the unrelated sub-request is not
  handled by this repair.
- The worker's pre-existing graph minting of `TeacherRequest` nodes on some
  unrelated prompts is preserved exactly as baseline; no teacher/model
  network transport is invoked.  Forbidden effects are compared against the
  matched unchanged parent baseline.
- Live daemon/worker rollout is not automatic: the service timer is not
  enabled, worker apply is an explicit command requiring review and a
  matching validated fresh base, and all trial evidence was produced on
  disposable copies.  Exact trial results, costs and checks are recorded in
  `evaluation/reports/ocelot_autonomous_self_repair_20261219.json`.
