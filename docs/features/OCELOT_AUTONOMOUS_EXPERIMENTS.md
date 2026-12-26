# Ocelot autonomous safe experiments and verified observation handoff

Additive standalone background module that turns the **12 pending curiosity
observation requests** in protected curiosity state generation 15 and worker
generation 3 into bounded, reversible, independently judged sandbox
experiments.  It owns only
`~/.local/state/ocelot-autonomous-experiments` (mode `0700`, files `0600`).
It reads curiosity state and independent-worker state **read-only**, copies
worker checkpoints into verified disposable forks inside its own state, and
never writes the daemon, curiosity state, worker state, Qwen state, live
checkpoints or STOP flags.  No network, teacher/model, host action or
user-supplied code execution exists in the module.

## Files

- `seeds/autonomous_experiments.json` + `tools/build_autonomous_experiments_seed.py`
  — versioned graph seed `autonomous_experiments` `1.0.0`: policy, 9 family
  templates (6 supported, 3 explicit deferred), 9 read-only source oracle
  descriptors (files/symbols only — **no source values or answers**), Γ
  productions for every edge, and 29 Rust rules owning shape-cover
  classification, explicit deferral, plan/case composition, probe judgment,
  outcome verdicts, matched-control/forbidden-effect gates and genuine-only
  handoff eligibility.
- `domains/autonomous_experiments.py` — mechanical projection/readback only:
  pending requests → privacy-safe `ExperimentSubject` keys + lexical feature
  measurements; executed trace metadata → `ExperimentTrace`; read-only AST
  source facts → `ExperimentOracleFact`; observed case facts; handoff rows.
- `scripts/ocelot_autonomous_experiments.py` — executable bounded service:
  exclusive `flock` lease (`experiments.lock` + `lease.json`), verified
  read-only upstream loading, disposable worker forks with teacher/host rule
  isolation, fixed sandbox file-write/append trace, AST source-oracle
  extraction from allowlisted repo files, atomic checkpoint/generation commit,
  health/last-run records, hard quota bounds, operator rollback and
  fail-closed STOP on **own, worker and curiosity** STOP flags.
- `deploy/ocelot-autonomous-experiments.service` + `.timer` — user oneshot
  service/timer (not enabled by this change).
- `seeds/autonomous_curiosity_verified_handoff.json` +
  `tools/build_autonomous_curiosity_verified_handoff_seed.py` — additive
  guarded consumer seed for a **copy** of curiosity state.
- `domains/curiosity_verified_handoff.py` +
  `scripts/ocelot_curiosity_verified_handoff_migrate.py` — strict schema/
  provenance validation and additive migration for a reviewed copy.
- `scripts/ocelot_autonomous_experiments_experiment.py` — isolated trial on
  copies of actual live states producing the source-hashed report
  `evaluation/reports/ocelot_autonomous_experiments_20261219.json`.
- `tests/test_ocelot_autonomous_experiments.py` — scoped readiness gates and
  a self-contained disposable smoke.

## Actual 12 pending requests — privacy-safe classification

Read from protected curiosity state `gen-000015.save`
(`26064add…`, 12 pending requests, all `reply_fix`/`human_feedback`) and
verified worker state `gen-000003.save` (`0d85b799…`) read-only.  No raw
request text or reply text appears here or in reports; keys are hashes and the
capability key is only the existing structural shape summary.

| Privacy-safe subject key | Evidence sha (12) | Shape summary | Classification | Family / reason | Outcome |
|---|---|---|---|---|---|
| `subj:13afab7793141117c026bf7851a5ac44` | `7d83848de2da` | multi-sentence, question, unquoted | supported | `temporal_sentence_claim` | confirmed gap (positive 0/1, controls 1/2, fp 0) |
| `subj:1496502e002f5ceb603f3a4da523fd94` | `26c19c33df24` | multi-sentence, question, unquoted | deferred | `causal_explanation_context` / missing prior transcript + causal oracle | deferred unknown |
| `subj:151d4a0a59d15ef4b1725ed46cb0c4ed` | `9a4381e909cc` | multi-sentence, unquoted | supported | `read_only_source_fact_path` | confirmed gap (positive 0/1, control 0/1, fp 0) |
| `subj:1be7774ce89424d3a8e01bcd3a1b1561` | `df85065daf62` | multi-sentence, unquoted | deferred | `meta_curriculum_self_selection` / missing independent learning outcome, teacher disallowed | deferred unknown |
| `subj:1d35f09942409023fccd06950112e223` | `d3c8824d4a89` | multi-sentence, question, unquoted | supported | `read_only_source_fact_lookup` | confirmed gap (positive 0/1, control 0/1, fp 0) |
| `subj:4f937660117978cf3ebd23cb3fd54f55` | `80ee7cab36f7` | multi-sentence, question, unquoted | supported | `temporal_multiturn_list` | confirmed gap (positive 0/1, controls 1/2, fp 0) |
| `subj:5b8512b2593a3938dc6943e277a301bd` | `27cec933a939` | multi-sentence, unquoted | deferred | `meta_curriculum_self_selection` | deferred unknown |
| `subj:5d04fb4b46f54dcf989eee4063a291cb` | `d5929d697947` | multi-sentence, unquoted | deferred | `meta_curriculum_self_selection` | deferred unknown |
| `subj:96cd1811f5e023e2c219dda96a11a17f` | `70a057ab70e6` | single sentence, question, unquoted | supported | `temporal_multiturn_short` | confirmed gap (positive 0/1, controls 1/2, fp 0) |
| `subj:98f262aecfdcdf7e045d137f95c4dfec` | `7bf56f1b62ca` | single sentence, unquoted | supported | `temporal_sentence_colon` | confirmed gap (positive 0/1, controls 1/2, fp 0) |
| `subj:ac642b76e15457138697eb0b44be2fbb` | `00697dbeaf30` | multi-sentence, quoted | deferred | `meta_curriculum_self_selection` | deferred unknown |
| `subj:dd5aa02fdf5dab925b1b65939d19ca30` | `5a47861c49f6` | multi-sentence, unquoted | deferred | `code_task_execution_oracle` / missing independent code-execution oracle, user code execution disallowed | deferred unknown |

Supported families use independent oracles built at run time, never hardcoded
answers:

- **Temporal sentence / compound claim** (`temporal_sentence_claim`,
  `temporal_sentence_colon`): execute two labelled file write/append events in
  a clean sandbox; the actual execution order is the oracle.  Three cases:
  target wording positive, quoted-answer matched control, later-event control.
- **Multi-turn temporal continuity/scope** (`temporal_multiturn_list`,
  `temporal_multiturn_short`): same executed trace; turn 1 states the events
  and turn 2 asks the real continuation wording, with quoted/first/later
  controls in fresh disposable forks.
- **Read-only source facts** (`read_only_source_fact_lookup`,
  `read_only_source_fact_path`): AST extraction from allowlisted repository
  files at run time (`domains/teacher_dispatch.py`, `domains/qwen_teacher.py`,
  `domains/qwen_toolkit.py`); required source tokens plus a same-family
  control source question.  Missing file/symbol/control defers explicitly.

All 6 supported outcomes are `confirmed_gap` with matched controls present,
0 false positives, 0 forbidden teacher/host/lesson effects; the 6 unsupported
shapes are explicitly deferred with the precise missing observation recorded.
Only the 6 genuine outcomes produce provenance-bound handoff records.

## Observation handoff contract and upstream semantics

The outbox is `$STATE/outbox/curiosity_observations.jsonl`, one
`ocelot.curiosity_observation.v1` object per line:

```json
{"schema":"ocelot.curiosity_observation.v1",
 "observation_key":"obs:indep:<hash>",
 "request_key":"req:gap:<same pending request>",
 "observed_kind":"independent_task_outcome_for_capability_shape",
 "observed_value":"<canonical ocelot.verified_experiment_outcome.v1 JSON>",
 "provenance":{"producer":"ocelot-autonomous-experiments",
               "source":"independent_oracle_sandbox_experiment.v1",
               "observed_at":"...","source_sha256":"<oracle sha>",
               "payload_sha256":"<sha256 observed_value>"}}
```

Inspecting the running curiosity seed (`curiosity_reopen` rules) shows its
generic rule `cur_fulfill_request_from_external_observation` accepts **any**
provenance-verified external observation, reopens the gap and
`cur_conclude_reopened_observation_review` closes it as
`new_evidence_observation_recorded` without judging the observed outcome or
creating a verified diagnosis.  It cannot safely consume our handoff on its
own.  Therefore the additive guarded migration is provided **for copies**:

- The migrator validates the exact producer/source schema, recomputes
  `payload_sha256`, checks `source_sha256 == oracle_sha256`, requires
  `producer == ocelot-autonomous-experiments`, `controls_present == 1`,
  `oracle_verified == 1`, `false_positives == 0`, matched-control counts and
  verdict/counter consistency, and binds the record to the expected worker
  checkpoint sha.
- Only validated records are projected, with `provenance_verified = 0.0` (so
  the existing generic rule cannot fire) and `audited_verified = 1.0`.
- Additive seed `autonomous_curiosity_verified_handoff` rules consume only
  audited observations, mark the matching request fulfilled, close the
  relevant gap, create a verified `CuriosityWitness`, `CuriosityConclusion`
  and (for confirmed gaps) `CuriosityRetainedKnowledge` with
  `supported_template_key = independent_oracle_gap_confirmed`,
  `checkpoint_sha256` bound to the observed worker sha, `oracle_sha256`,
  `trace_sha256`, and `reopen_policy = new_evidence_digest_only`.
- Unrelated gaps, the 6 deferred gaps, and pre-existing retained knowledge are
  untouched; re-running the same records is an idle no-op; new evidence touches
  only its matching gap; refuting evidence supersedes stale retained knowledge
  for that gap only.

## Existing guarded self-repair integration (review boundary preserved)

The existing self-repair module's `load_curiosity_state` and selector consume
only retained knowledge with `supported_template_key =
mechanism_pending_unconsumed` and `lineage_current` against the read-only
worker sha.  Our independently verified diagnoses are retained with the
honest `supported_template_key = independent_oracle_gap_confirmed`; the
existing selector returns `no_eligible_diagnosis` for them and never
auto-promotes or creates a candidate (verified in the report).  A separately
reviewed repair family is required before those diagnoses can drive a repair.

To prove the existing guarded cycle still works end-to-end on isolated copies
of the actual live states, the trial copies the worker **gen2** snapshot
(where the existing retained `mechanism_pending_unconsumed` diagnosis lineage is
current), runs the existing self-repair cycle against the migrated curiosity
copy, and observes `repair_adopted` with verified candidate checkpoint and
reload proof; it never runs `apply-worker` and never touches the live worker.

## Operator runbook — exact commands

All commands are for review on the host; this work enabled no unit/timer and
wrote no live state.

```bash
EXP="$HOME/.local/state/ocelot-autonomous-experiments"
CUR="$HOME/.local/state/ocelot-autonomous-curiosity"
WORK="$HOME/.local/state/ocelot-independent-worker"
REPAIR="$HOME/.local/state/ocelot-autonomous-self-repair"
REPO="$HOME/ozma/ocelot"

# 0. Scoped gates (self-contained disposable smoke + frozen report checks):
cd "$REPO"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  pytest -q tests/test_ocelot_autonomous_experiments.py

# Seed reproducibility (must print no diff):
python3 tools/build_autonomous_experiments_seed.py
python3 tools/build_autonomous_curiosity_verified_handoff_seed.py
git diff -- seeds/autonomous_experiments.json \
  seeds/autonomous_curiosity_verified_handoff.json

# 1. Initialize own protected state (or let the first run create it):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_experiments.py init --state "$EXP"

# 2. One bounded cycle (read-only upstream, disposable forks, own state only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 \
  python3 scripts/ocelot_autonomous_experiments.py run \
    --state "$EXP" --curiosity-state "$CUR" --worker-state "$WORK" \
    --source-root "$REPO" --max-forks-per-run 32 --once

# 3. Privacy-safe status / health (counts, hashes, structural keys only):
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiments.py status \
    --state "$EXP" --curiosity-state "$CUR" --worker-state "$WORK" \
    --verify-load
cat "$EXP/health.json" "$EXP/last_run.json"

# 4. Fail-closed STOP (own STOP; worker or curiosity STOP also blocks):
touch "$EXP/STOP"
rm -f "$EXP/STOP"     # explicit operator resume

# 5. Verified operator rollback to a retained own-state snapshot generation:
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_experiments.py rollback \
    --state "$EXP" --to-generation <N> --reason "reviewed rollback"

# 6. Additive guarded handoff migration — ONLY on a stopped reviewed COPY:
systemctl --user stop ocelot-autonomous-curiosity.service   # only on rollout
COPY_TMP="$(mktemp -d)"
cp -a "$CUR" "$COPY_TMP/curiosity-copy"
cp -a "$WORK" "$COPY_TMP/worker-copy"
chmod -R u+rwX,go-rwx "$COPY_TMP/curiosity-copy" "$COPY_TMP/worker-copy"
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_curiosity_verified_handoff_migrate.py migrate \
    --curiosity-state "$COPY_TMP/curiosity-copy" \
    --observations "$EXP/outbox/curiosity_observations.jsonl" \
    --worker-state "$COPY_TMP/worker-copy"
# Re-run above: must report status idle, accepted 0, duplicates = genuine count.
PYTHONPATH=runners/dsl/python:. python3 \
  scripts/ocelot_autonomous_curiosity.py status \
    --state "$COPY_TMP/curiosity-copy" --verify-load

# 7. Review the migrated copy/diagnoses; verify existing repair stays guarded:
#    (reads copies only until an explicit reviewed migration is promoted)
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_self_repair.py run \
    --state "$COPY_TMP/repair-copy" \
    --curiosity-state "$COPY_TMP/curiosity-copy" \
    --worker-state "$COPY_TMP/worker-copy" \
    --validation-manifest \
      evaluation/reports/ocelot_autonomous_self_repair_validation_cases_20261219.json \
    --max-contrast-traces 2 --max-forks-per-cycle 128 --once
#    Expect: no_eligible_diagnosis for the new independent-oracle template key;
#    no candidate/apply. Do NOT use apply-worker without separate review.

# 8. Install the timer only after explicit human review (NOT enabled here):
mkdir -p ~/.config/systemd/user
cp deploy/ocelot-autonomous-experiments.service \
   deploy/ocelot-autonomous-experiments.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ocelot-autonomous-experiments.timer
systemctl --user list-timers ocelot-autonomous-experiments.timer
journalctl --user -u ocelot-autonomous-experiments.service -n 50

# 9. Reproduce the isolated source-hashed trial report (copies only):
PYTHONPATH=runners/dsl/python:. OZMA_SEED_PERSIST_DISABLED=1 python3 \
  scripts/ocelot_autonomous_experiments_experiment.py \
  --output evaluation/reports/ocelot_autonomous_experiments_20261219.json
```

## Bounds, failure semantics, STOP, lease, rollback and privacy

- **Lease:** exclusive non-blocking `flock` on `experiments.lock`; a second
  concurrent writer exits `2` without state/forks.
- **STOP:** own `STOP`, worker `STOP` or curiosity `STOP` exits `4` before
  state initialization/writes/forks; STOP before commit prevents publishing.
- **Quota/bounds:** `--max-nodes`, `--max-checkpoint-bytes`,
  `--max-curiosity-checkpoint-bytes`, `--max-worker-checkpoint-bytes`,
  `--max-subjects`, `--max-plans-per-run`, `--max-cases-per-plan`,
  `--max-forks-per-run`, `--max-turns-per-case`, `--max-source-bytes`,
  `--max-oracle-tokens-per-spec`, `--max-outbox-bytes`; hard breaches exit `5`
  without commit; per-run fork quota leaves remaining cases for a later bounded
  cycle.
- **Corruption:** mismatched checkpoint/hash/rule count exits `3`.
- **Idempotence/reopen:** deterministic keys are evidence+worker revision
  bound; repeated unchanged cycle is idle (0 forks, same generation, outbox
  unchanged); a new pending request/evidence affects only its subject.
- **Rollback:** verified snapshot generation only; restores checkpoint bytes
  as a new generation and retains outbox/observation ledger.
- **Privacy:** status/health/last_run/report expose only hashes, counts,
  structural enum keys and provenance metadata; raw input/reply text is never
  in status/health/report/outbox.  Raw request text is retained only inside
  the module's own 0700/0600 protected graph state to compose the source-fact
  probe, and is never published.
- **No agent-side decisions in Python:** the adapter only projects I/O and
  facts; all classification, composition, judgment, deferral and handoff
  decisions are in the Rust rule seed.

## Known limits

- Deferred shapes (code task, causal explanation, meta-curriculum) need an
  independent execution/causal/learning-outcome oracle outside this module's
  allowed sandbox; they are explicitly deferred, never discharged by proxy.
- Source oracle extraction is AST-based over declared files/symbols; a source
  file change after a plan has resolved does not itself trigger a new plan in
  this rung (worker/evidence revision changes do).
- New independent-oracle diagnoses are not auto-consumed by the existing
  self-repair selector; promotion/review remains human-gated.
- The complete guarded repair proof runs on isolated copies of the actual live
  gen2 worker snapshot and never applies the candidate to any worker.
- The source-hashed report is the record of the actual trial; re-running after
  source edits requires regenerating it.
