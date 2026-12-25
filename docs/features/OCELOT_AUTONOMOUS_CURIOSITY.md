# Ocelot autonomous curiosity investigation

Additive standalone background module for investigating existing unresolved
concerns while nobody is talking. It is separate from the production daemon
and the independent worker; it owns only
`~/.local/state/ocelot-autonomous-curiosity` (mode `0700`, files `0600`) and
never writes daemon state, worker state, live checkpoints or STOP flags.

## Files

- `seeds/autonomous_curiosity_investigation.json` — graph-native policy,
  hypothesis templates and 33 Rust rules (graph data emitted by
  `tools/build_autonomous_curiosity_seed.py`). Rules own eligibility, dedup by
  evidence hash + structural capability key (never id/timestamp), one-gap
  selection per bounded run, competing mechanism/task hypotheses, experiment
  design, judgment with native terms (`StringIndexOf`, `Covers`, `Count`,
  `Filter`, `Exists`), retention/rejection/deferral, new-evidence-only
  reopening and operator withdrawal/restoration controls.
- `domains/autonomous_curiosity.py` — mechanical projection/readback only.
- `scripts/ocelot_autonomous_curiosity.py` — mechanical host adapter: loopback
  read-only `GET /api/self_concerns`, read-only verification/copy of the
  worker checkpoint for disposable forks, fixed local executed-trace sandbox,
  durable inbox/outbox, lease, atomic commit, STOP, rollback, privacy-safe
  status.
- `deploy/ocelot-autonomous-curiosity.service` + `.timer` — user units (not
  enabled by this change).
- `scripts/ocelot_autonomous_curiosity_experiment.py` — isolated trial/report.
- `tests/test_ocelot_autonomous_curiosity.py` — scoped readiness gates.

## Operator commands

```bash
STATE="$HOME/.local/state/ocelot-autonomous-curiosity"
WORKER="$HOME/.local/state/ocelot-independent-worker"

# Initialize a disposable/supervised state (or let the first run create it).
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_curiosity.py init --state "$STATE"

# One bounded run manually (exactly one supported gap selected per run):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_curiosity.py run \
    --state "$STATE" --worker-state "$WORKER" \
    --daemon-url http://127.0.0.1:8788 --once

# Privacy-safe status (counts/hashes only; no raw concern/reply text):
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_autonomous_curiosity.py status \
    --state "$STATE" --worker-state "$WORKER" --verify-load

# Fail-closed STOP (also stops if "$WORKER/STOP" exists):
touch "$STATE/STOP"
rm -f "$STATE/STOP"     # explicit operator resume

# Verified rollback to a retained snapshot generation:
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_autonomous_curiosity.py rollback \
    --state "$STATE" --worker-state "$WORKER" \
    --to-generation <N> --reason "reviewed rollback"

# Operator withdrawal / restoration of retained graph knowledge:
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_autonomous_curiosity.py control \
    --state "$STATE" --worker-state "$WORKER" \
    --action withdraw --knowledge-key <knowledge_key>
PYTHONPATH=runners/dsl/python:. \
  python3 scripts/ocelot_autonomous_curiosity.py control \
    --state "$STATE" --worker-state "$WORKER" \
    --action restore --knowledge-key <knowledge_key>

# External actual observation (explicit provenance only; pending otherwise):
# append one `ocelot.curiosity_observation.v1` JSON object per line to
#   "$STATE/inbox/observations.jsonl"
# Request keys are emitted (no raw text) to
#   "$STATE/outbox/observation_requests.jsonl".

# Trial report and scoped gates:
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_curiosity_experiment.py \
    --output evaluation/reports/ocelot_autonomous_curiosity_20261219.json
PYTHONPATH=runners/dsl/python:. pytest -q \
  tests/test_ocelot_autonomous_curiosity.py

# User timer (only after explicit review; not enabled here):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-curiosity.service \
   deploy/ocelot-autonomous-curiosity.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ocelot-autonomous-curiosity.timer
systemctl --user list-timers ocelot-autonomous-curiosity.timer
```

## Bounds, STOP, lease, rollback and privacy

- One writer lease (`curiosity.lock` + `lease.json`); concurrent launch exits 2.
- Own or worker STOP fails closed (exit 4) without buckling with writes/forks.
- Atomic generation commit (`checkpoints/gen-*.save` + atomically published
  `commit.json`); crashes before publish leave the previous committed pair.
- Bounded retention: checkpoints/snapshots, history, inbox/outbox/rejected
  bytes, observation-ledger keys, rows per run, experiments per run, nodes and
  checkpoint bytes; limit breach exits 5 without publishing.
- Corrupt commit/checkpoint hashes or mismatched worker checkpoint hashes fail
  closed (exit 3); no repair/teacher/host action.
- Verified rollback requires a retained snapshot generation, verifies hash and
  load, and retains the current observation cursor/ledger.
- Status, health, last_run, outbox requests and rejected logs contain only
  counts, hashes, structural enum/keys and provenance metadata; no raw concern
  text, probe replies or observation values.
- The worker checkpoint is verified read-only and copied into the module's own
  state for a disposable fork; the source worker state is never modified.

## Known limits

- Real backlog evidence is historical, not a new observation: promotion is not
  treated as proof the capability is still broken. The current trial evaluates
  one independent executed-trace task family; other capability shapes issue
  bounded discriminating observation requests rather than spinning.
- External observations are accepted only with explicit provenance from a local
  producer; a malicious local producer could still fabricate provenance, so
  this module records provenance rather than vouching for the producer.
- No daemon change is auto-promoted: conclusions and retained graph knowledge
  stay in this module's protected state for review.
- The scales and unit tests use disposable states and a disposable loopback
  HTTP server; live daemon read-only GET was exercised once for backlog counts
  only, without writing daemon/worker state.
