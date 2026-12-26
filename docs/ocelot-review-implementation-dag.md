# Ocelot review implementation DAG

**Historical plan.** The edit-stage notes below describe the checkout before the native rebuild. See the [26 December validation report](ocelot-review-validation-2026-12-26.md) for measured results and the [current handoff](ocelot-review-continuation-prompt.md) for the coding work.

Source: [25 December review](ocelot-review-2026-12-25.md). Each box in the first wave has one writer. Edges into integration are interface checks, so producers and consumers can work concurrently. No deploy, live repair, historical score refresh or native artifact publication is part of the edit stage.

```mermaid
flowchart TD
    R[Review and counterexamples] --> W[W Worker profile, intake and snapshots]
    R --> A[A Repair receipts and rollback]
    R --> I[I Investigator interoperability]
    R --> S[S Factor situation expressions]
    R --> M[M Manifold containment and validity]
    R --> T[T Native task semantics]
    R --> C[C Construction replay evidence]
    R --> P[P Program adoption lineage]
    R --> D[D Dialogue revision scope]
    R --> Q[Q Curriculum arbitration]
    R --> H[H Daemon durability and grammar import]
    R --> E[E Exact rule identity]
    R --> K[K Deterministic investigator fixtures]
    W & A & I --> X[Worker API integration]
    H & E & S --> Y[Seed and checkpoint integration]
    T & Q & D --> Z[Native registration and graph release]
    C & P & Z --> L[Learning evidence integration]
    X & Y & L & M & K --> F[Light checks and change review]
    F --> B[Later: native rebuild and provenance gate]
    B --> V1[Disposable worker, recovery and fault injection]
    B --> V2[Native projection and planning properties]
    B --> V3[Conversation, learning, withdrawal and controls]
    V1 & V2 & V3 --> G[Compare node IDs, measure costs and review rollout]
```

| Node | Ownership | Integration contract |
|---|---|---|
| W | `scripts/ocelot_independent_worker.py` | Explicit seed closure, size validation, idempotent rejects, legacy snapshot compatibility, rollback preconditions checked under worker lease |
| A | `scripts/ocelot_autonomous_self_repair.py` | Lock order repair then worker; recover interrupted application; reject wrong worker or stale graph |
| I | Three causal investigator scripts | Worker-compatible snapshots; refuse stale rollback |
| S | Situation builder and generated seed | Bind repeated history expressions once; retain ambiguity behavior |
| M | `future_manifold.rs` | Containment for symmetric and directed bounds, malformed input fails closed |
| T | `conversation_tasks.rs` | Structured status, reply and coverage; defer reference repair |
| C | `teacher_construction_replay.py` | Proposal-specific validation, no credit for unrelated built-in success |
| P | `qwen_program_replay.py` | Require exact witness, lesson, evaluator and artifact lineage |
| D | Dialogue adapter and seed | Scope supersession to the relevant evidence |
| Q | Conversation action and curriculum operations | Graph/runtime prioritization before deduplication, framing across kinds |
| K | Investigator v2/v3 test fixtures | Separate disposable tests from optional operator-state compatibility |
| H, E | Daemon, world adapter, rule IR | Safe rotation, strict grammar restore, episode refresh and exact emitted literals |
| X, Y, Z, L, F | Coordinator | Match producer/consumer schemas, register Rust hooks, check lightweight fixtures; retain existing unrelated work |

## Edit-stage handoff

All eleven parallel workstreams returned. The coordinator wired `curriculum_select` into both native tool dispatchers, connected status and reply intent to task plan JSON, added a repair-precedence rule, and required a matching construction witness and replay key at retention. New investigator candidates must explicitly identify the worker; old candidates without that identity need regeneration. Missing or invalid grammar productions reject a snapshot; if no complete older checkpoint loads after a grammar failure, daemon boot stops. The independent worker profile omits situation reasoning. These changes do not rewrite existing checkpoints, historical evaluation reports or the bundled engine.

Light checks on the edit-stage tree: 86 passed with one deployed-profile integration case deliberately deselected (checkpoint, rule IR, repair precedence, worker publication, situation history, dialogue revision and program lineage). Seven separate construction replay tests and four revised abstention tests passed. The 11 task module tests passed in isolation with a minimal Rust transport shim. These checks used the old extension for existing primitives or isolated native code; they do not verify a rebuilt integrated runtime. The strict pytest preflight correctly rejected the stale engine.

Important behavior change: prose-only constructions no longer earn passed witnesses from built-in comparator diagnostics. The bounded temporal and typed source-comparison paths have production replay contracts. Other proposal families need executable contracts before certification. The source-comparison path can remain blocked if its production route fails to fire. The four-phase evaluator reloads snapshots per case; measure its latency and memory before enabling it on large live graphs. New native conversation and curriculum behavior requires a rebuild. Existing tests that previously asserted prose-only certification now require explicit blockers instead.

## Later validation stage

1. Build the Rust engine with `bash scripts/engine_build.sh`. Use `python -m pytest --require-current-engine` with the scoped paths below to check the loaded artifact and source manifest in the measuring process. The pre-edit extension cannot certify new native behavior.
2. Use isolated temporary roots with `OZMA_SEED_PERSIST_DISABLED=1` and `PYTHONPATH=.:runners/dsl/python`. Run the focused new tests, the four scoped invocations in review §5 and the Rust module tests. Keep heavyweight jobs bounded; avoid unbounded pytest parallelism.
3. Exercise init → intake → replay → restart → duplicate → rollback with default budgets and a deliberately undersized budget. Fault at publication boundaries. Check worker identity, cursor, ledger, snapshots, retained rules and active receipt after each restart. Compare checkpoint bytes, cold boot and peak memory on worker and full profiles separately.
4. Verify projection containment monotonicity and failure on malformed inputs. Run the production synchronous and daemon routes on reversed, cyclic and ambiguous requests. Compare parent, candidate, withdrawal and restoration on the same inputs, with unrelated controls and immutable case manifests.
5. Report exact failing IDs relative to review §5. Preserve historical reports; a changed source digest needs new evidence. Do not infer deploy readiness from syntax checks.

Focused additions for the rebuilt run:

```bash
PYTHONPATH=.:runners/dsl/python OZMA_SEED_PERSIST_DISABLED=1 python -m pytest --require-current-engine -q \
  tests/test_review_checkpoint_integrity.py tests/test_rule_ir.py \
  tests/test_ocelot_independent_worker_recovery.py tests/test_ocelot_causal_worker.py \
  tests/test_ocelot_self_repair_worker_receipts.py tests/test_situation_named_history_migrated.py \
  tests/test_curriculum_selection_migrated.py tests/test_dialogue_relation_revision_migrated.py \
  tests/test_teacher_construction_candidate_replay.py tests/test_teacher_construction_judgement.py \
  tests/test_teacher_replay_blocker.py tests/test_qwen_program_replay_migrated.py \
  tests/test_qwen_conversation_task_rule.py tests/test_conversation_preference_replay.py \
  tests/test_qwen_wordplay_boundary_cycle.py tests/test_qwen_single_concern_bulk_compiler.py
```

Use `OCELOT_TEST_LIVE_STATE=1` only for a separately authorized local-state compatibility run. The disposable investigator fixtures supply mappings as preconditions, so they do not measure the original training process.
