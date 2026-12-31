# OCELOT — a graph-native cognitive engine

**OCELOT** (Ozma Cognitive Engine: Logarithmic Objective Tower) is the Rust substrate. **Jabberwock** is the research agent that runs on it. The project asks: **Can an agent learn and organise many different capabilities through an executive it can inspect and revise?**

## How it works

| Layer | What it does |
| --- | --- |
| **Substrate** | A typed graph and reflective admissibility grammar (Γ), executed by a Rust rule engine. Rules match the graph, apply effects, and run to a fixpoint. Knowledge, programs, and control rules are graph data. |
| **Algorithms** | Shape decoding, reflex nets, spatial navigation, speech and vision primitives, program synthesis, and solvers. Capabilities share an execution substrate and can use different algorithms. |
| **Executive** | Jabberwock's graph-resident program composes capabilities, schedules work, sets effort, arbitrates between reflex and deliberation, and decides when to escalate or consolidate. It runs on the same substrate as the capabilities it coordinates. |

Agents boot with **seeds**: versioned graph manifests with explicit dependencies. Seed sets determine which capabilities an agent starts with. Python world adapters translate external input and output; the running agent's decisions live in the graph and execute in Rust. See the [substrate review](docs/features/engine-substrate.md) and [architecture rules](CLAUDE.md).

## What distinguishes it

- **Dynamic quantisation — learn from what doesn't fit.** Decode an observation against a growing codebook of shapes. Try an exact match, a transformation in the current basis, then a missing dimension. When the residual warrants a new entry, mint it and decode again. The rule fixpoint drives that loop. [Dynamic quantisation](docs/features/dynamic-quantization.md)
- **Order-N processing — escalate what the current level can't resolve.** Local feedback keeps running while an unresolved part of the problem passes up a chain of capabilities. Multiple areas can operate in parallel. With practice, a successful higher-level response can become a lower-level routine. [Capability collapse](docs/research/engine_substrate/capability_collapse.md)
- **Admissibility grammar — generate the allowed moves.** Γ productions express which graph edges or moves are admissible in context, giving the agent a set to choose from. For externally consequential actions, the engine can compare projected futures for `wait`, `refine`, and `commit`; host vetoes and approval still apply. [Architecture rules](CLAUDE.md#engine-wide-decision-and-risk-boundary)
- **Analysis by synthesis — propose, reconstruct, compare.** Quantised shapes propose candidates; a generative model reconstructs what each candidate would produce and compares it with the observation. Handwriting is one test bed. [Dynamic quantisation](docs/features/dynamic-quantization.md)
- **Structural transfer and self-repair — learn over rules as well as observations.** The agent can extract a structural difference between known rules and apply it in a new context. Graph-native rules and control can be inspected, tested, and revised. Extending the runtime with a new Rust primitive goes through sandbox validation and human approval. [Rule shape experiments](docs/research/engine_substrate/RULE_SIGNATURE_SLICE_RESULTS.md) · [Self-improvement](docs/features/engine-substrate.md#self-improvement-and-self-account-machinery)

## How it relates to OpenCog / Hyperon

Both projects use graph-based knowledge and executable representations, and both accommodate many algorithms. **OpenCog/Hyperon starts from integration:** AtomSpace and MeTTa provide a common setting in which complementary reasoning methods can work together. **OCELOT and Jabberwock start from control:** define an executable, inspectable executive, then derive or admit algorithms that it can schedule, compose, and escalate. The research question for Jabberwock is whether that shared control structure transfers across domains while retaining the breadth a diverse portfolio provides. See the [prior-work review](docs/research/engine_substrate/capability_comparison_prior_work.md).

## Research status

OCELOT is a research engine. Its aim is transferable competence: can the same mechanism be re-derived in a different domain, and can the agent detect where it falls short? Benchmarks are targets for measuring that competence. An experiment showing a mechanism works and a benchmark showing it improves performance are separate results. The project's demonstrations are reported with their test conditions and limits; they do not establish general intelligence or independent replication.

Experiments follow **preregistration → measurement → results**, with controls, recorded engine provenance, and separate confirmatory seeds. Start with the [research handbook](docs/SCIENCE_RESEARCH.md), the [research index](docs/research/INDEX.md), or the [feature summaries](docs/features/). Known test failures are tracked by exact node ID in [`results/failure_baseline.json`](results/failure_baseline.json).

## Build and test

```bash
bash scripts/engine_build.sh
# Rebuild the Python runtime extension without relinking the Rust probe binaries:
bash scripts/engine_build.sh --lib-only
```

The wrapper runs Cargo and installs the native extension and its provenance safely in worktrees. Release builds use fat LTO and can be memory-intensive; Cargo debug builds are sufficient for Rust tests.

```bash
# Run the migrated tests for the feature you changed (for example, topic routing):
pytest tests/test_topic_route_selfheal_migrated.py

# Full migrated suite (allow a dedicated test window):
pytest tests/ -k migrated -n 6
```

The parallel command requires `pytest-xdist`. Use a scoped test for day-to-day changes; avoid `-n auto` for the full suite because it can exhaust RAM.

## Where to go next

- [Component review](docs/ocelot-utilisation-review.md) traces agent startup, scheduling, repository edits and restart through the running system. The [verification records](evaluation/ocelot_utilisation/README.md) include remaining failures.
- [Teach an edit to the graph](docs/ocelot-coding-ability.md#learn-from-a-working-edit), answer a question after restart or [teach a Python function](docs/ocelot-coding-ability.md#teach-a-small-function) and [reuse it on a new caller](docs/ocelot-recall-function.md#try-a-second-caller). Run `bash evaluation/repository_coding/check.sh --practice` or [replay five guided changes](docs/ocelot-integration-review.md#five-supervised-changes) with the separate editor hidden.
- [Follow one failed call to a second change](docs/ocelot-coding-ability.md#test-one-file-inside-a-package) with `bash evaluation/repository_coding/owner_limit_demo.sh ../ozma-sdk`. The graph uses four teaching examples and seven SDK checks to infer two edits. It previews the result in a temporary project.
- [Coding with Ocelot](docs/ocelot-coding-ability.md) covers planning an edit, testing a repair and reusing a verified example. [Repeat an edit from one line](docs/ocelot-coding-ability.md#repeat-an-edit-from-one-line), [select which matches to change](docs/ocelot-working-example.md#choose-which-lines-to-change), [run all 22 SDK checks](docs/ocelot-coding-ability.md#run-the-tests-in-supplied-files) or [preview the Studio change](docs/ocelot-coding-ability.md#check-a-changing-value-and-a-cancelled-preview).
- [Infer two properties from failing checks](docs/ocelot-coding-ability.md#summarize-a-loop-on-a-frozen-record) or [write a rollback test](docs/ocelot-coding-ability.md#test-rollback-after-a-failed-write). Both examples use SDK history. The [rollback comparison](docs/ocelot-rollback-test.md#results) measures which faults the new test detects.
- [Use a trusted test from another revision](docs/ocelot-coding-ability.md#compare-a-failing-record-with-a-trusted-test) or [run an Ozagia pytest file](docs/ocelot-coding-ability.md#run-a-pytest-file). The [five-repository study](docs/ocelot-sibling-repairs.md) separates eight initial misses from two later OzmaOS repairs and [one clarified change](docs/ocelot-linked-fields.md).
- The [transfer comparison](docs/ocelot-coding-transfer.md) found better results on known tasks and no measurable gain on ten fresh library tickets. All [51 later SDK and Studio subjects](docs/ocelot-fresh-siblings.md) needed clarification. The [ten-ticket pilot](docs/ocelot-coding-pilot.md), [independent Django repairs](docs/ocelot-independent-repair.md) and [research review](docs/ocelot-coding-research.md) explain the limits of the evidence.
- [Engineering and evidence plan](docs/features/DEVELOPMENT_PLAN.md) — current development priorities and integration checks; see the [cognition build plan](docs/research/engine_substrate/COGNITION_BUILD_PLAN_20261010.md) for scientific sequencing.
- [Code map](docs/CODE_MAP.md) — repository layout and entry points.
- [Seed development](docs/SEED_DEVELOPMENT.md) — author graph manifests, declare grammar productions, and test new capabilities.
- [Feature summaries](docs/features/) — perception, control, navigation, synthesis, and other test beds.
- [OpenAI-compatible chat API](docs/features/OPENAI_COMPATIBLE_COW_API.md) — bearer authentication and copy-on-write sessions.
