# Ocelot autonomous causal localisation and bounded causal repair

Standalone additive module that audits the six prior
`independent_oracle_gap_confirmed` findings **without trusting their
verdicts**, reproduces the six failures afresh in verified disposable worker
forks, records stage-by-stage lineage, keeps competing structural hypotheses
in graph data, runs one-link graph interventions with fresh rescue/reversal
and controls, retains unresolved cases with next discriminators, and derives
an isolated repair candidate with provenance and no auto-promotion.

It owns only
`~/.local/state/ocelot-autonomous-causal-investigator` (mode `0700`, files
`0600`). It reads worker, curiosity and experiments states **read-only**;
existing timer-loaded files, live services, live state, checkpoints, STOP
flags, the daemon and existing reports are never modified. No network,
Qwen/teacher/model call, host action or supplied code execution exists.

## Files

- `seeds/autonomous_causal_investigator.json` +
  `tools/build_autonomous_causal_investigator_seed.py` — versioned graph seed
  `autonomous_causal_investigator` `1.0.0`: policy, audit/hypothesis/
  intervention/attribution/retention/repair/validation/control rules, Γ
  productions for its edge types, and four executable repair/probe templates
  as graph data (representation bridge, competing surface-order bridge,
  source abstention probe-only consumer, temporal arbitration guard).
- `domains/autonomous_causal_investigator.py` — mechanical projection and
  privacy-safe readback only. No reasoning, selection, attribution, adoption
  or control decision lives here.
- `scripts/ocelot_autonomous_causal_investigator.py` — executable bounded
  service: exclusive lease, fail-closed STOP (own + worker + curiosity +
  experiments), read-only upstream verification, disposable worker forks,
  generic mechanical parse-candidate projection, executed local trace sandbox,
  one-link interventions, candidate validation, atomic commits, explicit
  guarded `apply-worker`/`rollback-worker`, operator `control` withdraw/
  restore, verified own-state `rollback`, and privacy-safe `status`.
- `tools/build_causal_investigator_manifests.py` +
  `evaluation/reports/ocelot_autonomous_causal_investigator_validation_cases_20261219.json`
  + `..._sealed_cases_20261219.json` — frozen deterministic manifests with
  placeholders only (no expected answer surface; labels derived from executed
  local traces at run time).
- `scripts/ocelot_autonomous_causal_investigator_experiment.py` — isolated
  trial on disposable copies of the live states and a source-hashed report.
- `deploy/ocelot-autonomous-causal-investigator.service` + `.timer` — user
  units (not enabled by this work; run only the bounded `run --once` path).
- `tests/test_ocelot_autonomous_causal_investigator.py` — scoped readiness
  gates and graph-rule smoke.
- `evaluation/reports/ocelot_autonomous_causal_investigator_20261219.json` —
  trial report with every prior failed control, individual case details,
  stage lineage, intervention gates, arms and limits.

## Audit of the six prior confirmed-gap findings (ground truth)

The upstream experiments module concluded `confirmed_gap` for six shapes
(temporal sentence claim, temporal sentence colon, temporal multiturn list,
temporal multiturn short, read-only source fact lookup, read-only source fact
path). The actual experiment state shows in **all six** cases:

- positives failed (`positive_passes = 0 / 1`);
- matched controls also did not all pass (`control_passes = 1 / 2` for the
  four temporal families; `0 / 1` for the two source families);
- the upstream scoring rules only required `positive_all_failed` and did not
  require `control_passes == control_total` before emitting `confirmed_gap`
  or a handoff (audited as read-only source facts against
  `seeds/autonomous_experiments.json`).

Therefore the prior `confirmed_gap` verdict is **not trustworthy**: its
individual failed controls (for example the later-probe control with an empty
reply, and source controls whose required token never appeared) are recorded
in the report per case with roles, pass flags, reply length/hashes and reason
codes. The investigator independently corrects the score to
`deferred_unknown` and attributes an `evaluator_defect` cause for each prior
finding separately from capability causes.

The live worker gen3 and live curiosity gen16 are read-only bound to the same
worker checkpoint SHA; the historical report, worker state and live daemon
are treated as distinct surfaces (the daemon was not contacted or modified).

## Causal localisation result (all six reproduced fresh)

Each of the six live request texts is executed in a fresh disposable fork of
worker gen3 with a unique session id. Stage facts cover `parse`,
`observations`, `predicates`, `reply_selection` and `release` (comp kind/
intent/dispatch, observation counts/status/source, mapping/consumer/plan
predicates, reply candidate/hash/len/route, release hash/len/rounds).

- **temporal sentence claim** — `unavailable_representation` +
  `evaluator_defect`: the generic worker parser produces no
  `TemporalOrderingObservation`; the existing adopted answer mapping consumer
  is present and answers when a structurally parsed observation is
  substituted. Basis: clause-order/before-after relation not represented.
- **temporal sentence colon** — `unavailable_representation` +
  **`wrong_arbitration`** + `evaluator_defect`: in addition to the missing
  observation, a competing bounded conversation-task plan claims the turn and
  would release a clarification before the temporal answer. Substituting the
  representation alone is insufficient; withdrawing the competing plan via a
  graph arbitration guard once the temporal observation is answered rescues
  the answer, and re-enabling the plan reverses the rescue.
- **temporal multiturn list / short (live requests are contextless
  follow-ups)** — `lost_context` + `evaluator_defect`: no prior answered
  temporal observation/turn exists for the anaphor; adding a fresh prior
  quoted event-pair turn rescues the later-event answer and withdrawing the
  context reverses it. These remain **unresolved retained** cases with next
  discriminator `supply_prior_turn_and_answered_event_pair`.
- **read-only source fact lookup / path** — `missing_consumer` +
  `evaluator_defect`: parse is misclassified to unrelated intents
  (`wordplay:concise`, `own_name`) and the worker holds no source-evidence
  consumer/representation (audited source fact: no bulk/source construction).
  Representation/consumer probe with a generic honesty-preserving abstention
  consumer rescues the observable reply contract and withdrawal reverses, but
  this is **not** adopted as a repair because it does not answer the source
  fact; these remain **unresolved retained** cases with next discriminator
  `attach_evaluated_source_evidence_or_approve_source_reader`.
- `wrong_arbitration` is falsified as a cause for non-colon shapes; it is
  attributed only for the colon case where competing plan withdrawal is
  causal.

All capability causes require at least two independent fresh rescue AND
reversal cases plus working positive control, sham-change non-rescue, wrong-
intervention non-rescue, negative preservation, cross-session/isolated-fork
non-leak and graph retention before attribution. The trial asserts these gates
per attributed hypothesis. No expected answer/expected label is injected;
fresh cases use labels produced by executed local file write/append traces and
the generic structural parse exposes only clause spans/connective/query order.

## Repair candidate and no-auto-promotion boundary

Supported `unavailable_representation` causes with the existing consumer
produce a graph-derived repair proposal (`representation_bridge_v1`), paired
with a competing surface-order proposal (`surface_order_v1`). Graph scoring
on frozen validation cases shows parent 0/4 positives, candidate 4/4,
competing 2/4; candidate preserves all unrelated controls/negatives with zero
regressions. The competing proposal is rejected; the derived repair (a rule
bundle: representation bridge + arbitration guard) is persisted only inside
this module's own `candidate/` directory with parent worker SHA, manifest SHA,
rule SHA, validation manifest SHA and reload proof. **Nothing is applied to
the live worker or daemon and no timer is enabled.**

Sealed probes (never read by the service) show parent 0/4, candidate 4/4,
competing 2/4, withdrawn 0/4, restored 4/4 with controls/negatives preserved.
Operator `control --action withdraw|restore` rebuilds the candidate checkpoint
policy status and reverses/restores the effect; `apply-worker` is an explicit
command that refuses stale bases (exit 6) and preserves worker cursor/ledger,
verified only on disposable copies; `rollback-worker` restores the pre-apply
snapshot as a new worker generation preserving new evidence state.

Retained graph nodes drive the next cycle: next-action nodes materialize per
retained case (`operator_review_sealed_probes_and_deploy_decision`,
`supply_prior_turn_and_answered_event_pair`,
`attach_evaluated_source_evidence_or_approve_source_reader`). An unchanged
evidence digest yields an idle cycle with zero forks and no generation/commit
growth. Retained graph results are linked to the repair proposal and kept in
protected state for the next bounded cycle.

Repair derivation uses the additive family adapter in this module, **not** a
spoofed key in the existing self-repair selector (that selector consumes only
`mechanism_pending_unconsumed` and was deliberately not rewritten or
spoofed). Supported causal findings feed the module's own graph-derived
candidate template, validation scoring, selective withdrawal/restoration and
provenance-bound candidate persistence.

## Operator runbook — exact commands

All commands are for review on the host; this work enabled no unit/timer and
wrote no live state.

```bash
STATE="$HOME/.local/state/ocelot-autonomous-causal-investigator"
WORKER="$HOME/.local/state/ocelot-independent-worker"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
EXP="$HOME/.local/state/ocelot-autonomous-experiments"
REPO="$HOME/ozma/ocelot"

cd "$REPO"

# 0. Scoped gates (fast):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 -m pytest -q tests/test_ocelot_autonomous_causal_investigator.py

# 1. Seed / manifest reproducibility (no diff expected):
python3 tools/build_autonomous_causal_investigator_seed.py
python3 tools/build_causal_investigator_manifests.py
git diff -- seeds/autonomous_causal_investigator.json \
  evaluation/reports/ocelot_autonomous_causal_investigator_validation_cases_20261219.json \
  evaluation/reports/ocelot_autonomous_causal_investigator_sealed_cases_20261219.json

# 2. Initialize own protected state (or let the first run create it):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator.py init --state "$STATE"

# 3. One bounded cycle (read-only upstream, disposable forks, own state only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_causal_investigator.py run \
    --state "$STATE" --worker-state "$WORKER" --curiosity-state "$CUR" \
    --experiments-state "$EXP" --source-root "$REPO" --once

# 4. Privacy-safe status / health (hashes, counts, structural enums only):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator.py status \
    --state "$STATE" --worker-state "$WORKER" --curiosity-state "$CUR" \
    --experiments-state "$EXP" --source-root "$REPO" --verify-load
cat "$STATE/health.json" "$STATE/last_run.json"

# 5. Fail-closed STOP (own STOP; worker/curiosity/experiments STOP also block):
touch "$STATE/STOP"
rm -f "$STATE/STOP"     # explicit operator resume

# 6. Verified operator rollback of own state to a retained generation:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator.py rollback \
    --state "$STATE" --to-generation <N> --reason "reviewed rollback"

# 7. Selective withdrawal / restoration of the adopted repair (candidate
#    checkpoint rebuilt with policy status; no live worker touched):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator.py control \
    --state "$STATE" --action withdraw \
    --repair-key repair:representation_bridge_v1 --reason "reviewed"
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator.py control \
    --state "$STATE" --action restore \
    --repair-key repair:representation_bridge_v1 --reason "reviewed"

# 8. Explicit reviewed worker apply (ONLY on stopped/reviewed worker copy or
#    after a deliberate rollout decision; stale base exits 6):
systemctl --user stop ocelot-independent-worker
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator.py apply-worker \
    --state "$STATE" --worker-state "$WORKER" \
    --repair-key repair:representation_bridge_v1 --reason "reviewed rollout"
# Reversible rollback preserving new worker evidence cursor/ledger:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_causal_investigator.py rollback-worker \
    --state "$STATE" --worker-state "$WORKER" --reason "reviewed rollback"

# 9. Reproduce the isolated trial/report on copies (writes only new report):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_causal_investigator_experiment.py \
  --output evaluation/reports/ocelot_autonomous_causal_investigator_20261219.json

# 10. Install timer ONLY after explicit review (NOT enabled by this work):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-causal-investigator.service \
   deploy/ocelot-autonomous-causal-investigator.timer \
   ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ocelot-autonomous-causal-investigator.timer
systemctl --user list-timers ocelot-autonomous-causal-investigator.timer
```

## Primitives / shape discipline

The causal investigator uses the substrate's existing shape/graph machinery
rather than scalar knobs: stage facts are neutral observations; hypotheses
are competing structural causes; interventions are graph-link
substitution/withdrawal/restoration trials; attribution requires matching the
supported shape (`>=2` independent fresh rescues and reversals plus all
control shapes); retention uses deterministic keys and next-discriminator
shapes; repair templates are graph data validated against independent executed
trace oracles (clause/order mapping already derived by the worker's existing
`AntiUnify`/mapping path, not hand-coded here). The only numeric bounds are
service resource/retention limits.

## Bounds, durability, failure semantics and privacy

- Exclusive non-blocking `flock` lease (`causal.lock` + `lease.json`); second
  writer exits `2` without state/forks.
- Own `STOP` or worker/curiosity/experiments `STOP` exits `4` before writes/
  forks.
- Graph node/edge/checkpoint bounds exit `5` without publishing; validation
  case bound and manifest byte bound fail closed.
- Corrupt commit/checkpoint/hash or upstream verification mismatch exits `3`.
- Stale worker base on `apply-worker` exits `6`; rollback failure exits `6`.
- Atomic checkpoint + commit publication: temp file fsynced/renamed, dir
  fsynced, commit manifest atomically published; orphan temp files cleaned/
  ignored on restart; deterministic keys make restart idempotent.
- Duplicate suppression: terminal run bound to deterministic evidence digest
  returns idle with zero forks and unchanged commit/generation on unchanged
  evidence.
- Rollback restores a retained own snapshot generation as a new generation and
  removes the candidate only when the restored graph has no adopted repair;
  worker rollback restores pre-apply snapshot as new generation preserving
  cursor/ledger.
- Privacy: status/health/last_run/report expose only hashes, counts,
  structural enum keys, provenance hashes and privacy-safe case keys. Raw
  request/reply/concern text is never published; internal graph state retains
  bounded request text only in this module's `0700/0600` protected state for
  composing probes.

## Known limits

- Source-fact lookup/path remain unresolved for actual source answers: the
  missing source-evidence consumer/representation is causally attributed and
  a generic abstention contract probe was used only for localisation, not
  adopted. Next discriminator is to attach evaluated source evidence or
  approve a source reader/excerpt; no source-answer capability is claimed.
- Contextless temporal follow-ups remain unresolved without prior turn/
  answered event pair; no answer is guessed or injected. Next discriminator
  requests the missing prior turn/transcript.
- The temporal representation bridge is a generic structural parser/projection
  (clause split at before/after, punctuation/reporting-clause cleanup, query
  order marker) not open-domain temporal reasoning; other surfaces/
  connectives fall back to unresolved retained state.
- The temporal sentence-colon repair requires the bundled arbitration guard in
  addition to representation; both are graph rules in the candidate bundle.
- The trial runs on disposable copies; live deployment, timer enablement and
  `apply-worker` remain explicit human review steps.
