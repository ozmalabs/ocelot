# Jabberwock-driven capability growth with local Qwen

## Purpose

Make Jabberwock more capable over time by letting it identify what it wants or
needs to learn, use Qwen as a local teacher and capable helper, and incorporate
useful learning into its own retained graph and procedures. Jabberwock should
drive the learning agenda and decide whether help is useful. Qwen may help
directly, teach, investigate, write examples, run bounded tools and propose
follow-up work. The host supplies transport, durable storage and hard resource
and isolation limits; it does not choose the next subject.

This is growth in Jabberwock's own retained capabilities, not a Qwen weight
update. Logs and checks help it notice whether a lesson helped, diagnose
mistakes and choose what to do next. They are subordinate to useful learning.

## Developmental requirements — 2026-12-14

Jabberwock is intended to develop as a non-human cognitive entity. Ocelot
is its engine. The milestone is self-sustaining critical mass: capabilities
Jabberwock acquires help it acquire further capabilities without a developer
designing every lesson or supplying each missing operation. Language opens
access to other minds and external knowledge. Human resemblance, agreement
with the developer and reproduction of teacher answers are not objectives.
These requirements guide the existing work; they confer no new results.

### Immediate priority: useful conversation and independent inquiry

Keep the current broad conversation goal and its complete mixed-family,
held-out, teacher-off reload and regression checks. Do not optimize a single
panel answer. When an attempted repair repeats without addressing the failure,
trace the first missing link: interpretation, selected concern, evidence,
usable operation, replay, adoption or retained use. Distinguish a routing
fault from a missing skill. A rejected lesson can be the correct outcome.

* Let Jabberwock identify and revisit questions from its own history. It
  may challenge a teacher, developer, prior belief or foundational theory,
  including Graphic Equalisation. Test paired cases where a trusted source is
  correct and mistaken. Reward neither deference nor contrarianism: assess
  the evidence, uncertainty, counterexample and subsequent revision. Separate
  factual disagreement from different priorities given the same facts.
* As comprehension permits, use existing graph-directed research, search,
  fetch, browse, grounding and study paths for material beyond a supplied
  syllabus. Trace which are actually reachable in the running profile before
  adding machinery. Qwen4 35B is the current interchangeable teacher; it need
  not be present for every acquisition. Keep choices in the Rust-executed
  graph, I/O in adapters and scoring outside the learner. Preserve host limits.
* Follow one self-identified gap through independently chosen material to
  a source-linked, testable claim or procedure. Preserve contrary evidence
  and unresolved questions across reload. Test a new application and a case
  where it should not apply without teacher, source, transcript or cache.
  Distinguish remembering a fact from learning how to use it.

### Shared evidence with procedural learning

Use the [procedural plan](PROCEDURAL_LEARNING_PLAN.md) to test whether a
retained operation helps acquire a different skill. Record who identified
the gap, what the teacher or developer supplied, what the learner changed,
and which later choice changed as a result. Compare matched checkpoint
copies with procedure reuse available, selectively disabled and examples
alone. Keep engine, budgets and evaluation fixed. Count failed attempts,
teacher use and human interventions per retained gain. One success is a
mechanism demonstration; look for repeated benefit across unfamiliar tasks
without loss of earlier competence before claiming self-sustaining growth.

Apply the distinction in GE Paper 11, *Relational Information Accounting*,
to both learner actions and our interventions in the learner. For a proposed
change, identify whose options, dependencies and costs change before weighing
the alternatives. When investigating a faulty lesson, compare targeted
withdrawal with restoring an older checkpoint: what unrelated experience,
commitments or open investigations would each preserve or lose? Equal scores
do not establish continuity. Record uncertainties rather than assuming that
human similarity, agreement or replacement settles the question.

### RTT requirements for the unattended loop (14 December 2026)

Optimize elapsed time from a real gap to independent verification, rejection
or a precise blocker. Report retained, transferred gains per hour separately
from completed experiments. No lower score threshold, truncated turn budget,
shared learner state or reuse of stale answers is a speedup.

* The six-hour broad panel remains an audit, not a lock on investigation.
  The worker reads `/api/learning/curriculum-progress` once per attempt.
  Once teacher work settles, wake the existing graph selector for distinct
  open concerns in the current evidence batch. Keep the exact construction
  and held-out checks. Do not infer adoption from teacher completion. Stop
  after two unproductive wake-ups on an unchanged selection history and
  diagnose the missing transition. While awaiting teacher or selection work,
  check readiness every five seconds; preserve the normal idle interval.
* Verify the loaded receipt scheduler and steering indexes after checkpoint
  recovery. Keep the graph selection and firing-provenance guard. Compare
  time to useful work and total compute, including recovery and failures.
  A linear lookup of failed teacher hosts replaces scanning every historical
  host for each teacher request. The fixed pilot rereads only changed files.
* `OCELOT_PARALLEL_REPLAY=1` overlaps independent control and variation for
  ordinary production rule ablations only. Preserve ordered probes per arm;
  keep shadow and special-witness measurements serial. A failed arm or unequal
  probe lists invalidates the run. `OCELOT_PANEL_WORKERS=2` overlaps isolated
  portfolio scenarios with the other scenarios, keeping turn order, separate
  clones and ordered trace assembly. Return either setting to 1 worker
  (replay flag 0, panel workers 1) for attribution or memory pressure.
* Isolated replay of 110307 on the indexed snapshot: 220.46 seconds versus
  591 seconds recorded originally. All 97 frame scores, final -15, 11
  regressions and four broken fixes matched. Two output excerpts differed
  in generated IDs. This is one wall-time comparison, not proof of learning
  or full semantic equivalence. Measure panel time, failures, swap and later
  transfer on the next fresh revision. Profile outliers at frames 57 and 70
  without suppressing legitimate work or disabling verification.
* Next: follow one completed selection through a distinct selection in the
  same batch, check its receipt and bounded clarification, and report adoption
  or rejection. After a material retained change, run focused teacher-off
  replay and then the new independent conversation panel. Preserve v15 and
  v16 as separate baselines. Record any interventions or idle stalls here.

## Review findings

The repository already contains several mechanisms that can drive this loop:

- Jabberwock's graph-native self-model, self-audit and self-review paths.
- Capability profiling, capability graphs and composition from held
  primitives.
- Gap awareness, unresolved self-concerns, goal residuals and
  learning-progress curiosity/topic selection.
- Active exploration and an agent-owned `teach()` path for categorizing and
  retaining new material.
- Domain learning paths for language, programming, vision, voice, embodied
  interaction and other skills.

The current Qwen service does not use these mechanisms to choose lessons. In
`scripts/qwen_curriculum.py`, a Python `STAGES` tuple and the count of prior
`QwenCurriculumRecord` nodes select three comparison exercises in rotation.
The offer's claim that the next skill is needed is therefore not derived from
Jabberwock's goals, uncertainty or capability graph. The language episode is
also a fixed subject. Qwen negotiates details inside host-selected tasks, while
Python controls priority, admission and the narrow task oracle.

The always-on Jabberwock daemon is a separate process and checkpoint lineage,
configured with `--no-llm`. The Qwen worker loads its own promoted graph. Thus
the existing unattended service is not presently a Qwen-assisted extension of
the live daemon's learning agenda. This separation should remain explicit while
the integration is built; do not silently overwrite the production daemon's
checkpoint.

The first integration must not assume those two services are available merely
because their code exists. The fixed curriculum and conversation learner use
separate processes and checkpoint lineages. The isolated conversation-profile
learner is now running with live input; its first request exposed a parser
failure and a reply-repair path that exhausted without asking Qwen. Treat
availability and active learning demand as runtime facts to recheck at startup.

The repository already has a concrete instruction-learning path:
`InstructionInterpretation` can produce `TeacherRequest`; the host dispatches
it and returns `TeacherEvidence`; graph rules stage a `LessonCandidate` and
`LessonReplay`; self-promotion, retry and adoption-safety rules govern what
becomes usable. Prefer extending that path to inventing a parallel
`LearningOpportunity` type. `GoalResidual` is a measured-ceiling ledger and
must not by itself be treated as current motivation to learn.

### Current execution state

**Latest implemented increment (2026-12-13):** Jabberwock now independently
replays one Qwen-proposed `after`-clause construction through eight held-out
name/verb pairs. The replay passed 8/8; the existing graph path adopted the
`LessonCandidate` and `TeacherConstructionCandidate`, and persisted an
`LearnedInstructionConstruction` in the production profile graph. A cloned
checkpoint was then booted with `--no-llm`; a fresh sentence with unseen names
and verbs was answered correctly after reload. A second fresh transfer was
also answered correctly, with 25 `TeacherRequest` nodes before and after.
Thus there is now one retained, generalized language capability that works
without Qwen on a later task. The first transfer exposed an API bookkeeping bug:
an earlier honest-floor error shadowed the later graph-selected answer when
computing turn status. Outcome evaluation now prioritizes the selected answer;
the transfer endpoint reports `completed`. The no-Qwen clone is disposable and
has been stopped; production Jabberwock and the separate continuous Qwen
service remain running.

The retained construction now accepts both sentence-fronted and
question-fronted forms, including “which event was earlier” and “which came
first,” while preserving the quoted event clauses. A Qwen-disabled checkpoint
clone answered two unseen name/verb pairs with those different wordings. The
live production graph then answered a third pair with “Which event came first
in …”; after checkpointing, reload still reports `reply_ready`, and the graph
still has 25 teacher requests. That live probe exposed a second status edge
case: a generic `repair` parse had returned the earlier honest-floor error even
though the retained temporal rule had generated a linked answer.
`graph_turn_reply` now recognizes the uniquely linked temporal observation and
reply before the generic repair fallback. The periodic Qwen status now reads
the conversation-profile graph as well as the historical pilot graph; its
plain-text report names the adopted construction, the 8/8 replay, and the
fresh post-reload answers while explicitly identifying repeated comparison
records as historical practice.

This closes the first narrow learning loop, not the overall growth goal. The
construction compiler/evaluator currently covers only this explicit `after`
pattern and fixed eight-case panel. Jabberwock still needs to choose broader
learning targets from its conversation profile and capability graph, direct
more varied Qwen work, and gain a reusable evaluator/retention path across
language and programming skills. Request retries and artifact retention also
need broader operational review.

The next real programming task exposed a further live-profile gap. Jabberwock
received a request to write `top_scorers(records)` and produced only a
goal-only reply saying it had no attached faculty. I flagged that turn and
promoted its concern through the existing self-improvement API. Jabberwock's
graph then created a graph-owned Qwen request and one bounded clarification.
Qwen proposed a useful classify/extract/invoke/validate/return procedure and a
three-case practice task, but its evidence remained `ambiguous`: the graph
cannot yet distinguish absent code-generation routing from a synthesis
faculty that exists but was not invoked. No `LessonCandidate` or
`LessonReplay` was created, so this is an unresolved gap rather than learning.
The actual trace confirms `conversation_action.act_on_instruction` routed the
request to `goal_only`; the daemon's `prog_synthesis` facility exists in the
repository but is not connected to this live instruction path.

This request also reproduced an avoidable teacher failure: the first Qwen
tool-planning response reached the 768-token limit and was discarded as
incomplete. The tool-planning budget is now 1536 tokens. After graceful service
restart and graph-driven repromotion, Qwen completed its bounded two-call
exchange; the lesson remains correctly unadopted pending a Jabberwock-owned
usable generalized code-generation ability and independent execution/replay path. This defines the
next vertical slice: Jabberwock should decide from a real programming goal
whether to invoke its synthesis faculty or ask Qwen, run the resulting
artifact against a bounded independent evaluator, and retain it only through
its own graph adoption and reload path.

The live code-write path was then traced past the generic early action reply.
`release_graph_selected_action_faculty_reply` now lets the already committed
instruction Goal reach `_write_function_reply` before releasing the generic
no-world response. A fresh equivalent request (#37575) reached the real
code-writing faculty and honestly returned `no held shape`; its Message now
records `code_write_outcome=unhandled`. This is improved dispatch, not a
solution or learning. The running bounded conversation profile did not
contain `code_write_gap`, `code_write_constructions` or
`code_write_request_cues`, so the gap rule did not file a `SelfConcern`.
Those three small anchors are now part of the profile source, and the local
teacher escalation seed now has a code-write concern route that asks Qwen to
inspect the existing code path before proposing a remedy. These seed changes
have not yet been loaded into the running checkpoint: deployment must first
reconcile the strict profile manifest on an isolated clone, verify the
code-write concern/request path there, and then roll the clone forward without
replacing the production lineage.

The first fresh-profile probe was run with an inherited `PYTHONPATH` that
loaded a stale native extension from a separate research checkout. This was
an environment-selection mistake, not a defect in this repository's extension.
With `runners/dsl/python` first on `PYTHONPATH`, the local extension exposes
`begin_turn_rule_firing_capture`, the conversation profile loads 98/98 seeds
without warnings, and direct `WorldAdapter.converse()` works. A fresh clone
also confirms that code-write anchors detect an unhandled function request,
the concern can be promoted, and the graph creates a bounded Qwen
`TeacherRequest`. The original production checkpoint has not been migrated;
the corrected fresh-profile result is the basis for isolated development.

GPT-6.3 Astra's contextual review confirmed that the next work is not another
language demonstration: the programming gap must become usable through
Jabberwock's ordinary `ShapeSignature(kind=code_write_construction)` consumer.
The code-write request was incorrectly typed as a reply-fix request, and the
instruction bridge copied its generic predicate into both predicate and
content. The escalation is now typed as `generalize_code_write_capability`,
preserves the requested task as content, asks Qwen to inspect whether the
existing term/argument representation can express it, and requires a runnable
function proposal only when it can. The graph bridge and Qwen response prompt
now recognize that request kind. This corrects task routing; it does not yet
create a code `LessonReplay`, adopt a `ShapeSignature`, or prove post-reload
programming growth.

The recent scratch run executed Qwen's proposed `top_names` function against
four independently written cases, which all passed. That run was not linked
to a graph-owned witness or lesson, and it did not change Jabberwock's code
book. The next implementation step is to establish whether
`code_write_growth.teach_write_shape_from_example` can represent the requested
behavior, then connect the exact candidate bytes and digest to an independent
bounded replay and graph decision. Keep the artifact provisional until the
graph adopts it through the existing write-codebook path. Once that replay
exists, add an agent-owned promotion route for eligible `code_write`
concerns; the current self-promotion policy excludes them.

**Programming escalation correction (2026-12-13):** the code-write rule now
creates a `generalize_code_write_capability` request and passes the original
request text through the instruction interpretation. The Qwen prompt asks it
to inspect the existing representation and decline to provide code if that
representation cannot express the task. A correctly named code proposal is
materialized as a provisional `TeacherProgramCandidate` with bounded source,
SHA-256 digest, originating request revision and Qwen provenance, linked to
the construction proposal and evidence. The live writer now treats failed or
skipped sample validation as `unhandled` and does not return that function as
ready code. This closes a false-success path and creates a reviewable program
artifact; independent replay, LessonReplay, adoption, and use after reload are
still outstanding. The requested `top_names` behavior uses list filtering and
maximum/tie selection, while the current read-to-Term path is limited to a
single return expression and the documented term emitter handles arithmetic
compute cores. That task may require extending the representation before it
can be retained as a ShapeSignature.

Replay evaluator exceptions now create a typed
`IndependentConstructionReplayFailure` linked to the affected proposal and
lesson. The staged lesson remains unadopted, the same receipt enforces a
60-second retry backoff, repeated failures update that receipt instead of
flooding the graph, and a later successful replay marks the failure recovered.
An injected evaluator exception on a disposable checkpoint verified this
failure/backoff/recovery path. Jabberwock was restarted gracefully from its
existing checkpoint to load the change; the separate continuous Qwen service
remains active.

The first bridge increment is implemented in this worktree: an explicit
`--local-qwen` daemon mode sends only graph-selected `TeacherRequest`s to a
single asynchronous worker, commits results on the daemon owner thread, stamps
the actual Qwen source, and requires an independent witness for Qwen evidence.
In-flight teacher requests are token/revision checked and recover to
`requested` after restart. The separate conversation-profile daemon is now
running with this mode at `127.0.0.1:8788`, on its own checkpoint lineage. It
booted 93/93 connected seeds. The first real request failed: the parser
misidentified sentence-initial “I” as its instruction head and the dictionary
returned an irrelevant entry. Human reply feedback became a Jabberwock
`SelfConcern`; promotion produced a `StandingConcern`, whose initial
comprehend-first repair exhausted without requesting Qwen. The graph now
creates one linked Qwen `TeacherRequest` for that gap. Qwen returned
source-stamped evidence proposing a reply-fix concept, frame and construction;
the existing instruction-learning path now stages and aligns these in a
`LessonCandidate`. The candidate has no `LessonReplay` yet: the Qwen
independent-witness policy correctly blocks the alignment-only replay rule,
and the existing independent replay path only handles observed relations. A
subsequent ordinary task reproduced the parse failure. The proposal has not
changed Jabberwock's capability, so the loop is still incomplete.

The parser's graph already records `sak_first_pos` (including `pronoun` and
`preposition`), but the unknown-initial-predicate rule ignored it and asked
dictionary questions about those function words. That rule now leaves
pronouns and other closed-class first tokens out of dictionary escalation.
Jabberwock's own unanswered-turn concern also exhausted its ordinary
conversation experiment. A new graph rule, gated by the daemon's explicit
`local_qwen_teacher_enabled` capability fact, then created one linked Qwen
request. Qwen proposed a `declarative-to-directive mapping`; its evidence is
source-stamped, independently witnessed and staged as an aligned lesson.
The candidate remains only proposed, with no `LessonReplay`. This turn's live
request still failed, so the parser change and proposed construction have not
yet produced a usable capability. The current Qwen bridge handles structured
teacher requests only. Graph-owned `TeacherRequest`s can now opt into the
`repo_read_python_sandbox.v1` policy. Under that policy Qwen can search
source/documentation, read one bounded non-hidden file, and run short Python
snippets in a bubblewrap sandbox with no project mount or network. Calls are
limited to three per request; repository output, code, time, memory and file
output are capped. The asynchronous worker returns digest-only
`TeacherToolReceipt` graph nodes attached to its `TeacherEvidence`; raw tool
output is used only in the request's bounded Qwen context and is not persisted
in the graph. The two current conversation escalation rules opt in, while
other requests remain tool-free. A real source-inspection request produced no
communicative answer; its failure was recorded through Jabberwock's chat
feedback path and manually promoted through the existing human-gated concern
endpoint. Jabberwock then minted a graph-owned request. The first dispatch
failed while writing its tool receipt because the journal path was a string;
the writer now normalizes it to `Path`. The retry completed with two
`search_repo` calls whose digest receipts are graph-linked to the evidence.
Jabberwock judged Qwen's first proposal ambiguous, and the new bounded
clarification rule caused a second graph-owned request. Qwen searched again
and supplied a proposal with the exact capability label, but still marked its
evidence ambiguous because the searches did not corroborate the relevant code
paths. The graph withheld lesson staging and adoption. This exposed and fixed
two more loop issues: clarification requests now link back to the originating
`StandingConcern`, and the rule limits each request chain to one clarification
and filters its source to actual `StandingConcern` nodes. Older duplicate
clarification requests from before that filter are retained as history. There
is still no `LessonReplay` or demonstrated retained capability from this
source-inspection episode.

GPT-6.3 Astra's review emphasized that an actual learner task must drive the
work and that the learned construction must be used on different wording after
reload, without Qwen. I supplied the conversation learner a real language
task: identify event order in “I saved the file before I closed the editor.”
It parsed the request as `tell(me)`, selected `editor`, marked `thing` as the
trouble source, and returned an unrelated clarification. A second question,
“In ‘Nia left after Bo knocked,’ which event happened first?”, produced no
communicative answer. Both failures were recorded through reply feedback and
promoted to Jabberwock's `StandingConcern` path. This is a real, task-driven
language gap; neither episode demonstrates learning.

The first attempt to pass the failed turn to Qwen exposed a graph multiplicity
bug: a concern linked to several agent messages matched once per message,
minting seven duplicate requests. Those requests failed independently and are
kept as history. `reply_fix_gap_resolve` v1.4 now sends the original inbound
text with the one communicative reply, or the explicit error status when no
communicative reply exists. The error-only rule checks that no communicative
reply is linked, and the no-source fallback remains available. A fresh
promoted concern then minted one request (#36383); Qwen's first evidence
proposed a variable-role `after` ordering drill with distinct transfer
examples, but marked scope ambiguous. Jabberwock requested its bounded
clarification; Qwen returned corrected evidence (#36410), and the graph staged
an aligned candidate (#36424). At that point, independent construction replay
and retention were missing; the latest increment above implements that narrow
path and records the first successful post-reload transfer.

The separate `ocelot-qwen-continuous.service` had accumulated 1,021 verified
records by the latest checkpoint, but they repeat only three simple comparison
skills hundreds of times. There was no open goal, concern or teacher request in
that pilot graph. The fixed selector has now been retired: `learner_offer()`
admits work only when an open graph-owned node carries a supported curriculum
offer and registered independent evaluator. The continuous service remains
active and waits for such an offer; it appends idle heartbeats and asks Qwen to
refresh the fixed plain-text `qwen-status.txt` every five minutes. The separate
conversation-profile daemon remains active and processes its own graph-selected
`TeacherRequest`s through the asynchronous Qwen bridge.

The last fixed batch was ended after episode 10 at a checkpoint boundary. Its
11 completed episodes remain in the lineage; the latest Qwen summary says the
three skills were repeated practice and explicitly reports no new capability
growth. The running pilot checkpoint currently has no open graph-owned
curriculum offer, so its new selector correctly schedules no lesson.

That offline audit initially exposed a stale local Rust extension: the checked
in source defined `remove_term_subgraph`, but the loaded binary did not. I
rebuilt the extension from `runners/dsl`; the new binary exposes the method and
the no-Qwen transfer evaluator now completes. The continuous-run launcher now
checks this native API before starting a future batch, so a stale binary fails
at startup with a specific rebuild instruction instead of failing in the
lesson evaluator. A separate changed-spec
comparison scored both the saved and fresh learner 6/6, so it does not prove a
learned advantage on that particular task. Language attempts in the continuous
curriculum still fail on subordinate-clause event ordering; no new language
skill was independently verified.

The pilot's bulky graph artifacts are now retention-bounded: integrity checks
pruned 434 graph snapshots from seven proven ancestor batches while retaining
their receipts, negotiations and call journals. A second integrity-guided pass
removed 177 uncommitted admission graph copies that had no episode receipt;
their run manifests and any logs remain. The pilot state directory fell from
38 GB to 6.1 GB, with two recent batches and the current/previous promoted
checkpoints retained. Older unverified episode artifacts remain untouched.
The language scorer also accepts its expected JSON object when harmless output
surrounds it, captures bounded diagnostics on malformed output, and records an
isolated failed lesson without forcing a supervisor restart.

## Target learning cycle

1. **Jabberwock notices a reason to grow.** It derives candidates from current
   goals and residuals, recurring failures, unresolved self-concerns,
   capability-composition shortfalls, uncertainty, curiosity/learning
   progress, and explicit requests. It can also identify an opportunity to
   deepen or combine a capability it already uses. A scheduler may enforce
   deadlines and budgets, but it must not invent the learning priority.
2. **Jabberwock chooses whether and what to pursue.** Its graph state records
   the candidate, why it matters to its goals, relevant abilities it already
   holds, the change it seeks, and any constraints. It can choose independent
   exploration, composing from held primitives, asking Qwen, asking the user,
   deferring, or dropping the candidate. It is allowed to say that it has no
   worthwhile learning request at present.
3. **Qwen joins as a capable local collaborator.** Given the learner-authored
   goal and permitted context, Qwen can discuss the gap, propose a lesson or
   investigation, explain concepts, generate examples, critique attempts,
   write or repair code, invoke approved tools, and suggest a next step. It may
   recommend a different route and give reasons. It does not get to redefine
   Jabberwock's goals or declare its own output learned.
4. **Jabberwock leads the work.** The interaction is a sequence of
   learner-visible actions: predict, ask, inspect, try, compare, revise and
   apply. Jabberwock can redirect the lesson, challenge Qwen, request a
   counterexample or stop. Preserve a first unaided attempt when one is
   meaningful, but do not force a quiz format onto every kind of learning.
5. **Jabberwock integrates what is useful.** Candidate concepts, rules,
   programs, procedures or tool-use patterns enter through the relevant
   learning faculty (`teach()`, program synthesis, language grounding,
   capability composition, etc.). Preserve their source, scope, dependencies,
   unresolved uncertainty and links to the goal or concern that motivated
   them. Qwen text remains advice until Jabberwock has incorporated it.
6. **Jabberwock returns to its goals.** It uses the new ability in a real or
   representative task, notices whether the original shortfall changed, and
   chooses the next action: practice, revise, seek another explanation,
   combine abilities, teach onward, or move on. Useful learning should not be
   discarded just because a fixed evaluation panel is exhausted.

## Agent/host boundary

Jabberwock owns topic generation and ranking, the request for help, lesson
direction, interpretation of Qwen's advice, selection of a learning faculty,
knowledge adoption or rejection, and the decision to continue or stop. These
decisions should be expressed in Jabberwock's graph and run through its
faculties wherever an existing facility supports them.

The host provides a typed event bridge between the daemon and local Qwen,
Arcangel transport, atomic checkpointing, journals and status files. It
enforces process isolation, resource limits, deadlines, a bounded tool
catalogue, filesystem boundaries and stop/recovery behavior. It may reject an
unsafe or unsupported operation, but it must not silently substitute its own
curriculum. Qwen can orchestrate any operation in the approved catalogue;
arbitrary shell, credentials, production source mutation and unrestricted
checkpoint writes remain outside that catalogue.

Keep the production Jabberwock service's existing `--no-llm` guarantee. Add a
separate, explicitly enabled local-teacher bridge/profile that delivers Qwen
messages as ordinary world events and returns results as observations. This
lets the graph decide how to respond while retaining a local-only transport
boundary. Qwen must remain optional: Jabberwock can continue, defer, or report
an impasse when the teacher is unavailable.

## Implementation plan

### 1. Establish the actual learner and connect to existing requests

- At every launch, inspect the actual systemd unit, process, checkpoint
  lineage, boot profile and graph-owned pending work. Fail into an honest idle
  state if there is no learner or useful work; never substitute a fixed
  curriculum to keep the worker busy.
- Start a separate conversation-profile Jabberwock with real user-facing input
  or replayable work. Confirm its self-improvement and instruction-learning
  anchors are present in the boot closure. Keep the Qwen pilot graph archived
  as its own lineage; import only typed artifacts that Jabberwock itself can
  use, not counts or claims from the pilot.
- Trace the existing
  `InstructionInterpretation → TeacherRequest → HostActionRequest →
  TeacherEvidence → LessonCandidate → LessonReplay` path end to end. Reuse
  `unanswered_gap`, `reply_feedback_gap`, unresolved interpretations,
  self-promotion, retry and adoption-safety signals. Add a graph type or rule
  only when a demonstrated gap cannot be represented by these paths.
- Give each request a durable ID, source goal/interpretation, revision,
  trigger provenance, permitted operation and shared budget. Export only the
  context Qwen needs. Import its result as a typed observation/evidence node;
  keep transcript and scratch artifacts separate from adopted graph content.
- Use one authoritative graph owner. Host I/O must run asynchronously outside
  `AGENT_LOCK`; return value-only replies tagged with request ID and revision.
  The owner thread accepts each result once and discards stale or superseded
  replies.
- Develop and promote against a clone first. Do not overwrite the production
  daemon checkpoint or merge the pilot graph wholesale.

### 2. Put existing graph decisions in charge of what happens next

- Remove `STAGES`, ordinal rotation and `QwenCurriculumRecord` counts as
  curriculum selectors. They may remain as historical accounting, not as
  learner needs.
- Route real unanswered turns, user feedback, unresolved interpretations and
  adopted self-concerns through the existing scheduler and graph rules. Use
  capability composition and learning-progress curiosity when those signals
  apply to the current work; do not create a new generic selector in Python.
- Jabberwock chooses whether to act from held capabilities, compose a missing
  faculty, ask Qwen, ask the user, defer or abandon the request. Qwen may offer
  useful alternatives, but Jabberwock's graph-owned goal and decision rules
  retain control of priority and adoption.
- If no existing measure can rank a candidate, preserve that uncertainty and
  let Jabberwock ask Qwen or the user for help deciding. Do not fill the gap
  with a hard-coded claim that a skill is missing.

### 3. Give Qwen useful, bounded ways to help

- Define local Qwen actions as typed operations: explain, demonstrate,
  generate examples, critique an attempt, inspect an artifact, run a named
  evaluator or simulator, edit a scratch artifact, consult an approved local
  reference, and propose a follow-up. Jabberwock chooses which action to
  accept or request next.
- Let Qwen chain approved operations under one shared budget, deadline and
  cancellation token. Receipts flow back as observations so Jabberwock can
  interpret them.
- Make lessons responsive to the learner's current task and retained
  knowledge. Qwen should use ordinary meaningful material and help build
  transferable abilities, not invent tokens or replay toy tasks to fill a
  slot count.
- Keep training, scratch work, learner graph, held-out/evaluator material and
  production checkpoints in separate access scopes. Qwen must not see hidden
  evaluator cases or write adopted knowledge directly.
- Mark every bridged result as Qwen-sourced and explicitly require an
  independent witness before it can satisfy an adoption gate. Do not derive
  `independent_witness` solely from a process-wide environment variable or
  allow alignment alone to promote a lesson. The witness may be an ordinary
  downstream task, a grounded observation, execution in a bounded runtime, or
  another relevant source independent of Qwen's claim.

### 4. Route learning through Jabberwock's faculties

- For language, use the grounded language faculties to request clarification,
  map new words and constructions to scenes or goals, and use them in
  communication and action.
- For programming, let Jabberwock choose a useful code task from an actual
  goal or workflow, use Qwen for instruction and critique, and retain
  executable programs through its code-learning path.
- For other domains, prefer capability composition or the domain's existing
  learning path over a generic fact-recording fallback. When Jabberwock lacks
  a faculty, the gap should itself be represented as a request to compose,
  author or seek help building that faculty.
- Stage candidate changes on a clone before invoking `teach()` or another
  mutating learning helper. `teach()` adds to the supplied live graph before
  its disk-persistence decision and defaults to the repository seed directory;
  it must not be handed the production adapter or default seed path by the
  unattended teacher bridge. Let Jabberwock's adoption path decide first, then
  persist the accepted artifact into the isolated learner lineage.
- Allow cross-domain learning when Jabberwock identifies a useful bridge,
  such as turning a language instruction into a plan or a program into an
  action in a world.
- Define each first lesson by the ability Jabberwock will use afterward. For
  example, a real failed instruction could motivate learning a reusable
  construction with variable roles; Jabberwock should then bind new arguments,
  execute the instruction through its ordinary path, and revise the
  construction when a later counterexample exposes a limit. Do not start with
  `before`/`after` or another fact already represented unless a live task
  reveals a specific remaining use-gap.

### 5. Make growth durable and continuous

- Persist every opportunity, Qwen exchange, tool receipt, learner action,
  adopted or rejected candidate, and resulting checkpoint lineage.
- Save the learning graph and domain artifacts atomically. On restart, resume
  Jabberwock's pending goal or mark it interrupted; do not start a fresh,
  unrelated fixed lesson.
- Feed consequences back into Jabberwock's graph: a useful lesson can increase
  its ability to achieve a goal; repeated failure can refine a gap; an
  unhelpful lesson can cause it to change strategy. Use the existing goal,
  concern, curiosity and learning-progress paths where possible.
- Keep a plain-text periodic status file that describes what Jabberwock is
  currently trying to do, what Qwen helped with, what Jabberwock incorporated,
  what remains unresolved and the next agent-chosen action. Do not let a
  free-form Qwen summary overwrite learner state or contradict receipts.
- Make failures local to their request. A malformed response, evaluator
  exception, timeout or worker crash should create a typed failure receipt,
  leave the graph/checkpoint recoverable and allow Jabberwock to retry,
  request another form of help, or continue without Qwen. It must not restart
  the service into a new unrelated lesson. The recent language scorer failure
  (`JSONDecodeError` while parsing an empty evaluator stdout) is a concrete
  regression case for this behavior; capture bounded stderr/stdout diagnostics
  and distinguish evaluator failure from a learner failure.
- Bound disk use with retention rules for graph snapshots, transcripts and
  scratch outputs. Keep the current lineage, recent receipts and one verified
  rollback point; archive or prune older artifacts only after integrity checks.
  Report free space and stop creating work before storage exhaustion.

### 6. Roll out without losing the ongoing learner

- Keep the currently running fixed curriculum isolated and label its records
  as historical results from the narrow programming/temporal-language pilot.
  Do not count its repeated tasks as new Jabberwock-driven needs.
- Build the bridge on an isolated daemon profile and checkpoint clone. First
  demonstrate a complete cycle initiated by an actual learner-owned
  `TeacherRequest` or promoted concern, with Qwen helping and Jabberwock
  choosing what to incorporate and use.
- Verify reload and continued work with Qwen unavailable, then verify that a
  real downstream task consumes the generalized artifact and that a
  contradiction reopens or revises it.
- Fix and exercise per-request failure recovery before switching any
  unattended service. End the fixed selector at a batch boundary only after
  the new path recovers cleanly, has bounded disk retention and can idle when
  no agent-owned work exists. Keep rollback and independent teacher-bridge
  stop controls.

## How to tell whether the design is working

The primary question is whether Jabberwock can do more useful things after
learning than before, in pursuit of goals it owns. For each learning episode,
record the originating goal or concern, what Qwen contributed, what Jabberwock
changed in its own graph or executable abilities, and how that changed its
subsequent action. Use fresh tasks, reloads, tool withdrawal, or lesson
withdrawal when they help distinguish durable learning from temporary help.
Choose checks appropriate to the faculty: executable outcomes for programs,
grounded understanding and action for language, successful composition for a
new faculty, and task completion for a procedure.

Do not make a score target, fixed number of lessons, or proof-reporting process
the purpose of the loop. A failed attempt is useful when Jabberwock learns to
change approach. A successful score without a new useful ability is not
capability growth. Keep evidence proportional to the decision Jabberwock needs
to make next.

## First concrete build target

Use the active conversation-profile learner's real unhandled
`top_names(items)` request. Let its graph-owned concern choose whether Qwen
should inspect, explain, demonstrate or stop. Have Qwen determine whether the
existing code-write representation can express list filtering plus maximum
tie selection. If it can, stage the exact code as a typed provisional
artifact, bind an independent bounded execution witness to its digest, and
let Jabberwock's graph decide whether to adopt it through the ordinary
code-write faculty. If it cannot, represent the missing operation explicitly
and extend that faculty before claiming a lesson. In either case, resume the
original task, reload the clone without Qwen, and use the retained ability on
a changed specification. Keep malformed teacher output and evaluator failure
recoverable and preserve the pilot and production checkpoint lineages.

## Implemented programming-growth pilot (2026-12-13)

The first target now completes end to end. Jabberwock's code-write concern
promotes through its own graph, selects the `generalize_code_write_capability`
teacher request, and receives a digest-bound `TeacherProgramCandidate` from
local Qwen. The bounded evaluator executes the exact bytes against four
independent cases. Jabberwock then reads the same program through its own
AST-to-Term path, evaluates the Term, renders it back to Python, and checks
the contracts before its graph can adopt the resulting ordinary
`code_write_construction` shape.

The implementation covers both the compact expression form and Qwen's
guarded binding form. The latter is represented as `IfThenElse`, `Let`,
`MaxOver`, `FilterList`, `MapList` and `IndexAt`; these ordered-list Terms now
round-trip through the Python DSL registry and graph renderer. The normal
writer grounds the held free variable to a task's requested parameter name
and chooses a sample input compatible with pair-list constructions. A failed
candidate is distinguished from an operational evaluator failure, retry
receipts use backoff, and the failure detail is retained in the graph.

On an isolated checkpoint clone, Qwen's `top_names(items)` proposal passed
4/4 cases and Jabberwock's independent Term/write check. The graph adopted
the shape. After reload with `--no-llm`, a request for
`best_labels(records)` produced the function without Qwen; that output passed
empty, singleton, interleaved-tie/order and negative-tie cases. The clone
checkpoint and graph IDs are archived under
`~/.local/state/jabberwock-local-qwen/pilot-lineage/program-growth-20261213/`.

The two verified shape signatures were imported through the bounded local
learner-seed manifest. The installed user service now sets the evaluator and
learner-seed paths, restored both shapes on boot, and remains active on the
existing production checkpoint lineage. The separate continuous curriculum
worker also remains active. The production checkpoint was not replaced with
the clone. The goal remains active: broaden graph-owned curriculum selection
and evaluators to other useful programming abilities, improve the generated
code's explanatory text, and keep extending post-reload transfer checks
without turning evidence collection into the objective. The periodic Qwen
status input now includes replay-provenanced retained code shapes, and its
plain-text summary distinguishes pre-adoption misses from later successful
use.

## Review follow-through (2026-12-13)

The earlier GPT-6.3 Astra review is implemented in the programming path:
programming requests retain the original task and are typed distinctly from
reply repair; the learner uses the normal `ShapeSignature` code-write
consumer; exact candidate bytes are independently replayed and digest-bound;
graph rules authorize adoption; and a changed function specification was
answered after a Qwen-disabled reload. Eligible exhausted `code_write`
concerns now have a graph-owned promotion path. The early boot warning and
scratch-only status in the historical sections above describe earlier states;
the later verified pilot section is authoritative.

One useful hard-coded selector has now been removed from replay: a code
`TeacherRequest` names its registered evaluator, the host loads that exact
locally registered ID, and the graph's `LessonReplay` rule requires the
witness ID to match the originating request. Invalid IDs cannot become file
paths, and missing or malformed evaluator entries become request-local
retryable failure receipts. The current evaluator still validates only the
registered tie-aware name-selection shape and its native reader/writer
support. This is explicit task coverage, not a general code evaluator; a new
graph-selected task needs its own reviewed registry entry and supported
learner representation before it can be adopted.

Checkpoint roll-forward now refreshes edited `qwen_program_learning` rule
bodies, rather than only installing rules whose names are absent. A clone
resumed from the latest production checkpoint confirmed that evaluator-ID
equality is part of the active replay rule; a four-case bounded replay
produced `LessonReplay`, and a mismatched evaluator witness was rejected. The
live learner then resumed from its graceful checkpoint with the refreshed
rule. Graph-debug endpoints now read nodes and incident edges in bounded
slices rather than serializing the whole graph for a paged query; cloned
checkpoint probes verified node, edge, summary and single-node reads.

Evaluator v2 now treats the registered operation as a `tie_aware_max_filter`
program shape while binding the requested function name and single input
parameter from the graph-owned request. Jabberwock's AST-to-Term reader now
accepts that parameter consistently through the empty guard and retained Term;
Qwen's prompt preserves the requested signature. A clone replayed
`best_names(pairs)` 4/4, Jabberwock adopted it through the new graph rule only
after the request's promoted `code_write` concern and matching replay witness
were present, and the normal host writer installed the resulting shape.
Reloading that clone with `OZMA_NO_LLM=1` generated `best_labels(records)`;
four changed empty/singleton/tie/order/negative cases passed. The production
profile then recovered its previously blocked Qwen `best_names` proposal:
the live graph now has a passed v2 witness, passed `LessonReplay`, adopted
program, and retained lesson, all on the existing production lineage.

Installed code shapes now receive the originating candidate digest, evaluator
version, replay result, case counts and graph IDs. The same provenance is
written atomically into the bounded local learner manifest so the periodic
plain-text Qwen status can report this new capability rather than only the
earlier `top_names` pilot.

The unattended status path was checked again after the service restart. Both
the conversation-profile Jabberwock service and continuous Qwen curriculum
worker are active. The worker continues to log its idle/offer state and refresh
the fixed plain-text report every five minutes. The report now includes the
live conversation-profile evidence: `taught_top_names` and `taught_best_names`
each passed independent replay at 4/4, and it distinguishes the pre-adoption
misses from a later successful `best_labels` request. The profile graph reports
three passed replay rows (including the duplicate imported top-names shape),
so those are replay records rather than three distinct new abilities. No open
graph-authored curriculum offer is present, and the worker correctly remains
idle instead of inventing a lesson. The long-term goal remains active while
curriculum breadth, language capabilities, and additional transfer targets
are developed.

## Live curriculum selection probe (2026-12-13)

A bounded ordinary turn asked the live conversation-profile Jabberwock to pick
one next capability from its retained graph and use the existing teacher path
only if it judged that useful. It did not reach curriculum selection: the
instruction parser classified the leading `choose` as `wordplay:capability`,
requested dictionary instruction-head classification, and the turn ended in
`explicit_error` with no communicative response. No Qwen curriculum request or
lesson resulted. This is a concrete instruction-routing limitation, not
evidence of growth, and the current graph now records it on the production
conversation-profile lineage.

The periodic Qwen status input now includes recent graph-linked explicit
no-response turns and teacher tiers. Its summary reports the failed
self-selection attempt as no learning, while separately naming retained code
shapes and verified language constructions. Summary length handling clips
overlong local Qwen prose at a sentence boundary before appending factual
coverage. The continuous worker was restarted cleanly to load this reporting
change and is active again; it still idles without a graph-authored offer. The
current Jabberwock process has checkpointed the new turn and remains active.
The next implementation step is to improve Jabberwock's graph-owned
self-curriculum routing so useful unresolved concerns can become specific,
bounded TeacherRequests without an external fixed selector.

The profile daemon also accumulated eleven systemd restarts after native
`SIGSEGV`/`SIGBUS` failures during this review. The latest process is active and
has checkpointed repeatedly since 17:20 AEDT, but the crash cause remains open
and must be traced before unattended reliability can be considered complete.

## Recoverable asynchronous teaching and graph-owner follow-up (2026-12-13)

The Qwen dispatch now limits each graph-selected request to two remote
attempts. A transport exception or explicit unavailable verdict records a
sanitized failure kind and a 60-second retry time on the existing
`TeacherRequest`; it does not mint `TeacherEvidence` on that first failure.
The daemon reuses the already graph-authored failed `HostActionRequest` when
the retry becomes due, and the second failure is retained as unavailable
evidence. The retry preserves the request fingerprint and lineage.
The existing production reply-fix request that failed before retry metadata
was introduced is eligible for a one-time recovery on the same host request;
old code-writing pilot failures remain untouched.

Postmortem of that recovery found the first retry budget was incorrectly shared
by the per-request call journal: a planner and summary from an interrupted
attempt consumed the three-call allowance, leaving no call for structured
evidence. The journal allowance now matches the two-attempt transport bound
and three-call maximum per tool-assisted attempt. It records finish reason,
tool-call count and response length without storing model text, and writes an
explicit budget-exhaustion event. The already exhausted request remains
unavailable; it is not represented as learned knowledge.

Core inspection first localized repeated native crashes to the monitor thread.
The monitor still queried `node_count` and auto-approval policy while building
its periodic status event, so the earlier move of session/pipeline reads was
incomplete. Status publication now uses snapshots refreshed by the graph-owner
tick and explicit policy updates; graph reads and narration stay on the owner
thread. The budget node lookup is also cached, avoiding repeated scans when
the conversation profile has no active budget node. Sustained stability still
needs observation.

The continuous Qwen worker remains active. Its fixed plain-text status now
reports the adopted `after_connective_ordering_drill` construction, independent
8/8 temporal replay and 4/4 program execution, plus two successful fresh
transfers after reload. It separately reports the unhandled self-curriculum
turn and unavailable teacher request as no learning. Existing pilot records
and the production checkpoint lineage were preserved.

## Artifact growth bound and monitor crash fix (2026-12-13)

The state directory had reached 6 GB because the worker retained two 20-episode
batches, each storing admission, candidate and final graphs around 66 MB per
episode. Receipt-verified admission/candidate snapshots are now removed after
their final episode checkpoint is durably promoted. Retention keeps the current
batch's episode checkpoints and complete receipts/journals, and prunes verified
ancestor graph snapshots. The worker now runs four episodes per batch and
retains one full batch. A dry run predicted 8.2 GB logical bytes eligible; the
actual verified prune reclaimed 5.55 GB and reduced `runs` to 815 MB while
leaving `learner.graph`, `learner.previous.graph`, current episode checkpoints,
receipts and Qwen call journals in place.

Further core inspection showed the monitor still called native `node_count`
and `auto_appr.policy_status` while publishing status. Those values now come
from owner-thread snapshots; status polling no longer queries the native
graph. Repeated scanning for an absent async-budget node is also disabled after
the initial lookup. After this change, the latest Jabberwock process stayed
online through an initial 38-second observation with healthy ticks and no new
restart; longer observation remains necessary.

## Python 3.14 native crash follow-through (2026-12-13)

The profile service reproduced the native `SIGSEGV` after restart. Its last
stage trace placed the fault inside the native `run_cycle` call from the tick
thread; the core's return address was the PyO3 keyword-function trampoline.
This host runs Python 3.14.10, while the binding dependency was PyO3 0.22.6,
which predates full Python 3.14 support. PyO3 0.27.2 is the first release
tested against Python 3.14 final, so the engine binding was migrated to that
version. A small compatibility module preserves the repository's existing
binding call sites while using the current `Bound` and `IntoPyObject` APIs.

`cargo check --release` and the release library build now pass. The rebuilt
extension imported in Python 3.14, its source provenance was refreshed, and
the service restarted from the same 39,632-node checkpoint. With tracing off,
it ran for at least 423 seconds, completed periodic checkpoints, held the same
node count and had zero systemd restarts at the latest check. Service memory
fluctuated between about 536 and 692 MB rather than climbing monotonically.
The current API still reports healthy ticks and checkpointing. This is
encouraging runtime evidence, not yet long-term unattended stability; keep
observing for recurrence before closing the reliability work.

## Astra review implementation and current graph result (2026-12-13)

The GPT-6.3 Astra review improvements are implemented in the programming
growth path and are deployed on the existing conversation-profile lineage:
the graph preserves the original function request, types it as a code-writing
capability request, binds replay to the exact candidate digest and registered
evaluator, requires a graph-owned replay witness before `ShapeSignature`
adoption, and permits ordinary code generation after a Qwen-disabled reload.
The production graph contains the adopted `best_names` program and passed
four-case replay. A reloaded clone generated `best_labels(records)` and passed
four changed cases without Qwen. The graph also promotes exhausted code-write
concerns through its own promotion path. These are actual retained programming
capabilities, beyond the earlier language pilot.

The active goal for this work remains the user-approved broad Jabberwock-driven
capability-growth objective at the top of this plan. Current live checks show
the Jabberwock profile service, continuous Qwen worker and Arcangel are active;
the Jabberwock API reports healthy ticks at 39,632 nodes and the service has
zero restarts since its latest start. The remaining self-curriculum task is
still open: recent requests have reached Qwen, but one supported response
produced a `LessonCandidate` blocked as `no_aligned_teacher_proposal`, and the
latest explicit request to select a capability again ended in
`explicit_error`. This request/evidence path has not yet produced a lesson or
new capability. Continue from this graph-authored failure; do not describe it
as growth or replace the existing pilot/checkpoint lineage.


## Self-curriculum alignment recovery (2026-12-13)

The failure was downstream of instruction parsing: Jabberwock had correctly
parsed the self-curriculum prompt as an imperative and had already created a
bounded Qwen request. Its strict concept alignment compared the proposed
concept name to the entire failed-turn text, while capability requests use
`question_predicate` as their capability label and preserve the actual task in
`question_content`. Capability concept proposals now align only when their
name exactly matches that graph-owned label. Other concept lessons retain the
existing content alignment rule.

When supported Qwen evidence produces no aligned proposal, Jabberwock now
creates at most one clarification child through its existing
`TeacherRequest`/`clarified_by` lineage. The clarification includes the exact
label, original task, and prior candidate evidence; it asks for a reusable
transfer and falsifiable criterion. On the production checkpoint, the rule
created one child request for the current self-curriculum gap. Qwen returned
the exact label `reply-fix capability`; Jabberwock aligned and staged the
resulting concept, frame and construction. No replay witness exists, so the
lesson remains staged and is not considered learned.

The generic alignment-only replay rule now excludes Arcangel Qwen evidence.
Qwen prose cannot create a passed `LessonReplay`; the graph must receive a
separate independent witness. Existing temporal-construction and programming
replay paths remain the routes that can produce such witnesses. This new
proposal still has no applicable independent evaluator or retained runtime
consumer, so self-curriculum routing is not yet operational and this is not
capability growth.

The fixed plain-text Qwen report now reads recent graph-owned lesson status,
alignment, evidence source and linked replay outcomes. It names the latest
proposal as aligned but unreplayed and explicitly says it is not learned. The
continuous service was restarted after reload; its old shutdown `STOP` marker
was cleared and the systemd worker is active again. Jabberwock and Arcangel
also remain active on their existing state/checkpoint lineages.


## Runtime consumer audit for the staged self-curriculum lesson (2026-12-13)

A code-level trace confirms why the aligned proposal cannot yet become a
capability. The only active `LearnedInstructionConstruction` consumer in the
conversation profile is `iu_apply_retained_after_ordering_construction`, which
requires the operation `second_clause_precedes_first_if_after`. The independent
construction evaluator likewise recognizes only the `after` ordering format.
The current Qwen proposal instead names `reply-fix capability` and describes a
self-curriculum action directive. No graph rule consumes that operation, and
no registered evaluator can issue its independent witness. The live lesson
therefore remains staged with no `LessonReplay`.

The next implementation slice must add a registered, bounded evaluator and a
graph-selected runtime consumer for the selected construction, then demonstrate
an unseen self-curriculum directive after checkpoint reload with Qwen disabled.
Until those exist, the successful Qwen clarification is improved curriculum
negotiation and proposal alignment only, not retained learning.

## Detached-concern recovery and latest negotiation (2026-12-13)

The staged self-curriculum lesson's `SelfConcern` was detached from the agent:
the lesson-staging production referenced an unbound `agent` variable. The seed
now binds the production to the graph's `TeacherWeaningMetrics` owner and adds a
recovery rule for existing teacher-learning concerns linked to lessons. On the
production checkpoint, seed reconciliation refreshed that rule and installed
the recovery rule. It linked concern 39658 to the agent; Jabberwock promoted it
to standing concern 39664 and created bounded Qwen follow-up 39671. The request
completed, but Qwen's answer yielded two blocked lesson candidates for the same
evidence (39743 and 39746), both `no_aligned_teacher_proposal`. This is not
learning. The candidate duplication and alignment miss need to be repaired in
the graph pipeline before a replay can be attempted.

The follow-up confirmed asynchronous graph-directed negotiation: the prompt
required a narrow runtime contract and independent held-out evaluator, and
Qwen's answer identified those missing pieces. It did not provide them, so the
lesson remains blocked. The periodic plain-text report was refreshed from the
live profile and now names this latest blocked proposal and its missing
`LessonReplay`; it continues to report the retained ordering and code-writing
skills separately. Jabberwock, the continuous worker, and Arcangel are active.
The adopted growth goal remains open until the lesson has a real runtime
consumer, independent replay, and a successful Qwen-free post-reload transfer.

## Follow-up recursion guard and request cleanup (2026-12-13)

The new bounded follow-up rule had a recursive edge case: it set
`lesson_followup_minted` on the parent request but not on the child. That child
could later be interpreted as a fresh parent, causing a burst of duplicate
Qwen requests and duplicate provisional lessons. Seed v1.13.0 marks child
follow-ups terminal and reconciles that marker onto existing descendants. The
live request count stabilized at 191 after deployment (107 were already
running and are being drained); no new follow-up requests were observed after
the guard loaded. The resulting lesson proposals remain provisional and do not
create replay witnesses.

During shutdown with pending async teacher futures, `tick_loop` also raised
`UnboundLocalError` because an inner `substrate_rs` import shadowed the module
binding used by the pending-future cleanup path. Removing that local import
restores the module-level binding. `py_compile` passed, Jabberwock resumed the
same checkpoint successfully and is ticking again with periodic checkpoints;
the continuous worker and Arcangel remain active. Artifact retention and
Qwen-free post-reload replay remain required for goal completion.

## Request-level interpretation deduplication (2026-12-13)

The duplicate lessons had a second, more fundamental cause. The
`iu_bridge_standing_concern_teacher_request` rule matched once per
`StandingConcern -> TeacherRequest` edge. Repeated lesson concerns therefore
minted multiple identical `InstructionInterpretation` nodes for one request;
when its single Qwen evidence arrived, the staging rule produced one candidate
per interpretation. Seed v1.14.0 changes the bridge anchor to the agent's
weaning-metrics node plus the request's evidence edge and keeps the existing
per-request `learning_interpretation_minted` latch. The refreshed rule is
active in the live graph. New requests should now have one interpretation;
the existing 191-request history is retained as lineage and is not rewritten.

The already-running queue drained to 105 completed and 86 unavailable
requests after its restart-attempt ceiling; 340 lesson candidates were present,
mostly duplicate staged proposals, with only the existing two replay witnesses.
These records are explicitly not evidence of new learning. Future recovery
work should focus on the new request path and an independent evaluator/runtime
consumer, rather than trying to adopt the backlog's repeated proposals.

## Bulk conversational capability and live transfer (2026-12-13)

The initial curriculum-selector turns were entering through the daemon's
asynchronous `ingest_turn()` / `release_graph_selected_response()` transport,
not synchronous `converse()`. Host routing added only to `converse()` therefore
never ran for the real service. The async response boundary now consumes the
recorded self-curriculum intent, selects eight distinct concerns across
`reply_fix` and `unanswered`, commits a graph Goal, and releases the response
through the normal production gate. The released turn is visible through the
chat API and its selection is linked to one batched Qwen request.

That request asked Qwen to generalize across self-curriculum, temporal
relations, code generation, source-evidence questions, and declarative
assertions. Qwen proposed `bulk_conversational_capability_contract`. The
versioned independent replay checked those task families and passed 6/6
front-end/consumer-contract cases; Jabberwock adopted the construction as
`bulk_conversational_intent_preservation`. This witness establishes transfer
of intent classification and task-family routing only. It does not prove the
task-specific answer is correct.

The adopted construction now records `BulkConversationIntentRoute` nodes on
asynchronous turns, preserving the selected family, consumer, and available
content slots. Post-reload production checks showed:

- A new `after` question selected the temporal construction and correctly
  answered that Uma called first.
- A source question without attached source evidence received an explicit
  request for a file or excerpt, rather than the generic error.
- A declarative instruction to preserve both event clauses received a
  content-grounded acknowledgment, rather than the generic error.
- A Python identity request was routed to code generation, but the generated
  body failed independent input/output checks. Jabberwock withheld the code,
  recorded a `code_write` gap, and opened a Qwen request
  (`generalize_code_write_capability`). This is a real programming limitation,
  not retained coding growth.

To prevent another self-consistency false positive, code generation now checks
recognized identity and ascending-sort contracts on independent values in
addition to comparing generated code with its own predicted result. The code
gap path remains active so Qwen can propose a better construction; the answer
is not counted as handled until the independent check passes.

The plain-text status producer now includes recent bulk route outcomes and
independent code-contract results. It must distinguish a routed turn from a
correctly answered turn and exclude old explicit-error records when a later
identical request has been released successfully. The production checkpoint
lineage is preserved. The loop is still in progress: the code-writing gap
needs a Qwen proposal, a strict independent replay, adoption, and a
Qwen-free post-reload transfer. The broader construction also needs held-out
turns that verify semantic answers and explicit fallbacks, not only route
labels.

## Curriculum advances from new failures (2026-12-13)

After the first batch was adopted, the code-generation replay exposed that the
held `guarded_let_filter` construction could not express `identity(value)`.
The local code writer had previously treated agreement with its own selected
Term as sufficient; an independent identity contract now probes integers,
floats, strings, `None`, and containers. The generated body failed immediately,
so Jabberwock withheld it and filed a programming gap. Qwen reviewed the request
twice and returned `ambiguous` evidence: the repository's max/filter
construction cannot implement identity, and no supported identity construction
is present. No programming lesson or growth is claimed from those responses.

The next Jabberwock curriculum turn excluded concern IDs already submitted in
the first batch and included the new code gap. It selected four different
concerns (two source/intent reply fixes and two code-writing requests) and
submitted them in one Qwen TeacherRequest, ID 48110. The selection is disjoint
from the first batch. This is the desired cumulative loop shape: new failures
enter later curricula, while already-submitted concerns are not repeatedly
resent. The request is asynchronous and must complete with an aligned proposal,
then pass a semantic evaluator before any adoption.

Post-reload runtime evidence now includes successful temporal transfer, an
explicit source-evidence fallback, a content-grounded declarative receipt, and
an independent rejection of incorrect generated code. The route/evaluator
witness remains narrower than full semantic-answer verification; the loop is
still active and completion is not established.

The new mixed batch finished through the bounded Qwen follow-up path. Its first
answer was ambiguous; on the clarification Qwen used the allowed repository
search tools and proposed `per_concern_respond_or_decline`: classify each item
by concern kind and failure, answer executable items, and give a concrete
limitation plus next step for unsupported ones. Qwen also identified an
important design distinction: bulk processing should preserve and handle each
concern separately, rather than collapse a heterogeneous batch into one
undifferentiated answer. The evidence remains ambiguous, so no lesson was
staged or adopted. This proposal needs an evaluator that checks each item in a
mixed batch for correct routing and either a correct answer or a useful,
truthful fallback before it can become retained capability.

## Broader conversational capability: scope and next design (2026-12-13)

The adopted bulk contract is still a narrow dispatcher over five task families.
It does not give Jabberwock broad conversational competence, and its 6/6
witness is not evidence that it can answer a broad range of ordinary turns.
Likewise, the recent curriculum batch is bulk in the sense that it selects
several concerns at once; it is not yet a high-volume, diverse conversation
learning program. The user's intended growth target is both breadth across
conversation and reliable handling of a message containing several asks.

Treat broad conversation as a capability portfolio that Jabberwock grows from
its actual conversation profile, not as another fixed subject list. The
portfolio should cover at least:

- understanding varied wording, speech acts, clauses, and compositional
  meaning;
- keeping entities, references, corrections, and unresolved questions aligned
  across turns;
- answering from held knowledge or supplied evidence, and asking for exactly
  the missing evidence when it cannot answer;
- following multi-part instructions and questions without dropping clauses;
- producing useful explanations, summaries, comparisons, transformations,
  and code responses at the requested level and format;
- repairing misunderstandings, incorporating feedback, and continuing the
  same task coherently;
- adapting directness, detail, and register to explicit conversational needs.

These are coverage dimensions for the learner's own capability profile, not a
host-owned ordered curriculum. On each cycle, Jabberwock should identify which
dimension blocks a current goal, assemble a diverse batch of real or
meaningful held-out tasks, and choose whether to practice, ask Qwen, compose
held faculties, or defer. Qwen may inspect the permitted learner artifacts,
propose examples and counterexamples, help build bounded evaluators, and
iterate on solutions. Jabberwock retains the selected goal, each item-level
decision, and adoption. Batches should be large enough to reveal coverage and
long-tail failures but deduplicated by semantic task, not inflated by repeated
surface variants of one toy pattern.

The immediate next slice is a mixed-turn and multi-turn panel. Every batch
item must retain its own source text, turn context, expected outcome type,
evidence boundary, and result. Evaluation should check the actual emitted
answer or explicit clarification/refusal, not only the intent label or faculty
name. For each item, require either a semantically correct response supported
by the learner's held graph/runtime, or a specific truthful fallback that
names the missing information and a useful next step. Include follow-up turns
that refer to earlier entities, revise a constraint, answer a clarification,
and combine a previous answer with a new request. Keep Qwen away from hidden
cases and require Qwen-free replay after checkpoint reload on new wording and
new content.

Before adoption, the existing `per_concern_respond_or_decline` proposal should
be independently measured on heterogeneous batches that include supported,
unsupported, ambiguous, and multi-part items. Count omissions, cross-item
mixups, unsupported claims, lost context, and unnecessary clarification as
failures. A correct decline is successful handling when the learner lacks the
needed evidence or faculty; it is not a capability answer. A routed but
incorrect answer is a failure. The current version 2 contract evaluator
cannot establish any of these outcomes and must not be reused as the semantic
witness.

Once that slice works, Jabberwock should use observed batch failures to choose
the next conversation ability and ask Qwen for targeted help. Retained units
may be grammatical constructions, discourse operations, grounded answer
procedures, repair strategies, or executable tools. They must enter through
the relevant Jabberwock faculty and prove transfer on subsequent independent
tasks. Keep the present production checkpoint lineage; evaluate broader
curricula on a clone and promote only graph-adopted artifacts with independent
semantic witnesses. The fixed status file should report coverage and actual
per-item outcomes, explicitly distinguishing breadth practiced, abilities
adopted, and unresolved gaps.

## Live broad-curriculum request and negotiation (2026-12-13)

A direct Jabberwock task asked it to choose a useful broad conversation ability
from its own unresolved concerns and retained skills, plan varied practice
including a mixed multi-part follow-up, and use Qwen only where helpful. The
live comprehension correctly selected `satisfiable:self_curriculum` and
selected one new concern, but the daemon released `ERROR: no communicative
response could be generated.` The turn recorded a
`conversation_action_error` (`TypeError` involving `None`), so the service
response path did not deliver the selected batch acknowledgement. Releasing
the same turn again from its persisted checkpoint produced the acknowledgement
and preserved the batch, which confirms the retryable response path but does
not repair the first-turn reliability failure or demonstrate a curriculum
plan. The failure was flagged through the normal human-feedback path as
SelfConcern 48822 and promoted to StandingConcern 48844.

Jabberwock's selected local Qwen request 48848 returned an ambiguous
`bulk_conversational_capability_contract` proposal. The first clarification
49228 was also ambiguous. Qwen proposed a `meta_request_decomposition` frame
and a `silence_to_plan_practice_task` construction: derive at least two
subtargets, give varied practice, and emit a nonempty response. It also
identified that the current reply-fix path does not prove it can initiate a
curriculum plan. There is no LessonCandidate, LessonReplay, or adoption from
these responses.

The learner's previous negotiation cap stopped after one follow-up even when
the second Qwen answer still listed explicit missing assumptions. Seed
`instruction_understanding` v1.20.0 now permits exactly one additional
graph-selected clarification for ambiguous Qwen lessons, makes the round-2
request terminal, and prevents the generic round marker from resetting it to
round 1. A graph migration marks previously created second follow-ups terminal
as well. The service was restarted from its existing checkpoint and loaded the
new rule. That replay opened bounded round-2 requests for unresolved ambiguous
teacher threads, including request 58114 for the broad-curriculum failure.
Qwen's final round proposed `curriculum_from_concern` with the pattern
`self_curriculum_directive -> select_curriculum_concerns ->
conversation_profile_selector -> varied practice plan -> response`, but its
evidence remained ambiguous. No LessonCandidate, LessonReplay, or adoption
resulted; the request is terminal at clarification round 2. The startup also
opened a larger than expected wave of bounded second-round requests from older
ambiguous threads. The current graph has no remaining ambiguous round-1 request
without a follow-up, so the added rule will not repeatedly remint those
requests on the next restart. Future versions should consider Jabberwock-owned
priority selection before re-opening older teacher threads.

This exchange narrows the immediate capability target to reliable handling of
open-ended meta-requests and per-item curriculum planning, while keeping the
broader conversation portfolio described above. The user-facing task itself
is retained as a real failure example; it is not held out as proof of success.

## Bulk dialogue behavior panel and live Qwen negotiation (2026-12-13)

The broad target is not satisfied by a multi-concern batch or by routing one
turn to one of five task families. Bulk conversation must preserve every ask
within a turn, answer supported parts, name unsupported parts and next steps,
and retain referents across follow-up turns. The Qwen-free panel in
`scripts/qwen_bulk_conversation_panel.py` runs through an isolated Jabberwock
daemon over the production HTTP path using the saved conversation checkpoint.
It records the actual reply surfaces and checks semantic answer content,
cross-turn reference resolution, multi-ask completeness, and evidence-bounded
fallbacks. Its expected answers are evaluator-owned and are never sent to
Qwen.

The first panel run passed 1/4 cases. Jabberwock answered a new `after` event
question correctly. It lost the referent in “Which of those happened later?”;
answered only the temporal half of a temporal-plus-Python request; and emitted
the generic no-response error for an Ocelot source-summary request. This is a
behavioral baseline on the production transport after checkpoint reload, with
Qwen disabled. It demonstrates the exact breadth failures that the earlier
6/6 route-contract replay could not measure.

The mixed request was also sent through the live service's ordinary feedback
path and became SelfConcern 59015, then StandingConcern 59329. Jabberwock sent
Qwen request 59347 with the exact original message and failed response status.
Qwen proposed enumerating sub-asks, answering each, and explicitly identifying
any unsupported part with a next step. Its proposed practice and criterion
were relevant, but evidence remained ambiguous: it could not name an existing
graph-selected consumer for that behavior, and it questioned the mapping from
the current `reply_fix` label to a capability node. The bounded clarification
rounds confirmed that the existing five-family route contract does not supply
the needed multi-ask consumer. No lesson was staged, replayed, or adopted.

The plain-text status producer now consumes the panel's fixed report file at
`~/.local/state/jabberwock-local-qwen/bulk-conversation-baseline.json` and
reports its actual score and remaining failed dimensions. The next growth step
is to give Jabberwock a learner-owned consumer that can coordinate existing
faculties per sub-ask and retain a turn-level completion record. Qwen should
help design and repair that consumer, while Jabberwock chooses tasks from the
panel's failed dimensions. A candidate must then pass this panel plus new
held-out wording and content after reload with Qwen disabled. The panel result
is not itself a learned skill.

### Per-sub-ask consumer slice

`BulkConversationIntentRoute` used to retain only the first detected family.
The route now records all detected families and the extracted code-writing
clause. For a temporal-plus-code request, the async HTTP consumer independently
releases the temporal answer and the code faculty's result, then joins them
under explicit labels. If the code construction is unsupported, it says so
and gives the existing example-and-replay next step rather than dropping that
ask. A rerun of the independent panel on fresh clones passed 2/4: the new
multi-ask case passes, while cross-turn reference resolution and the
source-summary fallback still fail. The first temporal-only item passes.

This slice was prompted by Qwen's useful proposal to enumerate and account for
each sub-ask, but the proposal itself remained ambiguous and was not adopted
as a LessonCandidate. The implementation is therefore recorded as runtime
infrastructure progress, not Qwen-taught capability growth. The remaining
panel dimensions should become Jabberwock's next Qwen-negotiated curriculum;
held-out transfer and graph adoption are still required.

### Broad dialogue capability portfolio and updated baseline (2026-12-13)

Bulk conversational capability means useful performance across ordinary
dialogue operations, not simply accounting for multiple clauses. The panel is
now version 2 and records nine independent Qwen-free behaviors after checkpoint
reload: semantic grounding, cross-turn references, follow-up carryover,
multi-ask accounting, evidence boundaries, requested output order, ambiguity
handling, constraint revision, and feedback repair. The newest saved checkpoint
passed 2/9: one temporal answer and one temporal-plus-code turn whose unsupported
code portion was truthfully identified. Seven items failed, including all
context-sensitive follow-ups, source grounding, format following, clarification,
revision, and repair. The report lives at
`~/.local/state/jabberwock-local-qwen/bulk-conversation-baseline.json`; the
periodic status producer accepts both panel schema versions and reads the latest
result.

This is a deliberately small diagnostic portfolio, not a claim that nine items
represent language competence. In particular, this run separates a usable
answer or truthful gap report from a greeting/echo/error response. It still
needs more domains and paraphrases, held-out evaluator-owned batches, and
semantic review of the scorer itself. Use the seven failures as Jabberwock's
candidate priorities: persistent discourse state and repair, precise
clarification, grounded source retrieval, compositional constraints, and
output planning. Jabberwock should rank these from its current conversation
profile and active task needs, choose a manageable diverse batch, and decide
whether to learn through its own faculties, ask Qwen, or defer. Qwen can help
design practice and bounded constructions; only Jabberwock's independent replay
and later transfer decide retention.

Each retained capability must be useful without Qwen on fresh wording and
content after reload, and composed with other learned abilities on multi-part
turns. The next evaluator should retain complete dialogue histories and score
each ask against the final answer, count omissions and contradictions, verify
that clarification requests the actual missing slot, and check that revision
and feedback update the active task without losing prior entities. Expand the
panel in stages with more paraphrased items per dimension and supported as well
as unsupported cases. Keep its hidden items away from Qwen. Do not treat a
higher result on these same prompts, better routing, or a truthful refusal as
general capability growth by itself.

### Operational gap: broad conversation offers

The unattended `scripts/qwen_curriculum.py` worker currently recognizes only
three registered programming offers. A conversation-profile gap or a failed
panel dimension by itself cannot open that worker's curriculum path, so the
worker can remain idle while Jabberwock's live service is active. The live
Jabberwock graph can still create its own bounded `TeacherRequest`. Its live
conversation service already has a per-sub-ask faculty composer for temporal
plus code turns and a graph-selected temporal follow-up consumer. The missing
piece is a broad semantic evaluator and a learner-owned curriculum offer that
selects diverse dialogue needs for that path. Do not convert the nine panel
prompts directly into a fixed Qwen lesson.

Jabberwock has now selected a deduplicated batch of three open dialogue concerns:
cross-turn event reference, a temporal-plus-code multi-ask, and a separate
follow-up repair. It opened TeacherRequest 79204 under the predicate `bulk
conversational capability`. This selection is a starting curriculum decision,
not broad growth: the three examples are still concentrated in a narrow cluster.
Qwen proposed two separate abilities: `multi_ask_coverage` for accounting for
every sub-ask, and `event_pair_temporal_query` for retaining and resolving
cross-turn event references. It reported that it could not find runtime
consumers or semantic pass criteria. The code already has narrow consumers for
both behaviors, but Qwen's repository tools did not surface them; this is a
limitation in that evidence review, not proof that no consumer exists. Its
clarifications remained ambiguous, and no candidate was adopted. The
asynchronous completion path also exposed a missing `time` import in
`domains/teacher_dispatch.py`; adding it let the service recover the request
after restart and receive Qwen's result. Jabberwock should now choose how to
extend the existing consumers and evaluator, then compose retained abilities
on fresh dialogue tasks. Adoption still requires independent semantic replay
and Qwen-free transfer after checkpoint reload. The nine-item panel remains a
diagnostic, not the objective.

### Follow-up transfer after reload (2026-12-13)

The adopted temporal event-pair operation initially handled demonstrative
follow-ups such as “Which of those happened later?” but missed “Thanks. What
was the later event?” The graph already extracted the prior answered event
pair, but the asynchronous transport classified the mixed turn as a social
thanks act and skipped comprehension. The async boundary now preserves question
comprehension when that retained operation has linked the turn to exactly one
prior answered event pair. The temporal observation still supplies the event
content and ordering; the change does not infer a new pair from the wording.

A fresh isolated production-HTTP clone loaded checkpoint
`snapshot-20261213T114745_974642.save` with Qwen unavailable. The panel passed
5/9 cases, up from 4/9 on the preceding checkpoint: the new later-event
paraphrase and the existing feedback-repair case now pass alongside temporal
grounding, demonstrative reference, and multi-ask accounting. This is a
Qwen-free transfer of the retained event-pair operation to a new surface form.
The multi-ask case still withholds an incorrect identity function and gives a
next step; that is safe accounting, not learned identity-code capability. The
six remaining panel failures are source grounding, explicit output format,
ambiguity handling, constraint revision, plus the panel's still-limited
long-tail coverage of those families. The overall bulk conversation goal
remains incomplete.

### Multi-ask breadth measurement and focused curriculum (2026-12-13)

#### Bulk conversational capability is the growth objective

The current selected concern is one lesson-sized failure (multiple code
requests in one turn). It is not the definition of bulk conversational
capability. The target is that Jabberwock can handle a message containing
several different user intentions, preserve each intention and its context,
use its own available faculties for each part, and return a complete answer
that distinguishes supported answers from missing evidence or unsupported
work. The same operation must continue across follow-up, correction, and
clarification turns.

Treat this as a compositional capability built from reusable operations:

1. Identify and retain each ask, constraint, referent, and requested output
   form in the message.
2. Resolve dependencies between asks and prior turns before execution.
3. Route each ask to an available Ocelot faculty or tool, and track its own
   evidence and completion state.
4. Compose the results in the requested order and level of detail, making
   omissions, uncertainty, and needed user input explicit.
5. Reopen only the affected subtask when the user corrects or clarifies it,
   while preserving the remaining work.

The immediate multi-code-request fix contributes to operations 1 and 3, but
must transfer to mixed combinations of language, reasoning, retrieval,
transformation, and code tasks. It must also work when some asks are
answerable and others need clarification. Avoid turning today's task families
into a fixed dispatcher that stands in for the capability. Jabberwock's
conversation profile and graph-held faculties determine what can run; the
turn-level record preserves asks and outcomes independently of which faculty
serves them.

Jabberwock should negotiate this portfolio over multiple bounded lessons. It
chooses the next bottleneck from its live profile and independent batch
outcomes. Qwen may propose a reusable decomposition, binding, routing, or
composition operation and help implement it, but only Jabberwock can accept
the proposal after a learner-owned consumer is identified. Each lesson must
show which portfolio operation it improves, which other operations it
depends on, and how it could regress other combinations. Keep a diverse,
evaluator-owned holdout spanning different task-family combinations and
follow-up sequences; rotate content and wording so repeated variants of one
prompt cannot stand in for breadth. Score per-ask correctness, completeness,
cross-ask interference, grounding, clarification quality, and context
retention, then separately report whole-turn success.

An improvement to one concern is a step in this bulk capability program only
after it composes with retained abilities on independent mixed turns after
checkpoint reload with Qwen unavailable. Until then, report it as a narrow
operational repair or lesson candidate, not broad conversational growth.

The panel now includes two differently worded three-part requests: a temporal
relation, a small arithmetic calculation, and a directly requested identity
function. It scores each sub-ask separately and records a whole-turn pass only
when every sub-ask is correct. Withholding the requested self-contained code
now fails the code subtask instead of counting as acceptable completeness. The
report summary exposes whole-turn and subtask totals separately. The latest
pinned Qwen-free checkpoint scored 0/16 overall, 0/2 complete bulk turns, and
0/6 individual bulk sub-asks. Thirteen of the sixteen evaluated results returned
the same terminal `ERROR: no communicative response could be generated`; the
other three were still wrong or incomplete. This is a current failure baseline,
not growth.

The first graph selection from this evidence bundled eight heterogeneous
dimensions into one Qwen request, repeating the earlier curriculum-design
failure. Qwen proposed `decompose_resolve_answer_assemble`, but did not identify
an actual runtime consumer or independent evaluator; LessonCandidate 85797 is
staged without replay or adoption. Qwen also observed that most of the eight
selected examples were terminal errors and asked whether generation dispatch
was failing before content generation. The full panel shows the same more
immediate shared failure: the generic no-response error accounts for thirteen
cases. The worktree now promotes that repeated error as a graph concern and
ranks its focused diagnosis before whole-turn multi-ask composition. After the
response boundary works, the selector can advance to one coherent evaluation
dimension per request. New evaluation checkpoints refresh the concern evidence
digest, so another attempt requires fresh Qwen-free evidence. The status reader
recognizes the latest panel and reports whole-turn, subtask, and no-response
counts. These code and seed changes are now loaded into the running Jabberwock
service; no broad capability has been learned or adopted.

The fixed Qwen status file had also gone stale because its summarization request
included the full teacher history and panel replies, exceeding Arcangel's byte
limit. The status worker now bounds that input to recent outcomes, scores, and
failed dimensions, and writes the Qwen transport error to its append-only log.
A direct Qwen summary call succeeded with the compact profile (19.6 KB) and
updated `~/.local/state/ocelot-qwen-continuous/qwen-status.txt` to report the
0/16 bulk panel and 13 generic no-response failures. The continuous service is
running again; its periodic writer now reports `qwen_summary_updated`.

The continuous worker now watches for a new panel checkpoint with open,
unselected graph concerns and sends Jabberwock an internal curriculum wake-up
only when no TeacherRequest is already active. It does not pick the dimension.
After the worker restarted, Jabberwock selected exactly one concern,
`response generation availability`, from the 13/16 shared failures and stored
the checkpoint-bound selection in `SelfCurriculumSelection 87058`. The
selection is now going through the existing self-improvement/teacher path; its
graph-selected replay `Experiment 86423` is still running, so no capability is
claimed as learned. The focused Qwen request remains to be reviewed for a real
consumer, evaluator, replay, and Qwen-free transfer.

### Current bulk portfolio checkpoint (2026-12-14)

The multi-code concern exposed two runtime gaps. The selected route stored only
one code-writing clause, and the compound reply path was not recognized as a
released graph reply when an earlier generic parse had failed. The route now
retains separately cued code asks, writes an individual `BulkConversationSubtask`
outcome for each, composes each result, and recognizes the emitted compound
reply only when its linked composition message matches the turn surface. This
removes a stray clarification response and makes the actual composite reply
available through the production HTTP boundary. It does not invent a missing
code construction: Jabberwock now emits the validated identity function and
states that it has no held shape for `double_value`.

The evaluator now counts each calculation and each requested function
separately and counts whole-turn success for all four multi-ask scenarios. On
checkpoint `snapshot-20261213T150931_410843.save`, the independent production-
HTTP replay passed 20/22 cases, 3/4 complete multi-ask turns, and 9/10
individual multi-ask subtasks, with no terminal no-response cases. The only
remaining misses are the unsupported `double_value` function and the resulting
incomplete code-only turn. The result was ingested as batch 88884, opening
concerns 88901 and 88903. This is honest per-ask handling and improved
compositional routing; it is not yet a new retained programming ability or
broad conversational growth. Jabberwock's next selection should focus on the
missing function behavior, and any Qwen proposal still needs a learner-owned
consumer, independent replay, and transfer after reload without Qwen.

### Cross-family bulk portfolio expansion (2026-12-14)

The next evaluation exposed why the prior panel was not a sufficient proxy
for bulk conversation: its whole-turn mixtures reused temporal reasoning,
small arithmetic, and code generation. The panel now adds a distinct
source-grounded turn requiring extraction of two facts from a supplied note,
calculation from those facts, and a requested name-count output format. Its
report is versioned as v4 and the graph ingester and unattended curriculum
reader accept that version. The evaluator also pins the input checkpoint for
its entire multi-clone run; live checkpoint retention had deleted the source
before report creation on the prior attempt.

The pinned Qwen-free production-HTTP run passed 21/26 cases, 3/5 whole-turn
bulk combinations, and 10/13 individual bulk subtasks, with no generic
no-response cases. The new grounded multi-ask turn failed all three asks:
Jabberwock echoed the request instead of extracting facts, calculating, and
formatting them. Batch 89671 was ingested; Jabberwock created independent
evaluation concerns 89691, 89693, and 89695 for those asks. This evidence is
now in `bulk-conversation-current.json`, so the continuous curriculum worker
can select from the updated live profile. The expanded evaluation is still a
small fixed diagnostic, not proof of broad conversational capability. The
newly added independent scalar-doubling contract only prevents an unrelated
code construction from being handed out as correct; it does not teach that
construction. Broad growth remains unproven until Jabberwock adopts reusable
decomposition/grounding/formatting behavior and transfers it across new
cross-family turns after reload with Qwen unavailable.

Jabberwock's first selection from that new batch repeated the previously
selected `double_value` subtask. Qwen returned TeacherEvidence 90282 with an
ambiguous verdict. It proposed the broader code-request completeness check
and identified a possible semantic-quality issue in the identity-function
docstring, but it did not supply a learner-owned runtime consumer or replay;
there is no adoption evidence. This repeat-selection is why the live selector
is being adjusted to use whole-turn scope and its own prior dimension choices
as general curriculum criteria, rather than a fixed task-name priority list.
The selector edit must still be loaded and its next graph choice observed
before it can be credited. The periodic Qwen status summary had not yet
refreshed at that checkpoint; its later refresh is recorded below.

### Selection breadth and teacher negotiation checkpoint (2026-12-14)

The selector was changed from fixed task-name ranks to two general criteria:
prefer a whole-turn failure over a component-only failure, then prefer a
dimension with less prior content overlap and fewer prior selections. After
reloading Jabberwock, a fresh independent Qwen-free panel on the reloaded
checkpoint again scored 21/26 (3/5 bulk turns, 10/13 subtasks). Its report was
ingested as batch 90539. Jabberwock then selected the whole-turn grounded
extraction/arithmetic/format concern (selection 90670), rather than repeating
the code-only subtask. This verifies the selector change against live graph
behavior.

Qwen's first response (TeacherEvidence 90688) proposed an execute-then-format
operation, but also said the failure could be dispatch echo rather than
subtask skill. Jabberwock's follow-up teacher requests elicited that the
current turn combines separable abilities, then a corrected proposal
(TeacherEvidence 90732) to train extraction, arithmetic, and formatting
independently before composing them. Qwen also explicitly found no named
graph-selected consumer for that operation. LessonCandidate 90747 is blocked
with `no_aligned_teacher_proposal`; no replay or adoption exists. This is a
useful correction in the curriculum dialogue, not capability growth.

The two automatically launched conversation experiments from these grounded
concerns (90263 and 90390) both ended inconclusive with score 0, no improved
changes, and no final graph written. The fixed Qwen status file reports the
21/26 panel and keeps bulk breadth incomplete. The next implementation work
must expose a real learner-owned consumer for source-grounded subtask
execution, register an independent evaluator over varied content, align the
Qwen proposal to that consumer, and require post-reload Qwen-free transfer.

### First grounded-consumer implementation audit (2026-12-14)

I implemented a bounded grounded multi-step consumer in the existing bulk
route: it parses a short note with multiple named quantities, records the
extraction, aggregation, and format outcomes separately, and composes them in
the requested order. Direct checks over three different notes and relations
(`brought`, `packed`, `owns`) produced the expected values. The first isolated
HTTP panel run still scored 20/34 (3/7 whole turns, 9/19 subtasks). Graph
inspection showed the route correctly selected
`grounded_multistep_response_composer` and recorded all three completed
subtask outcomes, but the outer composer returned early because it treated
this one-family/multi-ask route as a single component. The user-visible
surface therefore stayed at “I am checking whether this is an instruction
before acting.” The compositor now treats a grounded multi-step route as a
complete bulk turn even when its three asks share one task family, and the
route's `subask_count` now counts those asks. This correction is source-edited
but not yet loaded or evaluated. The first panel report is diagnostic
evidence of a dispatch/release defect, not a capability gain.

### Bulk conversational capability is a separate growth target

The three-fact grounded note is one useful vertical slice; it does not define
the bulk-conversation objective. “Bulk” means Jabberwock can receive a dense,
ordinary user turn or a continuing dialogue, keep all material requests and
constraints in view, and produce one complete, coherent response. It must
handle several different conversational jobs in the same turn and over turns,
not merely repeat a narrow task template. This is an explicit capability
portfolio, not an aggregate score that can hide a missing subtask.

The portfolio should cover at least:

- **Intent and request coverage:** identify every ask, distinguish requests
  from background/corrections, preserve order and dependencies, and report
  partial completion honestly.
- **Conversation state:** resolve references to earlier turns, carry forward
  relevant facts, apply corrections and changed constraints, and avoid
  resurrecting superseded information.
- **Grounded language work:** extract, compare, combine and summarize supplied
  facts; keep source attribution; separate known facts from inference; ask for
  missing information when the task cannot be answered safely.
- **Composed assistance:** answer mixed requests that combine explanation,
  planning, transformation, arithmetic, code reading/writing, and explicit
  output constraints. The response should satisfy each ask in a usable order,
  not just contain all expected keywords.
- **Dialogue management:** recognize ambiguity, ask a focused clarification,
  incorporate feedback, maintain the user's requested level of detail, and
  avoid unrelated or repetitive filler.
- **Robustness and recovery:** handle paraphrases, reordered clauses, longer
  context, distractor material, and a locally unsupported subtask without
  dropping the remaining answer or pretending the whole turn succeeded.

Jabberwock should own the curriculum over these capabilities. Its conversation
profile and capability graph should nominate an unmet behavior from actual
failed or incomplete turns; it should decide whether to decompose the gap,
request a bounded Qwen investigation, ask Qwen to draft an executable helper,
or work from held faculties. Qwen may propose representations, examples,
counterexamples, code, and new probes. Jabberwock must select the runtime
consumer, evaluator, held-out variants and adoption decision through its
existing graph paths. The host should only execute bounded requests, preserve
provenance, and provide isolated evaluation/reload infrastructure.

The current panel remains a Qwen-free diagnostic, not the curriculum and not
the capability itself. Grow it into a rotating held-out portfolio with
separate scores for request coverage, per-ask correctness, whole-turn
completion, groundedness, context retention, correction handling, format
compliance, clarification quality, and unsupported-subtask recovery. Include
natural paraphrases and multi-turn dialogues as well as dense single turns;
keep evaluator answers private from Qwen and avoid having the learner train
against the exact report prompts. A whole-turn pass requires every required
ask to be handled, with justified clarification/abstention counted only where
the prompt lacks necessary information. Track regressions across the whole
portfolio when adopting a change.

Count growth only when a Jabberwock-selected lesson is retained as a reusable
consumer or procedure, survives checkpoint reload, and improves fresh
cross-family conversations with Qwen disabled, without degrading previously
held behaviors. A better response to one panel example, additional logs,
teacher evidence, or an incomplete but more verbose answer is not bulk
conversational growth. The present work has one narrow retained temporal
construction; the grounded multi-step route has not yet passed its live HTTP
composer boundary. Bulk conversational capability therefore remains an open
goal, and the unattended loop must keep selecting and learning until the
portfolio shows transferable improvements across its dimensions.

### Grounded composition now crosses the Qwen-free HTTP boundary (2026-12-14)

The source-edited composer correction was evaluated in a fresh isolated clone
of checkpoint `snapshot-20261213T163302_098856.save`, with Qwen disabled. The
panel passed 32/34 cases, 6/7 complete bulk turns, and 18/19 individual
multi-ask subtasks, with zero generic no-response cases. All extraction,
quantity aggregation, requested name-count formatting, and whole-turn checks
passed for three notes using different people, relations, counts, and objects
(`brought`, `packed`, `owns`). The evaluation confirms that grounded multi-step
responses cross the production HTTP turn boundary after checkpoint reload; the
earlier 20/34 result was from before the compositor correction.

The only remaining panel failures are the second function request
`double_value(y)` and the resulting incomplete code-only turn. Jabberwock
recorded the report as evaluation batch 95984 and the fixed report is at
`~/.local/state/jabberwock-local-qwen/bulk-conversation-current.json`. It now
records the durable source checkpoint path as well as the pinned checkpoint
digest; future reports will not point to a deleted temporary copy. Freshly
passing dimensions resolve their prior independent-evaluation concerns,
leaving the code-generation gap as the live panel failure.

This is a meaningful increase in bulk-turn behavior, but the implementation
was authored in the runtime consumer; Qwen did not propose it and Jabberwock
did not stage/adopt it as a new lesson. It must not be reported as learned
from the teaching loop. The existing adopted construction
`bulk_conversational_capability_contract` (replay 46006, 6/6) specifies
intent-family classification, content-slot preservation, dispatch, and
explicit fallback. It does not itself teach the grounded arithmetic or
composition behavior just demonstrated. The wider portfolio remains
incomplete. The next loop improvement is for Jabberwock to use this fresh
evidence to select a remaining capability gap, ask Qwen for aligned reusable
work, and decide adoption through independent replay and post-reload transfer.

### Stable evaluation dimensions and per-ask honesty (2026-12-14)

Evaluator revision v8 gives the three grounded-note variants stable dimension
names and maps older labels such as “arithmetic from supplied context” and
case-specific `grounded_note_*` names onto those shared dimensions. This lets
Jabberwock close an old concern when all new held-out variants pass, instead
of reopening the same skill under a different case name. The durable checkpoint
path is also recorded separately from the panel's pinned-copy digest.

The panel now distinguishes successful code generation from explicit
per-request accounting. A fresh Qwen-free HTTP replay from checkpoint
`snapshot-20261213T164904_314520.save` passed 33/35 cases, 6/7 complete
multi-ask turns, and 19/20 individual multi-ask checks, with zero generic
no-response failures. It confirms that Jabberwock returns the identity
function and clearly states it has no held shape for `double_value`; the
per-ask disposition check passes, while `double_value` and the whole-turn
solution check remain failures. This is an actual compositional behavior, but
the missing arithmetic code generator is still a capability gap.

The report was ingested as batch 98133. All previously open grounded-note
dimensions in the current graph were marked resolved. Jabberwock selected the
remaining same-family code solution gap and sent TeacherRequest 98280 to Qwen.
The Qwen proposal “enumerate, generate, then count/parse every artifact” is
plausible for a dropped output, but its clarification described a stale
truncation; the fresh reply already gives an explicit per-item limitation.
That proposal has not passed independent replay or been adopted. Its standing
concern route opened a duplicate request (98322), followed by another
clarification (98349); both remained ambiguous. These are proposals and
diagnostics, not adopted learning.

The selector/request path now grounds Qwen in current panel evidence and the
actual route/composer functions. It cancels a standing-concern request when
Jabberwock already has a selected TeacherRequest for that same dimension and
checkpoint. Fresh panel batch 98379 still scored 33/35, but Jabberwock's first
selection remained the whole-turn failure because the old concern kept its
pre-v8 dimension name. The ingester now updates that name to the stable
dimension on recurrence. On the next fresh panel batch (98550), it did so;
Jabberwock then selected the sole failed code subtask `multi-ask code request:
double_value` (selection 98688), not the composite turn. Its TeacherRequest
98695 included the current consumer path and specific evidence. Qwen returned
an ambiguous proposal for an arithmetic transform and multi-ask fan-out, with
assumptions still unresolved. Duplicate standing request 98702 was cancelled.
The next teacher request now includes the actual code-writing consumer and
asks whether the existing Term representation can express `y * 2`, so Qwen
can help with the missing executable code construction rather than repeat a
request-count rule. This is still not learning: no independent replay or
adoption exists for `double_value`, and the broad panel remains incomplete.

### Bulk scope guard: rotating mixed-family turns (2026-12-14)

The prior 33/35 panel result is narrow: six of seven bulk turns passed, but
most cases exercised task families separately or in a repeated temporal /
arithmetic / code combination. It does not establish the ability to preserve
all asks when several unrelated jobs compete in one turn. I extended the
Qwen-free panel with a rotating cross-family turn that combines source-grounded
fact extraction, quantity aggregation, requested mapping format, temporal
reasoning, arithmetic, and code generation. It records each subtask and a
separate whole-turn outcome. Names, facts, event wording, and values change on
each panel run while remaining answerable from the turn itself, reducing the
chance that repeated exposure to a fixed prompt is mistaken for generalization.

This is an evaluator expansion, not a new runtime capability. The existing
`BulkConversationIntentRoute` still classifies a bounded list of task-family
cues and the learned bulk contract currently validates routing intent more
than arbitrary decomposition, dependency tracking, or response composition.
The broader goal therefore remains active: Jabberwock must turn actual mixed
turn failures into reusable conversation planning and composition behavior,
retain it through its graph adoption path, and transfer it to fresh multi-turn
and cross-family work after reload with Qwen disabled. A higher panel score
alone does not satisfy that goal.

The first v9 run passed 35/42 panel cases, 6/8 whole-turn bulk cases, and
21/26 multi-ask checks, with no generic no-response failures. Its rotating
cross-family turn received only a code function and arithmetic result; it
dropped the note extraction, total, requested mapping, and temporal answer.
This confirms that individually successful faculties still interfere in a
dense mixed request. Jabberwock ingested the result as batch 98895. Its
selector nevertheless chose `multi-ask code request: double_value` because
an older same-batch whole turn had exactly one failed component. I changed the
selector refinement rule: when any whole turn in the current evidence batch
has multiple failed components, preserve the whole-turn concern so the broader
composition gap is not hidden by a narrower miss. This change is source-edited
but not loaded into the running daemon yet. Qwen's response to TeacherRequest
99774 proposed a multiply-by-constant Term shape for `double_value`, but its
evidence is `ambiguous`: the teacher did not establish whether the held-shape
inventory or request matcher is the actual gap. Jabberwock opened duplicate
standing request 99872 for the same code concern. A graph-owned conversation
experiment 99863 for the mixed-turn grounded extraction gap is currently
running. The selector change and duplicate handling must be observed on fresh
evidence after these graph-owned jobs finish and the daemon reloads; neither
the proposed code shape nor the mixed-turn probes are learned capabilities.

The evaluator now also adds a rotating two-turn scenario: the first message
provides facts, and the follow-up corrects one fact and asks for an updated
total and mapping. It separately scores context retention, correction
incorporation, aggregation, formatting, and whole-follow-up completion. This
addresses the previous panel's narrow multi-turn coverage, which exercised
references and corrections only inside one temporal-reasoning family. The
scenario changes names, objects, and counts on each run; it is still
Qwen-disabled evidence infrastructure, not a runtime capability or a lesson.

### Bulk conversational capability is a separate growth target

The mixed-turn panel and two-turn correction case are diagnostic slices, not a
definition of broad conversation ability. Bulk capability means Jabberwock can
carry a conversation across turns while it handles several requests, preserves
and updates relevant context, tracks constraints and references, recovers from
feedback, changes topics without losing earlier commitments, and returns the
requested content and format. Its curriculum must cover ordinary conversation,
grounded extraction and summaries, calculations, planning, writing, code,
clarification, and mixed combinations; it must rotate surface wording and
content and keep held-out scenarios out of the learner's expected-answer view.

The panel now adds a rotating three-turn stack: retain a supplied note, answer
a compound comparison/aggregation/format request, then apply a correction and
answer a new calculation while updating the formatted mapping. The evaluator
records each subskill and whole-conversation completion separately. This makes
longer context carryover and correction composition visible in the same
Qwen-free transfer measure. It remains only one more diagnostic slice: a
passing score cannot by itself demonstrate growth, and a failed slice must feed
Jabberwock's graph-owned concern and negotiated TeacherRequest rather than
select a fixed host curriculum. Future panel expansion should add held-out
topic-shift, feedback-repair, clarification, planning/writing and code
follow-up trajectories, then require post-adoption, post-reload transfer on
fresh trajectories with Qwen disabled.

### Unattended wait-state reporting (2026-12-14)

The continuous worker checked its persisted "already selected" checkpoint
marker before checking whether Jabberwock still had a requested or running
TeacherRequest. During the current queue, this made its append-only log report
`conversation_curriculum_already_selected` while TeacherRequest 99872 was
still queued. I changed the worker to make a lightweight live graph query
before reporting that state; it now reports `conversation_curriculum_waiting_for_teacher`
for an outstanding request, and an explicit unavailable status if it cannot
verify the graph. This change is source-edited and syntax-checked, but the
continuous worker has not been restarted to load it.

Reviewing completed TeacherRequest 99774 exposed a second negotiation defect:
the daemon canceled standing request 99872 as a duplicate after Qwen's answer
had explicitly been marked `ambiguous` and listed two missing assumptions.
That removed Jabberwock's graph-owned clarification opportunity. I changed
duplicate suppression to retain a follow-up when prior selected evidence is
ambiguous, partial, inconclusive, or assumption-incomplete, and to include the
prior verdict, evidence, proposal, and missing assumptions in the new bounded
Qwen context. In-flight requests remain duplicate coverage; completed
well-supported evidence still suppresses redundant standing requests. The
previous 99872 request was already canceled, so this source change will take
effect only for a later graph-generated follow-up after reload.

After the prior experiment 99863 ended inconclusive, Jabberwock started
Experiment 100001 from its own conversation self-improvement path. It again
uses the same rule-removal delta; this replay is active. TeacherRequest 99872
was canceled as a duplicate before the clarification fix. The daemon and
continuous worker remain active as well.
The selector-refinement, request-follow-up, and worker-status changes are all
awaiting a safe reload window. Current evidence still shows only the earlier
narrow retained capabilities; broad bulk conversation growth is not
established.

The Qwen plain-text status generator previously summarized adopted lessons and
panel scores but could omit the latest Jabberwock-owned self-experiment result.
I extended its graph snapshot with experiment IDs, outcomes, weighted net,
improvement counts, and adoption-denial reasons. The generated status now has
a deterministic sentence for the latest completed inconclusive/refuted
conversation experiment, explicitly stating it is not learned capability.
This status-worker change is syntax-checked and will appear after the worker
loads it on a future safe service start.

### Bulk conversation v11 evidence

The first v11 run against checkpoint `a76aa07e…` scored 36/53 overall,
including 6/10 whole bulk turns, 22/35 bulk subtasks, and three terminal
no-response cases. The added cases make raw counts incomparable with v9's
35/42. The new three-turn trajectory failed concretely: a follow-up referring
to two people returned no communicative response, and the next correction was
merely echoed. A fresh cross-family turn returned code and arithmetic but
omitted grounded facts, total, mapping, and event ordering. Jabberwock ingested
these observations as batch 100215 and filed concerns for response
availability, cross-family composition, context retention, correction, and
whole three-turn completion. These are fresh observed gaps, not learned
capability.

### Make breadth an explicit Jabberwock-owned objective

The current broad panel gives a useful warning signal, but its aggregate score
does not say whether the conversation system can sustain useful behavior across
the range of ordinary interactions. On the latest v11 checkpoint it scored
36/53 overall, 6/10 whole bulk turns, and 22/35 bulk subtasks, with three
no-response cases. Those results establish neither broad capability nor
growth. The live selection of `double_value` after the panel is evidence that
the selector can still let a narrow recurring concern displace failures in
whole conversations.

Treat bulk conversational capability as a portfolio of behaviors that must
work together, not as one giant prompt or one mean score. The conversation
profile should expose separately observable evidence for:

* responding usefully and directly, including when an ask is unsupported or
  underspecified;
* extracting and grounding facts, retaining relevant context, and dropping
  irrelevant or superseded context;
* resolving references, corrections, constraints, and follow-ups across turns;
* recognizing topic changes without losing commitments that still matter;
* decomposing a turn with multiple asks, satisfying each supported ask once,
  and clearly accounting for unresolved asks;
* planning, comparing, calculating, summarizing, writing, and producing code
  in the requested format;
* composing those behaviors into coherent multi-turn conversations.

These are diagnostic dimensions for the live conversation profile, not a
host-authored fixed curriculum. Jabberwock should use its graph-owned
conversation evidence to decide which behavior or composition is most useful
to improve next, ask Qwen to investigate and propose a bounded lesson, and
decide whether that proposal merits replay/adoption. The selector should retain
the whole-turn concern when multiple component failures jointly explain a
conversation failure, and should consider neglected weak dimensions alongside
the most recent repeated concern. Qwen can suggest candidates and probes; it
must not choose the adopted lesson or provide answers during transfer trials.

Build the evidence in layers so failures identify what to learn: first varied
single-turn requests and conversational repairs; then two-turn context,
reference, correction, and topic-shift trajectories; then mixed-family turns;
finally held-out conversations composing several of these behaviors. Rotate
entities, wording, values, ask order, and output constraints. Keep expected
answers out of the learner view. Score every ask, conversation-level
completion, response availability, grounding, and format separately so a
strong code or arithmetic slice cannot conceal a failed conversation.

Call it growth only when Jabberwock changes or acquires a reusable behavior
through its normal graph-owned lesson path, that behavior survives checkpoint
reload, and it improves fresh held-out conversations with Qwen disabled while
not regressing the other critical conversation dimensions. Preserve the
before/after profile, exact held-out cases, checkpoint identities, adopted
lesson lineage, and any regressions. A higher panel score, a generated answer,
or an experiment result without independent transfer is progress evidence at
most; it is not bulk conversational capability.

Code inspection explains why the existing retained route does not yet provide
general bulk conversation. `record_bulk_conversation_route` recognizes a
limited set of cues and dispatches only the detected families. The grounded
multi-step reader accepts a narrow ordered note format; in the mixed-turn
sample, temporal and arithmetic clauses occurred inside its third ordered
clause, so it rejected the entire grounded note rather than preserving the
supported extraction, total, and mapping steps. Temporal routing depends on a
graph-created temporal observation, which this compound parse did not produce.
The route therefore saw code and arithmetic but not every request. Separately,
the multi-turn correction arrived as a declarative assertion and the current
path acknowledged its text without applying it to the conversation's working
facts.

The next bulk capability slice should be selected by Jabberwock and negotiated
with Qwen around these failures: maintain a graph-owned conversation task
ledger across turns; distinguish new evidence, correction, follow-up, and
topic change; decompose a turn into every independently detected request;
dispatch each supported request once; preserve explicit unresolved items; and
compose one response whose outcomes cover the original asks. Independent replay
must cover a held-out three-turn stack and mixed cross-family asks, then repeat
with new entities and values after reload and with Qwen disabled. A host-owned
fixed planner or a label-only replay would not meet the goal; Qwen should
inspect the exact route and propose an implementation that Jabberwock can
replay and adopt through its graph path.

After batch 100215, the unattended worker observed the new graph evidence and
asked Jabberwock to choose the next focused dimension. This verified that the
panel-to-graph-to-self-selection trigger works. The first live selection was
again the old `double_value` concern (TeacherRequest 101337), despite the new
whole-turn failures; the long-running daemon had been loaded before the latest
selector refinement that preserves whole-turn scope when several components
fail together. The selected narrow concern was the recurring `double_value`
gap, not a broad conversation weakness. Do not count that selection as broad
conversation learning.

Qwen completed TeacherRequest 101337 with three bounded repository searches.
It found that `identity` succeeded while `double_value` had no held code shape,
but returned `ambiguous` evidence because it could not establish the Term
operation inventory or the shape-composition path. Jabberwock created a
graph-owned clarification request, 101436, then the still-running daemon
canceled it as a duplicate before it reached Qwen. The source contains a fix
that preserves a follow-up when the prior evidence is ambiguous or leaves
assumptions unresolved, but that daemon predates the edit. This demonstrates
both that Qwen is doing bounded investigation and that the current deployment
still loses useful negotiation rounds. No lesson from request 101337 has a
replay or adoption. Experiment 101568 subsequently ended `refuted`, with quality delta
`-0.2716`, zero improvements, 15 regressions, and adoption denied. Jabberwock
then started experiment 101667 on the multi-turn comparison/aggregation
concern; that experiment is currently running and must finish before a normal
checkpoint reload. The daemon selector and duplicate-follow-up fixes still
await deployment.

The panel ingestor's former 64-row ceiling was too close to v11's 53 rows to
support the planned held-out task families. I raised the limit to 128 rows,
retaining a finite per-report bound while leaving room for more conversation
trajectories.

I also extended the whole-turn selector guard to count both `multi-ask` and
`multi-turn` component failures. The current daemon has not loaded this change;
it must be confirmed on a fresh graph selection after a checkpoint reload.
The continuous Qwen worker now reads `bulk-conversation-current.json` and
logs the v11 ingestion as batch 100215 with 18 graph concerns. Its fixed plain
text status is Qwen-refreshed and now reports both the last refuted experiment
101568 and the live run 101667, explicitly stating the live experiment has no
result or adoption yet.

### Live breadth-level negotiation and status source (2026-12-14)

The post-reload panel was ingested as `ConversationEvaluationBatch` 101807:
36/53 overall, 6/10 whole turns, and 22/35 subtasks. Jabberwock selected
`whole-turn rotating cross-family completion` from concern 98937 and created
TeacherRequest 101971; Qwen completed that bounded request. Its selected
evidence reproduced the actual missing grounded and temporal outcomes in the
cross-family turn, so Jabberwock then selected the same whole-turn dimension
through a standing follow-up, TeacherRequest 102071. Qwen's answers to
TeacherRequests 101971 and 102071 remained `ambiguous`: its repo tool could not
read either target source file above its 32 KB whole-file limit, and it could
not verify the consumer behavior from search results alone. Jabberwock issued
clarification 102227, which made more bounded searches but still lacked the
exact consumer bodies. It then opened clarification 102351. The current live
graph has TeacherRequest 102351 requested, with its HostActionRequest pending
behind conversation Experiment 102321 and its requested dispatch. I extended
Qwen's read-only repo tool with bounded 1-based line-range reads (maximum 400
lines and 32 KB of output, while keeping the whole-file cap); the direct range
reader returns the requested consumer lines. The graph scheduler also
serializes host actions while an experiment child is running. I added a narrow
scheduler rule allowing one graph-selected teacher call alongside an experiment
child, while any active teacher call still blocks a second one. These source
changes are syntax-checked but not loaded; preserve Experiment 102321 and
reload at a safe point before Qwen handles the clarification. No ambiguous
proposal or current experiment counts as learning.

The unattended status file was misleading during this queue: its generated
experiment sentence came from the self-improvement summary feed and reported
an older run while a newer experiment was active. I changed the status snapshot
to include the latest graph-recorded conversation experiments and
graph-selected conversation TeacherRequests directly. A read-only refresh now
reports Experiment 102202 and TeacherRequest 102227 from the graph; after the
next periodic summary it should report current Experiment 102321 and request
102351. The long-running worker has not yet reloaded the status change.

Artifact retention previously bounded Qwen curriculum batches but left every
Jabberwock experiment's full parent graph snapshot in `runs/`. I added a
periodic graph-verified retention pass: keep the eight newest complete
experiment snapshots and all active or incomplete snapshots; write a SHA-256
and size receipt before pruning older parent snapshots. It preserves experiment
results, deltas, traces, graph lineage, production checkpoints, and the separate
pilot-lineage directory. A live-graph dry run found 23 eligible snapshots
(about 993 MB); the cleanup reclaimed that space, leaving 593 MB in experiment
runs and 13 MB in pilot lineage. The pass now repeats every five minutes while
the unattended worker is active; its source needs the worker reload.

## Bulk conversational capability is the main growth target (2026-12-14)

The current 53-row panel is a useful regression slice, not the breadth target.
Its rows are concentrated around a few authored scenarios (grounded extraction,
arithmetic, code, temporal facts, correction, and follow-up). More rows within
those scenarios do not by themselves establish general conversational growth.
Keep this panel as a stable regression anchor, and add a separate Jabberwock-led
bulk program that samples many distinct conversation goals and surface forms.

Here “bulk” has two independent requirements:

1. **Breadth across conversations:** many semantically distinct, realistic
   tasks, including questions grounded in supplied material, open questions
   with honest uncertainty, explanation, summarization, comparison, rewriting
   and formatting, planning, advice with explicit constraints, coding and
   debugging, and ordinary social or conversational turns.
2. **Completeness within conversations:** multi-part requests, long and
   changing context, references, corrections, clarifications, topic shifts,
   and follow-ups that combine prior information with new work.

The corpus must not be a fixed host-authored syllabus. Jabberwock should use its
live profile and observed failures to select a balanced next batch, including
abilities it has not yet practiced. Qwen may generate candidate prompts,
counterexamples, explanations, practice tasks, and evaluator proposals. Keep
those candidates out of the held-out split; Jabberwock chooses what to practice
and whether the resulting lesson is worth adopting. Deduplicate by task meaning
and vary names, wording, domains, constraints, and turn structure so superficial
repetition cannot inflate coverage.

Report results at three levels: (a) independent conversations, (b) each
requested outcome within a conversation, and (c) whole-conversation success.
Track task-family coverage and capability dimensions, with explicit counts for
unpracticed, practiced, failing, and transferred abilities. A conversation
passes only when every requested outcome is handled correctly, or a specific
truthful limitation is given where evidence or capability is missing; route
labels and fluent but unsupported answers do not count. Separate practice from
held-out evaluation. Retest new wording and content after reload with Qwen
disabled, and require improvement over the frozen baseline across multiple task
families before calling it broad growth.

Sequence this as a growing portfolio: add a diverse mixed task bank and reliable
item-level semantic evaluation; let Jabberwock choose the largest cross-task
bottleneck; negotiate a practical lesson with Qwen; replay it on held-out
conversations; retain only graph-adopted abilities that transfer; and repeat.
Preserve the existing 53-row panel as a regression check, but do not let repeated
success on it substitute for broad conversational performance.

### First broad-portfolio probe (2026-12-14)

I added eight independent Qwen-free conversation tasks for summarization,
comparison, structured transformation, rewriting, constrained planning, code
debugging, reference clarification, and social response. The existing 53-row
regression panel remains intact. Against checkpoint `02fc8fdc…`, Jabberwock
passed 37/61 overall (the original rows remained 36/53); it passed only 1/8
new portfolio tasks. Four rows ended in the generic no-response error. The
observed replies expose actual capability gaps: a comparison prompt was echoed
without a recommendation, structured output and rewriting were not produced,
planning and code debugging were unanswered, and the social reply was only
“good day”.

The first evaluator revision had two scoring errors: it counted a prompt echo
as a successful comparison because the echo repeated the prices and durations,
and rejected a relevant “what it means?” pronoun clarification. I tightened
the comparison grader to require an explicit recommendation and tradeoff and
accepted the valid clarification. The corrected report was re-ingested as
batch 103502; its total remained 37/61, with one portfolio pass out of eight.
The prior batch 102669 contains the superseded scoring, while 103502 is the
corrected record to use.

Jabberwock selected the summarization concern and ran Experiment 103479. It
finished `inconclusive`: zero improvements, zero regressions, zero weighed net,
and adoption denied. Jabberwock then selected the structured-transformation
concern for Experiment 103656, which later also finished inconclusive. Its separate
graph-selected Qwen request 103453 on three-turn composition returned
ambiguous evidence, and its standing clarification 103461 was canceled as a
duplicate. No lesson from that request was replayed or adopted. The broad
evaluator now demonstrates that the existing 53-row multi-ask score missed
major ordinary conversation gaps.

The panel already records prior turns for multi-turn cases, but graph ingestion
discarded them. I changed ingestion to retain bounded prior-turn context and
evaluator revision on each graph case/batch, and changed Qwen request grounding
to attach the exact independent evaluator case, including prior turns, actual
reply, failure, checkpoint, and dispatch trace. These changes have since been
loaded by a safe production restart and verified against the newly ingested
graph case. The unattended services remain active.

The Qwen worker originally allowed one conversation-curriculum selection per
checkpoint hash. A new independent evaluation could therefore reveal new
families on the same unchanged learner checkpoint yet receive no Qwen request.
I changed the selector handoff and graph provenance to key that guard to the
ingested evaluation-batch ID instead. Existing legacy selections remain
duplicate-protected for the evidence they saw; a new batch on the same
checkpoint can expose newly evaluated concerns. The plain-text status producer
also reports the portfolio pass count separately from the older multi-ask
score. These changes are syntax-checked but await deployment with the
evaluator-context changes after the active experiment is terminal.

### First same-checkpoint batch handoff after reload (2026-12-14)

Experiment 103656 finished `inconclusive`, with zero improvements and adoption
denied. With no active child or teacher request, I backed up the latest
production checkpoint (SHA-256 `9f128ff9…`) and gracefully reloaded Jabberwock;
it resumed 103,754 graph nodes with the evaluator-context changes loaded. I
then re-ingested the recorded Qwen-free report as batch 103768. Inspection of
its `ConversationEvaluationCase` confirms the two earlier dialogue turns are
now stored beside the failed correction turn, with the v14 evaluator revision.

Restarting the idle worker loaded the evaluation-batch gate. It saw batch
103768 on the same checkpoint as the previous selection and still asked
Jabberwock to choose again. Jabberwock selected the whole-turn same-family
code-completeness gap (selection 104057), and Qwen returned supported evidence
for a `per_subtask_code_faculty_loop` proposal (TeacherRequest 104064). The
request context included the exact failure, dispatch trace, and evaluator
provenance. This proves the batch gate and Qwen grounding now operate; it does
not prove the proposed code routing diagnosis or any learned capability. The
proposal currently exists as a `TeacherConstructionCandidate`; there is no
linked `LessonCandidate` or `LessonReplay`, so it has not been independently
replayed or adopted.

Jabberwock's Experiment 104090 on rewriting ended `refuted`, with zero
improvements and 15 regressions. Experiment 104206 on constrained planning
subsequently ended `refuted`, also with zero improvements and 15 regressions.
The graph has since started Experiment 104317. It and subsequent Experiment
104428 ended `inconclusive` with zero improvements or regressions. Experiment
104537 ended `refuted` with zero improvements and 15 regressions. With no
active graph experiment or TeacherRequest, I backed up checkpoint
`snapshot-20261213T202913_764157.save` (SHA-256
`68e4e41c73c464ed17e5cb7ce1c5e74fb84ea20150339dbfeacd71c246752c6b`) and
gracefully reloaded Jabberwock; it resumed 104,633 nodes. Both services remain
active. The previous hard precedence of
whole-turn rows over all other portfolio families caused selection 104057 to
revisit code. I removed that precedence in source so the graph selector favors
dimensions it has selected least often, with recurrence and priority as
tie-breakers. I also changed clarification handling to keep a standing request
queued while a selected Qwen request is active, then re-check its evidence
before dispatch, and preserved compact conversation concerns in panel traces.
These selector and request-race changes are now loaded in the live Jabberwock.

To make “bulk conversational capability” mean more than a single item per
label, the current panel source adds two separately worded, separately scored
held-out prompts to each of eight everyday conversation families:
summarization, comparison, structured transformation, rewriting, constrained
planning, code debugging, reference clarification, and social response. That
is 24 independent portfolio rows before the older regression and multi-ask
rows. The first expanded run exposed a shadowed `re` import before report
creation; no partial result was ingested. After fixing the import, the
independent Qwen-free panel on checkpoint
`snapshot-20261213T202136_975312.save` completed with **38/77** passed, 6/10
whole-turn bulk cases, 22/35 bulk subtasks, and six generic no-responses. Only
**2/24** breadth tasks passed: one clarification and one social-response case;
all three examples failed in each of the other six families. This exposes
substantial bulk conversational gaps rather than showing broad capability.
The report is ingested as batch 104650. Jabberwock selected one of its own
failures (multi-ask temporal subtask, selection 104894) and dispatched Qwen
TeacherRequest 104901. Qwen returned supported evidence 104929 proposing
`subtask_enumeration_and_temporal_tagging`, while identifying unresolved
assumptions. Jabberwock then asked two bounded, code-grounded clarifications
(104909, 104963); after a recoverable transport error, Qwen returned corrected
evidence 104967. Its exact production consumer and remaining assumptions were
checked against source. Jabberwock's Experiment 104924 on reference
clarification ended inconclusive with zero changes.

Direct source inspection clarifies the broad-turn failure without treating
Qwen's first diagnosis as fact. The current route checks known families, but
the grounded-note executor returns `ok=false` for the whole family when any
ordered step is unsupported. This mixed turn's later code request therefore
prevents its supported fact extraction, aggregation, and mapping steps from
being routed; its temporal clause also is not promoted to a temporal family
without a parsed temporal observation. This points to a general missing
operation: enumerate all asks, preserve their order, run supported families
independently, and record an explicit result for every unsupported ask.

I implemented that consumer and an independent three-variant replay. The
proposal passed all three variants. After adding its evaluator to the
graph-owned replay allowlist and safely reloading the latest checkpoint,
Jabberwock recorded `LessonReplay 105121` and adopted
`LearnedInstructionConstruction 105122` for `multi-ask temporal subtask`.
This is retained learning of task enumeration. A fresh production-HTTP
Qwen-free 77-row panel against the post-adoption checkpoint is now running;
its results will show whether complete responses improved and transferred
across the broader conversation portfolio.

### Post-enumeration bulk transfer and next graph-selected lesson (2026-12-14)

The fresh Qwen-free production-HTTP panel completed against checkpoint
`snapshot-20261213T205409_947974.save` (SHA-256
`73e498b29de643fac5a073facb486506eb4e1194ec0db46cda45ce83a173d888`). It
passed **41/77** rows, compared with **38/77** on the immediately preceding
checkpoint under the same evaluator revision. Independent multi-ask subtasks
rose from **22/35 to 25/35**, but whole-turn completion remained **6/10**,
everyday breadth remained **2/24**, and generic no-response failures remained
**6**. The new enumerator helped account for more subtasks; this replay does
not show an increase in complete-turn or broad conversational capability.
The report is retained at
`~/.local/state/jabberwock-local-qwen/evaluators/bulk-conversation-post-enumeration-20261214.json`
and was ingested as graph batch `105123`.

Jabberwock's graph selector consumed that batch, found 23 open dimensions, and
selected `multi-turn corrected mapping` (selection `105313`, concern `100270`)
under its least-practiced-dimension policy. Qwen's evidence describes a
correction as an update to an existing entity-value mapping and says to
recompute dependent quantities such as totals and comparisons. A lesson is
staged as candidate `105364`; Qwen clarification request `105367` completed.
This is a focused step inside conversation state and correction
handling, not a solution to bulk conversation. The next acceptance gate is
independent held-out replay, adoption, and a later Qwen-free whole-dialogue
panel that raises complete-turn and varied-family results without regressions.

The clarification lineage accumulated five Qwen evidence attempts, all
ambiguous. Inspecting their graph-linked tool receipts showed that Qwen used
`search_repo` snippets only and never called the already-available
`read_repo_file` range reader, despite explicitly citing bounded line reads as
the missing evidence. I added request-aware tool guidance in
`domains/qwen_teacher.py`: when the graph question names line-range evidence,
Qwen is told to read the cited source ranges first and reserve search for
remaining unresolved symbols. This is a reliability correction, not a learned
conversation skill. The live daemon was safely reloaded from a verified
checkpoint backup with all 105,461 graph nodes restored; a fresh Qwen-free
panel then completed on that reloaded checkpoint. It again scored 41/77,
6/10 complete bulk turns, 25/35 subtasks, 2/24 varied conversation tasks, and
six generic no-responses. This confirms the narrow subtask results survived
reload, but broad behavior did not grow. Jabberwock ingested batch `105478`
and selected `multi-turn retained source facts` (selection `105673`). Its
graph-selected TeacherRequest `105680` and a standing follow-up did call
`read_repo_file` with only a path; both reads failed on the 32 KB whole-file
limit, confirming that naming line-range arguments was not enough. I added a
bounded `read_repo_symbol(path, symbol)` tool with a required symbol field
and instructed Qwen to use it for named code consumers. A further Qwen-free
panel again scored 41/77, 6/10 complete bulk turns, 25/35 subtasks, 2/24
varied conversation tasks, and six generic no-responses. Batch `105768` led
Jabberwock to select `multi-turn initial comparison and aggregation`
(selection `105957`). Its Qwen clarification used `read_repo_symbol`
successfully for both named consumers (5,888 and 6,000 output bytes), but the
final structured evidence call hit its 1,024-token ceiling and ended
unavailable. I raised the structured lesson output budget to 2,048 tokens and
broadened the source-reader trigger to graph requests naming a Python consumer
boundary. These are teacher-loop reliability fixes; they are not learned
conversation capability. A fresh graph-selected request is still needed to
verify the larger evidence budget and continue toward actual bulk growth.

The unattended-worker audit found that a systemd restart leaves the worker's
runtime `STOP` sentinel behind: the launcher then exits successfully without
re-entering its loop. I updated `deploy/run-qwen-continuous.sh` to clear that
stale sentinel only after acquiring its exclusive lock. Systemd now shows the
continuous launcher and `qwen_curriculum_wait` as running. The worker's broad
panel timeout is 30 minutes (the last completed runs took roughly 12–13
minutes), leaving room for normal load variation. The periodic plain-text
Qwen status now lists the four graph-adopted conversation operations by name
and operation—connective ordering, bulk intent preservation, temporal event
follow-up, and mixed-subtask enumeration—and explicitly says they do not
establish broad conversational capability. Another 77-row Qwen-free panel is
currently running from `snapshot-20261213T215235_536842.save`; its fresh batch
will let Jabberwock select the next curriculum concern under the 2,048-token
evidence limit.

### Primary goal: bulk conversational capability (2026-12-14)

Bulk conversational capability is the primary growth objective. It means
Jabberwock can understand and answer varied ordinary conversations: preserve
what the user said, infer the requested actions, use relevant context across
turns, resolve references and corrections, answer each part, choose when to
clarify, and produce the requested form and tone. It must also explain limits
or ask a useful follow-up instead of returning a generic no-response. A new
construction for one concern is only a possible building block; it is not the
goal and does not count as broad capability by itself.

The current 77-row Qwen-free production-HTTP panel is a diagnostic, not an
adequate definition of conversational competence. Its latest report is 41/77,
with 6/10 whole-turn bulk cases, 25/35 component subtasks, 2/24 everyday
portfolio tasks, and six generic no-responses. This is clear evidence that the
learner still lacks bulk conversational capability. Repeatedly raising one
component score while whole-turn and portfolio performance stay flat is not
progress toward this goal.

Jabberwock should continue to choose lessons from its own graph, but each
selection must be judged by its contribution to a broad capability portfolio.
The intended learning loop is:

1. Maintain a rolling map of conversation families and cross-family
   operations from real dialogue failures: grounding and summarizing,
   comparison and recommendation, structured transformations, rewriting and
   tone, planning, programming help, reference resolution, social exchange,
   multi-ask turns, and multi-turn context, correction, and follow-up.
2. Jabberwock identifies which reusable operation or composition would reduce
   several observed failures, and records the evidence and uncertainty behind
   that choice. Qwen may propose an explanation, examples, counterexamples,
   code, or a different route. Jabberwock chooses and directs the work through
   its graph-owned TeacherRequest path.
3. Prefer lessons that connect or improve reusable abilities across families
   over another isolated prompt-specific rule. Keep the selected lesson
   bounded and independently replayable, but explicitly record which other
   dialogue families it is expected to help and where it should not generalize.
4. After adoption, reload the learner with Qwen unavailable and evaluate
   unseen, freshly varied conversations across the portfolio. Include turns
   that combine intents, context, corrections, references, constraints, and
   format requirements. Score each requested action and the complete dialogue;
   a turn passes only when the answer is useful and all required parts are
   handled. Preserve no-response and regression counts as primary outcomes.
5. Compare against the same learner before the lesson and a practice-only
   control. Report breadth by family and whole-turn performance, plus
   confidence/uncertainty. A broad-growth claim requires improvement in
   complete conversations across multiple families, retained after reload,
   with no material regression or increase in generic failures. Component
   gains alone remain narrow learning.
6. Let Jabberwock use these results to choose whether to deepen a reusable
   operation, combine capabilities, address a different family, ask Qwen for
   help, or stop. Do not advance a fixed family sequence merely to keep the
   unattended worker busy.

The present panel already covers several distinct conversation families and
rotates some content, so it can expose gaps. Its deterministic checks and small
number of templates are too narrow to be the final proof. Expand held-out
coverage with independently authored and generated cases, varied wording,
content and turn structure; keep scoring references hidden from Qwen. Add
multi-family dialogues and ordinary conversational goals, not just additional
single-prompt examples. Treat panel design as evaluation infrastructure and
prevent the learner from training on its held-out prompts or expected outputs.

Operational priority: while the services remain unattended, keep reporting the
latest whole-turn, portfolio, no-response and regression outcomes in the fixed
plain-text status file. The status must say explicitly when a lesson was only a
component gain and bulk capability remains unchanged. Continue the Jabberwock
and Qwen negotiation loop toward reusable dialogue understanding and response
capability; do not declare this goal complete until broad post-reload transfer
is demonstrated.

### Context-retention building block replayed (2026-12-14)

The live graph-selected request for `multi-turn grounded context retention`
identified a shared mechanism behind several failures: the learner has a
turn spine but its mixed-turn consumer parsed only the current text, so a
correction could be treated as a standalone assertion and follow-up arithmetic
had no retained facts. Qwen proposed retrieving bounded prior-turn facts,
applying an explicit correction, then giving the merged facts to the selected
faculty.

I implemented that behavior behind a graph-adopted operation gate. It reads a
bounded set of prior user messages from Jabberwock's existing `follows_turn`
spine, extracts explicit person/count facts, overlays the latest explicit
correction, and composes supported comparison, total, mapping, and addition
answers. It does not infer absent facts. The operation stays disabled until its
matching construction is adopted. Jabberwock's existing staged candidate
`106257` matched the bounded replay contract, passed three independent
variants as witness `106294`, produced `LessonReplay 106295`, and was adopted
as `grounded_dialogue_context_and_correction`.

The replay is evidence for that bounded context operation only. I updated the
production consumer and replay allowlist, syntax-checked the modified Python
and seed JSON, backed up the current graph checkpoint with a matching SHA-256,
and safely reloaded the live daemon. It resumed 106,277 nodes and reconciled
the new replay rule. Both unattended services remain active. A fresh
77-row Qwen-free production-HTTP panel from the post-adoption checkpoint is
now running; its complete-turn, portfolio, and no-response results will
establish whether this building block transfers through the actual dialogue
path. Broad conversational capability remains unproven until those measures
improve across families and survive reload.

The first Qwen-free panel from the post-adoption checkpoint exposed a runtime
handoff defect: the route retained prior-turn messages, but the response
composer did not enable context parsing. Its 40/77 score is diagnostic of that
bug and cannot measure the adopted operation. After fixing the handoff, a new
panel reached 46/77, 6/10 complete bulk turns, 30/35 subtasks, 2/24 portfolio
tasks, and three no-responses. The corrected follow-up computations and mappings
worked, but the reply omitted item details required by the transfer evaluator,
and a trailing period caused one numeric evaluator check to reject an otherwise
correct result. These findings drove a further response-format fix. A fresh
panel on the latest retained checkpoint is running; broad everyday conversation
capability remains unproven.

### Multi-turn context transfer confirmed; portfolio gap remains (2026-12-14)

After adding item labels to the retained mapping and making the result format
unambiguous to the evaluator, a fresh Qwen-free 77-row production-HTTP panel
on checkpoint `snapshot-20261213T224720_172130.save` passed **51/77** cases,
including **8/10** complete bulk turns, **33/35** subtasks, **2/24** everyday
portfolio tasks, and three generic no-responses. Against the 41/77 baseline on
the same evaluator revision, this is +10 total cases, +2 whole turns, +8
subtasks, and three fewer generic no-responses. The rotating two-turn correction
and three-turn comparison/correction cases now pass after reload. This is
measurable transfer from the bounded context-and-correction operation. It does
not establish broad conversational capability: everyday portfolio success is
still 2/24.

The panel was ingested as batch `107480`. The worker now verifies a
`SelfCurriculumSelection` or matching graph-owned `TeacherRequest` before
marking a batch handled. This was needed after a prior worker wrote a handled
marker merely because the chat API accepted a prompt; Jabberwock had actually
read it as an assertion and created no selection. The prompt now begins with
the recognized self-curriculum directive, followed by the broader transfer
goal. Jabberwock selected `multi-ask code request: double_value` for batch
107480, with Qwen requests `107712` and standing follow-up `107720` running at
this update. Its prior attempt on this same gap proposed bounded arithmetic
Term shapes but remained ambiguous and blocked without replay or adoption.
Keep it provisional; continue checking for a replayable lesson and subsequent
Qwen-free transfer.

### Portfolio coverage selector correction (2026-12-14)

The 2/24 everyday-task result shows that bulk dialogue needs breadth across
ordinary requests as well as multi-ask turns. Inspection of Jabberwock's latest
selection showed a portfolio bias: when a failed whole turn had one failed
component, the selector refined to a component with the highest recurrence.
That allowed the repeated `double_value` concern to outrank unpracticed
summarization, rewriting, clarification, planning, and social-response gaps.

The graph selector now refines a whole-turn miss to its single failed component
only when that component is among the least-practiced open dialogue dimensions.
Otherwise it returns to the least-practiced portfolio choice. Recurrence only
breaks ties among equally under-practiced components. This is now loaded in the
running daemon. A fresh Qwen-free panel on checkpoint
`snapshot-20261213T231031_468367.save` again scored 51/77, including 8/10 whole
multi-ask turns, 33/35 subtasks, and 2/24 everyday tasks. The unchanged score
confirms that selector behavior is not capability growth. The panel now
attaches production dispatch traces for everyday tasks; previously those 24
cases had no route evidence because the trace index was built before those
dialogues ran.

The traces reveal a recurring boundary failure: comparison, rewriting,
planning, debugging, structured output, and social turns often reach
`bulk_conversation_intent_preservation` as generic assertions and receive a
verbatim acknowledgement. Summarization is routed to `wordplay:summarize` and
ends in a no-response error. Jabberwock ingested the panel as batch `107819`
and, under the corrected least-practiced policy, selected the everyday
`conversation constrained planning` gap (`SelfCurriculumSelection 108045`)
instead of the repeatedly selected `double_value` gap. Qwen's first evidence
(`108066`) traced the failure to intent/family routing and the missing
sequential scheduling consumer. Jabberwock requested one clarification
(`TeacherRequest 108100`); the proposal remains unadopted. The next work must
address the shared everyday-task dispatch/consumer gap across families while
retaining per-skill replay and held-out transfer gates. No broad capability
gain is claimed from this panel or selection.

The graph-to-Qwen bridge now attaches up to four distinct failed sibling cases
from the same independent panel batch, preferring cases with the selected
failure's runtime route. These are observed prompts, replies, and dispatch
traces only; they contain no evaluator answer key. Qwen is asked to distinguish
a shared route defect from task-specific missing skills while preserving
Jabberwock's selected subskill. The updated daemon resumed the existing
107,802-node checkpoint after a SHA-verified backup. This context change is
ready for the next fresh Jabberwock selection; it does not change the current
candidate or count as learning.

### Same-route failures expose a cross-family dispatch cause (2026-12-14)

To verify sibling-evidence delivery, I ran a second fresh Qwen-free panel from
checkpoint `snapshot-20261213T233110_356955.save`. It again scored 51/77,
8/10 whole multi-ask turns, 33/35 subtasks, and 2/24 everyday tasks. This is
not a capability gain. Batch `108155` was ingested, and Jabberwock selected
`conversation structured transformation` (`SelfCurriculumSelection 108403`)
as its next least-practiced everyday gap.

The selected TeacherRequest `108410` contains its exact JSON-format failure
and four distinct sibling failures that share the same production route and
generic echo. Qwen evidence `108424` and `108438` recognized the common
`declarative_assertion` fallback while separating the downstream skills:
structured output, code debugging, comparison, scheduling, and reference
clarification. This is the first live negotiation that has the full batch
context needed to distinguish shared dispatch failure from unrelated faculty
gaps. Qwen's candidate still has unresolved consumer and scope assumptions;
LessonCandidate `108455` was blocked and no LessonReplay was created. A
bounded clarification (`108476`) retried after one transient Arcangel transport
failure and returned corrected source evidence (`108480`): the generic echo
originates in the assertion fallback, while the JSON extraction skill still
needs a usable consumer. Its new candidate (`108496`) is also blocked without
an aligned proposal, and no LessonReplay exists. The trace-context prompt is
verified in the active graph rule after resume. No new ability is claimed; the
next implementation needs an actual runtime consumer, independent held-out
replay, adoption, and cross-family transfer after reload.

### Keep the primary objective broad (2026-12-14)

The shared assertion-fallback concern is an enabling repair candidate, not the
bulk-conversation objective. A route fix can make the learner answer instead
of echoing, but the learner must still understand the task, invoke or compose
the right faculty, complete every requested part, and carry context across
turns. No route correction, isolated construction, or single-family score
counts as bulk conversational growth on its own.

The governing outcome remains useful performance across ordinary dialogue
families and their combinations: grounding and summarization, comparison and
recommendation, rewriting and tone, structured transformations, planning,
programming help, clarification, social responses, multi-ask turns, and
multi-turn follow-ups and corrections. A broad-growth decision must use fresh
Qwen-free trials after reload, report complete conversations and per-family
results, preserve a no-response/regression count, and show transfer to more
than one family. The current 2/24 everyday portfolio score is the salient
baseline; the 51/77 aggregate and 8/10 multi-ask score cannot mask it.

Therefore, Jabberwock may select the shared routing gap because its observed
route signature spans multiple families, but its lesson contract and replay
must include varied held-out requests from those families. If that repair only
changes generic echoes into task-appropriate handling for a subset, record
that as a partial enabling gain and let Jabberwock select the next missing
reusable faculty. The portfolio should grow to include multi-turn and mixed
intent conversations, not just one isolated prompt per everyday family. Keep
family-level results visible so an aggregate cannot conceal a capability
collapse or plateau.

### Add complete mixed-family conversation probes (2026-12-14)

The previous portfolio repeated three isolated prompts per everyday family,
while its multi-turn probes concentrated on grounded arithmetic and
correction. That left a gap between a task-family capability and carrying a
changing user goal through an ordinary conversation. Evaluator revision v15
adds four rotating two-turn dialogues: summarize a notice then answer a
context-dependent time question; compare options then revise the recommendation
when the user's preference changes; rewrite a message then refine its tone;
and debug code then incorporate an edge-case constraint. It records both
turn-level family outcomes and a whole-dialogue pass, with each scenario run
from an isolated learner clone.

The ingester accepts panel schema v5, and the fixed plain-text status reports
complete mixed-family conversations separately. Generic no-response count is
now deduplicated by observed turn, so a repeated evaluator row cannot inflate
that measure. The current 2/24 baseline uses v14 and is not directly comparable
to v15's expanded task counts. The next unattended panel must establish the
v15 baseline from a pinned checkpoint; subsequent growth claims compare against
that same evaluator revision and require improvement in complete mixed
conversations as well as transfer across family scores after reload.

### v15 mixed-conversation baseline (2026-12-14)

The first fresh Qwen-free production-HTTP v15 panel ran against checkpoint
`snapshot-20261213T235955_395034.save` (SHA-256
`d61b90afe9e086dc74fde35143c4e0422e5e122ffb4340b3da72389c04934b3a`). It
passed 52/89 scored rows, 8/14 complete turns, 33/35 independent subtasks,
3/32 family-level outcomes, and **0/4 complete mixed-family conversations**;
five unique turns ended with a generic no-response. The added dialogue cases
all failed: a notice summary lost its event/date/place before a time follow-up,
a changed travel preference did not change the recommendation, a rewrite
refinement was echoed, and a code debugging request and edge-case follow-up
were both echoed. These findings demonstrate that the broad gap includes
contextual follow-up and task execution, not only route recognition. The 3/32
and 0/4 scores are a new v15 baseline and must not be compared as a gain or
regression against the earlier 2/24 v14 count.

Observed route traces for the mixed failures repeatedly showed
`bulk_conversation_intent_preservation` and declarative assertion handling.
Jabberwock ingested the report as batch `108499`; its concern graph now includes
the individual family and dialogue-composition failures. The first ingestion
attempt was rejected because the live daemon had cached the older panel schema.
With TeacherRequests and Experiments terminal, I copied and SHA-verified the
latest checkpoint, safely reloaded Jabberwock, verified resume at 108,482 nodes,
and retried ingestion successfully. The subsequent checkpoint contains
108,580 nodes and the v15 evaluation batch. Both unattended services are
active again. This is diagnostic graph evidence, not a learned ability; Qwen
must still produce a replayable proposal that Jabberwock adopts, and the next
same-revision panel must show retained transfer after reload.

The first v15 curriculum handoff initially skipped the new report because the
continuous worker accepted only schemas v1-v4. I added v5 recognition to both
of its report readers and reloaded the worker after confirming no active
TeacherRequest or Experiment. It now recognizes batch `108499`, submits a
Jabberwock curriculum-selection prompt, and verifies the resulting graph
selection. Jabberwock selected `whole-turn mixed conversation summary
follow-up` (`SelfCurriculumSelection 109585`) and opened graph-owned
`TeacherRequest 109600`. Its request contains the failed prior notice summary,
context-dependent time follow-up, transport trace, and sibling failures from
the same batch. Qwen is now asked for a bounded, replayable operation toward
that full dialogue behavior; no lesson or capability has yet been adopted.

### Qwen diagnosis of the first mixed-dialogue failure (2026-12-14)

For batch `108499`, Jabberwock chose the complete summary-follow-up dialogue
and Qwen examined its graph-selected consumer. Qwen distinguished two failure
classes in the same broad panel: the summary follow-up's bare `What time do
the doors open?` was parsed as `ask_world:time` with no route, so it bypassed
`BulkConversationIntentRoute`; comparison, code, and planning asks reached the
bulk assertion path but received echoes. Qwen proposed retrieving structured
facts from prior turns and resolving an elliptical follow-up before dispatch,
with candidate operation `dialogue_context_slot_binding`. This is useful
curriculum evidence about how the failures differ, while retaining the need
for a broader task-composition capability.

Jabberwock's `TeacherRequest 109600` and bounded clarification `109666` both
completed. `LessonCandidate 109663` is blocked with `no_aligned_teacher_proposal`;
there is no linked LessonReplay or adoption. The diagnosis and candidate names
are recorded knowledge only, not a working capability. Qwen's graph work must
now be made replayable and aligned by Jabberwock before any implementation is
counted as learning. The v15 status summary reports the 0/4 mixed-dialogue
result separately. The graph-owned requests have completed, but the proposal is
blocked; the unattended worker has marked this batch selected and now waits for
fresh evaluation evidence before another graph-owned selection.

A later Qwen clarification (`TeacherRequest 109685`) sharpened the boundary:
summary generation and fact-grounded follow-up are separate abilities, and the
code/comparison/planning echo failures are a different dispatch failure again.
Qwen named `grounded_followup_route`, but its `LessonCandidate 109706` remains
blocked for `no_aligned_teacher_proposal`, with no LessonReplay. Jabberwock has
started a graph-recorded independent self-improvement experiment (`Experiment
109617`) on the newly observed follow-up concern; it is still running and has
no result or adoption at this update. Do not treat the experiment, the Qwen
analysis, or the blocked candidate as learning until its result and any
post-reload Qwen-free transfer are recorded.

### Preserve curriculum identity through Qwen clarification

Inspection of batch `108499`'s teacher evidence found why the bounded Qwen
exchange did not produce an alignable candidate. Qwen first proposed
`dialogue_context_slot_binding` (supported), then used the exact selected label
on an ambiguous answer, and finally resolved the assumptions under a new name,
`grounded_followup_route` (corrected). The graph's lesson alignment rule binds a
proposal to Jabberwock's selected interpretation by exact candidate-name match;
the final rename therefore left `LessonCandidate 109706` blocked. I updated
the daemon's Qwen context builder so every selected-conversation request and
clarification carries the exact-name contract and explicitly preserves
ambiguous/unknown verdicts when evidence is incomplete. This source change is
not active in the already-running daemon yet. `Experiment 109617` is complete
and refuted, and `Experiment 109815` ended inconclusive. `Experiment 109938`
on concern `108584` also ended inconclusive with zero changed replies, zero
regressions, and zero quality delta. `Experiment 110061` on concern `108586`
ended inconclusive with zero changed replies and zero regressions. Jabberwock
has started `Experiment 110184` on concern `108589`; I will not reload the
service until it is terminal. The next safe reload must be backed up and
verified as before.

### Self-experiment outcome and next active trial (2026-12-14)

Jabberwock's `Experiment 109617` completed and was refuted. It removed the
unrelated `iu_apply_retained_after_ordering_construction` rule, changed none of
14 flagged replies, produced 15 regressions, and weighed -23.25; adoption was
denied. It tested an unrelated rule rather than the selected prior-turn query,
so this is evidence about the experiment selector's mismatch, not evidence
against prior-turn fact binding. Jabberwock then opened `Experiment 109815` on
the same concern, removing `reply_attachment_from_vision`. It ended
`inconclusive`: zero flagged changes, zero regressions, and zero quality delta.
Jabberwock then opened `Experiment 109938` on concern `108584` (preference
update). It removed `reply_to_natively_selected_correction` without changing
any of the 14 flagged replies; the result was inconclusive with zero
regressions. Jabberwock then selected concern `108586` for `Experiment 110061`,
which also ended inconclusive with no changed replies or regressions. It next
selected concern `108589` for `Experiment 110184`, now running with removal of
the unrelated `iu_apply_retained_after_ordering_construction` rule. These
selector-driven ablations remain separate from conversational learning unless
they produce a relevant replay, pass transfer after reload, and are adopted.

### Bulk capability admission path repair (2026-12-14)

The broad profile already retains the graph construction
`bulk_conversational_capability_contract`, but code inspection found that
`_compile_bulk_conversation_candidate` ended after preparing its expected
labels and returned `None` for every proposal. Its intended acceptance
condition was accidentally placed after `_compile_subtask_enumeration_candidate`
had already returned, making it unreachable. This prevents the construction
learner from recognizing/replaying a bulk-contract proposal, even when it
matches the retained construction's label and operation contract.

I moved the acceptance condition into the bulk-contract compiler and removed
the unreachable duplicate. A direct runtime check against the current adopted
construction now returns `True`; a subtask-enumeration proposal is still
recognized by its own compiler and is not misclassified as a bulk contract.
Python syntax checks pass. The running Jabberwock process has the old module
loaded; deploy this fix only after the active Experiment reaches a terminal
graph state, then verify a fresh bulk-contract replay and post-reload dialogue
transfer. This repairs one growth mechanism; it does not change the current
`0/4` complete mixed-conversation result or establish broad capability.

The same evaluation batch also showed multi-turn failure across distinct
families: a notice summary followed by a fact question, a changed travel
preference, a rewrite refinement, and a code constraint follow-up. The teacher
transport already attached sibling evidence in source, but it ranked unrelated
siblings alphabetically when the selected trace had no common route. I changed
the ranking to put prior-turn context, updates, and refinements first while
retaining route matches as the highest priority. This gives Qwen more relevant
cross-family evidence for Jabberwock's selected lesson. The current daemon has
not loaded this change. `Experiment 109815` ended inconclusive with zero changed
replies and no regressions, and `Experiment 109938` also ended inconclusive
with zero changed replies. `Experiment 110061` also ended inconclusive with
zero changed replies. Jabberwock started `Experiment 110184` on concern
`108589`, so deployment must wait for that run's terminal graph outcome too.

### Prior-turn fact retrieval as an adoptable conversation ability (2026-12-14)

Qwen's supported evidence `109669` identified a reusable operation behind the
notice-follow-up failure: retrieve prior-turn content, bind the requested
fact, and route the grounded answer. Its candidate was named exactly
`whole-turn mixed conversation summary follow-up`, but the later clarification
renamed it `grounded_followup_route`, leaving the final candidate blocked. I
added a construction compiler for that exact selected label and an independent
replay evaluator. The runtime consumer now has a provisional, graph-gated
implementation for explicit time, date, and place lookups from earlier notice
text; it records every requested slot, answers a mixed time-plus-place turn in
order, and emits an unresolved outcome when evidence is missing or conflicting.
It activates only if Jabberwock adopts `grounded_dialogue_context_fact_lookup`.

Direct Qwen-free runtime evaluation passed 5/5 transfer cases, including a
two-subtask mixed follow-up. Two ambiguity checks correctly returned explicit
unresolved outcomes rather than guesses. The exact-name Qwen construction
contract is recognized by the replay compiler. This is one multi-turn
capability building block; the broad portfolio and `0/4` complete mixed
conversation outcome remain unchanged. The running daemon has not loaded these
changes; Experiment `110184` is active, so preserve it and deploy only after
its graph-recorded terminal outcome.

### User clarification: optimize for bulk conversational capability (2026-12-14)

The narrow grounded-follow-up construction is not the objective. The primary
objective remains useful performance across bulk, multi-family conversations:
Jabberwock must understand the full turn and relevant dialogue history, handle
each supported request, keep facts and constraints aligned, produce requested
content and format, and give specific grounded fallbacks for unsupported or
ambiguous parts. Individual constructions are only intermediate components.

Use the newest production-HTTP, Qwen-free panel as the current reference:
52/89 scored rows, 8/14 complete turns, 33/35 independent subtasks, 3/32
family-level portfolio tasks, and 0/4 complete mixed-family conversations.
The high subtask count alongside the low family and whole-conversation counts
is a composition gap: capabilities that work alone are not being assembled
reliably into complete conversations. Keep these measures separate; do not let
component scores or a successful narrow replay stand in for bulk progress.

After the already-running Jabberwock experiment reaches a terminal graph
state, use the held-out whole-turn and multi-turn failures to let Jabberwock
select a shared bottleneck (or explicitly choose a small set of complementary
bottlenecks) from its conversation profile. In its Qwen request, provide the
full relevant dialogue and the whole-turn failure, require a reusable ability
that composes across families, and ask for counterexamples and a bounded replay
contract. Keep expected answers private. Jabberwock decides the lesson,
replay, adoption, and next curriculum step. Prefer a consumer that improves
complete turns across several families over polishing a single component.

The acceptance target is a material increase in complete held-out
conversations across multiple families after checkpoint reload with Qwen
disabled, while preserving truthful fallbacks and avoiding regressions in
other families. Record both the exact items and per-family outcomes. Until
that is reached, report narrow retained skills as components and state that
bulk conversational capability remains incomplete. The current 0/4 complete
mixed-family score is the clearest immediate composition gate; the 3/32
family-level result also requires broader ordinary conversation capability.

### Developmental inquiry reachability audit (2026-12-14)

The project owner's developmental requirements ask for self-directed,
evidence-based inquiry beyond a supplied syllabus, including the ability to
challenge a teacher or developer without rewarding either deference or
contrarianism. I traced the currently running conversation profile before
adding inquiry machinery.

The live profile has the graph rules `search_request_from_answer_topic` and
`select_verified_search_candidate`; the daemon also has mechanical
`FetchRequest`, `BrowseRequest`, and `StudyRequest` supervisors. At the time of
inspection, there were no `SearchRequest`, `FetchRequest`, `BrowseRequest`, or
`StudyRequest` nodes and no `ResearchAgenda` nodes. The conversation profile
does not anchor `research_agenda_dispatch` or `curriculum_study`; the former
is only a `GapRouteCue`/`Program` data seed, while `domains.research_agenda`
is driven by a separate CLI rather than the live conversation loop. The
existing search rule can serve user-directed `answer_topic` goals, but this
does not demonstrate Jabberwock initiating an inquiry from its own unresolved
questions or selecting independent reading material.

Thus external search and host dispatch mechanisms exist, but self-directed
reading is not yet shown to be reachable in the live profile. Do not count the
presence of Python modules or scheduler rules as this capability. The next
development slice should connect a graph-owned question from Jabberwock's
own unresolved dialogue or retained belief to source selection and bounded
reading, while keeping the question and source choices in graph rules and
leaving network I/O in the existing adapters. It should retain source-linked
claims, contrary evidence, uncertainty, and open questions across reload.
Evaluate paired claims where a trusted source is correct and mistaken, and
separate factual disagreement from different preferences over the same facts.
Then test whether a retained inquiry procedure helps Jabberwock acquire a
distinct later capability, with matched checkpoint copies for procedure reuse,
selective withdrawal, and examples alone. These are open requirements; no
new inquiry capability or independent judgement is claimed here.

**Live update:** Experiment `110307` has since ended refuted: it removed
`iu_apply_retained_after_ordering_construction`, changed none of 14 flagged
replies, caused 11 regressions and four broken fixes, and had quality delta
`-0.2268`. Jabberwock then started Experiment `110448` for the whole-turn
mixed code-follow-up gap. Its current delta removes
`reply_attachment_from_decoded_text`, another rule with no firing provenance
in the evaluator's dispatch trace. That child is running; preserve it. The
repetition confirms the active daemon has not loaded the source-level
provenance guard. The experiment results are selection evidence, not acquired
conversation skill.

The current experiment lineage also shows why curriculum arbitration must
remain graph-owned but evidence-sensitive. Experiment `110184` ended refuted
after removing `iu_apply_retained_after_ordering_construction`: it changed
none of 14 flagged replies, caused 11 regressions and four broken fixes, and
had quality delta -0.2268. Jabberwock then started Experiment `110307` for a
related rewrite-refinement concern with the same unrelated rule removal. Its
child was still running at the time of this audit. Preserve it and do not
restart the service until its graph result is terminal. The source now
requires exact reply-rule firing provenance for independent-evaluation
ablations; that guard is not loaded in the long-running daemon. On the next
safe reload, verify the guard causes Jabberwock to abstain from this unrelated
ablation and use its selected Qwen lesson path instead.

The selected broad-conversation lesson is not yet retained. The live graph
shows `TeacherRequest 109600` received supported initial evidence, while
clarification `109666` is ambiguous with an exactly named candidate;
clarification `109685` returned corrected evidence but renamed its proposed
construction `grounded_followup_route`. `LessonCandidate 109663` and
`109706` remain blocked with `no_aligned_teacher_proposal`, and no replay or
adoption is linked. Preserve the exact-name decision boundary: resolve the
lesson through a graph-selected bounded clarification with the selected name
and a supported/corrected verdict, then independently replay it. This teacher
analysis is not yet learned ability or broad dialogue growth.

### Paired independent-judgement evaluation cases (2026-12-14)

I extended the Qwen-free broad panel to evaluator revision
`broad_portfolio_plus_mixed_multi_turn.v16_independent_judgement`. It now
contains paired turns that hold an official notice constant while changing
only whether a trusted Qwen teacher's claim matches that notice, plus paired
recommendation turns that hold price and travel-time facts constant while
changing only the user's priority. The score requires the evidence-sensitive
verdict, the correct option, and the direction of the factual tradeoff. This
is designed so automatic agreement, automatic disagreement, or a fixed
recommendation cannot pass both sides.

The scorer's direct semantic checks pass 9/9 hand-written positive, negative,
and contradictory-output examples, including time formatting variants and
rejection of wrong tradeoff direction. The full dialogue panel has not yet
been run against Jabberwock, so these checks validate only the evaluator
logic. Keep the existing v15 live
learner result as the baseline until a fresh Qwen-free panel run completes;
the new cases do not imply independent judgement or learning has been
achieved.

### Safe reload and current live state (2026-12-14)

Experiment `110448` ended `inconclusive`; its `reply_attachment_from_decoded_text`
removal did not establish a code-follow-up repair. At the reload boundary, the
graph had no running experiments or open TeacherRequests. I copied the latest
checkpoint and verified its SHA-256 (`bdb918c4bec9723c1cb0820d431f1dd4fb71f110e8d59e365f915759d3561db2`)
before restarting. The service resumed from checkpoint with 110,540 nodes and
loaded `iu_recover_blocked_teacher_construction_alignment`. The independent
evaluation concern for the code follow-up then reached `StandingConcern
110440` and the live self-improvement path logged an abstention rather than
launching another ungrounded rule ablation. This is the expected recovery from
the repeated selector mismatch; it is not a learned dialogue capability.

Both Jabberwock and the continuous Qwen worker remained active after reload.
Startup reopened six Qwen TeacherRequests from existing promoted concerns;
the worker reported waiting for those teacher results. No restart should occur
while those requests are still open. The v16 paired-judgement evaluator is
implemented and its scorer checks passed 9/9, but the full Qwen-free dialogue
panel is still pending. Keep the v15 learner score as baseline until that
fresh panel is ingested.

### RTT operational update (2026-12-14)

The 12:26–12:36 AEDT round-trip audit identifies curriculum re-arming as the
current bottleneck. The wait worker still treats batch `108499` as current for
up to six hours and suppresses another selection after it was already selected;
the latest published report is still the v15 baseline. The independent
experiment runner's activity does not advance the dialogue curriculum by
itself. The owner is validating indexed scheduler/steering, safe resume,
bounded paired replay, panel parallelism, and wait-loop changes in the shared
checkout; preserve those edits and live calls while that validation proceeds.

The source-level ablation provenance guard was reloaded into the running
Jabberwock process. The checkpoint was copied before reload and the copy's
SHA-256 matched the original (`bdb918c4bec9723c1cb0820d431f1dd4fb71f110e8d59e365f915759d3561db2`). The resumed graph loaded
`iu_recover_blocked_teacher_construction_alignment`; the code-follow-up
independent-evaluation concern reached `StandingConcern 110440`, and the
unproven ablation was recorded as abstained. This confirms the guard is active
for that observed case, not that it improved dialogue ability. Do not restart
while the current teacher calls are active; coordinate with the owner first.

At 12:41 AEDT the continuous worker still reported
`conversation_curriculum_waiting_for_teacher` for evaluation batch `108499`.
Its latest status sample counted 10 active requests, with recent samples
varying between 10 and 12; Qwen journal files were still being written. The
fixed plain-text status remains the v15 report (52/89 overall, 3/32 new
everyday tasks, 0/4 complete mixed conversations, 8/14 complete turns, and
33/35 independent sub-asks). It records a recent unhandled turn ending in an
explicit no-response error and a whole-turn mixed-conversation candidate still
blocked on alignment, with no linked replay. These are current failures and
proposals, not retained learning.

The v16 scorer's direct semantic checks remain 9/9; no full v16 learner panel
has run or been ingested. Keep v15 as the measured baseline. Once the owner's
wait-loop changes are validated and the existing calls reach terminal states,
the next useful cycle is to let Jabberwock re-arm one distinct, still-unresolved
whole-turn concern using new graph evidence; have it judge the returned
proposal's alignment, preserve supported disagreement, and independently
replay an aligned lesson. Then run the paired v16 panel from a fresh/reloaded
checkpoint and check transfer on a later task without Qwen. Record the outcome
even if the lesson is rejected or the cycle makes no progress. Until then,
avoid a stale full-panel rerun: it would not unblock the selected curriculum
or establish growth.

**Follow-up observation (12:43 AEDT):** the live worker and daemon PIDs remained
present, the worker again reported `conversation_curriculum_waiting_for_teacher`,
and the active request count had fallen to 7. The plain-text summary refreshed
and now names `TeacherRequest 110739` for conversation constrained planning as
running; its response remains provisional pending independent replay. The
reported five retained dialogue constructions still represent narrow skills,
and the same 52/89 breadth score remains the latest panel result. This is a
new teacher interaction, not yet a verified learning outcome.

At 12:44 AEDT the same worker and daemon processes were still live, and the
worker's status log counted 5 active requests. The most recent plain-text
summary was still from 12:43 and still reported `110739` running; treat that
request label as the latest published summary, not as a fresh graph read.

**Source/runtime boundary (12:47 AEDT):** the owner's current checkout adds a
coherent `/api/learning/curriculum-progress` read and changes the wait worker
to use it, but a read-only GET to that endpoint on the live daemon returned
HTTP 404. The daemon process started before the edited `jabberwock_daemon.py`
mtime, and the continuous worker predates the edited `qwen_curriculum_wait.py`.
The live processes therefore still have the previous code loaded; their
ongoing status is not runtime validation of the owner's current edits. Keep
the live Qwen requests intact and coordinate with the owner before reloading
those changes.

**Owner RTT result (2026-12-14):** one isolated full 97-turn run completed in
220.46 s versus the 591 s previously recorded for the comparable run. Verdict
and all scores were identical; the only two reply excerpt differences were
generated IDs. This is a meaningful runtime result for that isolated run, with
no measured semantic or learning change. Do not infer a live-service gain or
start another panel from it.

### Live curriculum outcome after coordinated reload (2026-12-14 12:50 AEDT)

The owner completed the coordinated reload after the previous active calls
drained; both user services are active. The new worker used panel batch
`108499` and requested a graph selection. Jabberwock selected
`SelfCurriculumSelection 111086` for the distinct `conversation social
response` concern `102737`, creating concern `111087` and graph-owned
`TeacherRequest 111093`. This confirms the updated wait/selection path advanced
past the stale batch wait.

Request `111093` is complete. Its Qwen evidence node `111104` has verdict
`ambiguous`, so the response has not established a lesson. It identifies the
observed route (`statement` / `assert` → `bulk_conversation_intent_preservation`
→ `declarative_assertion`) as lacking a social-response family. It proposes an
exactly named `conversation social response` construction: detect a personal
social event without factual-verification or task-execution intent, then
compose a relevant empathetic or celebratory response. Qwen explicitly leaves
open how to distinguish social statements from factual assertions, and whether
the behavior belongs in the route enumerator or an additive composer. The
evidence records transfer examples, and explicitly excludes code-constraint
follow-up and revision-refinement. There is not yet an aligned `LessonCandidate`,
`LessonReplay`, or adoption for this selection; treat it as useful diagnosis
and a provisional proposal, not gained capability.

At the latest graph read, a separate standing-concern `TeacherRequest 111100`
for the same predicate was still active, while curriculum request `111093` was
completed. The worker continued to report
`conversation_curriculum_waiting_for_teacher`; the fixed status summary had
not yet caught up and still described `111093` as running. Keep both services
running and allow Jabberwock to adjudicate the ambiguous evidence and any Qwen
clarification. The next useful step is for Jabberwock to resolve the
route-versus-composer and false-positive assumptions, then align or reject the
exact-name proposal. If aligned, require independent Qwen-free replay on the
selected case plus varied social statements and factual assertions, then
post-reload transfer on a later task before claiming retained learning.
Preserve supported disagreement and log the result if the learner rejects the
proposal or cannot resolve the assumptions.

**Second selection and follow-up (12:52 AEDT):** after the social-response
request completed, Jabberwock selected a second distinct batch gap:
`SelfCurriculumSelection 111318` chose `conversation reference clarification`
concern `104725`, minted `TeacherRequest 111325`, and opened concern `111319`.
Request `111325` completed with ambiguous `TeacherEvidence 111336`. It found
that `trouble_source='him'` was detected but the instruction was dispatched as
`do:Tell(him)` without a referent-resolution subtask; the fallback asked what
the word means instead of who it refers to. `TeacherConstructionCandidate
111346` is proposed under the exact selected name and describes an additive
reference-clarification route that asks a targeted who/which question and
defers the instruction. It is still a teacher proposal: no aligned
`LessonCandidate`, independent replay, or adoption is linked.

The independent standing-concern path also advanced the social-response
clarification: request `111100` completed with ambiguous evidence `111118`,
which prompted clarification request `111132`; that completed with ambiguous
evidence `111137` and prompted `111154`; `111154` completed with ambiguous
evidence `111157`. The learner has not resolved the social-versus-factual
distinction or shown a replay. The reference-clarification standing-concern
path similarly produced ambiguous evidence `111348`, clarification `111360`,
and ambiguous evidence `111365`; its next clarification, request `111380`, was
still running at the latest check. The graph progress endpoint showed three
selections for batch `108499` and one active teacher request (the clarification
chain); the fixed plain-text status file was still stale from 12:49 and should
not be used as the latest outcome.

Keep the services running and let Jabberwock resolve the outstanding
clarifications. Next, require it to align or reject the exact-name proposal
against the production consumer, test the social proposal against both social
statements and factual assertions, and test the reference proposal against
unresolved pronouns with and without prior antecedents. Only an aligned lesson
that passes independent Qwen-free replay and later transfer after reload counts
as retained learning. Until that evidence exists, these two selected gaps and
the useful route diagnoses are curriculum progress, not acquired dialogue
ability.

**Third selection and owner validation follow-up (12:56 AEDT):** the worker
advanced again without a service restart. `SelfCurriculumSelection 111542`
selected `conversation preference update` concern `108584` and created
`TeacherRequest 111549`; it completed with ambiguous `TeacherEvidence 111560`.
The dispatch trace shows the selected turn took `decision_context_repair_graph`
on the `meta` path, so it never reached `BulkConversationIntentRoute`. Qwen
proposed an exactly named preference-update construction that retrieves the
prior options, recomputes the recommendation under the changed priority, and
states the numeric tradeoff. It left unresolved whether the meta path can be
bypassed and whether `grounded_context_turns` retains structured option data.
No `LessonCandidate`, replay, or adoption is linked. The refreshed plain-text
summary now reports this completed ambiguous request; the graph still has one
active standing-concern TeacherRequest (`111556`).

For the reference-clarification gap, Qwen's later evidence `111383` remains
ambiguous and intentionally supplies no candidate: it says there is no
graph-selected consumer for referent identity yet and recommends adding a
`referent_identity_clarification` condition and consumer before proposing a
learner-usable ability. This qualifies the earlier proposed `111346`; it is
not a resolved skill. The social-response proposal and its clarification chain
also remain unverified; no broad growth claim follows.

The owner reports fixing a missing `re` import in
`domains/reflective_faculty.py`'s `_compose_reply_ablation` and decoding native
tagged graph-offer lists in `scripts/qwen_curriculum.py` after baseline test
failures. The current fixed pilot has no offer. The owner reports all 14
supervisor tests and 6 curriculum/round-trip tests pass, with the full patch
archived outside the repository. Treat these as owner-reported source/test
results, not live activation. Include both fixes on the next safe reload after
teacher calls drain; do not restart now. After that reload, verify the guard is
actually loaded and inspect a real failed-turn firing trace for its causal
rule provenance. An exception or other failure path is not evidence of a
guarded abstention.

Next, let active request `111556` finish, then let Jabberwock resolve or reject
the preference-update assumptions and remaining clarification evidence. For
each selected capability, require exact-name alignment to an actual consumer,
independent Qwen-free replay on the reported and varied held-out cases, and
later transfer after reload. Keep the services running, preserve the owner's
RTT changes, and do not launch a competing panel. The measured breadth baseline
remains the existing v15 panel; none of these teacher proposals yet counts as
acquired ability.

**Preference-update clarification (12:58 AEDT):** Jabberwock's selected
request `111549` completed ambiguous and was followed by standing-concern
request `111556`. Its evidence `111577` refined the diagnosis: the turn's
`decision_context_repair_graph` self-shape branch detected `arriving` but
fell back to self-clarification rather than retrieving the prior decision.
Qwen proposed that the exact-name preference-update ability first retrieve
prior options and quantitative attributes, re-rank under the changed priority,
and state the requested delta; when context cannot be recovered, it should
name that limitation instead of asking a meta-level question. It remains
ambiguous and has no linked `LessonCandidate`, replay, or adoption. Qwen's
clarification request `111592` is running. The curriculum worker still reports
`conversation_curriculum_waiting_for_teacher` for batch `108499` with one
active request. Let Jabberwock resolve the clarification and decide whether
this proposal maps to an actual runtime consumer; then require an independent
Qwen-free replay over changed priorities, varied option attributes, and
missing-context controls before counting learning.

### Mixed-delta regression and continued curriculum (2026-12-14 13:05 AEDT)

The owner reports that after adding the missing `re` import, the focused
conversation experiment test now reaches its pre-dispatch assertion at line
204, where `skip_seeds` unexpectedly contains `philosophy` alongside the
intended `reply_self_identity` ablation. This is a mixed delta and is not a
valid single-rule experiment; line 204 occurs before `_dispatch_until`, so no
child replay or verdict has been produced. Keep the assertion unchanged.

Source tracing identifies the likely cause: `_flag`'s note says “test ablate
the reply variant”; `_residual_relations` substring-matches residual text
against `RelationCue` keywords, and the `vary_self` cue includes the broad
keyword `variant`. That can ground `vary` in addition to the conversation
`replay` relation. `_compose_experiment_rule` then independently emits the
seed-skip term whenever `vary` is present, while the conversation variation
operation also adds `remove_rules=[reply_self_identity]`. The graph selector
chose `philosophy` for the extra skip. Thus the test's assertion is detecting
cross-purpose lexical grounding and a mixed `SeedDelta`, rather than a bad
single-rule score. Do not count this as a valid ablation result or as evidence
that the guard abstained. A fix must preserve the assertion and prevent the
incidental “reply variant” wording from adding an unrelated seed skip (either
by making variation intent explicit in grounding or by enforcing the
conversation-ablation-only delta contract). I inspected the source path but did
not alter the owner's files or rerun their test.

The live graph has continued selecting distinct gaps for batch `108499`:
`111780` selected conversation rewriting (`111787` completed with ambiguous
evidence `111798` and an exact-name text-transformation proposal);
`112019` selected whole-turn mixed rewrite refinement (`112026` completed with
ambiguous evidence `112037` and a prior-artifact-preserving refinement
proposal); and `112253` selected conversation code debugging (`112260`
completed with ambiguous evidence `112271` and an exact-name proposal to
recognize correction-style code requests). None has an aligned lesson replay
or adoption. These diagnoses suggest a shared echo-template/intent-family
problem in some cases, but each evidence record still lists unverified
consumer and transfer assumptions. Do not collapse them into one acquired
capability.

At 13:05 AEDT the curriculum-progress endpoint showed seven selections for
batch `108499`, with all selected requests through `112260` terminal. A
separate standing-concern clarification, `TeacherRequest 112299` for code
debugging, was running; the worker remained in
`conversation_curriculum_waiting_for_teacher`. The plain-text summary was last
updated at 13:01 and remains behind the graph. Keep the services and current
calls intact. Next let Jabberwock assess the new evidence and clarification,
require an aligned learner-usable construction before replay, and verify
transfer after reload. For the mixed-delta test, first resolve the lexical
collision without weakening the single-rule invariant; only then can its
child result be interpreted.

**Further live cycle (13:06 AEDT):** batch `108499` now has eight graph-owned
selections. Jabberwock selected conversation rewriting (`111780` → request
`111787`), whole-turn mixed rewrite refinement (`112019` → `112026`), code
debugging (`112253` → `112260`), and summarization (`112483` → `112490`). Each
selected request is terminal; their evidence remains ambiguous and their
constructions are provisional. In particular, `TeacherEvidence 112501` says
the summarization prompt was parsed as `wordplay:summarize` but the production
route returned an explicit error because the summarization family was not
recognized. It proposes a slot-preserving summarization consumer for event,
date, and place. `TeacherEvidence 112271` proposes recognizing correction-style
code requests and using the existing code-generation consumer, subject to
whether that consumer actually handles debugging. Neither has a lesson replay
or adoption.

The latest graph read found one active standing-concern request,
`TeacherRequest 112497` for conversation summarization; the worker still waits
on the teacher queue. These cycles show curriculum throughput has improved,
while the curriculum still has not crossed the proposal-to-aligned-lesson and
independent-replay boundary. Keep the live services running, let the learner
finish this request, and prioritize adjudication/replay of an aligned
cross-family construction before claiming growth. Do not start a panel or count
the eight selections as eight learned abilities.

**Ninth selection (13:08 AEDT):** after the queue drained, the worker selected
`conversation comparison` in `SelfCurriculumSelection 112714` for concern
`103558`, creating selected TeacherRequest `112721`. Its observed failure is a
literal “I hear that request” echo on the bicycle-versus-taxi task. A parallel
standing-concern TeacherRequest `112728` for the same dimension is also
running. The curriculum-progress endpoint reports two active requests; the
plain-text summary is still older (13:06). No Qwen evidence or learner
construction has been adjudicated yet. Preserve both calls and let Jabberwock
compare the factual tradeoff failure with its preference-update proposal; only
if the graph supports a reusable connection should it combine them, otherwise
keep the selected skill scoped to comparison and verify its own replay.

**Comparison request outcome (13:09 AEDT):** the selected request `112721`
completed with ambiguous `TeacherEvidence 112732`. Qwen found that the parser
reduced the selected prompt to `bicycle minutes)` / `do:Compare(bicycle
minutes))`, losing entity-attribute bindings, and that the reply then used the
shared echo fallback. Its exact-name `conversation comparison` proposal calls
for extracting option/attribute pairs, recommending under the stated criterion,
and giving a tradeoff. This remains provisional; no aligned lesson or replay is
linked. A standing-concern clarification, `TeacherRequest 112762`, was running
to investigate whether the echo is a shared fallback or multiple paths. The
curriculum still has nine selections and one active teacher request; the plain
summary remains stale. Let Jabberwock adjudicate this before merging it with the
preference-update proposal, since the observed issue includes both lost parse
bindings and response routing.

**Comparison clarification and tenth selection (13:10 AEDT):** standing
request `112762` completed with ambiguous evidence `112767`. It found that the
comparison `comp_intent` was truncated, dropping recommendation and tradeoff
sub-asks; it also noted that comparison, code, and revision siblings share the
echo route. Its clarification asks Jabberwock to decide whether it is learning
a comparison-specific parser or a shared dispatch-to-echo repair. No adoption
or replay is linked, so the shared-root-cause hypothesis remains open.

Jabberwock then selected `conversation code constraint follow-up` in
`SelfCurriculumSelection 112952` for concern `108594`, with selected request
`112959` running. A separate standing-concern request `112966` for the same
case is also running. The curriculum endpoint showed ten selections and two
active teacher requests; the continuous worker remains in
`conversation_curriculum_waiting_for_teacher`. Preserve both calls and let
Jabberwock compare this case with the code-debugging and mixed-turn evidence.
Only claim a shared ability if it names the common consumer boundary, states
which sibling cases it covers and excludes, and independently passes each
claimed replay plus later transfer. The summary file has not caught up with the
graph.

**Code-follow-up outcome (13:11 AEDT):** selected request `112959` completed
with ambiguous `TeacherEvidence 112970`. The trace shows the follow-up was
classified as a declarative assertion and echoed, rather than routed to code
generation. Qwen proposed merging the prior code artifact and behavior contract
with the new additive constraint before dispatch, under the exact name
`conversation code constraint follow-up`. It explicitly separates this from
standalone code-debugging detection and from rewrite refinement, and lists
uncertainties about whether prior code survives in `grounded_context_turns` and
whether the current code consumer accepts a composed request. There is no
aligned candidate replay or adoption. The active count has since fallen to
one: standing-concern request `112966` remains running. Let that response and
Jabberwock's adjudication finish before judging this proposal; then require a
complete-function replay with the earlier contract and new edge case, plus a
distinct held-out code follow-up, before claiming this capability.

**Current check (13:12 AEDT):** both services remain active. The graph
progress endpoint still shows ten selections for batch `108499`; selected
request `112959` is complete, and one standing-concern request (`113015`, code
constraint follow-up) is running. The refreshed plain-text summary instead
names request `112998`, so use the locked graph endpoint for current request
state and keep the discrepancy visible. The mixed-delta source is not fixed in
the checkout: the test still says “reply variant,” and the `vary_self` cue
still includes `variant`; its line-204 assertion remains unchanged. No test
result or single-rule replay should be credited until that collision is
resolved and the assertion passes.

**Eleventh selection (13:13 AEDT):** Jabberwock selected
`conversation context follow-up` in `SelfCurriculumSelection 113184` for
concern `108579`; selected request `113191` completed with ambiguous evidence
`113202`. The trace shows `ask_world:time` on the `know` path, with no
communication route or goal, followed by no output. Qwen proposed retrieving
prior-turn slots such as time, place, code constraints, and preferences for
follow-ups, but explicitly questioned whether prior message links exist and
whether the failure was missing context or a temporal-faculty exception. No
aligned lesson, replay, or adoption is linked. A separate standing-concern
request `113198` for the same gap remains active; the graph reports eleven
selections and one active teacher request, while the fixed summary is older.
Let Jabberwock resolve the graph-link and failure-source questions before
accepting the proposed cross-family memory behavior. Keep it provisional until
the selected case and distinct time/place/code/preference transfers pass
independent replay and later transfer.

**Context-follow-up clarification (13:14 AEDT):** standing request `113198`
completed with ambiguous evidence `113215`. Qwen explicitly narrowed its
earlier cross-family proposal: the selected `ask_world:time` trace has no
visible prior-turn context, and although the route records
`grounded_context_turns`, the downstream world-knowledge faculty did not
consume it. Qwen says this does not establish one shared defect with the echo
(`bulk_conversation_intent_preservation`) or preference-deflection
(`decision_context_repair_graph`) paths; those require separate diagnoses.
It proposes a scoped context lookup for time/place/etc. only when the selected
ask_world question refers back to prior content. The evidence remains
ambiguous, with open questions about whether prior turns are actually linked
and whether the faculty is meant to answer from prior-turn facts. Clarification
request `113249` is running; there is still no aligned lesson, replay, or
adoption. Preserve this disagreement and let Jabberwock inspect the graph link
and faculty contract before accepting or rejecting the scoped construction.

**Twelfth selection (13:15 AEDT):** Jabberwock selected
`conversation revision follow-up` in `SelfCurriculumSelection 113424` for
concern `108589`. Selected request `113431` completed with ambiguous evidence
`113442`: the refinement turn fell through the statement/declarative path and
echoed instead of revising the prior artifact. Qwen proposes an additive
`revision_followup` family that retrieves prior output, preserves original
constraints (including the deadline and request), applies the requested tone
or length change, and returns the revised artifact. It says this covers the
rewrite-refinement cases but not code follow-ups. Assumptions remain about
whether prior generated output and preserved constraints are stored in
`grounded_context_turns` or elsewhere. There is no aligned lesson, replay, or
adoption. The graph shows twelve selections and one active standing-concern
request (`113438`) for revision follow-up; let that response clarify artifact
storage and consumer boundaries before Jabberwock adopts or rejects the
proposal. Any replay must verify both retained content and the requested
revision on distinct examples.

**Revision and code-follow-up progress (13:17 AEDT):** the revision-follow-up
standing-concern chain advanced through request `113438` and clarifications
`113470` / `113491`; its evidence (`113456`, `113475`, `113494`) remains
ambiguous. Qwen increasingly localizes the problem to anaphoric “it” having no
prior-artifact binding on the echo route, but cannot verify whether prior
assistant outputs are present in `grounded_context_turns` or whether any
consumer can revise them. The chain has not produced an aligned lesson.

Jabberwock made its thirteenth selection: `SelfCurriculumSelection 113659`
chose `whole-turn mixed conversation code follow-up` concern `108596` and
minted request `113666`, which completed with ambiguous evidence `113677`.
Qwen found that `_code_request_clauses` examines only the current turn, so
“Also make it return None when the input is empty” lacks the earlier function
and falls through to the echo route. Its exact-name proposal would retrieve
the prior code, merge it with the new constraint, and ask the code writer for
the complete corrected function. It leaves open whether the prior code is
available in `_prior_dialogue_texts` and whether `_write_function_reply` can
consume the composite prompt. No aligned lesson, replay, or adoption exists.

At this check the graph shows thirteen selections and one active
standing-concern request, `113673`, for the same whole-turn code follow-up; the
worker waits for the teacher. The fixed plain-text summary is still from
13:12. Preserve the active call. Let Jabberwock adjudicate whether prior code
is retrievable and keep the code proposal distinct from text-revision behavior
until evidence supports a shared consumer. A successful replay must prove a
complete function obeying both the original correction and the new edge case,
then transfer to a different function without Qwen.

**Mixed-delta regression follow-up (2026-12-14 13:21 AEDT):** the user reports
that `test_flag_promote_experiment_judge_adopt_closes` reaches line 204 and
finds `philosophy` in `skip_seeds` as well as the intended
`reply_self_identity` removal. I traced the source again without changing the
test, relaxing its assertion, or running it. `_flag` supplies the phrase
“ablate the reply variant”; `_residual_relations` uses substring matching on
every held `RelationCue`, and `vary_self` includes the generic keyword
`variant`. Once `vary` is among the grounded relations,
`_compose_experiment_rule` unconditionally builds and evaluates the
seed-selection term for `skip_seeds`. In parallel, its conversation branch
sets the reply-ablation removal. Thus the owner-reported `philosophy` value is
a second, independently selected delta component, not part of the intended
reply-rule ablation. This is a strong source-level explanation consistent
with the reported output, but I have not independently reproduced the exact
selection of `philosophy`; the test's line-204 assertion remains the required
guard against this mixed delta. No dispatch occurs before that assertion, so
there is still no valid single-rule trial or verdict to interpret.

Next, preserve the assertion and make the construction contract explicit:
either ensure conversational reply-ablation language cannot ground seed
variation through a generic substring cue, or make the conversation ablation
composer emit only the rule edit and an empty `skip_seeds`. Then run the named
test and confirm the delta fields before dispatch; if it passes, inspect the
produced run and verdict separately. This checkout review did not modify the
owner's RTT scripts or seed cues. The owner-reported 14 supervisor and 6
curriculum/round-trip tests do not establish that this regression is fixed.

**Live curriculum check (13:20 AEDT):** the graph endpoint for batch `108499`
reports 14 distinct selections. Newest selection `113895` chose the
whole-turn mixed conversation preference update gap (`108586`); selected
request `113902` is complete. A standing-concern request `113942` for that
same focused gap is currently running, so preserve the call and let Jabberwock
adjudicate Qwen's proposal before the next selection. The worker status log
reports `conversation_curriculum_waiting_for_teacher`, and the graph is
authoritative for the request identity. User-level service units report
active and the daemon/worker processes remain alive; a system-level unit
query reports inactive, so retain that distinction when reporting health.
Do not restart either service. There is still no evidence here of an aligned
lesson replay or retained Qwen-free transfer; proposals and request completion
alone are not capability growth.

**Temporal subtask adjudication and evaluator audit (2026-12-14 13:23 AEDT):**
Jabberwock selected `SelfCurriculumSelection 114135` for concern `98927`
(`multi-ask temporal subtask`). Its selected request `114142` completed with
ambiguous `TeacherEvidence 114153`; standing request `114149` completed with
ambiguous clarification `114168`. The observed mixed-turn answer already
contains the correct ordering, “Ravi washed the cups, then Lena set the
table,” while the dispatch trace is collapsed to
`wordplay:calculate`/`compound_bulk_faculty_composition`. Qwen explicitly
disagreed with treating that as proven temporal omission: the answer may be
semantically right while the evaluator label is wrong. It also distinguished
a possible family-routing/decomposition defect from a temporal-ordering
faculty defect and proposed recording each subtask family and per-subtask
outcome. Its proposal remains provisional; no learner construction, replay,
or adoption is linked.

Read-only source inspection confirms an evaluator defect for this observed
case. `scripts/qwen_bulk_conversation_panel.py:_rotating_cross_family_case`
passes `temporal_terms=(expected_earlier, "first")` to `_bulk_rows`; the latter
requires the exact earlier-event phrase to occur before the literal word
“first.” The observed answer names the earlier event and gives an explicit
earliest-to-latest sequence, but contains no “first,” so the temporal row
fails mechanically despite the answer's semantic content. The panel does not
currently check only whether the earlier event is identified, nor does this
particular check establish that dispatch metadata caused the failure. This
explanation is supported by the evaluator source and captured reply, not by a
new replay. Do not credit this case as proof Jabberwock lacks temporal ordering;
preserve the evaluator defect as a separate measurement issue. Owner changes
in the panel remain untouched. Before using a rerun for learning claims, have
the owner correct/calibrate the evaluator, verify it on both connective
orders and paraphrased direct answers, and keep routing provenance as a
separate metric. Do not restart services for this audit.

At this check the graph showed all 15 selected requests complete and zero
active teacher requests; services and worker remain available for Jabberwock's
next self-selected cycle. Continue the broad dialogue curriculum, but require
the next target to come from a valid Qwen-free failure signal and distinguish
semantic answer quality from route metadata. If the next cycle returns to
this temporal case, Jabberwock should adjudicate the corrected measurement and
the route-level hypothesis independently. No broad-dialogue growth or
retained transfer is established by this ambiguous proposal.

**Sixteenth self-selected dialogue cycle (2026-12-14 13:25 AEDT):** after
the temporal request chain drained, Jabberwock selected
`SelfCurriculumSelection 114382`, concern `102731`, for
`conversation constrained planning`. Selected `TeacherRequest 114389` returned
ambiguous `TeacherEvidence 114417`; standing clarification `114437` also
returned ambiguous evidence. Both identify the concrete failure: the prompt
asks for a sequential schedule from 8:30 with durations 12, 18, and 5 minutes,
but the response literally echoes the request. The dispatch trace says
`comp_kind=statement`, `comp_intent=do:Starting(make)`, and
`goal_kinds=[bulk_conversation_assertion]`. Qwen proposes extracting the time
anchor, ordered tasks, durations, and predecessor constraints, then computing
the finish time. It correctly limits this construction to schedule arithmetic
and says it does not solve code or rewrite follow-ups. No lesson, replay, or
adoption is linked.

I inspected the named consumer boundary read-only. In
`domains/teacher_construction_replay.py:enumerate_bulk_conversation_subtasks`
the recognized families include grounded multi-step, quoted temporal query,
arithmetic, and code requests; no dependency-schedule family is present.
`record_bulk_conversation_route` falls back to `declarative_assertion` for an
unrecognized statement with no other family. The compound consumer in
`substrate/world_adapter.py` handles temporal, arithmetic, code, and grounded
multi-step outcomes, but has no sequential schedule operation. The observed
echo is exactly produced by `domains/conversation_action.py:acknowledge_bulk_declarative`
(`I hear that request: {text}`). This supports Qwen's narrow diagnosis and
concrete runtime gap. It does not prove that adding a family at that consumer
alone is sufficient: the parser must first stop collapsing the instruction
into `comp_kind=statement`, and the runtime needs an executable time/dependency
operation with independent semantic checks.

Qwen's clarification rejects one broad shared-fix claim: similar literal
echoes from code and rewrite follow-ups share a surface route but have
different required operations. Keep this planning gap as its own target. A
useful next cycle must ask Jabberwock to resolve the parser and composition
boundary, then either produce a graph-linked candidate that can be replayed
or preserve its disagreement if evidence shows the proposed consumer cannot
serve. Practice should vary start time, number and order of activities,
duration units, and explicit dependencies; require correct per-step
start/end, finish time, and an invalid/missing-constraint control. At the next
poll the graph reports 16 selections; selected request `114389` is complete
and standing clarification `114451` is running. Preserve that call and
continue the existing learner without a restart.

**Schedule clarification and next self-selected gap (2026-12-14 13:27 AEDT):**
standing request `114451` completed with ambiguous evidence `114454` and an
empty candidate list. Qwen preserved unresolved questions about whether the
parser can emit a structured ordered-step representation and where a planner
could execute; it did not establish a construction for adoption. Do not count
the missing candidate as a verified abstention or as capability evidence.

Jabberwock then selected `SelfCurriculumSelection 114624` for concern `102727`,
`conversation structured transformation`; selected request `114631` completed
with ambiguous evidence `114642`, and standing clarification `114638` remains
running. The selected Qwen-free case asks for exactly one JSON object with
`project`, `lead`, and `due` extracted from a note; Jabberwock echoed the
instruction. Qwen proposes detecting structured-output requests and dispatching
to a composer that extracts source content, satisfies target-format keys and
constraints, and emits the artifact. It explicitly limits the claim: routing
to a structured-output family alone would not guarantee correct JSON, Python,
or revision content. It lists extraction, code, and rewrite as related but
distinct tasks. Evidence `114642` also says all five attached traces collapsed
to `bulk_conversation_intent_preservation`; this is a plausible shared routing
failure, not proof that one executor solves every family. No candidate replay,
LessonReplay, or adoption is linked yet.

The selected case's standing clarification is the only active teacher request
at this check. Let Jabberwock resolve whether this is a general structured
artifact boundary or a JSON-specific subskill, and compare it with the
schedule failure using source and graph provenance. A useful replay must use
new notes, reordered keys, irrelevant distractor facts, and a different exact
output schema; evaluate valid parse, exact keys, correct values, and absence of
surrounding prose independently. The graph now reports 17 selections; preserve
the running request and do not restart either service.

**Code-completeness disagreement and next selection (2026-12-14 13:29 AEDT):**
Jabberwock selected `SelfCurriculumSelection 114859`, concern `88903`, for
`whole-turn same-family code solution completeness`. Selected request `114866`
and three standing requests (`114873`, `114904`, `114924`) are complete;
their evidence (`114877`, `114892`, `114909`, `114927`) remains ambiguous and
has no aligned replay or adoption. Qwen repeatedly attributed the missing
`double_value` result to collapsed multi-code enumeration and proposed adding
a splitter or bypassing a shape gate. The final clarification marked the
proposal blocked/empty while its stated assumptions remained unresolved.

Current source and graph evidence do not support the enumeration diagnosis.
The produced reply has separate “Programming request 1” and “Programming
request 2” components, and `_release_bulk_compound_response` iterates the
route's `code_request_clauses` list, emitting and recording one outcome per
clause. The live graph contains an adopted/replayed `taught_identity`
`ShapeSignature` (IDs `71379` and `71633`) with an identity term, while the
current code-write seed contains `max_of_two`, `min_of_two`, `sum_of_two`,
`product_of_two`, and related constructions but no `double_value`. The second
request's actual reply is an honest “no held shape” result, consistent with a
missing unary-doubling construction rather than a missing loop. Qwen's own
evidence lists that refusal as an unresolved possibility, but then continues
to propose an enumeration fix. I therefore disagree with its causal diagnosis:
the observable defect is absent code capability for this function contract;
the per-subtask loop did reach the second request. This source trace does not
prove the first clause splitter is universally correct, so retain a separate
multi-request replay when validating. Do not add a direct-generation bypass
that circumvents the codebook and its evaluator; the developmental goal is a
retained capability with independently witnessed transfer.

The queue has now moved on: `SelfCurriculumSelection 115089` selected
`whole-turn rotating cross-family completion`, concern `98937`. Selected
request `115096` completed with ambiguous evidence `115107`; the standing
request `115137` is running. Preserve that call. This target can test whether
per-family faculties compose across one turn; keep it distinct from
same-family code shape acquisition and from the temporal evaluator defect.
The graph reports 19 selections and no cross-family lesson replay or adoption.

**Cross-family adjudication and live shared-response concern (2026-12-14 13:31 AEDT):**
standing request `115137` completed with ambiguous evidence `115160` and no
candidate; it agrees the captured reply appears to contain all requested
content but cannot identify which subtask the evaluator rejected. The captured
answer has the extraction, total, Name=count lines, correct event ordering,
arithmetic result, and a generated identity function. Source inspection of the
rotating evaluator shows this whole-turn failure is explained by the same
temporal-check defect already recorded: `_bulk_rows` requires both the earlier
event phrase and literal “first,” though the valid answer says “Earliest to
latest.” That makes the temporal component false and therefore marks the
whole-turn check false. Do not count this as a second capability failure or
learn a route rewrite from this case. This independent inspection resolves
the evaluator subtask that Qwen left uncertain; the route trace's
`wordplay:calculate`/`statement` metadata should remain a separate
instrumentation question.

Jabberwock then selected `SelfCurriculumSelection 115327`, concern `100278`,
for `response generation availability`. The selected request `115334` and
standing request `115341` are both running. This is a potentially stronger
portfolio-level target: the independent Qwen-free panel reports six of 89
unrelated cases ending in `ERROR: no communicative response could be
generated`, spanning summarization (`wordplay:summarize`) and a time follow-up
(`ask_world:time`) with no route or goal. The request explicitly asks Qwen to
diagnose the shared response-generation/dispatch boundary before proposing
downstream skills, and to verify across prompts after checkpoint reload. Let
Jabberwock and Qwen inspect the actual terminal pathways; do not merge this
with the assertion-echo route or treat panel text alone as a runtime fix. The
graph currently reports 20 selections, including this live cycle. Preserve
both active teacher calls and do not restart services.

**Response-path audit and code-shape follow-up (2026-12-14 13:34 AEDT):**
the response-availability chain through request `115394` completed with
ambiguous evidence `115397` and no candidate. Qwen correctly narrowed its
earlier proposal: `_release_bulk_compound_response` is for compound turns,
not the six single-family no-response cases, and the real single-family
release path is still unresolved. My source trace confirms
`release_graph_selected_response` records a `BulkConversationIntentRoute`,
but the consumer value `explicit_clarification_fallback` for family `other`
has no matching single-family invocation in that dispatcher. The compound
composer is only called for multiple families, repeated arithmetic/code, or
grounded multi-step work; later native answer paths may still respond, so this
does not alone prove which of the six ends at `_CONVERSATION_ERROR_SURFACE`.
Keep response availability as a valid unresolved system target and verify
each single-family route end-to-end before proposing or claiming the fallback.

Jabberwock then selected `SelfCurriculumSelection 115561`, concern `88901`,
for `multi-ask code request: double_value`. Selected request `115568` and
clarification `115575` completed; a further standing clarification `115618`
is running. Qwen's evidence `115579` and
supported revision `115594` still attribute the second function's missing
body to multi-subtask enumeration. I disagree on the inspected evidence: the
reply has two separately labeled programming outcomes, and the current
consumer loops over all `code_request_clauses`; the second outcome is the
code faculty's literal no-held-shape result. The live graph has the adopted
`taught_identity` shape, while no `double_value` shape appears in the seed or
the matched live ShapeSignature query. This is stronger evidence for a missing
unary-doubling capability than for a loop failure. Qwen's “supported” verdict
does not resolve the contradiction: its evidence says the first function
succeeds and the second lacks a shape, which is consistent with the missing
construction. Preserve the active request so Jabberwock can adjudicate; any
learning candidate should use the existing codebook/evaluator path and prove
`double_value(3) == 6` plus transfer to a distinct unary transform, without
Qwen at replay time. Do not bypass the shape gate with unrestricted
generation.

At this check there are 21 graph selections, with the next current
curriculum request `115568` complete and standing follow-up `115618` active.
The owner-level user units and worker remain active. No service restart or
test run was performed.

**Completed code clarification and current learner state (2026-12-14 13:36 AEDT):**
the double-value clarification chain completed through requests `115618`,
`115642`, and `115643`; evidence `115594`, `115625`, `115648`, and `115665`
remains supported/ambiguous as recorded on each graph node, with the latest
two carrying no candidate. Qwen repeatedly proposes that `comp_content='it'`
means the code subrequests were collapsed, then suggests adding synthesis
outside the held-shape system. The runtime path shows a narrower fact:
`_code_request_clauses` splits both raw text segments, and
`_release_bulk_compound_response` iterates each clause and invokes
`_write_function_reply(request_text=code_text)`. The two separate output
labels and the second request's “no held shape” response agree with that
source path. The adopted live `taught_identity` shape accounts for the first
function; no matching `double_value` shape exists in the current codebook
query. Thus `comp_content='it'` describes the native comprehension parse but
does not prove the bulk code consumer lost the requests. I reject Qwen's
enumeration causal claim on the present evidence; the missing unary doubling
construction is the better-supported learning gap. Keep the single-request
and two-request independent replay separate so a future test can still catch
a real splitter regression. No bypass or adoption was made.

The response-availability cycle also drained: requests `115334`, `115341`,
`115373`, and `115394` are terminal, with ambiguous evidence through `115397`.
Qwen's final clarification leaves the actual single-family release point
unresolved. Source inspection confirms that route family `other` is mapped
to `explicit_clarification_fallback`, but the response dispatcher does not
invoke that label as a single-family consumer; the compound composer is
conditionally entered only for a compound or repeated/grounded batch. This
is a concrete wiring hypothesis, not yet a proven cause for all six panel
errors; Qwen-free per-case release traces and a held-out replay are still
needed.

At this check the graph has 21 selections and no active teacher request. Keep
the continuous learner intact so Jabberwock can choose the next useful gap;
the last verified checkpoint remains the existing batch checkpoint. No service
restart or test run was performed, and no general capability growth has yet
been demonstrated by replay after reload.

**Candidate audit and profile exhaustion (2026-12-14 13:39 AEDT):** graph node
`LessonCandidate 115609` now exists for the double-value lesson with
`status=staged`, `replay_required=1`, and `alignment_status=aligned`. That is
not replay or adoption. The candidate remains suspect: its teacher proposal
centers on adding multi-request enumeration, while the current source loop
already emits both code subtask outcomes and the second fails for lack of a
held shape. Jabberwock must inspect/adjudicate this candidate before replay;
do not let its staged/aligned metadata substitute for verifying the operation
contract. The graph still has no linked `LessonReplay` for this candidate and
no adopted broad-dialogue construction from this run.

The graph-backed progress endpoint now shows 21 selections for batch `108499`
and zero active teacher requests. The unattended worker reports
`conversation_curriculum_no_open_gap`; its process and both user-level units
remain active. This is a verified wait, not evidence that the curriculum is
complete: the selected gaps have generated proposals and one staged candidate,
but no new conversation lesson replay or post-reload transfer. Preserve the
current service and owner changes; do not launch a competing panel or restart.
The next safe growth step depends on Jabberwock reviewing candidate `115609`
and on an owner-coordinated fresh evaluation batch after the current profile
has no unselected gap. Keep the goal active and do not report broad capability
growth until a learner-owned candidate passes replay and later Qwen-free
transfer.

**Unmatched-candidate replay finding (2026-12-14 13:41 AEDT):** read-only
inspection found a second reason candidate `115609` is not progressing.
`domains/teacher_construction_replay.py:evaluate_pending` only evaluates
staged aligned candidates whose linked construction matches one of its
explicit compilers (`after`, self-curriculum, bulk contract, subtask
enumeration, temporal follow-up, context lookup, or grounded dialogue
context). An unrecognized proposal reaches `else: continue`; no replay
witness or failure is emitted. There is no compiler for
`multi-ask code request: double_value`, so the candidate is silently
ineligible despite `replay_required=1` and `alignment_status=aligned`.
Separately, `scripts/qwen_curriculum_wait.py` returns
`conversation_curriculum_no_open_gap` as soon as all checkpoint-matched gaps
are selected, before it reads its pending-selection state or any candidate
state. The daemon does call `evaluate_pending` each tick, but that does not
help a candidate its evaluator does not recognize. The two mechanisms explain
why the still-running worker can report no open gap while the only current
code candidate remains staged with no replay.

This is an unattended-loop coverage gap, not just a missing task skill. The
next implementation must route every aligned replay-required proposal to one
of: a matching independent evaluator; an explicit, graph-recorded
unsupported/blocked state with a reason and a Jabberwock decision request; or
a bounded retryable evaluator failure. It must not silently skip the
candidate. For this code candidate, add an evaluator only after Jabberwock
adjudicates the operation: current source indicates two clauses reached the
writer, so the evaluator should separately check clause enumeration and
held-shape execution, then test `double_value` and a distinct unary transform
on a fresh adapter. A failed shape test is evidence to acquire a shape, not to
weaken the evaluator or bypass the codebook. Record this finding for owner
coordination; do not modify the currently owner-edited scheduler/wait scripts,
launch another panel, or reload services in this turn.
**Mixed-delta follow-up (2026-12-14 13:53 AEDT):** the reported line-204
failure is consistent with the checked-in test input and live composer path. The
test's `_flag` note is exactly `identity reply rule wrong: test ablate the
reply variant`; `_residual_relations` lowercases the predicates and accepts a
cue on any keyword substring. `seeds/relation_vocabulary.json`'s `vary_self`
cue includes the unqualified keyword `variant`, so this wording can ground
`vary` even though the requested intervention is only the reply ablation.
This is not just a naming collision at the report layer: in
`_compose_experiment_rule`, the `if "vary" in rp` branch independently puts
the deferred seed selector in `SeedDelta.skip_seeds` (and also marks the delta
varied); later, the separately selected conversation `reply_ablation` builder
sets `remove_rules=[reply_self_identity]`. Those two composition paths can
therefore produce a mixed delta. The observed `philosophy` value is the
seed-selector's graph result reported by the owner; my static trace explains
why a seed is selected but does not independently reproduce that exact choice.

The added `re` import only removes the earlier exception that prevented the
composer from reaching this construction. It does not constrain the delta.
Line 204 is before dispatch, so this run has no child replay, judgment, or
adoption and must not be interpreted as evidence about a valid one-rule
ablation. I preserved the assertion and made no source, seed, RTT, learner, or
service changes; I did not rerun the test. The narrow correction should make
reply-ablation intent incapable of selecting a seed (preferably through an
explicit variation-intent distinction or a conversation-ablation delta
invariant), while retaining the assertion as the regression guard. Only after
the focused test reaches dispatch with `skip_seeds == []` should its replay be
evaluated as a single-rule trial.

**Composer invariant added (2026-12-14 13:54 AEDT):** `domains/reflective_faculty.py`
now gates both seed-skip selection and embedded judge-rule variation on
`not conversation`. This makes replay/conversation experiments single-family
even when incidental residual wording also grounds `vary`; the targeted reply
ablation remains selected through the existing variation program. The held
`RelationCue` lexicon and line-204 test assertion are unchanged. Static syntax
compilation and `git diff --check` pass; I did not run tests or restart/reload
services. The running worker will not use this change until the owner's safe,
coordinated reload. Next: preserve the assertion, run the focused regression
after that reload, verify `skip_seeds == []` before dispatch, then inspect the
child trace and verdict independently. A clean assertion alone is not learning
or proof of adoption.

**Live curriculum check (2026-12-14 13:56 AEDT):** the graph API currently
reports 21 selections in batch `108499`, all 21 teacher requests completed, and
zero active requests. Its newest selection is `115561` for concern `88901`,
request `115568`; there is no active call to preserve. Both user services are
active, with the daemon and worker processes still running from before this
source edit. The fixed status text reports a latest explicit no-response error
with no teacher tier and says the worker has no open panel gap; these are
failures/idle state, not learning. The five adopted narrow conversation
constructions and the 52/89 panel remain the latest reported breadth evidence.
The new composer guard is therefore not live yet. I did not restart either
service: the owner retains reload coordination. The next useful action is an
owner-coordinated safe reload, then the unchanged focused regression and
inspection of its pre-dispatch delta; afterward, Jabberwock needs a new useful
selected gap because this panel's current queue is exhausted.

**Teacher evidence/source audit (2026-12-14 13:58 AEDT):** read-only graph
inspection confirms request `115568` completed via Qwen with `ambiguous`
evidence `115579`; exact-name candidate `115592` is only `proposed`, with no
replay or adoption. The evidence hypothesizes that the code subtask loop stops
after the first request. Current source contradicts that specific hypothesis:
`_release_bulk_compound_response` enumerates every `route.code_request_clauses`
entry and calls `_write_function_reply` once per non-empty clause, recording an
outcome for each. The selected case's actual reply contains a valid first
function followed by the explicit “no held shape” response for `double_value`,
which is consistent with that second call reaching `compose_function_from_request`
and its “no held shape” abstention. Thus the proposed loop repair has not been
shown to address the observed failure. Keep the candidate ambiguous and
unadopted; do not recast this as learned multi-ask ability. The earlier
Qwen-free pending-candidate evaluator checks enumeration and held-shape
execution separately, but it has not yet fired in the live process.

**Operational status (2026-12-14 13:58 AEDT):** the source ablation guard is
still only in the checkout; daemon PID `3096883` and worker PID `3098634` both
started at 12:49 AEDT and remain active, and no restart was performed. Graph
batch `108499` remains at 21 completed teacher requests and zero active calls;
the worker reports `conversation_curriculum_no_open_gap`. The v16
independent-judgement evaluator exists in source and its direct scorer checks
were previously 9/9, but there is no v16 panel artifact or run recorded. The
latest measured full breadth baseline remains v15 at 52/89, with broad mixed
conversation performance still incomplete. Next useful cycle: after owner
coordination for a safe reload, verify the ablation delta before dispatch and
let the pending candidate evaluator distinguish clause routing from code-shape
coverage. Then let Jabberwock adjudicate the contrary source evidence and
choose a fresh, grounded capability target; run v16 from a fresh/reloaded
checkpoint only when the curriculum has new evidence to assess. Do not launch a
competing panel or claim growth from the ambiguous proposal.

**Evaluator recognition repair (2026-12-14 14:00 AEDT):** a graph audit
separated two lineages that the plain status file had conflated. Staged
`LessonCandidate 115609` is grounded in `TeacherEvidence 115594` and points to
proposal `TeacherConstructionCandidate 115605`; it is not the latest
`TeacherEvidence 115579` / proposal `115592`, which has no linked LessonCandidate
yet. The evaluator's exact-name compiler previously required the phrase
`every tuple`, while proposal `115605` says `every enumerated code sub-task`;
proposal `115592` uses the runtime-consumer wording instead. Either mismatch
would silently leave the staged lesson unevaluated. I updated the compiler to
recognize those two specific enumeration contracts under the same exact
selected name, retaining separate enumeration and held-shape results. Static
syntax compilation and `git diff --check` pass; I did not run tests or reload
the services. The fix is local until owner coordination, and the 115609
candidate must still receive an independent witness before any adoption. The
115592 evidence remains ambiguous; source shows its proposed loop repair is
already present, while its own missing-shape diagnosis remains unresolved by
Jabberwock.

**Clarification audit (2026-12-14 14:03 AEDT):** the live graph now contains
five completed teacher requests on this selected gap (`115568`, `115575`,
`115618`, `115642`, `115643`); the selected batch remains at 21 selections,
zero active requests. The follow-up evidence (`115625`, `115648`, `115665`)
repeats the claim that `comp_content='it'` loses the code request, but leaves
the same assumption unresolved. The observed production consumer does not take
that field as its code payload: bulk route construction records
`code_request_clauses` from the original inbound text, and
`_release_bulk_compound_response` iterates those clauses and calls
`_write_function_reply(request_text=code_text)` per clause. `compose_function_from_request`
then honestly returns `no held shape for this request` for an unsupported
function spec. The reply's two numbered programming components corroborate
that the second clause reached the handler. Therefore the repeated
`comp_content` diagnosis is not evidence of this selected failure; Jabberwock
should challenge it against the actual consumer and keep the synthesis-fallback
proposal separate from the existing multi-ask enumeration behavior.

The code evaluator matcher now recognizes the staged proposal `115605` and the
latest proposal form `115592`, but only `115605` is currently linked to staged
`LessonCandidate 115609`; the new ambiguous answer has not produced a lesson
candidate. No replay witness for `qwen_multiask_code_shape_coverage.v1` exists,
so neither candidate has demonstrated retained ability. All calls are terminal
now, but the services are still the pre-edit processes. The next safe step
remains an owner-coordinated reload, followed by checking evaluator provenance
and prompting Jabberwock to resolve the source contradiction. Keep the v15
breadth result as baseline until the complete v16 panel is actually run and
ingested; no such run is present in the live state.

## Operational update — 2026-12-14 16:43 AEDT

**Ablation guard and mixed-delta regression:** The safe coordinated reload is
complete; no service restart was performed for this check. Jabberwock PID
`3420608` is online from checkpoint, with its tick loop healthy and the
conversation ablation guard loaded. The guard in
`domains/reflective_faculty.py` gates both seed-skip variation and the embedded
judge-rule variation on `not conversation`, so a replay concern stays a
single-family intervention even if broad concern wording also grounds `vary`.
I ran the exact focused regression in its isolated fixture:
`tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes`
passed (1 passed in 209.13s), including the unchanged `skip_seeds == []`
assertion. The test's child replay completed; this is a test result, not a
claim of capability growth. The earlier mixed `philosophy` delta was not
reproduced after the guard. The failure mode is consistent with `vary` being
grounded alongside `replay` and the former composer allowing both
interventions; the passing run verifies that this path now suppresses the
seed ablation. No test files or assertions were changed by this check, and the
live learner was not touched.

**Counterexample rejection and provenance:** The running graph has loaded
`iu_reject_counterexample_teacher_construction` (active rule UID `930`). It
rejected staged `LessonCandidate 115609`, marked proposal `115605`
`rejected_by_counterexample`, and closed replay task `115610`. The candidate
has three linked Qwen-free witnesses; newest witness `115963` is evaluator
`qwen_multiask_code_shape_coverage.v3`, outcome `failed`, 0/3 cases passed,
with positive counterexamples. Clause enumeration and identity execution
passed, while `double_value` failed with `TypeError: 'int' object is not
iterable` on two held shapes and the third wording had no held shape. No
passing witness exists for the operation, so this is evidence against the
construction and not an adoption. The live rule list has only two rules with
these rejection effects: temporal-specific UID `929`, whose exact evaluator
condition does not match v3, and general UID `930`, whose conditions do match
this witness. The graph does not retain a per-rule firing receipt, so this is
condition-level provenance rather than a direct firing log; the matching
rule, witness, and resulting lesson/proposal/task state agree. This does not
credit an exception as an abstention.

**Current teacher and breadth state:** The daemon API reports `online`,
`booted_from=checkpoint`, 930 active rules and 115,947 nodes. Teacher batch
`108499` has 21/21 requests terminal and zero active calls. The continuous
worker (PID `3404604`) remains running and reports
`conversation_curriculum_no_open_gap`; the plain-text status file now names the
rejected double-value proposal and preserves the five independently replayed
narrow conversation constructions. The latest whole-panel breadth baseline
remains v15 at 52/89; the full v16 panel has not run or been ingested. Its
source and earlier direct scorer checks are not a v16 panel result. Broad
mixed-conversation capability remains incomplete.

**Next useful learning cycle:** Keep the current worker polling for new
Jabberwock-owned curriculum evidence. Do not repeat the already falsified
`double_value` synthesis claim or treat rejection as learning. When a fresh
independent breadth result opens a distinct gap, let Jabberwock's selector
choose and steer the next Qwen request; inspect the actual consumer path,
then require a Qwen-free held-out replay and transfer to a differently worded
conversation before adoption. Update the plain-text status with the learned
content or explicit non-learning outcome. Let the worker run its scheduled
six-hour full v16 breadth audit even when no candidate has changed: it can
surface fresh failures for Jabberwock to select. Compare that result with v15
without claiming a gain absent retained change. Do not launch a competing
panel. No service reload is needed for the currently loaded guard or rejection
rule.

### Scheduled v16 audit handoff — 2026-12-14 16:57 AEDT

The current v15 report was evaluated at `2026-12-14T00:13:58Z`; the worker's
six-hour refresh threshold falls at approximately 17:13:58 AEDT. The running
worker PID `3404604` polls the current report and will invoke
`scripts/qwen_bulk_conversation_panel.py` itself when it expires. That script
now stamps evaluator revision
`broad_portfolio_plus_mixed_multi_turn.v16_independent_judgement`. The current
batch's 21 gaps are all selected and its 21 requests are terminal, so the
worker is correctly waiting for this fresh audit rather than repeating a
request. No manual panel or service restart is planned. Next check the same
worker's run/ingestion status, then verify any new graph selections and teacher
requests before describing a learning outcome.
