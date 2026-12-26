# Accelerating conversational learning in Ocelot

Proposed 15 December 2026 against `4d0bb271`. Companion to the [local teaching plan](LOCAL_QWEN_TEACHING_PLAN.md) and [procedural learning plan](PROCEDURAL_LEARNING_PLAN.md).

## Objective

Increase the number of unfamiliar, complete conversations Jabberwock can handle after reload with Qwen offline, per hour of learning. Start by finding where language fails to recruit an existing ability. Reserve procedure acquisition for operations the learner cannot yet perform. Jabberwock chooses concerns and judges evidence. Keep scoring independent and record developer interventions separately from learned gains.

## Baseline and limits

- Independent panel v16, batch `139098`, scored 54/95 overall, 33/35 bulk subtasks, 8/14 complete bulk turns, 5/38 portfolio tasks and 0/4 mixed conversations. Of 41 failed checks, 26 echoed the request. Applying the shared detector's dimension and route conditions to the raw panel leaves 23 checks across 11 dimensions. These checks overlap and share a symptom. They do not establish 23 recoverable tasks.
- The saved panel checkpoint was pruned. Preserve the next baseline snapshot, its digest, profile, evaluator revision, ordered dialogues and dispatch traces through all comparisons. Rerun the baseline on that snapshot. Keep v16 for historical context.
- In the local teacher journals sampled on 15 December, 77 files with request IDs above 139098 contained 377 received calls, 3,481,168 cumulative prompt tokens and 4,506 seconds of recorded inference. Median per journal was five calls and 55.4 seconds. The ID cutoff approximates recent work. Join requests to selections and timestamps before attributing costs to a batch. Measure idle, queue, tools, graph execution, recovery and evaluation separately.

## Implementation sequence

### 1. Connect the shared routing evidence

At review time [panel ingestion](../../domains/conversation_panel_ingest.py) defined `_record_shared_actionable_route_concern` without a caller. Check for concurrent changes first. Invoke it once per new batch after case creation, passing normalized rows, batch ID and checkpoint hash. Include its returned ID once in the response. Verify batch and case links, duplicate ingestion, recurrence, resolution below threshold and a negative control with similar text on a different route.

Replay v16 in an isolated graph. Check the normalized count against the raw 23/11, explain any difference and verify that the selector can see the shared concern alongside individual gaps. Check required capability axes. Leave ranking to the graph. Preserve the scheduled live panel and transcript handoff test.

### 2. Locate the first failed step before asking Qwen

Trace the full ordered dialogue through interpretation, goal binding, retrieval, execution, composition and release. Compare the normal HTTP path with direct execution on a matched copy using the same available context. Record the earliest divergence. Distinguish missing inputs, inaccessible operations, absent procedures and release failures.

Start with the bus/train comparison. [The grounded executor](../../domains/grounded_multistep.py) failed the opening request but handled the revised priority with prior text and context enabled. Check the actual turn links and which adopted operation enabled context in [construction replay](../../domains/teacher_construction_replay.py). Disable one operation at a time on copies. Require success on both turns, reversed priorities, renamed options and missing values. A direct helper pass earns no live learning credit.

### 3. Reduce routine teacher cost

For a graph-selected gap, supply the ordered role-separated episode, first failed step, relevant available operation contracts and expected output form. Preserve request identity, digest, profile and provenance. Trial one call for demonstrations and one or two for procedure proposals. Escalate to the existing tool investigation when the learner identifies an unresolved mechanism or contradictory evidence. Compare total cost including retries at equal verification standards.

Group varied paraphrases, corrections and counterexamples around one relationship. Keep independent probes hidden. Reopen a blocked concern when a relevant dependency, evaluator, trace or piece of evidence changes. Preserve previous judgements and bounded retry limits. An exhausted selection history says nothing about mastery.

### 4. Test one connection to existing procedure acquisition

Inspect the resolved [conversation profile](../../substrate/boot_profiles.py), active policies and firing evidence. For a proposal outside the specialised replay compilers, try existing capability matching, induction, lifting and transfer on an isolated copy. Enable only the dependencies needed for the trial. Keep existing staging, qualification, independent replay and adoption rules. Record unsupported proposals with the missing contract or operation.

Require a second task family to use the acquired procedure with different wording and roles. Compare with procedure reuse disabled and examples alone. If the proposed operation cannot affect execution, document the missing connection before generating more examples.

## Decision experiment

Use independent copies of one frozen checkpoint with equal elapsed time, compute limits, turn budgets and held-out evaluation. Keep dialogue order within each arm.

| Arm | Change from previous arm | Question |
| --- | --- | --- |
| A | Current loop | What does the baseline retain? |
| B | Shared concern and existing capability recovery | Can the learner recruit more of what it has? |
| C | Compact teaching and grouped demonstrations | Does teacher cost fall per verified gain? |
| D | Selected procedural acquisition path | Does reuse improve a second family? |

Report distinct retained transfers per wall-clock hour, complete unseen dialogues, mixed-family completions, regressions, teacher seconds and tokens per gain, and human interventions. Report raw costs when gains are zero. Count a gain only after independent replay, reload and distinct Qwen-free transfer. Reject changes that lose earlier competence or merely replace an echo with another incomplete answer. Retain the smallest effective change and rerun the broad audit after a material gain.

## Progress review, 15 December 2026 at 16:05 AEDT

**No new conversational transfer has been verified since the handoff.** The shared routing detector now runs during ingestion and has regression coverage. The production teacher receives ordered multi-turn histories, and the request snapshot survives reload. These changes improve diagnosis. The compact teaching trial and the connection to procedural acquisition remain the priorities.

### Teacher cost at the 16:04 check

| Per-journal median | Earlier sample | Recent sample |
| --- | ---: | ---: |
| Received inference calls | 5 | 5 |
| Accumulated inference seconds | 55.4 | 55.6 |
| Cumulative prompt tokens | 45,154 | 38,765 |

The recent sample covered 67 journals with received calls and request IDs above 146900. It contained 270 calls, 2,385,461 prompt tokens and 3,825 seconds of accumulated inference. The median prompt volume fell about 14% while median inference time stayed effectively flat. Request ID cutoffs approximate the cohorts and some requests were still open. These figures describe cost, not a controlled estimate of learning speed.

### Evaluation correction

Exclude the 3/95 report for batch 146900 from retained-skill comparisons. The clone silently booted fresh seeds because the copied filename missed the loader's snapshot pattern. Treat diagnoses derived from those rows as unverified until reproduced with the intended graph. The corrected loader checks the exact resume record. One verified replay resumed 146,880 nodes and answered the temporal ordering prompt correctly, confirming an existing skill. No corrected full report was present in the baseline directory at 16:05. The historical 54/95 result remains a reference only.

### Recommended next work

1. Confirm the corrected panel's outcome and retain its resume evidence. Check which concerns from the invalid run reproduce before spending additional teacher calls on them.
2. Start the compact teaching comparison on isolated copies using valid, graph-selected evidence. Give routine demonstrations one call and procedure proposals one or two. Record escalation reasons, total time including retries, and where each proposal stops. Preserve full dialogue provenance and the existing approval and replay checks.
3. Trace one unfamiliar construction through existing procedural acquisition. Record the first missing executable connection, then test whether the acquired procedure changes a second family after reload with Qwen offline.

Report the next result as a verified transfer with cost, or identify the precise blocked transition and the evidence needed to resolve it. Preserve active production work during isolated tests.

## Corrected evaluation and replay review, 15 December 2026 at 16:45 AEDT

**The shared detector led to three staged proposals. All three lack an independent evaluator.** The corrected Qwen-free panel establishes a baseline for testing them. It predates their staging, so they cannot explain its higher score.

| Measure | Historical v16 | Verified resume, batch 154320 |
| --- | ---: | ---: |
| Overall | 54/95 | 56/95 |
| Complete bulk turns | 8/14 | 9/14 |
| Subtasks | 33/35 | 33/35 |
| Portfolio tasks | 5/38 | 6/38 |
| Complete mixed conversations | 0/4 | 1/4 |

Both additional passes score one preference-change dialogue. The earlier opening compared bus and train, the later one bicycle and taxi. Use identical inputs on matched copies to attribute a change, then test unseen alternatives after reload. Exclude the invalid fresh-seed run.

At 16:44 the 20 journals with received calls and IDs above 154320 contained 87 calls, 730,430 cumulative prompt tokens and 1,172 seconds of recorded inference. Medians were five calls, 39,089 prompt tokens and 57.7 seconds per journal. This small, partly active sample gives no evidence of faster teaching.

### Priority for the next experiment

1. Follow concern `154416` from its 22 matching failures across 11 dimensions to candidates `154944`, `155001` and `155038`. The focused blocker regression passed on disk. After the planned safe reload, verify the live blocker records and check that none produced a spurious replay witness.
2. Trace one candidate into existing procedure acquisition and independent replay on an isolated copy. Compare the actual consumer and completed task against an unchanged control. Include a genuine assertion and an ambiguous request. A clarification alone cannot demonstrate completion of a fully specified task. Record the first missing binding or evaluator contract if execution remains blocked.
3. Treat rewrite candidate `155583` separately. It requires a completed draft, while the observed earlier reply echoed the instruction. Test both prior-draft and missing-draft histories and verify the actual route before attributing a cause.
4. Prioritize this executable test over further open-ended teacher investigation. Keep the compact teaching comparison and report cost per verified transfer once there is a gain. Require distinct Qwen-free post-reload use before claiming acquisition.

See the [16:44 live checkpoint](LOCAL_QWEN_TEACHING_PLAN.md#live-checkpoint--2026-12-15-1644-aedt) for the negotiation and deployment state.

## Bounded engineering backlog and unattended operation

Leave routine teaching, evaluation and status reporting to the local services. End each engineering task with its result or a reproducible blocker. Do not keep a Codex goal running between tasks.

1. **Procedure acquisition and replay.** Trace one staged routing proposal on an isolated copy through the existing procedure machinery. Deliver a working consumer and independent completion check, or document the first missing contract with a reproducer. Preserve assertion and ambiguity controls.
2. **Compact teaching.** Compare one-call demonstrations and bounded procedure proposals with the existing tool loop on the same frozen inputs. Report total teacher cost, escalations and outcomes, including failures.
3. **Verification.** Run one matched comparison with the changes isolated, then check unseen mixed dialogues after reload without Qwen. Report gains, regressions and provenance. End the trial even if there are zero gains.
4. **Review on demand.** Use accumulated worker logs, checkpoint receipts and panel results. Reopen engineering work for a specific new blocker, a reproducible regression or a requested review. No scheduled Codex polling.
