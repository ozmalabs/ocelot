# Code map

Ocelot represents the agent as a graph. Rust runs its rules and Python
connects it to the outside world. This guide maps those roles to the
source tree.
The counts use tracked files in the 27 December 2026 review, including the
verification tests. Use `git ls-files` with the relevant suffix and directory
for source counts.
Local corpora and generated caches vary by installation. See the
[development plan](features/DEVELOPMENT_PLAN.md) for proposed work.

For measured use, start with the [component review](ocelot-utilisation-review.md).
The [inventory](../evaluation/ocelot_utilisation/inventory.json) links Python
modules to the test runs that actually entered them. The [profile results](../evaluation/ocelot_utilisation/measurement.json)
distinguish installation, processing and observed progress. The
[reproduction instructions](../evaluation/ocelot_utilisation/README.md)
show how to regenerate per-file and per-rule details.

For narrative summaries of what each subsystem *does*, see `docs/features/`.
For the full historical record behind any of it, see `docs/research/`.

## `runners/dsl/` — the Rust substrate crate (`substrate_rs`)

The agent runtime. This is not a library the agent calls into — it *is* the
agent: the typed graph (G), the admissibility grammar (Γ), the Term-tree DSL
evaluator, the `run_rules` fixpoint engine, the reflex/tick scheduler, and
every primitive (audio/cochlea/FFT, video/codec, shape-decode/dynamic
quantization, space-quantize navigation, stroke/handwriting quantization,
JIT compile path) the graph can invoke.

- `src/` — 132 tracked Rust files and 176,902 lines. Start with `graph.rs` /
  `graph_rules.rs` (G, Γ, the rule engine), `term.rs` (the DSL's Term
  variants), `rewrite.rs` (`run_rules` fixpoint), `shape_decode.rs` (the sd
  loop: decode / recognize / mint / transform / dim-infer — see
  `docs/features/dynamic-quantization.md`), `space_quantize.rs` (quanta
  navigation), `strokes.rs` (handwriting quantization), `substrate.rs` (the
  graph operations Python calls through), `py.rs` (the PyO3 binding surface
  — CLAUDE.md's rule: this file should be one-line handoffs, never logic),
  plus audio (`audio_primitives.rs`, `cochlear_nucleus.rs`,
  `auditory_cortex.rs`), video/codec (`h264_*.rs`, `cabac.rs`, `codec.rs`),
  and a small x86_64 JIT (`gpu_me.rs`/`gpu_me.wgsl` for the optional GPU
  motion-estimation path).
- `python/substrate_rs/` — the PyO3-generated Python package: `_native.abi3.so`
  (tracked here with `_native.build.json`) plus thin Python wrappers (`audio.py`,
  `video.py`, `vision.py`, `speech.py`, `bitstream.py`, `communication.py`,
  `ext.py`) that mirror `substrate/dsl.py`'s Term-factory surface so callers
  can swap `from substrate import ...` for `from substrate_rs import ...`.
- `target/` — gitignored Cargo build output.
- `Cargo.toml` sets `codegen-units=1` + fat LTO for the release profile
  (benchmark fidelity); `.cargo/config.toml` caps `jobs = 4` because this box
  runs swap-heavy and a full-parallelism release build OOMs mid-compile
  (exit 137) — see that file's comment before "fixing" the job count back up.
- Use [the engine build script](../scripts/engine_build.sh) for native builds
  and [the Cargo test wrapper](../scripts/engine_cargo_test.sh) for Rust tests.
  Verify the binary loaded by the measuring process even when a tracked
  artifact exists. See [provenance](SCIENCE_RESEARCH.md).

### Other native runners

- [Coding](../runners/coding/src/lib.rs) reads a task and source snapshots,
  resolves edits and records proposal evidence. The [coding entry points](#coding-entry-points)
  connect it to the agent.
- [Frame recognition](../runners/rust/src/lib.rs) provides an optional
  compiled matcher for installed language frames.
- [Ozma](../runners/ozma/src/lib.rs) evaluates dependency and constraint
  graphs. [Ozagia](../evaluation/ocelot_utilisation/check_ozagia.py) consumes
  this profile as WebAssembly.
- [Browser bindings](../runners/wasm/src/lib.rs) expose the general substrate
  to [Studio](../runners/wasm/web/app.js) and its [worker](../runners/wasm/web/worker.js).
  See the [consumer checks](../evaluation/ocelot_utilisation/README.md#webassembly-consumers).

## `domains/` — world adapters, seed-emitter scripts, capability classes

856 tracked Python files. Per CLAUDE.md this directory must stay
mechanical I/O — translating external events into substrate mutations and
back, never making an agent decision itself. In practice it holds three
kinds of file:

1. **World adapters** — one per simulated environment or sense (e.g.
   `eye_world.py`, `harvest_world.py`, `doom_pattern_eye.py`,
   `crossframe_world.py`). Each does ingest (events → nodes/edges) + emit
   (graph state → external effect), and calls `substrate.tick()` in
   between. No conditionals over graph state.
2. **Seed-authoring / emitter helpers** (`concept_expansions.py`,
   `concept_promotion_rules.py`, `self_authored.py`, ...) — Python that
   *emits* seed JSON, not Python that reasons at runtime.
3. **Capability classes with no agent decisions** — `ToolBox`, teacher
   classes, `GraphEye`, and similar; per CLAUDE.md's "what still exists in
   Python" section these are legal because they hold no agent state and make
   no decisions, only expose primitives.

`py_cst_ingest.py` is the Python twin of `ts_ingest.py`: token + trivia
`CstNode` leaves whose `flat_text` is byte-for-byte the source (comments
included). `ts_ingest.py` is the Rust/Lua tree-sitter equivalent;
`ast_to_term.py` remains the semantic AST overlay (now with spans).

`reflective_faculty.py` and `question_driver.py` also live here; per
CLAUDE.md (2026-07-02 migration) they are now thin shims over `ShapeDecode`
and the seeded rule loops, not where the reasoning happens.

### Coding entry points

- **Read and write a function.** [Code reading](../domains/code_reading.py)
  maps supported Python functions to graph terms. [Code writing](../domains/code_writing.py)
  renders functions and exposes `write_function_from_request`. Trace the
  conversation path through `WorldAdapter._write_function_reply` in the
  [world adapter](../substrate/world_adapter.py).
- **Learn from an example.** The [gap rule](../seeds/code_write_gap.json)
  records unanswered requests. [Code growth](../domains/code_write_growth.py)
  handles examples. For teacher proposals, [program replay](../domains/qwen_program_replay.py)
  produces evidence for the [adoption rules](../seeds/qwen_program_learning.json).
- **Change a repository.** The [command-line entry point](../scripts/ocelot_code.py)
  and [world adapter](../domains/repository_coding.py) supply snapshots to
  the [native editor](../runners/coding/src/lib.rs). Its [operations](../runners/coding/src/operations/mod.rs)
  bind source locations and its [comparison](../runners/coding/src/assessment.rs)
  records the effect on named checks. For a ticket with missing detail,
  follow `WorldAdapter.discover_code_change`, `clarify_code_change` and
  `replay_code_change`. For failure-driven changes, `repair_code_change`
  and `clarify_code_repair` connect the [Rust repair search](../runners/coding/src/repair/mod.rs)
  and its [decision graph](../runners/coding/src/evidence/repair.rs) to
  [optional local observations](../domains/repository_checks.py). The
  [offline evaluation](../evaluation/repository_coding/repair/README.md)
  retains the original answers before grading. See the [coding guide](ocelot-coding-ability.md),
  [well-formedness review](ocelot-coding-research.md) and [handoff](ocelot-review-continuation-prompt.md).

## `domains_rs/` — parity-pinned Rust-backed domain mirrors

A small, newer sibling of `domains/`: each module here mirrors a `domains/`
Python file but builds its substrate on `substrate_rs` directly, parity-pinned
against the Python original via the test suite. Currently just `conway.py` —
watch this directory if more of `domains/` migrates onto the Rust substrate
API directly rather than through `substrate/world_adapter.py`.

## `worlds/` — newer world adapters (Bigville, ARC/LS20, affordance)

42 tracked Python files. World adapters translate simulator events into
graph mutations and graph outputs into world effects. The LS20 family lives
here. Bigville owns the town simulation and client in a separate repository.
The two remaining Bigville modules are `bigville_can_beliefs.py` and
`bigville_ocelot_adapter.py`. See the [integration boundary](features/bigville.md).

## `substrate/` — the Python boot layer

The boot layer assembles the graph and handles inputs and outputs. The
Rust engine executes its rules.

- [Core boot](../substrate/boot_core.py) creates the substrate, adds an
  agent root and loads core seeds through the native loader.
- [Profiles](../substrate/boot_profiles.py) select chat, conversation and
  cognition providers. [Bulk loading](../substrate/boot_all.py) discovers
  manifests, selects a set and orders dependencies.
- [Seed loading](../substrate/seed_loader.py) reads and normalizes individual
  manifests. [Installation records](../substrate/seed_installation.py) tie
  the installed content to its agent. The [native loader](../runners/dsl/src/seed_manifest.rs)
  installs declarations in the graph.
- The [world adapter](../substrate/world_adapter.py) supplies observations
  and routes replies, teaching events, goals and plans between the graph
  and its callers.
- `dsl.py`, `graph.py`, `grammar.py`, `checker.py`, `learner.py`,
  `persistence.py`, `primitives.py`, `rule_ir.py`, `weighted.py`,
  `jsonio.py`, `seeds.py` — the **legacy pure-Python `(G,Γ)` engine**.
  CLAUDE.md is explicit that this is retained only as a reference /
  world-graph-construction helper for tests; no agent runs on it — the agent
  runs on `substrate_rs`. See `docs/research/engine_substrate/` for the
  migration history (`SUBSTRATE_RS_MIGRATION.md`) that made the Rust engine
  canonical.

## `seeds/` — graph-data manifests

The directory has 949 top-level JSON files. Seed manifests specify
identity, version, dependencies and graph content. For examples of the
capabilities discussed in `CLAUDE.md`, see `conversation.json`,
`intent.json`, `psychology.json`, `relations.json`, `speech.json`,
`shape_decode_loop.json` (the sd/dynamic-quantization loop),
`quanta_navigation.json` (space-quantize flood), `gap_awareness.json`
(self-gap finding), `composer_dispatch.json`, `core_emotions.json`.

Additional directories can hold generated expansions, code-authoring
lessons, and material learned by the agent. `seeds/acquired/` is a local
cache of per-concept groundings. Its size depends on the installation.
Seed emitters in `tools/` assemble JSON declarations that the engine loads.

## `scripts/` — one-off measurement / build / report scripts

4,305 tracked Python files. Many studies record the plan in
`*_PREREG.md` before running a measurement and publish outcomes in
`*_RESULTS.md`. This directory also contains the
project's own gates/audits (`seed_claim.py`, `seed_audit.py`,
`seed_ledger_audit.py`, `failure_baseline.py`) and the `jabberwock_*.py`
family of scripts that run a specific measured session (e.g.
`jabberwock_daemon.py`, the long-running checkpointed agent process).
Several development tools now live in Ozagia. For example,
`ocelot_code_search.py` and `ocelot_dev_memory.py` forward calls to
Ozagia. The [coding command](../scripts/ocelot_code.py) and the
[session API](../scripts/ocelot_api.py) live in Ocelot.
`ocelot_ir_edit.py` renders authored `Prog*` terms through
`domains/render_python` before splicing them into the lossless text.
See [the Ozagia adapter](features/OZAGIA.md).

## `tools/` — seed-authoring / emitter scripts

90 tracked Python files. These scripts build seed JSON
(`build_*_seed.py`, `author_*.py`) or audit seed authorship
(`term_ast_audit.py`, `guard_coalesce_lint.py`).

## `tests/` — the migrated gate suite

The 1,539 top-level `test_*.py` files include 787 named
`test_*_migrated.py`. Use `--require-current-engine` to have
[conftest.py](../conftest.py) check the loaded Rust binary against its
build record and source inputs before running tests. The [verification
guide](../evaluation/ocelot_utilisation/README.md) lists focused test
commands and optional data requirements.

## `web/` — viewers

- `web/index.html` + `app.js` + `mock_server.py` — a graph visualiser /
  interrogation frontend (`graph_interrogate.py`'s "ASK" counterpart to this
  "LOOK" viewer — see `docs/research/engine_substrate/`).
- Bigville's game client and town viewer now live in the standalone
  [`ozmalabs/bigville`](https://github.com/ozmalabs/bigville) repository. Ocelot
  retains only the substrate and explicit integration boundaries; it does not
  carry a duplicate Bigville renderer.

## Top-level non-source directories (not part of this reorg's scope)

`data/`, `results/`, `runs/`, `recordings/`, `.worktrees/`, `benchmarks/`,
`demos/`, `deploy/`, `protocols/`, `schemas/`, `naming_corpus/`,
`pronunciation_corpus/`, `repeating_corpus/`, `simulators/`, `var/`, `viz/` —
corpora, generated results, run logs, protocol definitions, and other
non-documentation trees. Untouched by the docs reorg this map accompanies.

## Documentation layout (this reorg)

- `README.md`, `CLAUDE.md`, `VISION_PROTOCOL.md` — repo root (see below for
  why `VISION_PROTOCOL.md` stays put).
- `docs/CODE_MAP.md` — this file.
- `docs/SEED_DEVELOPMENT.md` — guide to authoring, emitting, registering, and
  testing new graph-data seeds (`seeds/<id>.json`).
- `docs/SCIENCE_RESEARCH.md` — guide to conducting scientific research on the
  substrate (`PREREG → Measure → RESULTS`, instrument calibration, engine
  provenance, RNG seed accounting, and baseline discipline).
- `docs/features/` — synthesized current-state summaries, one per major
  subsystem.
- `docs/meta/` — `SPEC.md`, `SCREENCAST.md`, `NOTICES.md`, `JABBERWOCKY.md`.
- `docs/research/<topic>/` — the full historical PREREG/RESULTS/plan corpus,
  grouped by subject; see `docs/research/INDEX.md`.
- `docs/attempts/`, `docs/literature/` — pre-existing subdirectories, left
  as-is by this reorg.

**Why `VISION_PROTOCOL.md` did not move.** Unlike every other `VISION_*.md`
document, this one is not a historical research note — it is the live,
actively-parsed burned-seed ledger. `scripts/seed_ledger_audit.py` hardcodes
`os.path.join(ROOT, "VISION_PROTOCOL.md")` and several gated tests reference
it by bare root-relative filename. Moving it would have required either
rewriting a live parsing path for a single, heavily-load-bearing file with no
real documentation-organization benefit, or accepting a subtle path-drift
risk — so it stays at root, alongside `CLAUDE.md` and `README.md`, as a
deliberate exception. See the "landmine" note in
`domains/seed_record.py`'s `PREREG_DIR` for the one path reference that *did*
need to move (`VISION_*_PREREG.md` documents, which relocated to
`docs/research/vision/` along with every other `VISION_*` research file, with
the scanner updated to match).
