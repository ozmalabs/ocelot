# How Ocelot uses the components it ships

Review started 26 December 2026 at `7168d93e`. The
[code map](CODE_MAP.md) explains the tree. The
[engineering plan](features/DEVELOPMENT_PLAN.md) calls for evidence that
a profile installs its declared dependencies, exposes missing providers
and actually uses the engine built from the checkout.

## What the review found

Ocelot is usable for **supervised edits and small functions**. Give it a
bounded operation, examples or a learned plan, a source snapshot and an
independent check. Review the patch and rerun the project checks. A useful
comparison is a programmable refactoring tool with a conversation interface
and memory for checked edits. On 13 recent and earlier commits, the subject
alone produced 13 clarification requests and zero patches. The results
below measure finding a file, proposing an edit and validating it separately.

The [verification record](../evaluation/ocelot_utilisation/README.md)
links the inventory, repeatable profile probes, tests, input requirements
and unresolved checks. The inventory covers the tracked tree. The probes
sample behavior. A successful test can exercise an adapter without ever
invoking its optional backend.

### How much was exercised

The [December 27 recheck](ocelot-integration-review.md) repeats the
nine profiles, scans the merged editor and traces two selected test
runs. Use the larger historical sample below for the wider set of
entry points.

The [inventory](../evaluation/ocelot_utilisation/inventory.json) classifies
22,265 tracked files. All 18 configured service commands and ten timers
resolved. The Python scanner parsed 8,737 files. It excluded 110 archive,
fixture and draft files and recorded two superseded analyzers with syntax
errors and working replacements. Across 141 test runs with a zero exit status,
4,897 distinct pytest IDs passed in 337 modules. Three of those runs
contained only skips and contributed no function calls. The sample spans
revisions and has 31 skipped test IDs without a pass elsewhere.

| Python entry points | Possible runtime modules | Entered somewhere in the tests |
| --- | ---: | ---: |
| Agent and API | 332 | 285 |
| Coding command | 305 | 259 |
| Service launchers | 337 | 290 |
| All runtime libraries | 929 | 395 |

Rows overlap. A module may be called from several entry points. The
inventory lists all 534 modules without an observed call. Many belong
to tools, experiments, optional speech or vision components. For 60
libraries the only visible static path is through tests. The static
scan found one library without a path and a second copy of the Rust
arena probe outside the declared crate sources. Neither is enabled by
this review. The scan also found 221 files referring to an older
checkout location. None were reachable from the agent or service
entry points by the measured import paths.

## Where the graph does work

| Load path | Seeds installed | Rule slots | Observed effect |
| --- | ---: | ---: | --- |
| Core | 16 | 115 | A request became a goal and the saved graph could be reused. |
| Cognition | 109 | 940 | A request became a goal on the larger profile. |
| Small chat | 33 | 260 | The agent released a greeting and answered after restart. |
| Conversation, direct or extended | 111 | 711 | Starting directly, adding the profile later and loading readers first converged. |
| Coding, either reader order | 18 | 113 | The agent read and wrote code and ran a separate synthesized function on unseen inputs. |
| Bulk | 774 | 3,011 | Installed without unresolved dependencies, content links or unattributed rule slots. |

Each row is an independent load. Counts overlap. The bulk loader reports
13 on-demand dependency pairs. The [profile probe](../scripts/measure_ocelot_utilisation.py)
separates registered rules, scheduled work and observable progress. For
example, during the small coding exercise the engine processed 113 slots
and 12 made progress. Other rules need different evidence, a different
event or an explicit task.

### Does a tied choice settle?

The December 27 migration run exposed a loop in the
[refusal rule](../seeds/refusal_representable.json). A tied choice
kept satisfying the rule after it had created a record of the tie.
With that seed alone on both `705a0960` and `7196590c`, one query
with five equal scores produced 128 records in 128 steps. Running
another 128 steps left 256. With promotion enabled the first run
produced 127 records and one concern.

Version 1.0.1 checks the query's linked records for a `Residual` of
kind `no_unique_extremum`. Several probes can match the same query
before effects run. The native `add_node_if_absent` effect now includes
the query identity, so those matches share one new record. Two queries
with the same scores still receive separate records. Existing linked
records count even after promotion. This change leaves old duplicates
in saved graphs untouched.

The [bounded checks](../tests/test_refusal_representable_migrated.py)
require a fixed point and check the actual nodes. In the same experiment
the rule now produces one record and a repeat takes zero steps. A unique
minimum and an empty choice produce none. The
[promotion tests](../tests/test_residual_promote_migrated.py) also
require convergence. The consumer inventory now checks the refusal rule
and the four existing `ArgminRefusal` bindings in
[dual process arbitration](../seeds/dual_process_core.json). The prior
assertion that only one seed consumed that term already failed at
`705a0960`. These are graph checks, separate from the coding scores.

### Boot, scheduling and restart

- Cold startup, incremental extension and restored sessions now share
  records of the providers the agent already holds. The checks include
  empty selections, transitive dependencies, conflicting installations
  and disabled rules. A partial installation cannot count as complete.
- A coding concern can create an explicit request for planning and a
  follow-up measurement. Checkpointing preserves the work budget. A
  measured plan still needs a separate approval decision. Other areas
  run through the normal settling loop, dynamic requests or opt-in
  consumers. The manifest scan found 30 explicit linked task requests
  for six areas. Another 118 areas have no literal request in a seed.
  Establishing inactivity there requires tracing the relevant workload.
- Conversation, chat and daemon checks exercised actual reply selection,
  attribution to the inbound turn and restart. The API check sent a
  request through a loopback service, stopped the process and recovered
  the session from disk. The profile retains graph state. The service
  supplies trusted callbacks again on startup.

### Selection, evidence and memory

- The matcher now enforces the identity of repeated variables. Removing
  an edge can wake a previously blocked rule. Rewrites consult the live
  indexes and restore shared edges on rollback.
- The connected language paths use the live vocabulary and available
  offline dictionaries. The checks cover instructions containing code,
  anaphora across turns, incomplete information and competing sources.
  When the evidence comparator wins selection, the agent can read the
  released message back after a restart. Its evidence must name the
  same goal and message as the release. A different agent's learned
  construction cannot authorize a response.
- Reader and content changes invalidate derived views. Restoring a world
  retains the counters and learning state required for subsequent turns.
  Operational devices, model sessions and callbacks stay outside the
  saved graph.

### Navigation, experiments and external consumers

- The simulator can reclassify locations while preserving their coordinate
  identity. Reloading a board now recovers all 64 locations even when 58
  have acquired a more specific class. Direction selection has one winning
  action, and a new episode clears obsolete agent marks.
- In the [acting test](../tests/test_acting_variant.py)
  both runs started from a saved policy. The control won in 12 actions.
  Changing the navigation rule led to a repeating four-step cycle and zero
  score after 40 actions. This paired check shows the simulated agent used
  the policy. A single game does not establish general navigation ability.
- Composer probes followed control, decision, grouping, browsing,
  construction and distributional requests into graph-authored rules.
  A measured latency problem came from materializing rule signatures for
  3,052 summaries during a single planning tick. With the filter applied
  before materialization, the same experiment and rule change required 49
  signatures. On this machine one run fell from 397.42 to 27.80 seconds.
  Startup took about 22 seconds in each run. This is one local comparison,
  with no dispatch of the proposed experiment.
- The review exercised the optional Rust frame recognizer, the Ozma bridge,
  WebAssembly loading through Ozagia, the Bigville provider contract,
  offline speech and vision, and the API image in rootless Podman. Which
  providers are installed depends on the selected profile and available
  data. The [record](../evaluation/ocelot_utilisation/README.md) separates
  archived inputs, local data, injected providers and real local processes.
- The [Chromium check](../evaluation/ocelot_utilisation/check_browser.py)
  found two startup paths racing in Substrate Studio. In worker mode the
  page seeded a temporary graph on the main thread. The selected engine
  now owns the experiment, graph edits, rules, expression evaluation,
  telemetry and export. After the fix, the main thread and the worker
  produced identical graphs for all 12 presets before and after one tick.
  Browser tool callbacks remain available only on the main thread.
- A [local comparison](../evaluation/ocelot_utilisation/check_ozagia.py)
  ran two dependency graphs through both Ozagia's packaged profile and
  the rebuilt Ozma profile. The native graphs and findings agreed.
  The profile hashes differed, which also changed the finding IDs. All
  four IDs verified against their respective profiles and premises.
  The restored graphs yielded one analogy marked as a hypothesis.

### Function synthesis

The [paired run](../evaluation/ocelot_utilisation/synthesis.json)
uses the same evaluator and fixtures at `7168d93e` and `f2ebc9d8`.
The two synthetic measures held at 91/125. The MBPP test split moved from
89 to 90 passes out of 257. There were no lost passes. Two synthetic
disagreements and five MBPP disagreements became explicit gaps. One new
pass came from taking the minimum of products within pairs.

A fixed passing example can conceal the wrong program. In one case the
previous program returned 36 even for two pairs with products of −6 and 4.
The request called for the largest absolute product, 6. In another case
multiplying all three entries in `[2, 3, 2]` returned 12 although the request
asked for distinct entries, giving 6. A graph-selected composition can now
require every named operation. A contradictory example leaves a gap. A
separate guard checks a literal bound on an outermost `Min` or `Max`.
If it came from just one distinct answer, the candidate needs support
from the request, a supplied constant or another input at that bound.

[Extra inputs](../evaluation/ocelot_utilisation/collection_witnesses.json)
test all ordered pairs of pairs over the integers −2 to 2 and every list
over the same range up to length four. The inputs are generated after
synthesis. Both native execution and emitted Python passed all 2,031 checks.
The older native programs passed 707. These are development probes for three
known cases. They do not change the benchmark denominators.

## Transfer to newer sibling changes

The follow-up used the 51 SDK commits after `2cbd663d` and ten Ozma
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
files and the SDK module ranked fifth from 952 files. Both the subject
and the guided request failed to produce a patch. Naming the workflow and issuing
a watch command per entry stopped at the first wildcard.

### Results from the sibling repositories

The [later trials](../evaluation/ocelot_utilisation/later_changes.json) extend
the original [coding pilot](ocelot-coding-pilot.md). We read both upstream
diffs to choose the tasks and write the requests. The first attempts at
`8f819607` are preserved. Neither guided request produced a proposal then.

| Task | What the new editor did | What the check established |
| --- | --- | --- |
| Ozma Android workflow at `ba71ceb9` | Applied eight ordered path patterns to both event lists. | The workflow matched the upstream bytes. The check inspected YAML and ran no Android builds. |
| SDK cache peak at `04842cb` | Tracked transient occupancy and read the peak through an optional owner. | One failing upstream check recovered and 70 remained green. The implementation differed in placement and naming. The proposal omitted the accompanying documentation and tests. |

Both changes needed instructions. Wildcards in workflow data give the
editor no additional filesystem access. Repeating the proposal on its
result, resolving ambiguous ownership, restarting and checking a changed
source are separate tests of the editor's boundaries.

Two [injected SDK failures](../evaluation/ocelot_utilisation/status_repair.json)
tested whether observations can guide a repair. Chromium ran local tests with
intercepted 403, 404 and 503 responses. Given the observation and a guided
instruction, Ocelot corrected both the sender and renderer. It could replay
each correction after a restart and refused stale evidence. These examples
were constructed from known code.

The [repository search trial](../evaluation/ocelot_utilisation/repository_search.json)
started with 11 earlier tasks from OzmaOS, the SDK, Ozma, Ozma Studio and
Ozagia, then added these two. Nine of the first 11 had a target file among
the first ten leads. Removing the explicit file path from known instructions
reproduced ten earlier patches. The remaining case needed a workflow name.
None of the 13 commit subjects produced a patch unaided. Explicit answers led
to replayable proposals after restart. This checks proposal recovery. It
does not repeat the earlier 88 project checks.

For a code lesson in the conversation interface, the
[verified lesson test](../tests/test_verified_coding_lesson.py) asks for a
function that doubles an integer. Identity and doubling agree at zero. The
agent selects the distinguishing input 3. A service configured for verified
teaching accepts the lesson only with a trusted answer and the selection
evidence. The service must supply its trusted providers again after load.
The new shape remains available after a second restart. This demonstrates
one supervised generalisation within a declared problem family.

## Limits that still matter

- A subject is rarely enough to choose the transformation. The original
  ten-ticket pilot required 55 worked lessons. In the later trials Ocelot
  could replay a correction once the user supplied the missing detail.
  File discovery, proposing a change, passing project tests and saving
  engineering time each need separate evidence. There is no measured
  human time saving yet.
- The [wider regression checks](ocelot-coding-ability.md#wider-regression-checks)
  still have failures. Ten historical source and binary comparisons fail
  on the starting checkout and the reviewed build. The recorded hashes
  remain unchanged. A separate speech-act comparison still disagrees on
  four readings with the optional English resource present, just as at
  the start. Without it more readings differ. A story report now retains
  the object in “the mouse ate the cheese” where the previous snapshot
  expected “the mouse ate.”
- Imported code may be unreachable for a particular user or configuration.
  Functions seen in tests may be present only as fixtures or negative
  controls. Optional corpora, generated media, live operator state and
  some historical revisions were unavailable or deliberately excluded.
  No deployment, autonomous rollout, online model use or physical control
  was part of this review.

## Independent tests after this review

The [two subsequent samples](ocelot-independent-repair.md) used historical
issues and held-out checks. Neither sample produced an accepted first
patch under either condition. On the [next library comparison](ocelot-coding-transfer.md#results-on-the-next-ten),
both frozen editors made the same one plausible repair when given three
public methods. Neither made a patch from the ticket alone.

The [effect checks](ocelot-coding-transfer.md#m-check-whether-the-instructions-affect-the-result)
exercise SDK assertions and Studio feedback individually. The
[saved expression comparison](ocelot-coding-transfer.md#additional-measurements)
separates a lesson being loaded from a lesson actually guiding the
repair. Its target functions had deliberate errors. No background
process or automatic selection of lessons was enabled.

A prospective timing study remains open.
The following criteria apply to the next independent comparison.

Freeze the engine, allowed guidance, budget and check selection before
reading the answers. Ask a separate author to choose ten fresh tickets
with executable checks. Keep the first patch and any clarification
requests. Report time to a useful proposal, human instruction time,
failing checks recovered, existing checks lost, and final review effort.
The earlier goal of five accepted first proposals out of ten with no
regressions remains open. The latest subject-only results give no basis
for a completion date.

## Review plan and scope

### Decision rules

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

### Review order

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
