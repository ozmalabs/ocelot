# Ocelot engineering and evidence plan

Review baseline `b7fda1c9`, 2026-12-12. This is a development backlog for
the existing engine and its consumers. [CLAUDE.md](../../CLAUDE.md) governs
architecture. The [cognition build](../research/engine_substrate/COGNITION_BUILD_PLAN_20261010.md)
owns scientific sequencing. Proposed checks here confer no experiment
approval, benchmark result, capability level or release qualification.

The question for each change is whether the same graph mechanism still works
when its input, body, history or resource budget changes. Ocelot supplies the
engine. Jabberwock is one entity that uses it. Keep reasoning, learning,
selection and mutable agent state in the graph executed by Rust. Keep Python
responsible for mechanical I/O, construction, orchestration and external
measurement. Keep independent evaluators outside the decision path.

[Unattended local Qwen teaching](LOCAL_QWEN_TEACHING_PLAN.md) extends the
reproducible development path with a proposed language and programming pilot.

## First review units

| Priority | Change to review | Exit evidence |
| --- | --- | --- |
| 1 | Reconcile native provenance, boot profile and development index | One receipt connects source, loaded engine, selected manifests, actual installation and named tests. An omitted provider is visible. |
| 2 | Reproduce the current cognition failures under recorded conditions | Compare exact node IDs, engine and fixture conditions with the checked-in baseline. Investigate discrepancies independently of timing limits. |
| 3 | Resolve the two Ozagia upgrade incompatibilities | Run the same compatibility suite at both pins with no missing imports or skipped adapter cases. Review changes to task coverage and schema handling before moving the pin. |
| 4 | Profile one ordinary graph update and one concurrent API session | Report work, memory and visible results before and after each isolated optimization. Include a cold start and restart. |
| 5 | Prepare a cross-domain transfer comparison | Freeze the question, arms, measurements and failure criteria through the normal research protocol before any new confirmatory work. |

Keep the original P22 obligation separate. Its resource, lineage, approval
and freeze gates remain open. The [P28 decision](../research/engine_substrate/COGNITION_OUSIOMETRIC_DECISION.md)
retains the default representation after the paired outcome curves matched.
A subsequent representation proposal needs a supported calibration or an
observable decision that can distinguish the alternatives. Do not reopen
held-out data to find such a case.

## December 12 diagnostic priorities

The following are local development observations at `b7fda1c9`. Preserve
[the baseline](../../results/cognition_gate_baseline.json) and reproduce its
conditions before classifying regressions. The local checks used Python 3
with this checkout's native package and the pinned Ozagia source on the
import path. The tracked binary digest and all 130 recorded source digests
matched [the build manifest](../../runners/dsl/python/substrate_rs/_native.build.json).
This verifies the recorded inputs here. It does not certify another build.

- **Frozen core.** Direct reruns of the three named baseline cases in
  [the invariant suite](../../tests/test_frozen_core_invariant.py) failed.
  The dependency comparison reports `cognitive_pareto`, `program_synthesis`
  and `metacognitive_learning` beyond the expected set. Trace each new edge
  back to its generator. Review the intended frozen boundary and rerun the
  mutation refusal cases before proposing any manifest or expectation change.
- **Dual process.** The baseline's
  `test_unique_grounded_default_commits_without_system_two` failed with
  `trajectory_quantized_feedback` before the commit. Establish whether the
  extra event affects selection or accounting before revising trace expectations.
- **Capability control.** The shared-process diagnostic stopped after more
  than 420 seconds without a new completed case in
  [the control fabric suite](../../tests/test_capability_control_fabric_migrated.py).
  Record this as incomplete. The baseline also identifies this file as over
  budget under different conditions. Isolate each remaining case, separate
  fixture setup from tick time, and record work by authority scope before
  changing the limit. Preserve scope independence and receipt checks.
- **ARC decomposition.** Running the final twelve files from
  [the gate list](../../scripts/cognition_gate_suite.txt) separately exposed
  fourteen failures in [one file](../../tests/test_arc_decompose_migrated.py).
  The expected `results/arc6_structural_ceiling.json` was absent, and multiple
  cases lacked the structural goal. First establish the fixture's original
  provenance and digest, then rerun the exact cases in disposable state.
  A missing artifact alone cannot explain all failures. Keep synthetic
  controls separate from tests requiring historical measurements.
- **Application boundaries.** Prioritize [checkpoint recovery](OPENAI_COMPATIBLE_COW_API_PLAN.md#measure-contention-before-changing-isolation)
  and [Bigville identity and action checks](bigville.md#outstanding-adapter-regressions).
  Maintain the [Ozagia pin](OZAGIA.md#upgrade-and-index-acceptance) until the
  candidate passes both task coverage and research migration cases.

## One reproducible development path

Start with an existing public development fixture. Record its source event,
profile, dependency closure and renderer version. Capture the graph before
ingest, after the rule fixpoint, after an intervening codebook change and
after restart. Compare the final emitted observation and the path that
produced it. Include a missing prerequisite and an interrupted turn.

1. **Identify inputs.** Record source commit and relevant working-tree
   digests, native binary and build manifest, selected profile, manifest IDs,
   paths and hashes, disabled policies, corpus status and the test selector.
   Keep RNG allocations separate from graph seed IDs.
2. **Prove the mechanism.** Trace the funded request, its native consumer,
   the selected rule or abstention, committed graph effect and observed
   receipt. Keep predictions and simulated evidence distinct from observed
   effects. Require the same host vetoes and approval boundaries on resume.
3. **Bound costs.** Separate manifest discovery, JSON parsing, graph install,
   initial convergence, steady ticks, reactivation and checkpoint restore.
   Capture elapsed and CPU time, peak resident memory, graph size, detached
   buffers, matches examined, firings, budget debits and missing outcomes.
4. **Test an alternative.** Change one implementation detail per comparison.
   Preserve stable ordering, tie semantics, refusal, qualified identity and
   terminal outcomes. Compare canonical graph observations with a clean run.
   Declare any permitted equivalence before measurement.
5. **Report scope.** Link the precise command and failing IDs, skips, resource
   exclusions and any diagnostic reruns. Label machine observations separately
   from claims of transfer. Publish reports only through the existing protocol.

## Development feedback and release efficiency

Use the existing [science guide](../SCIENCE_RESEARCH.md) and
[seed workflow](../SEED_DEVELOPMENT.md) for mechanics. Proposed automation
should start with a local command that can also run on a clean CI host.

| Lane | Trigger and contents | Failure behavior |
| --- | --- | --- |
| Documentation | Changed Markdown, local links, referenced paths, archive navigation and build instructions | Report drift with the affected source location. Preserve frozen reports. |
| Manifest | Changed seed, emitter or grammar | Regenerate in isolation, check idempotence, dependency-only boot, disabled defaults and skipped declarations. Exercise reverse dependents. |
| Native | Rust, Cargo inputs, wrapper or artifact | Verify the actual loaded engine first. Use the sanctioned build and test scripts. Run affected Rust and Python boundary cases. |
| Integration | Adapter, API, tooling or dependency revision | Exercise the supported pin and candidate separately, including restart, malformed input, missing optional dependencies and isolation. |
| Regression | Candidate promotion or scheduled sweep | Run the existing migrated and cognition selectors under their documented conditions. Keep corpus-dependent and explicitly approved measurements separate. |

Build the affected-test list from generator outputs, dependency edges, Rust
Term dispatch, adapter bindings and explicit test references. Unknown impact
widens coverage. Fail on zero matches for a required selector. Compare the
proposed selection with full sweeps before using it to save time.

Use historical per-file elapsed time and peak memory to pack bounded workers.
Reserve memory for the largest remaining file and avoid competing builds.
Keep process-global counter tests serial. Separate queue delay, setup, test
time and collection failure. Reuse immutable artifacts only after verifying
their inputs. Give mutable graph state and result directories separate owners
per run. Preserve the first result when rerunning a failure.

Keep a small review record for each change with the hypothesis, owner,
affected profile, comparator, expected failure case, verification command,
evidence location and rollback. A passing fixture supports that fixture.
Track the original protocol, amendments and later diagnostic interpretations
as separate records. Generate navigation from these records to prevent an
old next-action paragraph from sending a developer through a completed phase.

## Subsystem work

| Area | First decision |
| --- | --- |
| [Substrate](engine-substrate.md#execution-cost-and-equivalence) | Which rules can safely skip reevaluation? |
| [Dynamic quantization](dynamic-quantization.md#rearm-and-selector-coverage) | Which invalidated observations actually reach generative inference? |
| [Vision](vision.md#transfer-under-changed-viewing-conditions) and [spatial reasoning](ls20-spatial.md#separate-mapping-from-navigation) | Does acquired structure survive a changed view or new layout? |
| [Audio](audio-speech.md#streaming-and-transfer-checks) and [embodiment](humanoid.md#embodiment-transfer-in-simulation) | Can one mechanism retain useful structure with new timing and feedback? |
| [Program synthesis](program-synthesis.md#measure-reuse-and-repair) | Does a learned construction reduce total future work? |
| [Procedural learning](PROCEDURAL_LEARNING_PLAN.md) | Can a practised plan run locally, transfer across domains and cover more cases through simplification or expansion? |
| [Affect](psychology-affect.md#distinguish-signal-from-behavior) | Does the representation change an actual decision under matched evidence? |
| [Bigville](bigville.md#backend-compatibility-exercise) | Can a separate world replay the same scoped event contract? |
| [API](OPENAI_COMPATIBLE_COW_API_PLAN.md#measure-contention-before-changing-isolation) | Can unrelated principals make progress during checkpoint I/O? |
| [Ozagia](OZAGIA.md#upgrade-and-index-acceptance), [IR editing](IR_EDIT.md#edit-and-reindex-consistency) and [research](RESEARCH_ASSISTANT_PLAN.md#portable-research-and-ocelot-provenance) | Can an upgrade preserve coverage, exact edits and provenance? |

## Expansion criterion

For the first transfer study, choose two independently encoded development
worlds with a shared transformation and an observable outcome. Compare fresh,
matched-source, mismatched-source and disabled-mechanism learners at equal
information and work budgets. Include reconstruction, target learning,
delayed retention and interference with the source task. Charge acquisition,
storage, decoding and any extra search. Preserve abstentions and failed arms.

A faster repeat on one task supports reuse. Evidence for transfer requires
an advantage on the distinct target under the registered controls. A useful
null identifies where the chain stopped, from acquisition through retrieval,
application and external effect. Feed that diagnosis into a separate proposal.
