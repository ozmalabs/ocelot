# How Ocelot uses the components it ships

Review started 26 December 2026 at `7168d93e`. The
[code map](CODE_MAP.md) explains the tree. The
[engineering plan](features/DEVELOPMENT_PLAN.md) calls for evidence that
a profile installs its declared dependencies, exposes missing providers
and actually uses the engine built from the checkout.

## Scope and decision rules

Trace the normal entry points from input through the graph to an
observable result. Count source references, installation, execution and
demonstrated effects separately. A module reachable only from a simulation
may be doing its intended job. A lesson appearing in a file, a rule being
registered or a worker being packaged is insufficient evidence that a
running agent used it.

Keep the default, conversation, cognition, full and on-demand profiles
distinct. Preserve deliberate opt-ins, external review, the approval
boundary and the autonomous rollout hold. Use local disposable worlds
and fixtures. No live user state, deployed services, production model
calls or physical devices. Keep frozen research evidence at its original
revision. Missing data or permission to run an experiment remains a
visible limitation.

## Review order

```mermaid
flowchart TD
  A[Inventory tracked components and existing controls] --> B[Compare declared seeds with native installs]
  A --> C[Exercise local interfaces and profile consumers]
  A --> D[Run native, cognition and domain checks]
  B --> E[Trace omissions, duplicates and policy gates to their owners]
  C --> E
  D --> E
  E --> F[Fix reproducible faults and test refusal and restart]
  F --> G[Repeat on a clean checkout and publish the limits]
```

1. Inventory the Rust crates, Python entry points, seeds, worlds, tools,
   deployment units, evaluation and data. Distinguish runtime consumers
   from tests, generators, legacy code and historical artifacts.
2. Compare actual rule installations and graph evidence across cold boot,
   extension, repeated use and restore. Check disabled policies without
   turning them on. Exercise a missing dependency, a failed install and a
   conflicting declaration. Verify that protected dependencies remain
   protected.
3. Inspect the executive, reasoning and learning paths, conversation,
   coding, perception, movement and external adapters. Select behavioral
   tests with observable outputs and negative controls. Preserve first
   failures and distinguish unavailable fixtures from functional defects.
4. Repair shared causes where the contract and observed outcome disagree.
   Keep decisions and state in the Rust graph. Update emitters together
   with generated manifests. Check the original cases alongside new ones.
5. Repeat the affected checks with verified engine provenance. Account for
   unexercised paths, failures and explicitly excluded activities. Link the
   findings and reproducible commands from the main development guides.

## Transfer to newer sibling changes

The next check uses the 51 SDK commits after `2cbd663d` and ten Ozma
commits after `ef19787c` available during the review. The sample contains
two small supported-language changes. We read the diffs to choose them
and write the requests. This is development work with known answers.

```mermaid
flowchart TD
  A[Record parent snapshots and first requests] --> B[Check ordered workflow patterns]
  A --> C[Trace counter writes and optional owner]
  B --> D[Compare both trigger lists and the whole workflow]
  C --> E[Run the unchanged SDK tests before and after]
  D --> F[Repeat after restart and test refusals]
  E --> F
  F --> G[Retest earlier tasks and publish both attempts]
```

The [starting results](../evaluation/ocelot_utilisation/transfer_baseline.json)
use `8f819607`. The Android workflow ranked first among leads from 2,474
files and the SDK module ranked fifth from 952 files. Neither subject
or guided request produced a patch. Even naming the workflow and issuing
a watch command per entry stopped at the first wildcard.

Keep the literal file boundary intact. Wildcards in workflow data grant no
file access. Require a unique anchor, preserve order and test a competing
workflow. For the SDK, use the named counter and optional owner in the
parent source. Check disabled and cleared caches, transient occupancy
and fresh handles. Keep the SDK documentation and new upstream tests
outside the proposed production edit. Count the controls independently
of the ability to reproduce historical bytes.
