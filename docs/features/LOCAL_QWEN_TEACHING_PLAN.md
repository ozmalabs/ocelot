# Jabberwock-driven capability growth with local Qwen

## Semantic acquisition experiment checkpoint — 2026-12-16

The bounded Qwen-free experiment is runnable at
[`qwen_semantic_acquisition_experiment.py`](../../scripts/qwen_semantic_acquisition_experiment.py);
its measured report is
[`qwen_semantic_acquisition_20261216.json`](../../evaluation/reports/qwen_semantic_acquisition_20261216.json).
The isolated conversation-profile arms completed in 6.3 seconds across nine
graph adapters, with zero Qwen calls or tokens. The no-teaching and consolidation-off
controls created no relation mapping. With consolidation on, four scheduler
replays selected typed dialogue episodes and induced one `glim -> capacity:guest`
mapping from two distinct attributed examples. Counterbalancing the examples
to “has doors” instead induced `glim -> count:door`. After reload, the capacity
mapping answered unseen entities with varied quantities (7 and 2 guests), and
the counterbalanced mapping answered 3 and 8 doors. The two matched controls
did not answer. Each released answer plan links the current fact to the learned
mapping and its two distinct attributed training sources.

The direct known-word control (“How many guests can Zeta hold?”) also passed
after save/reload. Targeted withdrawal marked only the learned mapping
`withdrawn` and removed the alias answer; restoring the saved mapping restored
transfer for a new entity. No recall receipt was used. Training claims remain
attributed speech, not verified facts.

The initial alias-answer failure came from encoding filtered counts as
`Count` nodes with ignored `var_name` and `predicate` fields. Native `Count`
counts its whole source, so the “exactly one fact for this entity/relation”
guard counted unrelated Kora and Mira evidence too. Rewriting the guard as
`Count(Filter(...))` fixed alias and known-relation selection. The same repair
was applied to all filtered counts in the relation seed.

Only after direct transfer passed, the fresh Qwen-free branch tested
quantitative composition: shortage returned “Short by 1 guest,” exact fit
returned “It fits exactly,” and spare capacity returned “There is room for 3
more guests.” A query with missing capacity evidence produced no answer. These
numbers differ from training and vary across entities, which rules out the
pilot's earlier fixed answer. The known-word control and every successful
composition plan are graph-grounded; recall receipts remain zero.

The misleading correction branch retained both Kora claims as attributed
speech, marked both conflicting quantities `disputed`, and created no mapping.
This tests disagreement preservation; it does not claim independent truth
verification. The replay-priority regression also now preserves recorded
surprise values while treating absent legacy surprise as neutral. Across the
64-epoch ordinary-dialogue diagnostic it selected 13 typed episodes and 3
legacy episodes; measured surprises remain unchanged. Symmetric evidence-pair
matching was fixed so two examples create exactly one mapping. Scheduler firing
is verified from a one-pass conversation-profile boot, avoiding duplicate
profile policies from incremental frozen-seed loading.

Focused verification: 25 tests passed across the scheduler, semantic
consolidation, developmental-pilot and acquisition suites. Reproduce the
experiment and tests with:

```bash
python scripts/qwen_semantic_acquisition_experiment.py --output evaluation/reports/qwen_semantic_acquisition_20261216.json
pytest -q tests/test_qwen_semantic_acquisition_experiment.py tests/test_consolidation_scheduler_migrated.py tests/test_qwen_semantic_consolidation_probe.py tests/test_qwen_developmental_conversation_pilot.py
```

Next: broaden the bounded transfer checks to the other dialogue strands in the
developmental plan, retaining matched controls, attribution, reload and
withdrawal checks. This semantic pilot is complete; no bulk expansion is
authorized by it. No production service or checkpoint was changed or restarted.

## Developmental semantic consolidation probe — 2026-12-16

The bounded experiment is complete; semantic transfer was **not** demonstrated.
The runnable probe and complete evidence are in
[`qwen_semantic_consolidation_probe.py`](../../scripts/qwen_semantic_consolidation_probe.py),
[`test_qwen_semantic_consolidation_probe.py`](../../tests/test_qwen_semantic_consolidation_probe.py),
and [`qwen_semantic_consolidation_probe_20261216.json`](../../evaluation/reports/qwen_semantic_consolidation_probe_20261216.json).
Eight focused tests pass. The paired CPU-only arms used the same isolated seed
graph: no teaching; three ordinary conversational utterances with consolidation
disabled; the same teaching with consolidation enabled; and those utterances
plus a misleading correction. All branches were saved and reloaded before the
unfamiliar Qwen-free probe. The controls produced no semantic support. In the
enabled branch, 64 idle epochs selected 16 replays, every one a
`legacy_message_episode`; all three typed `attributed_conversation_utterance`
episodes stayed at replay count zero. No `SemanticSupport` was created.

The false correction remained an observed *speech event* with
`claim_status=attributed_speech_not_verified_world_fact`, and shared the same
generic utterance schema as ordinary dialogue. Thus the current path neither
learned nor promoted its capacity claim, but it also did not parse its content
or demonstrate correction rejection. The generic scheduler can create semantic
support for directly schema-bound events (covered by the existing scheduler
test), but a repository search found no semantic-support consumer in the
conversation reply path. The first missing transition is ordinary typed dialogue
episode -> selected replay; after that, the path still needs a grounded,
contrast-aware relationship representation and a response consumer.

A separate read-only in-memory baseline from conversation snapshot
`snapshot-20261215T203722_145783.save` (SHA-256 recorded in the report) had 49
typed utterance events, 372 legacy episodes, one episodic policy, no
consolidation scheduler and no semantic support. Its unfamiliar Qwen-free probe
returned the explicit no-response error and emitted no recall receipt. A prior
checkpoint probe did emit a recall receipt for an unrelated “cobalt kite” message
via shared-concept retrieval; the receipt correctly marked the quote as not a
world claim. This is why a recall receipt must be excluded from transfer credit.
The measured run took 15.4 seconds for the four paired arms plus 38.9 seconds for
the production-checkpoint read-only probe; zero Qwen generations or tokens.

Rerun command:

```bash
python scripts/qwen_semantic_consolidation_probe.py --output evaluation/reports/qwen_semantic_consolidation_probe_20261216.json --checkpoint /home/matt/.local/state/jabberwock-local-qwen/checkpoints/snapshot-20261215T203722_145783.save
```

The source snapshot may be rotated out by checkpoint retention, in which case
rerun the four-arm probe without `--checkpoint` or supply a retained snapshot.
No daemon or production checkpoint was modified. Stop this experiment here; the
next learning cycle should first route native typed dialogue episodes into the
existing bounded replay selector and add a provenance-aware relationship
induction/consumer path, with false-correction and Qwen-free transfer tests
before any wider pilot.

## Progress checkpoint — 2026-12-16, 07:22 AEDT

Both `jabberwock-local-qwen.service` and `ocelot-qwen-continuous.service` are
active. Jabberwock reports `runtime_state=online`, no tick error, and a fresh
checkpoint; the graph has 178,574 nodes. The constrained-planning dialogue
finished (final selected request `178376` completed). Jabberwock has since
selected structured transformation, concern `102727`, at selection `178579`.
Its selected Qwen request `178586` and standing comparison `178593` are both
running. Preserve those calls and let Jabberwock judge the returned proposals.

The installed `double_value` code lesson remains adopted and its 4/4
independent program witness remains linked. Qwen's fixed plain-text status
last refreshed at 07:17 and still names request `178298` as running; the graph
shows that request completed, followed by `178376`, and now `178586`/`178593`
running. The append log advanced through 07:21. Use the fixed report for
aggregate outcomes and the graph for live request state.

That report records narrow retained programming constructions including
`taught_double_value` (4/4), while the latest staged temporal lesson still has
no `LessonReplay`. Its latest Qwen-free breadth panel is 53/95 overall,
8/14 complete turns, 32/35 subtasks, 5/38 new breadth cases, and 0/4 complete
mixed-family turns. It also reports five self-improvement items stalled at
`processed_no_axis`, and an unhandled turn with an explicit error and no
teacher tier. Broad dialogue capability remains incomplete; the present
selected task is structured transformation. The next evidence to check is
whether `178586`/`178593` produce an aligned construction and a registered
independent replay. A proposal alone does not count as growth.

## Live outcome — 2026-12-15, 23:23 AEDT

The evaluator-path and graph-adoption repairs are now loaded in the live
Jabberwock process. The service resumed its checkpoint, reconciled the new
`qwen_program_learning` rule, and is healthy as PID `3028602`; the continuous
Qwen worker remains active. No live call was interrupted by either reload.

The previously blocked `double_value` lesson completed its real graph path:
candidate `162616` is adopted; its code artifact is program candidate `165067`
with `installation_succeeded` and installed shape `taught_double_value`.
Independent witness `165084` passed 4/4 scalar cases and the native code-write
compatibility gate; lesson replay `165085` passed 4/4. Jabberwock's graph
recorded adoption decision `165386`, bound to evaluator
`scalar_multiplication.v1` and the program digest. The old blocker `162618` is
resolved, not treated as abstention.

The end-to-end isolated test also reloaded the installed learner seed without
Qwen, asked for `double_value(count)` with new wording, and executed the result
on `7, -3, 0, 1.25` to produce `14, -6, 0, 2.5`. The live shape is installed;
the no-Qwen reload transfer is verified in the isolated copy. This establishes
one specific programming capability, not broad dialogue sufficiency.

At the 23:23 check Jabberwock had selected concern `108589`, conversation
revision follow-up, selection `165378`. Request `165385` has since completed;
requests `165421` and `165437` are running. Preserve both calls. Continue the
selected multi-turn dialogue, then obtain the next independent replay and
Qwen-free transfer before crediting any further lesson. Broad conversation
results remain incomplete.

## Replay-path repair — 2026-12-15, 23:06 AEDT

The `double_value` replay blocker is now addressed in the shared checkout.
Teacher dispatch had stored Qwen's exact function body as a
`TeacherConstructionCandidate`, while the registered scalar evaluator is
consumed only by the separate `TeacherProgramCandidate` replay path. The
program replay now binds a code-shaped proposal to a program artifact only
when the request has an explicit registered evaluator, the requested function
matches the evaluator identity, and the source passes the bounded AST gate.
It then runs the independent evaluator and Jabberwock's native code-write
compatibility check. A successful program witness resolves the misleading
construction-level blocker; graph adoption rules still decide whether to
install it. The generic construction evaluator now defers to the linked
program replay for that case.

The isolated regression reproduces the former blocker, then passes all four
independent scalar cases and native compatibility; the blocker is marked
resolved. `pytest -q tests/test_qwen_program_replay_migrated.py` passes (16
tests). This code is **not loaded by the live daemon yet**. The code-follow-up
and rewrite-refinement exchanges completed. The latest selection is `164774`,
Jabberwock-selected whole-turn mixed conversation summary follow-up (concern
`108581`); Qwen requests `164825` and `164843` are active. Preserve those
calls. After current requests drain, reload Jabberwock, verify candidate `162616`
gets its registered program replay, and let Jabberwock's graph rules determine
adoption. If adopted, check installation and Qwen-free transfer after reload;
otherwise record its independent replay outcome and preserve the rejection.

## Progress checkpoint — 2026-12-15, 22:57 AEDT

Both Jabberwock and `ocelot-qwen-continuous.service` are active. Jabberwock
has reached 164,216 graph nodes, is checkpointing, and reports no runtime tick
error. The latest graph-owned selection is `164130`, chosen by Jabberwock for
the broad dialogue goal: whole-turn mixed conversation code follow-up
(concern `108596`). Its final bounded Qwen exchange, request `164236`, is
running. Request `164197` completed with unresolved questions about whether
the failure is missing prior-code context or intent classification; do not
credit a fix until Jabberwock resolves that distinction and a Qwen-free replay
passes.

The previous selected `double_value(y)` lesson (`162616`) remains staged and
blocked: blocker `162618` says `no_registered_independent_evaluator`. No replay
or adoption exists for it. The fixed plain-text Qwen status still describes
request `164197` as running, but it was last refreshed at 22:54; the graph
progress endpoint is current and shows `164236` running. The append log
continued through 22:57. Treat the summary as a delayed snapshot.

The plain-text status reports several *narrow* retained constructions with
independent passing replays (temporal follow-up, subtask enumeration, grounded
dialogue context, and curriculum selection). It also reports the latest
independent breadth panel at 54/95, 8/14 complete turns, 33/35 subtasks, 5/38
new breadth cases and 0/4 complete mixed-family turns. These are not broad
dialogue sufficiency; the status itself lists many failed families and says
bulk breadth remains incomplete. The most useful next step remains finishing
the selected code-follow-up dialogue, checking the missing evidence against
the trace, then requiring independent Qwen-free transfer after reload. Do not
relax evaluator criteria or treat a staged proposal as learned.

## Live checkpoint — 2026-12-15, 21:18 AEDT

Jabberwock was restarted on user authorization and is healthy as
`jabberwock-local-qwen.service` (PID `2726018`). ArcAngel was left untouched;
`ocelot-qwen-continuous.service` also remains active (PID `1292181`). The new
daemon resumed the latest checkpoint, `snapshot-20261215T101633_293526.save`,
with all 162,883 graph nodes. Runtime is online, `last_tick_error` is empty,
`work_pending` is false, and no teacher request is active. The pre-restart
checkpoint was copied and SHA-256 verified at
`/tmp/ocelot-jabberwock-restart-20261215/snapshot-20261215T101459_981309.save`.

A bounded live dialogue smoke check passed after reload: user turn `162907`
was stored as an attributed episodic event; turn `163073` asked about its
shared cue and received the exact source quote. `MemoryRetrievalRequest`
`163108` completed and `ConversationRecallReceipt` `163113` was released with
`world_claim_status=not_asserted`. This verifies ordinary dialogue continuity
through the reloaded graph and code. It does not establish new semantic
learning or generalized capability growth; the smoke check required no Qwen
call.

The resumed curriculum's latest selection is `162555`, concern `88901`, the
missing `double_value(y)` clause in a multi-ask code request. Qwen requests
`162562` and `162586` and standing comparison `162569` completed; duplicate
standing request `162605` was cancelled. Jabberwock staged aligned candidate
`162616`; it has not been independently replayed or adopted. No active teacher
calls remain. **Next useful cycle:** preserve Jabberwock's staging decision,
then run its graph-authorized independent code replay and Qwen-free held-out
transfer, checking the existing evaluator and read/write path. If no replay is
released, identify the first missing graph binding/evaluator and let Jabberwock
select the next gap rather than claiming growth from the proposal alone.

The mixed-delta ablation guard's focused regression was previously passed with
its single-intervention assertion intact; the selected ablation was rejected
as broken. This reload starts the currently installed code, but no new live
ablation trial was run. The last valid v16 result remains batch `154320` on
checkpoint `72876f3f…10358b`: 56/95, with the noted mismatch to historical
54/95 attributable to two checks in one preference-change dialogue, not a
matched broad-growth result. The invalid fresh-seed 3/95 remains excluded.
No new v16 panel was run during this restart check.

## Live checkpoint — 2026-12-15, 17:52 AEDT

The Jabberwock API on `127.0.0.1:8788` is responding. The named systemd
units still report `inactive`; current daemon supervision remains unconfirmed.
Speed-priority selection `157944` ended without a staged candidate
(`158100` ambiguous). Trusted-source pair selection `158298` also ended
without staging; its latest Qwen evidence `158424` remained ambiguous. Jabberwock
selected concern `98927`, “multi-ask temporal subtask,” at selection `158660`.
Requests `158667` and `158674` completed with ambiguous evidence. Jabberwock
opened follow-ups `158696` and `158719`, both running. The selected panel result
appears to be a scorer false negative: the recorded reply says “Earliest to
latest: Inez sent a message, then Pavel answered the call,” which correctly
answers which event happened first. Preserve the live dialogue and Jabberwock's
judgement; do not restart while requests are active.

The preceding pair-selection dialogue ended with ambiguous Qwen evidence
`157696` and no staged candidate. The exact task used identical bike/taxi
facts in two same-turn prompts, with opposing cost and speed priorities. The
existing `_preference_update` handles a changed priority in a later turn; it
cannot satisfy this paired task with no prior conversation. On the related
single-turn speed-priority concern, the live trace confirms
`comp_kind=statement`, `comp_intent=assert`, route
`bulk_conversation_intent_preservation`, and `goal_kinds=[bulk_conversation_assertion]`.
Qwen's first evidence `157979` proposed a recommendation consumer; standing
evidence `158020` and final evidence `158100` remained ambiguous. Jabberwock
did not stage a candidate. Source inspection locates the boundary: `WorldAdapter._graph_kind_for`
sets `sak_ends_q` from `kind_signals` and runs the graph's `sak_kind` rules.
For this utterance `kind_signals` reports `ends_q=False` because the whole turn
ends with the imperative “State the dollar difference and the time tradeoff.”
That makes `statement` a predictable final-sentence classification; a
question-only reclassification would still not separate recommendation,
numeric tradeoff, and paired task components. `record_bulk_conversation_route`
has no cost/speed recommendation family. The existing
`_preference_update` requires prior-turn options plus an explicit “matters more
than” correction, so it cannot consume this same-turn request. The smallest
useful next bridge is a candidate-specific parser/consumer for explicit option
facts plus a priority, with semantic controls for cost-first, speed-first,
matching priorities, missing values, and ambiguity. Keep it provisional until
Jabberwock stages it and Qwen-free replay succeeds. The trusted-source pair required distinct judgements over identical evidence:
same source/claim values should be supported, differing time contradicted.
Qwen's proposals remained ambiguous (`158316`, `158333`, `158354`, `158371`,
`158389`, `158406`, `158424`); no candidate was staged. That selected record
has no dispatch trace, so the exact route and consumer remain unconfirmed. The
committed `conversation_evidence` helper handles one explicit source/claim
question and does not segment `PAIR CASE:` prompts; it must not be credited for
that task as written.

For current concern `98927`, the exact user asked which event happened first.
The actual reply orders “Inez sent a message” before “Pavel answered the call”
and labels it “Earliest to latest.” However,
`scripts/qwen_bulk_conversation_panel.py::_bulk_rows` sets `temporal_ok` only
when the expected earlier-event text occurs before the literal word `first`.
Since this valid answer uses “Earliest to latest,” the check returns false.
The recorded dispatch trace is `compound_bulk_faculty_composition` with
`goal_kinds=[]`, not the assertion echo from earlier concerns. The selected
Qwen evidence `158678` proposes adding a temporal family, while standing
proposal `158699` suggests adding the literal word `first` after the earlier
event. Both are ambiguous. The actual reply already contains a labeled
“Temporal question” component in the correct order, so a missing-family fix is
not established. The scorer in `_bulk_rows` requires the expected event text to
precede a literal `first`; it rejects the semantically adequate “Earliest to
latest” answer. Treat this as a likely evaluator false negative, not a
verified temporal capability gap. Jabberwock should challenge the panel
judgement before staging or adopting either proposal.

The previous selection `157227` (evidence disagreement) produced staged
candidate `157278` from supported evidence `157261`. Its independent replay
was blocked at `157283` because no evaluator was registered; there is no
witness or adoption. I have added a narrow provisional source/claim comparison
helper, evaluator registration and graph-gated runtime consumer in the working
tree. It reports only what the supplied source supports, contradicts, or
leaves unresolved; it does not rank sources as truth. The new consumer emits
a `SourceClaimComparisonReceipt` for invocation provenance. These changes are
on disk only and have not been loaded into the live process. Syntax compilation
and `git diff --check` pass; no behavioral tests or isolated replay have been
run. Reload only after active calls drain and the coordinated owner agrees.

Source inspection for the evidence-disagreement task establishes that its
sentence-final speech-act signal is false: `kind_signals` checks the utterance
ending, while the embedded “Is that claim supported?” is followed by “Briefly
explain.” The task therefore reaches the statement/assert branch; it is a
lost multi-sentence task boundary, not simply evidence that the classifier
lacks a question category. `record_bulk_conversation_route` only selects its
existing `source_evidence_question` family for Ocelot-source queries, not
arbitrary quoted-source comparisons. `source_evidence_fallback` asks for an
Ocelot file/excerpt and is not a usable consumer when the source excerpt is
already in the prompt. The logged `bulk_conversation_assertion` goal is minted
by `acknowledge_bulk_declarative`; that unique goal kind plus the exact echo
supports the attribution, though the old turn has no explicit invocation
receipt. The new consumer records a receipt on future adopted uses.

The latest valid Qwen-free v16 panel is batch `154320` on resumed checkpoint
SHA-256 `72876f3f09ce8a21f212538894b15814e2cfbc99471d34836d1ab317aa10358b`:
56/95 overall, 9/14 complete dialogue turns, 33/35 subtasks, 6/38 portfolio
tasks, and 1/4 complete mixed-family conversations. Historical v16 scored
54/95, but both extra passes are one preference-change dialogue with changed
options (bus/train vs bicycle/taxi), not a matched growth comparison. Exclude
the invalid fresh-seed 3/95 run. At 16:44 the 20-journal cost sample was 87
calls, 730,430 prompt tokens and 1,172 inference seconds; median five calls
and 57.7 seconds. It does not show faster teaching.

The mixed-delta ablation guard remains loaded. It entered at the coordinated
12:01 reload and was present after the 14:15 checkpoint-resume reload; the
focused mixed-delta regression passed with the single-intervention assertion
intact, and its ablation was judged broken and not adopted. The current reload
also loaded the replay-blocker change.

**Live blocker verification:** the evaluator recorded explicit
`no_registered_independent_evaluator` blockers for staged candidates
`154944`, `155001`, `155038` and `155583`. There are 96 such markers total for
unmatched staged proposals; the marker is diagnostic, not a counterexample or
abstention. Those four lessons remain staged. There is no new `LessonReplay`
or adoption linked to them. Nine older replay records remain in the graph.
The matcher regression tests preserve this status and do not forge a witness.

**Matched routing trace:** on isolated copies using the existing adopted bulk
route, the actual evidence-disagreement request is currently parsed as a
statement and routes to `declarative_assertion`. Simulating the staged
classifier-only proposal by setting `comp_kind=question` changes it to
`other`/`explicit_clarification_fallback`; it still has no task-family
consumer. A genuine assertion stays `declarative_assertion`; the ambiguous
control “Which one should I choose?” also routes to `other`. This preserves the
assertion and ambiguity controls, but the independent replay cannot proceed
because the proposed operation has no registered consumer/evaluator. The
first missing bridge is therefore not only classification: a grounded
task-family executor and an independent completion evaluator are absent. This
was a route-level probe, not an end-to-end reply test; the historical v16 HTTP
trace for the mistaken-claim task is the actual observed echo. Do not adopt a
route change or count a clarification as completion.

For rewrite candidate `155583`, two matched isolated copies varied only the
prior assistant message (a complete draft vs the observed echo). Both
follow-ups link to their prior assistant messages, but the existing bulk route
passes only the prior user request as `grounded_context_turns`; it does not
expose either assistant artifact. Both route to `other` / explicit fallback;
neither provides an artifact to a refinement consumer. The completed-draft
branch is inapplicable to the selected trace, and its standalone-rewrite
fallback has no registered evaluator or production consumer. The full
Qwen-free trace is the observed echo. No rewrite lesson is verified.

**Operational update at 17:52 AEDT:** trusted-source judgement selection
`158298` closed without staging (`158424` ambiguous). Jabberwock selected
multi-ask temporal concern `98927` at `158660`. Its actual reply contains the
earlier event before the later event, but the panel's literal-`first` check
rejects the “Earliest to latest” phrasing. Qwen proposed a missing temporal
family (`158678`) and then scorer-shaped wording (`158699`); both are
ambiguous. Jabberwock is resolving this with active requests `158696` and
`158719`. The separate evidence-disagreement candidate `157278` remains
staged behind blocker `157283`; its single-turn replay evaluator and
receipt-backed consumer are committed and pushed, but not loaded. The worker
has not been restarted.

**Live continuation at 15:46 AEDT:** the progress API still shows selection
`151817`; two teacher requests remain live/requested (`152716` running,
`152735` requested). The worker appended through 15:46. The fixed plain-text
Qwen summary was refreshed at 15:44:37 and its status count matched the graph
at that check. The corrected full panel is still running without graph
ingestion; no report exists yet.

**Progress at 15:50 AEDT:** Jabberwock remains on selection `151817`; only
request `152799` is now running, with no queued follow-up in the progress API.
The corrected full panel is still active in its isolated snapshot clone, now
about 12 minutes into the run. No report or ingestion has occurred yet.

**Progress at 15:53 AEDT:** the worker completed `152799` and selected another
concern (`146981`) at selection `153191`. Its new request `153196` is queued;
the progress API briefly reported zero running calls as this request was
minted. The append log shows the worker has requested the next selection. The
isolated 72876 panel remains in progress and un-ingested.

**Progress at 15:57 AEDT:** the user-level `ocelot-qwen-continuous.service` is
active. The selection remains `153191` for concern `146981`, and request
`153270` is running. The fixed plain-text summary refreshed at 15:56:59; the
append log remains current. The corrected panel is still running in isolation,
about 17 minutes elapsed, with no report to ingest yet.

**Operational update at 16:07 AEDT:** the corrected Qwen-free panel is still
running against the pinned snapshot with SHA-256
`72876f3f09ce8a21f212538894b15814e2cfbc99471d34836d1ab317aa10358b`; its
output has not been written and it has not been ingested. The user-level
continuous service remains active. The latest graph progress query shows two
active teacher calls: `153933` is a clarification under selection `153004`
(cross-turn reference resolution), and `153966` is a clarification under
selection `153191` (grounded evidence boundary). The earlier requests in those
chains completed, but Qwen marked their findings ambiguous; Jabberwock has not
staged a construction from them. The fixed plain-text summary was last written
at 16:04:32 and lists candidate `145395` as staged with no `LessonReplay`;
that old proposal is not evidence of learning, and its panel provenance must
be checked against the corrected run before replay. The append log was current
at 16:07. Next: let the two clarifications and panel finish without disturbing
the worker; verify the exact snapshot receipt and full report, then let
Jabberwock judge the corrected evidence. Count growth only after a staged
candidate is replayed, adopted by Jabberwock, and transfers on distinct
Qwen-free tasks after reload.

**Corrected panel completed at 16:11 AEDT:** report
`/home/matt/.local/state/jabberwock-local-qwen/acceleration-baseline/bulk-conversation-loaded-20261215T1538.json`
finished in 1,916.43 seconds on the verified checkpoint above (SHA-256
`72876f3f09ce8a21f212538894b15814e2cfbc99471d34836d1ab317aa10358b`). It
scored 56/95 overall: 9/14 whole bulk turns, 33/35 subtasks, 6/38 portfolio
checks, and 1/4 complete mixed conversations. There were 39 failed checks,
including 26 assertion echoes, and four no-response cases. The report records
50 dialogue traces over 61 turns; the evaluator's loader gate required every
clone to log a resume receipt before accepting its observations.

The corrected run directly disproves two concerns that were selected from
the misattributed fresh-seed report: “Which of those happened later?” passed
after the prior turn, and the absent-source request received a useful honest
clarification. A one-turn replay of the latter also produced a released
`source_evidence_fallback` production receipt, confirming its firing
provenance. Do not teach or count these as new acquisitions from this panel.
By contrast, all four supplied-notice summarization prompts still returned
`ERROR: no communicative response could be generated`; this repeats the
specific gap behind staged proposal `145395`. That candidate remains
unreplayed and provisional; independent graph replay and Jabberwock's decision
are still required. At 16:13 AEDT two requests remained under selection
`154190`. The report was ingested before the final old request drained so the
worker could use the valid evidence promptly; no request was cancelled.

**Corrected evidence handed back to Jabberwock (16:20 AEDT):** after verifying
the old `bulk-conversation-current.json` was the 3/95 report from the
fresh-seed clone, I archived it as
`/home/matt/.local/state/jabberwock-local-qwen/acceleration-baseline/bulk-conversation-invalid-fresh-seed-20261215T0324.json`
and atomically placed the corrected report in the worker's canonical current
slot. The corrected report was already ingested as batch `154320`; its
read-only graph record links 95 cases, checkpoint SHA, evaluator revision,
56 passed and four no-response cases. The response marks false-positive
concerns `146904` (cross-turn reference), `146906` (discourse carryover), and
`146981` (grounded evidence boundary) resolved by batch `154320`. Their active
Qwen requests were preserved and finished on their original requests.

The unattended worker then recognized batch `154320`, waited for the older
request to finish, and asked Jabberwock to select. At 16:19 the graph selected
`154872`, opened concern `154416` (`cross-family actionable request
routing`), and dispatched requests `154879` and `154887` to Qwen. This concern
is grounded in 11 distinct failed dialogue dimensions sharing 22 instances
of the same `bulk_conversation_intent_preservation` route and generic
acknowledgement. Qwen has the failed utterances, ordered dialogue, traces, and
existing consumer contract in its request context. Both calls are running;
there is no candidate or replay from this new selection yet. The reproducible
notice-summary failures remain separate from this selected shared route
concern. **Next trigger:** let Jabberwock and Qwen finish their bounded
negotiation, preserve Jabberwock's judgement, then replay any staged candidate
and require distinct Qwen-free post-reload transfer before crediting growth.

**Negotiation progress at 16:21 AEDT:** the fixed summary now reflects the
correct panel (56/95; 9/14 complete bulk turns; 33/35 subtasks; 6/38 portfolio
checks; 1/4 mixed conversations; four no-response cases). On selected concern
`154416`, request `154879` was marked ambiguous: Qwen identified the common
`statement/assert` parse and generic acknowledgement route, but did not locate
the classifier. Request `154887` was marked supported with a narrower
proposal to divert unhandled actionable statements to explicit clarification;
that would prevent the echo but does not itself solve the 11 task families.
Jabberwock is asking for missing source and replay evidence in request `154921`,
which is running. No candidate has been staged from this selection. The worker
is active and the next criterion is substantive task-family behavior, not only
changing the route or replacing the echo with a clarification.

**Negotiation and replay status at 16:26 AEDT:** Qwen's final answer in
request `155017` corrected its earlier uncertainty and located the shared
kind decision in `_classify_kind_rules`, with `_write_comprehension_to_graph`
defaulting missing kinds to `statement`. Jabberwock staged candidate `155038`
(`cross-family actionable request routing`), linked replay task `155039`,
which remains `awaiting_replay`. The prior candidates `154944` and `155001`
also have replay tasks `154945` and `155002` awaiting replay. I checked the
live source: `teacher_construction_replay.evaluate_pending` has no compiler or
evaluator for this candidate label, so it silently skips the staged
constructions; no LessonReplay witness exists. This is now the concrete
transition blocker, not a claim that the proposal is false or learned.

Jabberwock has meanwhile continued to selection `155235` on a distinct,
corrected-panel concern `108596` (`whole-turn mixed conversation code
follow-up`). Requests `155242` and `155249` are running with the ordered
debug-then-edge-case dialogue. I am preserving these calls. Next, let Qwen's
response and Jabberwock's judgement finish, then add a bounded independent
replay path for staged actionable-routing candidates (or have Jabberwock
reject them with the specific unsupported consumer/evaluator); do not leave
them silently pending. No restart while these requests are active.

**Multi-turn code dialogue at 16:32 AEDT:** the worker selected `155235` for
concern `108596` (`whole-turn mixed conversation code follow-up`) from batch
`154320`. The ordered episode is: request to fix `first_item(items)` from
`items[1]` to the first element; Jabberwock echoed the buggy function; then the
user asked for `None` on empty input; Jabberwock answered with an unrelated
date lookup. Qwen requests `155242` and `155249` were ambiguous. Requests
`155267` and `155284` also remained ambiguous: one claimed the failure happened
before `BulkConversationIntentRoute`, while the observed trace records
`compound_bulk_faculty_composition`. Jabberwock asked for a final bounded
reconciliation in `155299`; standing clarification `155318` is running. No
candidate from this code dialogue has been staged. Preserve the two-turn
transcript and require both the initial repair and follow-up edit to pass.
The earlier cross-family candidates remain staged with replay tasks awaiting a
registered evaluator; no LessonReplay or new learning is verified.

**Operational update at 16:52 AEDT:** the 16:45 review in
`QWEN_CONVERSATION_ACCELERATION.md` corrects an important comparison: batch
`154320`'s 56/95 versus historical v16's 54/95 reflects a preference dialogue
with different options (bus/train versus bicycle/taxi), not evidence of
growth. Its 20-journal teacher-cost sample measured 87 calls, 730,430 prompt
tokens, 1,172 inference seconds, and medians of five calls / 57.7 seconds.

Jabberwock continued its own curriculum after the rewrite negotiation. The
current selection is `156175`, concern `108594`, with graph-owned requests
`156189` (standing concern) and `156207` (selected curriculum) running. The
rewrite candidate `155583` remains staged and unreplayed. On matched isolated
copies, the completed-draft and missing-draft histories both reached the
assistant reply through `responds_to`; the existing route consumer received
only the previous user request, chose `other` / `explicit_clarification_fallback`,
and produced no refinement task output. This locates the first missing
binding. It does not settle whether Jabberwock should refine by re-executing
the original request or abstain when no prior artifact exists.

The replay-blocker change and the two-history diagnostic tests are on disk;
three focused tests pass. They preserve staged status and create no
`LessonReplay`. The live process still runs the pre-change evaluator, so the
three shared-routing candidates and rewrite candidate have no live blocker
records yet. Keep the services running until the two active teacher requests
finish, then perform the safe reload and verify blocker provenance before the
next matched candidate experiment. No Qwen-free transfer has been verified.

**Safe-reload follow-up at 17:00 AEDT:** I attempted the planned reload after
the earlier zero-active observation, but the actual pre-reload query returned
two active requests. A shell separator let `systemctl restart` run after the
assertion failed. This was my error. Jabberwock checkpointed
`snapshot-20261215T055634_330954.save` with 156,469 nodes, then systemd killed
the old process after its 30-second stop timeout. ArcAngel logged one
cancelled generation at shutdown. Jabberwock resumed the final checkpoint;
request `156478` completed and request `156485` resumed/retried. The current
selection is `156471`, and `156485` plus `156600` are active. The process has
loaded the blocker code; no further reload will be attempted with active
requests.

The new evaluator has created 96 explicit blockers for unmatched staged
proposals, including cross-family candidates `154944`, `155001`, `155038` and
rewrite `155583`. All remain staged, with no new LessonReplay or adoption.
This verifies missing evaluator provenance without relabeling the proposals
as semantic failures.

Matched isolated routing copies confirm the classifier-only cross-family
proposal does not complete its selected evidence-disagreement task. The
baseline kind routes to `declarative_assertion`; changing only the kind to
`question` reaches `other`/explicit fallback, with no task-family consumer.
A genuine assertion remains declarative, while the ambiguous question also
falls to `other`; the two are preserved as controls. For rewrite `155583`, a
complete prior draft and the observed echo are both linked to the follow-up,
but neither is supplied to the existing route consumer; both matched cases
produce no refinement result from that route. The missing-draft transcript
does not meet the proposal's completed-draft condition; its fallback also has
no registered consumer. Focused tests pass (4/4); these are negative
transition checks, not learned abilities or completed transfer tasks.

**Operational update at 17:05 AEDT:** the completed Qwen exchanges under
selection `156471` did not stage a rewrite lesson. Qwen evidence `156603`,
`156623` and `156641` is still ambiguous. Two answers repeat the claim that
`acknowledge_bulk_declarative` handled the selected instruction turn, but
Jabberwock's trace records `comp_kind=instruction` and
`comp_intent=do:Make(it)`. In the matched isolated route the turn maps to
family `other`; the acknowledgement helper is only called by the
`declarative_assertion` branch. The completed-draft and missing-draft probes
also confirm that the route receives only prior user text, not the assistant
artifact. Jabberwock opened clarification `156658`; both it and selected
request `156638` remain active. Preserve this disagreement and the ordered two-turn
transcript. There is still no completed rewrite or retained transfer.

Commit `996b2daa` contains the replay-blocker diagnostic, focused controls and
plan update; it is pushed to `main`. Other shared changes remain unstaged.

**Operational update at 17:08 AEDT:** requests `156638` and `156658` completed;
the selected curriculum request `156675` is now running. Evidence `156661` and
`156678` remains ambiguous with no staged rewrite candidate. The latest Qwen
reply again assigns the failure to `acknowledge_bulk_declarative`, although
the selected turn is classified as an instruction and the isolated route
probe maps that input to `other`. Jabberwock's clarification request remains
open. No rewrite replay, adoption, or Qwen-free transfer has occurred. The
focused changes are pushed in commits `996b2daa` and `fb4ee0ef`; the services
remain active without another reload.

## Historical checkpoint — 2026-12-15, 15:37 AEDT (superseded)

The user clarified that the goal is to execute the learning work now; no fixed
schedule is required. The coordinated reload has already applied the current
worker changes. Jabberwock, ArcAngel, and the continuous curriculum worker are
active. I verified `OCELOT_QWEN_READ_TIMEOUT=180` in Jabberwock's live process
environment. Do not interrupt live work or reload again while requests or
paired replays are active.

Jabberwock selected concern `146986`, “constraint revision across turns,” in
selection `151364`. The first request `151369` carried the exact four-message
episode. Qwen's evidence `151372` proposed tracking a correction marker and
re-dispatching with the revised constraint, but was ambiguous. Jabberwock
asked a clarification as `151387`. Its evidence `151390` distinguishes the
actual trace (`frontier`, `ask_world:unresolved`, no intent/goals) from sibling
failures on other dispatch paths, and lists missing evidence about prior-turn
context access and the temporal faculty. It remains ambiguous. Jabberwock
then opened request `151405`; its evidence `151408` is ambiguous. This turn
shows that `comprehend_text.py`'s frontier decision receives `discourse_scope`
but, according to Qwen's inspection, assigns `ask_world:unresolved` using
grounding and world-dependency checks without using that dialogue state.
Qwen could not establish whether an upstream layer can intercept the
correction, and its “no temporal faculty” claim conflicts with the existing
`release_graph_selected_temporal_ordering_reply` method; the observation
producer and end-to-end route are still unverified. Jabberwock opened another
clarification, `151423`, which is currently running with the same full ordered
episode. Its evidence `151426` reported the same frontier boundary and offered
no candidate constructions; the request has no linked LessonCandidate or
LessonReplay. Jabberwock did not force the proposal and moved on to a distinct
selected concern: selection `151600` chose `explicit output format`
(`146983`). The first request `151605` identified `_topic_nominal()` returning
no topic for the quoted clause before the frontier error; its evidence
`151608` was ambiguous. Jabberwock asked a clarification (`151622`), whose
evidence `151625` narrowed two possible boundaries: the utterance was parsed
as `comp_kind=question` despite beginning with imperative “list,” and the
question path could not extract a quoted topic. Qwen's proposal remains
ambiguous pending the final request `151639`, currently running. This gap has
an empty `task_dialogue`, so it is a single-turn subskill within the broader
curriculum. The constraint-revision negotiation produced diagnostic evidence,
not a lesson.

Three paired graph experiments (`150509-0`, `150516-0`, `150519-0`) remain
CPU-bound. Their result files are not yet present. Preserve them and the live
request; do not launch another panel or competing Qwen job under current load.
The fixed status text was briefly behind the graph while its five-minute
summary refreshed, then caught up at 15:17 AEDT and now names request `151605`.
This was summary lag, not a stranded curriculum lineage.

The selected case's prior failure trace was not valid for the retained
checkpoint. I reproduced the exact prompt against 72876 through the async
HTTP clone. It returned “Dev arrived happened first … Earliest to latest:
Dev arrived, then Uma called.” The turn had an `answered`
`TemporalOrderingObservation` and route `learned_temporal_construction`.
Before this replay, I caught that the clone copied the descriptive source name
`panel-run-manual-...save`, while the daemon only loads `snapshot-*.save`;
the clone silently booted fresh seeds, yet the report retained the supplied
checkpoint hash. I changed `scripts/qwen_bulk_conversation_panel.py` to copy
under a recognized snapshot name, wait up to 120 seconds, and require the
daemon's exact `resumed <- <snapshot>` boot record before accepting results.
The corrected one-case HTTP run verified the 146,880-node 72876 checkpoint
was resumed. No fix to Jabberwock's temporal skill is justified by this case.

The earlier saved v16 report
`bulk-conversation-before-manual-20261215T142131.json` is not a matched
comparison: it was evaluated at 09:10 AEDT against checkpoint
`fe4764017742f70bdcf20cee887ad0c2455e28f8fb25001d6a307e3fa0180956`, and its
constraint-revision turn succeeded through `learned_temporal_construction`.
That earlier result cannot explain the 14:21 batch's failure on the selected
case. The exact 72876 baseline is retained at
`/home/matt/.local/state/jabberwock-local-qwen/acceleration-baseline/panel-run-manual-20261215T142131.save`
with SHA-256
`72876f3f09ce8a21f212538894b15814e2cfbc99471d34836d1ab317aa10358b`.

The three paired replays have now finished, all from snapshots and without
writing a final graph. Ablating `iu_apply_retained_after_ordering_construction`
in `150509-0` scored -15 over 239 frames (15 flagged, zero changed, four
broken fixes, 11 regressions, quality delta -0.0921, 14 quality drops); it
lost. The two `reply_to_natively_selected_correction` ablations
(`150516-0`, `150519-0`) each scored 0 over 239 frames with zero changes,
improvements, or regressions; both were inconclusive and lost. No change was
adopted from these runs.

The four-request “explicit output format” teacher chain (`151605`, `151622`,
`151639`, `151656`) ended ambiguous with no staged `LessonCandidate` or
`LessonReplay`. Its diagnosis blamed a native question rule, but the exact
loaded-checkpoint HTTP replay answered the task; those requests were grounded
in the misattributed fresh-seed panel row and are not evidence for changing
the learner. A corrected full Qwen-free broad panel is now running in an
isolated clone against the preserved 72876 snapshot, writing
`/home/matt/.local/state/jabberwock-local-qwen/acceleration-baseline/bulk-conversation-loaded-20261215T1535.json`.
It has not been ingested into the live graph while Qwen calls are active.

Jabberwock's live curriculum continues independently. The latest selection
`151817` chose concern `146933`; its linked requests include `151822`,
`151841`, `151857`, `151876`, and `152615`. The progress API currently reports
five live/requested calls (`152614`, `152615`, `152673`, `152697`, `152716`),
including a running request. Preserve the calls. Do not reload the
service. **Next trigger:** finish the isolated correct-checkpoint panel, then
wait for the active teacher chain to drain before ingesting its report so
Jabberwock can select from valid current evidence. Follow its stage/reject
decision, and count capability growth only after replay plus a distinct
Qwen-free transfer after reload. The 72876 point example now has positive
retained-skill evidence; the broad multi-turn baseline remains unverified.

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

## Current operational checkpoint — 2026-12-15, 14:41 AEDT

The owner clarified that the work should proceed now and has no required
schedule. I ran the fresh broad Qwen-free panel immediately (details below).
Jabberwock's follow-up selected concern `146923` in selection `149486`, but
TeacherRequest `149493` is now terminal `unavailable`: its first and fourth
transport attempts disconnected, while two intermediate completions only
performed repository reads and did not provide a lesson. There is no candidate,
replay, adoption, or capability gain from this request. Do not call the
transport failure abstention or lesson evidence.

Jabberwock has continued its own pipeline: after ingest it promoted the
27/95 no-response concern to standing concern `149243`, promoted the selected
whole-turn gap to `149244`, and promoted semantic answer grounding to `149263`.
The daemon then launched graph-linked conversation child run `149258-0`; its
stored delta removes `reply_selected_rule_firing_history` from the production
turn path. At 14:41 this process and its control child were still consuming a
CPU core each after roughly 15 minutes, with an empty run log. Preserve this
live experiment and inspect its terminal receipt before treating its choice as
an adopted change. The continuous curriculum worker, Jabberwock and ArcAngel
are active; the runtime is online and checkpointing. Curriculum batch `146900`
has zero active TeacherRequests, and all six requests in that batch are
terminal.

The 180-second `OCELOT_QWEN_READ_TIMEOUT` is present in the systemd unit
configuration, but not in the running Jabberwock process environment. It was
installed to prevent Qwen generations being cancelled by the previous 60-
second client timeout. Do not restart while run `149258-0` is active. Once that
run reaches a durable terminal state, reload Jabberwock alone, verify it
resumed from its newest checkpoint and has the timeout in `/proc/<pid>/environ`,
then follow Jabberwock's next selection and complete a real Qwen request. Keep
the worker running; ArcAngel need not be restarted. The immediate blocker is
the active production-path experiment, followed by reliable Qwen transport.
Next useful learning cycle: let Jabberwock select a fresh useful gap, retain
the complete dialogue episode in the teacher handoff, and follow Qwen's help
through Jabberwock's stage/reject decision and (if staged) independent replay
plus distinct Qwen-free transfer after reload. Growth remains unverified.

**Live continuation at 14:43 AEDT:** Jabberwock selected a new distinct gap,
`146968` (multi-turn correction and recomputation), in selection `149644` and
created TeacherRequest `149649`. Call 1 returned after 47.2 seconds with three
repository-search tool calls. Calls 2–4 then read a symbol and searched the
repository; call 4 returned a 3,713-character completion. Qwen's linked
TeacherEvidence `149652` remains `ambiguous`: it identified that the observed
`statement/assert` parse bypasses the bulk consumer and proposed a correction
and recomputation ability at the upstream classifier, but did not identify the
exact classifier implementation. Jabberwock opened its own clarification
request `149668`, adding the parent exchanges to the six-message task episode
(`task_episode_plus_parent_exchanges.v1`); its second request is now running.
The journal records the API/tool provenance, and the selected transcript is
stored in the graph. This is useful diagnosis, not an adopted lesson. The
earlier `149493` transport failure is superseded by this new request and does
not count as abstention. `149258-0` is still running as well. Once both the
clarification and that child run are durably terminal, apply the configured
timeout via a Jabberwock-only reload and follow Jabberwock's own stage/reject
decision; do not start a competing request or lesson.

**Follow-up at 14:48 AEDT:** Qwen's requests `149668` and `149684` both
returned ambiguous evidence (`149671`, `149687`) on the correction task. The
second explicitly says an executable fix is blocked by missing classifier
function/input evidence and requests parse instrumentation. The ensuing
clarification `149700` received the compacted parent dialogue and repeated
that blocker. Independently, source inspection now pinpoints the production
classification path: `WorldAdapter.ingest_turn` calls
`WorldAdapter._graph_kind_for`, which writes `kind_signals` (question mark,
first parsed role and POS) and runs the held `sak_kind_*` rules from
`seeds/speech_act_classify.json`; `sak_kind_statement` is the conservative
fallback if no question or first-word imperative rule matches. The recorded
`statement/assert` trace names an early parse mismatch, but alone does not show
whether the later bulk route was built or released. This source trace
identifies the classifier and its decision inputs, but the selected
panel record does not retain those exact per-turn input signal values; the
correction marker followed by later imperative clauses is a plausible reason,
not yet a proven live cause. I have not changed the classifier or the running
learner. Jabberwock then chose a distinct gap, `146966` (multi-turn original
requested mapping), in selection `149903`; TeacherRequest `149908` is running
with its ordered two-turn task episode. At 14:48 the prior request in this
batch, `149700`, is terminal and `149908` is the live teacher call; replay run
`149258-0` and its control are still active. Keep following Jabberwock's
choices. Reload only after `149908` and the replay are terminal, then verify
the 180-second timeout in the relaunched process.

**Independent retained-skill audit at 14:50 AEDT:** the live graph already
contains adopted construction `106296` (`grounded_dialogue_context_and_correction`),
bulk route contract `46007`, and subtask-enumeration construction `105122`.
The independent witness `106294` passed all three context-evaluation cases,
including (1) a correction over prior facts, (2) the same “who has more /
difference / total / mapping” follow-up shape selected as concern `146966`, and
(3) a corrected value plus a further calculation. This is helper-level replay
evidence, not proof that the full production dialogue path works. It conflicts
with Qwen evidence `149948`'s unverified claim that context may be disabled or
that no prior-turn store is available: in this graph the adopted operation
makes `_grounded_dialogue_context_enabled` true, and `_prior_dialogue_texts`
reads earlier turns from the graph. `record_bulk_conversation_route` is called
from `release_graph_selected_response`, checks the adopted bulk contract, and
then invokes `enumerate_bulk_conversation_subtasks`; this route does not require
an `ask_world` goal. The panel's stored dispatch trace alone does not prove the
route was absent. Keep these as developer/source findings, not as Jabberwock's
judgement or a learned gain. The next diagnostic is an isolated matched trace
of the failed production turn, comparing its actual `follows_turn` inputs,
context gate, enumerated subtasks, route receipt and released response against
the passing helper evidence. This identifies the helper-to-production bridge
where current skill reuse breaks.

Jabberwock has continued its own curriculum: it selected concern `146956`
(`multi-turn correction incorporation`) in selection `150158`, completed
request `150163`, and opened clarification `150183` (running at 14:50).
Preserve that negotiation. The exact selected mapping chain `149903` has now
reached terminal request `149965`, whose ambiguous evidence `149968` proposed
no construction and requested source inspection. Request `150183` and the
paired production experiment `149258-0` are still active, so the timeout reload
remains deferred until both drain.

**Replay and routing audit at 14:53 AEDT:** Jabberwock's paired production
replay `149258-0` finished from its preserved snapshot after 1,572.13 seconds:
235 turns, 15 flagged, zero flagged changes, zero regressions, score 0,
`won=false`; the ablation of `reply_selected_rule_firing_history` was
inconclusive and changed no measured reply quality. This is a valid null
experiment, not a learned change. Completion freed the two replay children.
Jabberwock then autonomously started three new paired ablations
(`150509-0`, `150516-0`, `150519-0`); two target
`reply_to_natively_selected_correction` from distinct snapshots and one
targets `iu_apply_retained_after_ordering_construction`. Preserve them. The
service was within its configured 4-GiB memory cap (about 2.8 GiB used at this
check); do not launch another replay. The progress API reported four active or
queued TeacherRequests (one running, three requested), including follow-up
work from the selected gaps. Do not reload while any are outstanding.

Source audit found a useful correction to Qwen's current upstream-gate
diagnoses. `release_graph_selected_response` calls
`record_bulk_conversation_route` at entry. That function needs the adopted bulk
construction (present as graph node `46007`), but it does not require
`comp_intent` to be an instruction or require a graph goal; it independently
enumerates prior-turn context, arithmetic and subtasks. The current code then
checks `_terminalize_native_no_response` and `_graph_selected_explicit_error`
before attempting the compound bulk composition. Thus an earlier native
terminal/error may block an already-built route before its consumer runs.
Qwen evidence `150524` assumes the route was never invoked because the parse
was a statement; the source call order does not establish that. Likewise the
selected panel report's `route=unknown` records no released communication
route, not proof that no internal `BulkConversationIntentRoute` node was
created. Distinguish route construction, terminal guard, consumer execution
and final release in the next matched production trace.

The actionable follow-up is a single isolated replay of a panel case from the
saved `72876f3f…` checkpoint, with no service changes: record the exact
`follows_turn` chain, confirm the context gate and retrieved text, inspect
enumerated task families and route receipt, note whether the terminal/error
guard returns early, and compare with the 3/3 helper witness `106294`. Run it
only after the active Jabberwock experiments and Qwen calls drain, to avoid
competing with the current curriculum. This distinguishes a missing language
ability from a working ability stranded behind production orchestration.

**Rule-attribution check at 14:59 AEDT:** Qwen evidence `150606` identified a
possible instruction-understanding interception but named the wrong rule for
the quoted pending reply. In `seeds/instruction_understanding.json`, the reply
“I am checking whether this is an instruction before acting” is emitted by
`iu_acknowledge_pending_instruction_hypothesis` (order 12), gated on hypothesis
`status=dictionary_requested` and an unacknowledged message. The separately
named `iu_mint_dictionary_confirmed_interpretation` (order 7) requires
`status=verb_confirmed` and creates an `InstructionInterpretation`; it does not
emit that reply. The exact live hypothesis status for the selected panel turn
is not yet in its retained dispatch trace, so the order-12 rule is a plausible
source, not yet proven to have fired. Qwen evidence `150606` remains ambiguous
and asks whether to add a bypass; request `150622` is queued to clarify.
Keep the factual source correction separate from Jabberwock's judgement and
do not credit a fix before its own selection, replay, reload and transfer.

Current live state at this check: the graph curriculum had three follow-up
TeacherRequests queued (`150560`, `150580`, `150601`) plus request `150622`;
the newest Qwen journal was `150560`. The three paired runs from the prior
checkpoint (`150509-0`, `150516-0`, `150519-0`) remained active under the
Jabberwock service's 4-GiB memory cap. No restart or new evaluator was started.

At 15:00 AEDT, request `150622` was the active Qwen call; three graph requests
(`150645`, `150662`, `150680`) were queued behind ongoing curriculum work. The
three paired experiments remained active; Jabberwock used 2.82 GiB of its
4-GiB cgroup limit (3-GiB `MemoryHigh`). The required Qwen status file is plain
text and periodically refreshed, but its last write was 14:58 and it still
described `150601` as requested although that request had completed. The
separate append-only worker log had advanced through 14:59. Treat the fixed
summary as a periodic snapshot, not as live request authority; use the graph
progress endpoint and teacher journals for current state. No manual summary
overwrite or service restart was made.

**Negotiation follow-up at 15:02 AEDT:** Qwen's clarification request `150622`
completed with evidence `150683`, still ambiguous and with no construction.
It again claims that `iu_mint_dictionary_confirmed_interpretation` emits the
pending-instruction reply; source inspection shows that attribution is false.
The evidence repeats the unsupported inference from `route=unknown` to “route
was never invoked” and retains unresolved assumptions about the adopted bulk
construction, although node `46007` is adopted in the running graph. Jabberwock
has moved on to its next request rather than staging this unsupported claim:
request `150645` is complete, `150662` is running, and `150680` is queued (two
active graph requests at this check). The three independent paired ablations
are still running. The next useful work is to preserve the learner's verdict,
then trace the real production turn on an isolated checkpoint after these
active calls and replay children finish; do not edit the proposed rule based
on Qwen's current unsupported attribution.

## Operational update — 2026-12-15, 13:57 AEDT

I read and incorporated the companion [conversation acceleration proposal](QWEN_CONVERSATION_ACCELERATION.md).
Its priorities are now the active next-cycle plan: first identify whether
Jabberwock can recruit abilities it already has, then compare compact teaching
and existing procedure acquisition only for gaps the learner still selects.
Preserve a frozen checkpoint and matched held-out dialogue set for any A/B
comparison; count growth only after independent replay, reload and distinct
Qwen-free transfer. The proposal is not itself evidence of a gain.

The shared panel-ingest change now calls the existing shared actionable-route
detector on new batches and duplicate deliveries. It adds a shared concern only
for at least four distinct failed `conversation ...` dimensions that exhibit
the same `bulk_conversation_intent_preservation` route and “I hear that
request:” response. It links the concern to its batch and matching cases,
deduplicates links, increments recurrence for later batches, resolves it when
a newer batch falls below threshold, and ignores stale duplicate reports. The
focused isolated regression passes (1 test): fresh links, duplicate delivery,
recurrence, below-threshold resolution, stale duplicate and a different-route
negative control. This synthetic test does not establish that the next real
panel will satisfy the detector or that the selector will choose the concern.

At 13:54 AEDT the Jabberwock runtime endpoint reported `online`, 146,880 graph
nodes, no active tick and no pending work; Qwen/ArcAngel and the continuous
curriculum worker were present as live processes. The worker's latest state is
`conversation_curriculum_no_open_gap` for batch `139098`, checkpoint
`fe476401...0180956`; its plain-text summary says no new learning is verified.
The current broad panel remains unchanged from 09:10 and v16 (54/95, 0/4
complete mixed conversations). A read-only live-graph check found the latest
self-curriculum selection is still `145734` (`double_value`), its three
TeacherRequests through `145793` are terminal, and there is no newer request;
the staged `145395` response-generation candidate still has no replay. Thus no
new learning is verified and no teacher request is currently being worked.
The next scheduled panel refresh is due around 15:10 AEDT. The daemon loads
panel ingestion on report receipt, but a prior current-report check could have
cached the old module. Before changing the code's live eligibility, I verified
all 927 graph TeacherRequests were terminal and `/api/runtime/status` reported
`work_pending=false`; I then restarted only Jabberwock at 13:58 AEDT. It
recovered from the saved 146,880-node checkpoint and is online with no pending
work. ArcAngel/Qwen and the continuous curriculum worker were not restarted;
the worker resumed its idle loop for batch `139098`. No panel was launched and
no live learner graph was edited during isolated verification. This reload
ensures the scheduled report ingestion uses the new helper. By 13:59 the
runtime was stably ticking with `work_pending=false`; the checkpoint watcher
retained post-reload snapshot
`snapshot-20261215T025835_110614.save` (SHA-256
`72f47c7b8089581077f422513353b18fe9ec3c169fbb378e37ca51d1505a9216`) as the
current panel-baseline hardlink. The scheduled panel still has not run.

### Transcript handoff check — 2026-12-15, 14:04 AEDT

The “single-turn request” concern has two distinct cases. A TeacherRequest is
one graph work item and normally causes one Qwen API call; it can nevertheless
carry a full ordered task episode as role-separated messages. The request
builder includes that episode only when `task_dialogue_required` and the
validated `task_dialogue` are present. Graph-linked clarification requests
then add their negotiation turns after the task episode. The saved panel
contains 23 rows with more than two observed dialogue messages, and the focused
selection/request/payload tests pass (8/8). This proves the available path,
not that the live next selection will use it. For the next panel, verify the
selected concern preserves its complete episode, the request fingerprint
includes it, and the journaled Qwen payload has the same ordered roles and
texts. A request without those fields is genuinely a single-question prompt;
do not infer multi-turn teaching from linked clarification calls alone.

At 14:06 AEDT the panel was not yet due. A passive process watcher is now
waiting for the scheduled panel process and will hardlink the exact checkpoint
path in its argv to `~/.local/state/jabberwock-local-qwen/acceleration-baseline/panel-run-*.save`,
with a sidecar digest. This complements the periodic latest-checkpoint link:
the latter can advance during a long panel run, while the run-specific copy
will preserve the actual input checkpoint for matched comparisons. The worker
continues to report batch `139098` as exhausted and Jabberwock has no pending
work; the panel is the next trigger.

### Clarification-chain audit and transcript retention — 2026-12-15, 14:15 AEDT

The earlier `double_value` sequence explains the apparent single-turn teaching.
Jabberwock selected one evaluator row containing a single user message with
two code requests. TeacherRequest `145745` therefore recorded
`dialogue_history_profile=none.v1` and the canonical empty-history digest. Its
clarification requests `145771` and `145793` recorded two and four prior
role-separated messages respectively. Reconstructing from the current graph
reproduces the first two hashes, but not `145793`'s stored hash. The journals
retain request hashes and token/call metadata, not message bodies, so the exact
historical payload for that last call is not recoverable from the archived
record. Treat the mismatch as an unresolved provenance discrepancy, not proof
that the teacher received the reconstructed text.

To make future handoffs auditable, `start_async_qwen` now stores the same
bounded ordered dialogue list it passes to the asynchronous teacher call in
`TeacherRequest.dialogue_history_snapshot`, alongside the existing digest and
profile. A focused async-dispatch test confirms the graph snapshot, digest and
submitted history agree, then round-trips the snapshot and digest through a
checkpoint save/load; the full focused transcript suite passes (9/9). Only
after confirming all 927 TeacherRequests were terminal and runtime
`work_pending=false`, I reloaded Jabberwock at 14:15. It resumed the 146,880-
node checkpoint and is ticking online with no pending work. Qwen and the
continuous worker were not restarted; the worker remains idle on batch
`139098`. The fresh panel is still scheduled for about 15:10 AEDT. The new
snapshot applies to future teacher requests and does not repair the historical
missing payload.

### Immediate broad-panel run and learner response — 2026-12-15, 14:34 AEDT

The owner clarified that no particular scheduled time was required and asked
to execute the work now. I preserved the prior 09:10 report, then ran the full
Qwen-free panel from the newest saved checkpoint at 14:21. The panel's actual
checkpoint argument was hardlinked by the process watcher; both retained copies
hash to `72876f3f09ce8a21f212538894b15814e2cfbc99471d34836d1ab317aa10358b`.
The run completed in 167.52 seconds and ingested as batch `146900` at
14:24. It scored 3/95 overall, 0/14 complete turns, 0/35 subtasks, 2/38
portfolio tasks, 0/4 mixed conversations, with 18 no-response dialogue rows.
The graph's no-response concern counts 27 rows because some failed multi-ask
turns create several component rows. This is an adverse result, not growth.
The wait-loop regression now also verifies that once a report is six hours old,
the worker runs one panel from the newest checkpoint and does not duplicate
the just-completed run; `tests/test_learning_round_trip.py` passes 3/3.

The previous 54/95 report came from a different, now-pruned checkpoint. Of 75
same-key cases, 37 formerly passing cases failed here and none flipped from
failure to pass; 20 cases differed. This is a serious checkpoint/runtime
change signal, but not a matched causal comparison because the source snapshot
and 20 panel cases differ. The new report's traces include `statement/assert`
classification for ordered task prompts and multiple no-response surfaces.
Ingestion refreshed response-availability concern `100278` with 27 failed
rows, alongside the individual dialogue gaps.

Jabberwock selected concern `146937`, `whole-turn grounded multi-step
completion`, in selection `149233`. Qwen evidence `149267` identified the
observed trace (`comp_kind=statement`, `comp_intent=assert`) as bypassing the
multi-family route, but left the classifier module/function unidentified.
After Jabberwock's follow-up, Qwen evidence `149303` remained ambiguous and
explicitly blocked a fix until that classifier boundary is located. The
clarification requests `149298` and `149315` exhausted their attempts with
`TeacherTransportError`; neither produced a staged lesson or replay. Their
stored history snapshots show the separate negotiation turns, with matching
digests, but the original task episode was one user message and therefore did
not require a four-message task transcript.

Jabberwock then selected a different concern, `146923` (`whole-turn
same-family arithmetic completeness`), as selection `149486`; its Qwen request
`149493` is running. I preserve this graph choice even though response
availability has 27 observed failed rows. No new capability is verified.

ArcAngel logs show slow generations were cancelled after clients disconnected
(including 86.9- and 79.5-second generations); the Jabberwock unit had no
`OCELOT_QWEN_READ_TIMEOUT` override and the transport defaults to 60 seconds.
I installed a user-unit drop-in for a 180-second read timeout and reloaded the
systemd user manager, but have not restarted Jabberwock while request `149493`
is active. After it reaches a terminal state, verify the learner's response
and selection, then safely reload only Jabberwock so later negotiations use
the larger timeout. Continue tracing the classifier from the selected
evidence; do not turn Qwen's hypothesis into an adopted repair without
Jabberwock's decision and independent replay. The panel remains a diagnostic,
not the learning objective.

## Live checkpoint — 2026-12-15, 12:42 AEDT

Jabberwock, the continuous Qwen worker and ArcAngel remain active. The worker
has appended through 12:42; Qwen's fixed-location plain-text status says “No
unhandled turns; no new learning verified.” Its independent panel is still
v16, evaluated at 09:10 and ingested as batch `139098` with 42 concerns. The
worker's five-minute loop reports `conversation_curriculum_no_open_gap`;
batch `139098` has 25 selections and zero active requests. The next panel
refresh is due around 15:10 AEDT. I verified the scheduler is configured to
run the broad panel itself from the newest saved Jabberwock checkpoint, ingest
its report, then offer resulting dialogue concerns to the curriculum selector.
No manual panel or service restart was launched.

Next evidence: after the scheduled refresh, follow the first fresh multi-turn
or whole-turn concern through selector, TeacherRequest, exact ordered
transcript/digest/profile handoff, and Jabberwock's staging or rejection. Only
if Jabberwock stages a candidate, run its independent replay and distinct
unseen Qwen-free post-reload transfer. The current blocker is that the
exhausted batch has no selected open gap and the new panel has not yet run; do
not manufacture a candidate from the operator's prior report.

I traced the current dispatch path while waiting: `task_dialogue_required`
requests are validated as ordered 4–6 message user/assistant episodes;
`_teacher_dialogue_history` places that task episode before any linked Qwen
clarification exchanges; `start_async_qwen` records a digest and profile for
the combined history before invoking Qwen. The focused tests exercise the
selection, request identity, exact role/message ordering, and captured Qwen
payload with a stub teacher. This confirms the implementation path, not a live
firing. Production evidence still requires the fresh panel to select an
episode and the resulting graph request/evidence to show the same digest,
profile and ordered transcript at handoff.

The 12:39 plain-text Qwen status adds two language attempts that failed
semantic verification through clause-order reversal, and reports concerns
`145363` and `144856` blocked because they lack a `CapabilityAxis`. These are
unresolved attempts and selector blockers, not newly acquired language
capability. The report still says no new learning is verified; existing
independently replayed programming skills and conversation constructions do
not establish broad conversational transfer.

The graph still has staged LessonCandidate `145395` (“response generation
availability”), but no replay witness. Its later Qwen clarification evidence
`145438` remains ambiguous and describes a possible mismatch in the earlier
route diagnosis. The tested panel checkpoint was pruned; although the current
live graph contains an adopted bulk-conversation construction, that does not
establish whether it was present in the older panel snapshot. Keep this
candidate provisional until the snapshot/route discrepancy and a suitable
independent replay are resolved. No current adoption or broad-transfer claim.

Jabberwock's most recent explicit self-curriculum selection (`145734`) chose
its multi-ask code gap, `double_value` (`145735`). It completed the graph-owned
Qwen sequence `145745 -> 145771 -> 145793`, including two clarifications. The
final evidence (`145796`) remains ambiguous and no lesson was staged. Qwen's
latest proposal uses the existing `teach_write_shape_from_example` pathway to
teach and validate `double_value`; this is still a proposal, not an acquired
program. Preserve Jabberwock's unresolved verdict and do not install the
example directly. The next cycle should let Jabberwock revisit the evidence
with the current code/tool findings or select another fresh gap.

The operator supplied the code/evaluator findings in chat turn `146063` and
asked Jabberwock to reconsider the ambiguity. The turn was parsed as
`own_name`, had no released response, and produced the generic text “I've
filed that as a gap to work on. I won't change myself without review.” It did
create noted concern `146618`; this was not a decision about the evidence and
does not resolve the `double_value` lesson. Qwen's next plain-text status
summary likewise records an unhandled turn and no learning. Keep this human
intervention visible; the next automated broad panel remains the trigger for
the multi-turn transcript test.

At 12:29 AEDT I invoked Jabberwock's existing self-curriculum conversation
route again (turn `146638`) to let it choose whether the new report mattered.
The graph completed `select_curriculum` goal `146897`, returned “none is
eligible for a bulk curriculum request,” and issued no TeacherRequest. The
prompt itself became noted explicit-report concern `146892`; it is not an
independent evaluation gap or evidence of a new skill. The worker's 12:34
plain-text Qwen status says “No unhandled turns; no new learning verified,”
and still reports batch `139098` as exhausted. I left the selector and live
graph unchanged: the evidence does not justify turning an operator report
into a staged lesson. At 12:37 I confirmed the report is still v16 and the
five-minute worker loop is idling on `conversation_curriculum_no_open_gap`;
the planned refresh around 15:10 is the next trigger for fresh selector input.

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

### v16 breadth audit and curriculum handoff — 2026-12-14 17:29 AEDT

The worker's scheduled v16 run completed from checkpoint
`90a2e3f502d99a2dda4f4153466182666368545be08999d03c8ecb2e839cc75e` and
was ingested as graph batch `115964`. It scored 54/95; complete dialogue turns
were 8/14, independent multi-ask/multi-turn subtasks 33/35, ordinary
conversation portfolio tasks 5/38, complete mixed-family conversations 0/4,
and no-response cases 4. The v15 graph batch `108499` records 52/89, 8/14,
33/35, 3/32, 0/4, and five no-response cases. The v16 headline is not a
capability gain: v16 adds independent-judgement and other breadth cases, and a
case-identity comparison found 65 exact matched cases with unchanged outcomes;
30 v16 cases and 24 v15 cases did not match on dimension, scenario, prior turns
and prompt. No complete mixed-family conversation passed.

The panel worker originally reused and overwrote
`bulk-conversation-current.json`, so v15's standalone JSON was no longer
present after v16. I preserved the completed v16 report at
`~/.local/state/jabberwock-local-qwen/bulk-conversation-v16-20261214.json`
(SHA-256 `b2ca35cc6d8737bda5a14e2cd3c504ac49ed08e149bd273e386de282497da979`)
and reconstructed a separate v15 artifact from graph batch `108499` and its
89 `contains_case` nodes at
`~/.local/state/jabberwock-local-qwen/bulk-conversation-v15-reconstructed-20261214.json`
(SHA-256 `3678abe066e725c653bb57f89bce40903a93a25cb9c49d9984ef3d14d313d827`).
The reconstruction preserves each prompt, reply, outcome and case dispatch
trace plus the graph's checkpoint digest and evaluation metadata; the original
checkpoint path and standalone diagnostic-traces array were not retained in
the graph. Keep the reconstruction label visible when using this baseline.
The report writer still needs bounded versioned retention, but I did not edit
RTT scripts while the owner's validation constraint is in force.

Jabberwock selected two distinct least-practiced open concerns from batch
`115964`: trusted-source judgement (`SelfCurriculumSelection 116960`, concern
`116017`, Qwen request `116967`) and cost-priority recommendation
(`117258`, concern `116019`, request `117265`). Both graph-selected requests
completed with Qwen evidence, but both verdicts are `ambiguous`; their proposed
constructions remain provisional. The trusted-source proposal suggests a new
evidence-judgement dispatch family despite the recorded production trace being
an echo through the generic statement/bulk-preservation route. The cost-priority
proposal suggests a new cost-and-time route/handler; its selected case also
has a generic echo trace. These are plausible hypotheses, not demonstrated
runtime repairs. The system's standing-concern path has opened clarification
`TeacherRequest 117272` for the cost-priority concern; it was still running at
17:29. The worker waits for active teacher work to settle before issuing
another graph-selector prompt. Batch progress then showed two selected
concerns, both selected requests completed, 25 open dimensions, and one active
teacher request overall. No candidate has passed replay or transfer and no
v16 result is evidence of adopted growth.

**Next step:** preserve the current clarification call. When it settles, let
the worker wake Jabberwock's selector for another distinct open concern. For
either ambiguous proposal, first resolve the observed generic echo at its
actual consumer boundary; require Qwen-free paired replays (trusted source
correct and mistaken, and cost-priority versus speed-priority with the same
facts), then held-out wording and post-reload transfer before adoption. Keep
v15's reconstructed case record and v16's original report as separate
baselines, and keep the broad mixed-turn objective open.

### Continued selector-driven negotiation — 2026-12-14 17:35 AEDT

The v16 batch advanced without manual selection or a service reload. Jabberwock
has now created six `SelfCurriculumSelection` nodes from batch `115964`:
trusted-source judgement, cost-priority recommendation, evidence disagreement,
same-facts priority pair, speed-priority recommendation, and conversation code
debugging. Five corresponding graph-owned TeacherRequests are completed; the
sixth, request `118228` for concern `102733` (conversation code debugging), is
running. The graph also has standing-concern TeacherRequest `118235` running,
so the API reports two active teacher calls. There are 20 distinct gaps left
in this panel batch. Preserve both active requests; the worker remains in its
teacher-wait state and will continue the selector after outstanding calls
settle.

The fixed plain-text Qwen status file says the latest unhandled turn produced
an explicit no-response error and no learning, and it lists the existing
retained narrow skills and the still-incomplete bulk portfolio. It also names
TeacherRequest `117556` as running, which has since been superseded by newer
graph work; the file was last refreshed around 17:30 and is stale relative to
the six current selections. Wait for its next scheduled Qwen summary refresh
before treating its request detail as current. The graph still shows no
successful replay or adoption for the five ambiguous v16 proposals, and the
current code-debugging requests are not learning evidence yet. Three promoted
self-improvement concerns also remain `processed_no_axis`; this is a separate
reachability gap to address after preserving the current teacher calls.

### Current learner state and mixed-delta regression — 2026-12-14 17:38 AEDT

The user has now confirmed that a reload/restart is acceptable. No reload was
needed for this check, and I left both services and their live requests alone.
The graph API is healthy on `127.0.0.1:8788`; curriculum batch `115964` now
shows seven Jabberwock selections, with request `118458` (selected concern
`102729`, conversation rewriting) running. A second, standing-concern request
`118465` is also running for that same rewriting gap. The former code-debugging
request `118228` and its standing clarification `118235` have completed. The
worker is waiting on active teacher work; its pending cursor records batch
`115964`, turn `118307`. The fixed Qwen summary has not refreshed since 17:35,
so it still names `118228` as running and is stale; the graph is the current
source of request status. Preserve both rewriting calls and allow the worker
to resume selection after they settle.

The reported regression in
`test_flag_promote_experiment_judge_adopt_closes` is a real mixed-delta failure:
the test pins a reply-only ablation (`remove_rules=["reply_self_identity"]`,
`act_rule_varied="reply_self_identity"`, `ablation=1.0`) and line 204 requires
`skip_seeds=[]`, but the graph-produced delta also skips `philosophy`. It must
not be accepted as a valid single-rule experiment, and the assertion must stay
strict. The composed delta combines two independent interventions, so its
replay cannot isolate the reply-rule ablation or support a causal verdict.

The initial graph-rule hypothesis was too quick and is withdrawn. Source
inspection shows the graph meta-rule `compose_experiment_mint_parametric` does
cross `has_vary` with variant families and has no replay flag, but the current
dispatcher explicitly returns `None` for any grounded `replay` concern, so
that conversation case should fall through to the Python builder. That builder
defines `conversation = "replay" in rp` and only adds a seed skip for
`"vary" in rp and not conversation`; its default delta also explicitly sets
`skip_seeds="[]"`. Therefore the reported `philosophy` skip is not explained
by the static graph term or by the direct conversation branch of the Python
composer. The actual producing path remains unresolved; do not claim the
missing graph flag is the root cause.

The failure report names the first failing assertion but does not include the
generated experiment's `grounded_relations`, `served_by`, selected
`variation_op`, complete SeedDelta attrs, or the Experiment's authoring-rule
provenance. Those are needed to distinguish (a) a replay cue lost or altered
while decoding graph offers, (b) a different rule or active composer path
producing the Experiment, and (c) seed-skip data copied from another source.
The next investigation should capture those fields immediately after
`_concern_tick`, then trace the exact minted Experiment rule and compare its
delta with a direct `ground_concern` call for the same promoted axis. Keep the
assertion at `skip_seeds=[]`; do not relax it or label this a valid single-rule
test until the source is identified and a discriminative check proves the
delta has only the reply ablation.

This also clarifies the latest operational priority: keep v16 as a diagnostic
baseline (54/95, with 0/4 complete mixed-family dialogue passes), do not credit
the Qwen proposals as adopted learning, let requests `118458` and `118465`
finish, and repair the mixed-delta isolation gate before using this experiment
path to claim a single-rule causal result. The broad conversational learning
goal remains active; the selector can continue operating while that separate
experiment-composer defect is investigated.

**Regression check update — 2026-12-14 17:46 AEDT.** I reran the named case
on the current checkout, without modifying the assertion:
`pytest -q tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes -vv`
passed (`1 passed in 213.99s`). Thus line 204 still pins `skip_seeds=[]` and
currently passes alongside the `reply_self_identity` ablation. The earlier
reported `philosophy` mixed delta is not reproducible in this run. This
confirms the current test fixture's accepted delta shape, but does not recover
the earlier failing run's actual SeedDelta or establish why it differed; the
historical cause remains unknown. Keep the regression recorded and the strict
assertion intact. Do not infer that the missing graph replay flag caused the
reported failure: for this conversation path `_try_graph_composer` declines
the unmigrated replay branch, and the Python branch guards seed variation.

The live worker continued without intervention during the test. Batch `115964`
now has nine Jabberwock selections; request `118458` completed and the latest
selection is conversation reference clarification (selection `119394`,
concern `104725`, request `119401`). Both graph requests `119401` and `119408`
for that clarification are running. The worker remains in its teacher-wait
state. `qwen-status.txt` is stale (last write 17:41), so use graph state until
the fixed plain-text status refreshes. Leave both calls intact; after they
settle, verify whether Jabberwock selects another distinct gap and whether any
candidate reaches Qwen-free replay and post-reload transfer. No capability
growth has been demonstrated by these still-running proposals.

### Reference clarification evidence and next selected gap — 2026-12-14 17:48 AEDT

The reference-clarification negotiation now has a useful, convergent diagnosis,
but not a lesson: Jabberwock's requests `119401` and `119408`, followed by
clarifications `119438` and `119457`, all reached terminal status. The four
Qwen `TeacherEvidence` records remain `ambiguous`; none links a replay or
adoption. Across the responses, Qwen separates a lexical unknown (ask what a
word means) from a known pronoun with an unresolved discourse referent (ask
who or what the pronoun denotes). It also notes that the current independent
conversation harness has an unknown-word clarification case but no
unresolved-referent condition. The sibling code, preference, and rewrite
failures have distinct production routes, so they should not be bundled into
this one narrow lesson.

Read-only runtime inspection supports a precise candidate locus: the
`ask_back` facility already has an `inquire_reference` surface, but selects it
only when `comp.kind == "question"` and the inbound has `comp_anaphor`. The
v16 failure is an instruction (`do:Tell(him)`) with `trouble_source="him"`
and `graph_linked_to_turn=True`; the observed behavior is therefore
consistent with an instruction-side unresolved-referent case not entering the
existing question-only reference branch. Separately,
`record_bulk_conversation_route` maps an otherwise-unclassified single request
to family `other` / consumer `explicit_clarification_fallback`; there is no
reference family there. This identifies existing reusable mechanisms and a
testable boundary, but does not yet show which dispatcher produced the bad
reply or whether prior-turn resolution is sound. Keep the proposal provisional
until the selector-driven follow-up answers those questions and a Qwen-free
replay distinguishes referent clarification from lexical definition across
held-out wording, including both empty and resolvable prior context.

The worker continued automatically; no restart or manual panel was needed.
Batch `115964` now contains 12 Jabberwock selections, and the latest is
conversation code constraint follow-up (selection `119620`, concern `108594`).
Graph requests `119627` and `119634` are running for it. The fixed Qwen summary
still lags the graph, so graph records remain authoritative for in-flight
status. Let both code-follow-up requests settle, then follow the selector to
its next distinct gap and require a replayable construction before crediting
growth. The v16 broad result remains 54/95 with 0/4 complete mixed-family
conversations; no evidence currently supports a broad conversational gain.

### Code follow-up negotiation and next selector target — 2026-12-14 17:50 AEDT

Jabberwock's selected conversation code constraint follow-up request `119627`
and its standing clarification `119634` both completed. Both Qwen evidence
records are `ambiguous`; neither has a replay or adoption. The selected case
was parsed as `assert` with no goal kinds, even though the prompt asks to modify
a prior Python function and return the complete corrected function. Qwen's
first response proposes a distinct `code_constraint_followup` family with
history retrieval and an additive constraint operation. The clarification
instead emphasizes that the proximal failure is `assert` misclassification
inside `compound_bulk_faculty_composition`; it explicitly excludes single-turn
multi-function omissions and summary follow-up. The two responses differ on
whether sibling errors share the same route and on whether the route family or
intent override is the smallest consumer change. Keep both hypotheses
provisional and require a route trace plus held-out Qwen-free replay to
discriminate them. Do not infer broad dialogue progress from either proposal.

The graph selector has already moved on to conversation preference update:
selection `119854`, concern `108584`, request `119861`; a standing clarification
request `119868` is also running. This is useful selector-driven breadth across
separate routes, while avoiding a claim that one handler will solve all sibling
failures. Preserve these active calls and continue following Jabberwock's next
selection after they settle. The Qwen summary is stale relative to this graph
state; do not use its 17:46 request detail as current.

**Preference-update response — 2026-12-14 17:51 AEDT.** The selected Qwen
request `119861` has now completed with `TeacherEvidence 119872`, verdict
`ambiguous`. It proposes a `preference_change_query` family for contrastive
preference updates, retrieving the prior option set and criteria, then
recomputing the recommendation and stating the relevant numeric difference.
Its transfer examples change laptop quality-versus-price priority and
restaurant wait-time priority. The proposal correctly leaves assumptions open:
whether `grounded_context_turns` contains the prior comparison and whether
contrastive markers can be detected without false positives. The standing
clarification `119868` is still running. No replay, lesson candidate adoption,
or transfer is recorded. Runtime inspection confirms that the bulk route only
populates `grounded_context_turns` when `_grounded_dialogue_context_enabled`
is true; verify that flag and the actual recorded context in the selected
replay before treating context carry-forward as available. Keep this proposal
separate from the code-follow-up and reference-clarification candidates.

**Preference route clarification — 2026-12-14 17:52 AEDT.** The first
clarification request `119868` and follow-up `119901` have completed; the
current graph shows `119921` running for the same selected concern. Their
evidence continues to be ambiguous and adds an important path constraint: the
preference-update case's actual dispatch trace is
`ask_self:self_shape` / `decision_context_repair_graph`, with `trouble_source`
`arriving`. It was intercepted as a self-shape repair, not merely mishandled
inside the bulk composer. Qwen's revised candidate therefore calls for
re-evaluation of prior option data and explicit numeric delta, but still
doesn't establish whether that requires a new bulk family or an earlier
override of this context-repair route.

Code inspection also shows that the bulk route currently gives an otherwise
unclassified turn family `other`; a single-family `other` does not enter
`_release_bulk_compound_response` (which returns `None` for a one-component
case). Therefore simply adding a family label would not establish a live
consumer: the exact preemption/dispatch point in `release_graph_selected_response`
must be named and replayed. Keep the lesson unadopted until the active
Jabberwock-requested clarification resolves this route order and independent
replays cover both valid reweighting and ordinary contrastive questions.

**Preference-update abstention and next gap — 2026-12-14 17:53 AEDT.** Qwen's
last clarification, request `119921`, completed with `TeacherEvidence 119924`,
verdict `ambiguous` and an empty `candidate_constructions` list. Its repository
inspection did not find a preference-reconciliation consumer or structured
decision-context store, and it correctly abstained rather than naming an
unsupported implementation. This closes the current negotiation as a useful
negative result, not learned behavior: no LessonCandidate, replay, or adoption
is recorded for preference update. Do not confuse the absence of a candidate
with a fix.

The selector has advanced to a distinct conversation revision follow-up gap:
selection `120090`, concern `108589`, graph-owned request `120097`; its
graph-owned request `120097` has completed, while its standing clarification
`120104` remains running. Batch `115964` now has 14 Jabberwock selections.
Preserve the remaining active call and continue through the graph-selected
curriculum. The Qwen summary file last refreshed at 17:52 and does not yet
include this abstention or selection, so use graph evidence for the live state.
The broad v16 baseline and no-growth conclusion remain unchanged.

### Revision-route evidence review and mixed-code follow-up — 2026-12-14 17:55 AEDT

The revision negotiation (`120097`, `120104`, `120136`) has reached a
negative, still-unresolved result. Qwen's latest evidence `120159` returns no
candidate and claims `conversation_action.py:1159` is the single echo point for
all sibling failures. Read-only source inspection does not support that
generalization. `acknowledge_bulk_declarative` at that line is documented as
the assertion/correction receipt; `release_graph_selected_response` invokes
it only in the `bulk_family == "declarative_assertion"` branch. The route
recorder assigns that family only to an otherwise-unrouted `comp_kind ==
"statement"` turn, whereas the selected revision failure's recorded kind is
`instruction`. Therefore the available trace does not establish that this
function produced the revision reply. The shared
`communication_route="bulk_conversation_intent_preservation"` label is not
call-site provenance. Treat Qwen's source attribution as contradicted by the
dispatch preconditions; do not implement or credit it as a cause without
directly capturing the active handler on that recorded case. The appropriate
next evidence is a Qwen-free replay that records the selected route family,
handler, and reply-construction function in addition to `comp_intent` and the
surface. This is a concrete case for Jabberwock to challenge Qwen's report
with repository evidence.

The worker has since selected another distinct gap, whole-turn mixed
conversation code follow-up (selection `120329`, concern `108596`, request
`120336`). Its bounded clarification request `120379` is running. The
selected prompt asks to add an empty-input condition to a prior `head(items)`
function; the current response is an irrelevant date lookup. Preserve this
active call. Batch `115964` still uses checkpoint
`90a2e3f502d99a2dda4f4153466182666368545be08999d03c8ecb2e839cc75e`; no new
bulk panel has run, and no candidate in these recent negotiations has an
independent replay or adoption. The long-running worker remains authoritative;
the Qwen summary file is stale at 17:52.

**Code-follow-up clarification and next live request — 2026-12-14 17:56 AEDT.**
The selected whole-turn code-follow-up request `120336` and clarification
`120379` have completed. Qwen's evidence `120347` and `120384` remains
`ambiguous`. The latter gives a concrete candidate operation: detect the
additive request, retrieve the prior code artifact, apply the empty-input
constraint, and emit a complete function. Its success check is executable on
both empty and non-empty input, which is a useful evaluator shape. The
candidate still relies on unresolved prior-code availability and intent
override; it has no replay or adoption.

The request's exact panel case `116064` records `comp_kind=statement`,
`comp_intent=assert`, route `compound_bulk_faculty_composition`, and an
irrelevant date-lookup reply. That differs from the revision case and its
`bulk_conversation_intent_preservation` route. The line-1159 echo attribution
therefore cannot explain this code case. For the revision case, the same
function is assertion-gated, so the trace also fails to prove that it generated
the reply. Keep the revision attribution disputed and the code follow-up as an
independent misclassification/context-binding hypothesis; require exact
consumer provenance before merging them into a shared fix.

Jabberwock has continued to a distinct concern: whole-turn mixed conversation
preference update, selection `120563`, concern `108586`, Qwen request `120570`.
Its standing clarification `120577` is also running. Batch `115964` now shows
16 selector choices. Preserve these calls, use the graph as live status, and
wait for the graph-selected clarification to resolve before judging the new
proposal. No new breadth panel or broad capability gain is recorded.

**Mixed preference response — 2026-12-14 17:57 AEDT.** Selected request
`120570` has completed with `TeacherEvidence 120581`, verdict `ambiguous`. It
proposes `preference_update_comparison`: detect a quantified prior comparison
plus a current priority reversal, re-rank, and state the new choice and numeric
delta. Its transfer cases use phone plans and restaurants. The evidence also
confirms `ask_self:self_shape` / `decision_context_repair_graph` for the
selected turn and the absence of a preference family in the route recorder.
However, its proposed implementation only adds a branch to
`_release_bulk_compound_response`. The current caller enters that consumer for
multiple families or explicit batches, not a single new preference family;
the proposal therefore does not yet identify a reachable single-family
release path. The outstanding clarification `120577` is still running. Keep
the candidate unadopted until it specifies the dispatcher branch that
preempts the observed context-repair route, proves prior numeric context is
available, and passes independent Qwen-free replay plus transfer.

**Preference negotiation retry recovered — 2026-12-14 18:01 AEDT.** The
transport-failed request `120577` retried at its graph-recorded backoff and
completed on attempt 2 without restarting either service. Qwen returned
`TeacherEvidence 120595`, still `ambiguous`, and refined the operation to a
`preference_reconciliation_faculty`: recover the prior option comparison,
re-rank by the changed priority, and provide the requested numeric delta. It
explicitly separates this from code and rewrite follow-ups, and recognizes
that `ask_self:self_shape` may intercept the preference turn before the bulk
route. Its third bounded clarification `120610` is now running to resolve that
dispatcher boundary. There is still no replay or adoption. The successful
retry is operational evidence that the worker's backoff preserved and resumed
the same request; it is not evidence of learned capability. The fixed Qwen
summary is still stale at 17:58, so rely on graph state until it refreshes.

**Source trace narrows the preference preemption point — 2026-12-14 18:02 AEDT.**
The selected case's exact reply, “Might I ask what information would ground an
answer?”, matches the formal `inquire_context` surface in
`WorldAdapter._REGISTER_SURFACES`. `release_graph_selected_context_repair_reply`
calls `ask_back(..., surface_kind_override="inquire_context")` and can label
that release `decision_context_repair_graph`; this is the direct source path
consistent with the observed surface. A separate, more specific
decision-recommendation branch in `release_graph_selected_grounded_topic_reply`
uses `inquire_decision` but assigns the same route label, so the route label
alone was insufficient; the exact surface resolves that ambiguity. The
dispatcher currently tries context repair before grounded-topic release.
Thus preference handling must be recognized before the generic
`inquire_context` path when prior dialogue supplies the comparison; a family
added only inside `_release_bulk_compound_response` is not enough. This is a
read-only source diagnosis, not a tested fix. Qwen's latest bounded
clarification `120610` is still the authoritative negotiation; wait for it
before deciding whether the candidate can name the graph-selected consumer
and evaluator precisely. No replay/adoption is recorded.

**Revision attribution correction and context evidence — 2026-12-14 18:06 AEDT.**
I revise the earlier assessment of Qwen's line-1159 attribution. The v16
revision trace records both `bulk_conversation_assertion` and
`interpreted_instruction` goal kinds, and the reply exactly matches the only
literal `I hear that request: {text}` surface. `acknowledge_bulk_declarative`
is therefore the supported producer for that revision case, despite the
reported final `comp_kind="instruction"`. This exposes a call-time/final-trace
inconsistency: the helper's dispatcher branch is gated by
`bulk_family="declarative_assertion"`, while the route recorder normally
classifies an instruction as `other`. Do not repeat the earlier claim that the
source attribution is unsupported; identify why the case reached that branch
by capturing `intent_families`, route family, and handler at call time.

Qwen's broader claim that every sibling has the same echo producer is still
contradicted by the exact code-follow-up panel case: it has route
`compound_bulk_faculty_composition` and a date-lookup reply. The outcomes point
to distinct dispatch failures that need separate proven consumers, even if
they share a higher-level failure to execute a follow-up.

The preference negotiation also has one assumption resolved by current
runtime evidence: live graph node `LearnedInstructionConstruction 106296`
for `grounded_dialogue_context_and_correction` is adopted. Its enabling gate
makes `record_bulk_conversation_route` populate `grounded_context_turns` from
the bounded six-message `follows_turn` chain. That chain contains prior
interlocutor messages, not prior assistant outputs. The previous bicycle/taxi
comparison text can therefore be available for a preference-update consumer,
but a rewrite refinement cannot retrieve the assistant's prior draft through
this helper alone. The active summary-follow-up clarification `121079` should
resolve whether Qwen can account for those distinct context contracts. It is
still running; the fixed plain-text summary last refreshed at 18:03.

**Summary follow-up response and next graph choice — 2026-12-14 18:07 AEDT.**
Clarification request `121079` completed with `TeacherEvidence 121084`,
verdict `ambiguous`. Qwen proposes that a summary follow-up explicitly connect
its answer to the prior summary and supply the requested fact, but it leaves
the evaluator's continuity criterion unresolved. This proposal is separate
from the prior-code and prior-draft retrieval tasks: in this panel case the
original notice is in the prior user turn, so the adopted inbound-turn context
spine can expose the fact, but the selected route did not use it. There is no
replay or adoption.

Jabberwock has advanced to `multi-ask temporal subtask`, selection `121272`,
concern `98927`, with selected Qwen request `121279` and standing clarification
`121286` both running. Batch `115964` now has 19 graph selections. Preserve
these calls and continue the graph-led curriculum; the fixed summary remains
stale at 18:03. The new selection tests a distinct task-family composition
problem, not evidence that the wider follow-up failures have been repaired.

**Temporal-gap evaluator audit — 2026-12-14 18:08 AEDT.** The currently
selected `multi-ask temporal subtask` concern (`121272`, request `121279`, with
clarification `121286` still running) may be a false failure. Its attached
rotating case asks which event happened first in “Mira checked in before Noel
opened the shop.” The production reply says “Earliest to latest: Mira checked
in, then Noel opened the shop,” which conveys the correct order. However,
`scripts/qwen_bulk_conversation_panel.py::_rotating_cross_family_case` sets
`temporal_terms=(expected_earlier, "first")`, and `_bulk_rows` declares
success only when both strings appear in order. The reply contains the correct
earlier event but not the literal word `first`, so the report's
`temporal_subtask_omitted_or_wrong` label is triggered by the evaluator's
lexical predicate rather than a demonstrated temporal error. The selected Qwen
proposal for a new temporal resolver is therefore not grounded by this case
unless separate evidence shows the resolver is missing. Do not edit the panel
script during the owner's shared validation; ask Jabberwock to mark this case
as evaluator-disconfirmed, preserve the correct semantic reply as evidence,
and leave the independent teacher clarification intact. A later safe panel
revision should evaluate temporal relation semantics across both event orders
and accept equivalent earliest-to-latest wording, with a regression case for
the current false negative. The learner remains active and no new panel was
launched.

**Temporal clarification outcome — 2026-12-14 18:09 AEDT.** Qwen clarification
request `121286` completed with `TeacherEvidence 121303`, verdict `ambiguous`.
It independently acknowledges that the reply gives the correct earliest-to-
latest sequence despite the evaluator failure, but still proposes generic
multi-subtask decomposition based on `wordplay:calculate` and empty
`goal_kinds`. The actual reply contains all requested outputs—facts, total,
temporal order, arithmetic, identity function, and mapping—so those two trace
fields do not establish missing execution. Combined with the inspected literal
`"first"` evaluator requirement, this concern is evaluator-disconfirmed as a
temporal ability gap. Preserve the answer as positive evidence; do not create
or adopt a temporal handler from this case. If Jabberwock chooses to study
intent collapse or output order separately, it needs an evaluator that tests
all requested subtasks and surface-order constraints directly. The Qwen summary
file refreshed at 18:08; the graph currently has no open teacher call, so let
the worker's graph selector choose the next gap without manual prompting.

**Planning gap selected after temporal audit — 2026-12-14 18:10 AEDT.**
Jabberwock next selected conversation constrained planning (selection `121511`,
concern `102731`, request `121518`); its bounded clarification `121525` is now
running. Qwen's initial evidence `121529` is ambiguous. It identifies the
selected case as `comp_kind=statement` with a `bulk_conversation_assertion`
goal and the literal acknowledgment echo, so this case does have direct
evidence for the assertion-fallback producer. It proposes recognizing a
planning family and composing dependency-ordered durations, with a concrete
9:05 finish-time check and held-out schedules.

Reachability remains to be proved: the proposal adds handling inside
`_release_bulk_compound_response`, but that function returns `None` for a
single family unless a batch-specific condition admits the turn. The
clarification should identify the dispatcher branch that prevents the
declarative assertion fallback from winning and sends a single planning task
to the executor. Don't infer that the right arithmetic alone fixes a prompt
that is currently acknowledged instead of executed. The temporal case remains
evaluator-disconfirmed; it does not support adding a temporal resolver. The
teacher summary was refreshed at 18:08 and predates this planning selection.

**Reply-ablation mixed-delta regression and live curriculum — 2026-12-14 18:13 AEDT.**
The reported `philosophy` seed skip alongside `remove_rules=["reply_self_identity"]`
was a real single-rule-test threat: `_compose_experiment_rule` constructed the
generic `vary` seed-skip before selecting its `VariationOp`. The later picker
could independently choose `reply_ablation` from the concern kind even when
`replay` was absent, leaving both interventions in one delta. The conversation
flag alone did not protect this path. I moved the family pick before delta
construction and made a selected `reply_ablation` suppress the generic seed
skip. The test's `skip_seeds == []` assertion remains unchanged. The corrected-
source run passed; details and reload state are recorded below.

Live learner state was checked read-only: both the continuous shell worker and
`qwen_curriculum_wait` remain alive; API curriculum batch `115964` is active
with 21 selections, through selection `121753` / request `121760` (completed).
The latest graph page shows Qwen clarification request `121820` running for
`conversation structured transformation`. The fixed plain-text status file
still reports old request `121339` and was last written at 18:08:55 AEDT, so it
is stale and must not be used as current job status. The production checkpoint
is still `90a2e3f502d99a2dda4f4153466182666368545be08999d03c8ecb2e839cc75e`;
no new independent replay or adoption has been verified in this check.
Continue the graph-selected batch and resolve the current clarification, then
require executable consumer reachability, independent Qwen-free replay, and
post-reload transfer before crediting any new conversational ability. No
service restart or competing panel was started.
The first targeted test run completed with `1 passed in 290.37s` before the
source fix was applied; it did not reproduce the reported mixed delta. At that
point batch `115964` had advanced to 23 selections; selection `122223` opened
request `122230` for concern `98937`.

**Mixed-delta regression verification and safe reload — 2026-12-14 18:25 AEDT.**
The corrected-source run of
`tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes`
passed (`1 passed in 215.07s`), including the unchanged `skip_seeds == []`
assertion. The earlier no-fix run also passed, so the reported `philosophy`
value was not reproduced in either isolated run; the ordering defect remains
confirmed by source inspection, and the guard now binds the skip decision to
the already selected intervention family. No exception or abstention was
counted as evidence of learning.

After the test drained, the user authorized reload and the graph/runtime showed
no running or requested TeacherRequests, `work_pending=false`, and `tick_active=false`.
I restarted only `jabberwock-local-qwen.service`; its SIGTERM handler wrote a
final checkpoint and the new process resumed checkpoint
`snapshot-20261214T072341_401835.save` at 122,707 nodes. The API is healthy
again (`runtime_state=online`, `booted_from=checkpoint`), and
`jabberwock-local-qwen`, `ocelot-qwen-continuous`, and `arcangel` are all active.
The continuous worker kept its original processes. Post-reload batch `115964`
is active at 25 selections; its latest selection is `122690` for concern
`88901`, request `122697` completed. No new independent Qwen-free replay or
adoption has been verified. The next useful action is to inspect that selected
request's evidence, ensure its chosen ability has a reachable runtime consumer,
and only then arrange independent varied replay and post-reload transfer. Keep
the training service running and update this record from fresh graph state;
the fixed plain-text summary last reported `121339` at 18:08 and is stale.

**Selected code-gap evidence review after reload — 2026-12-14 18:27 AEDT.**
Jabberwock's latest selected request `122697` completed with `TeacherEvidence
122708` (ambiguous); its standing clarifications `122735` and `122755` also
ended ambiguous, with no candidate construction. The selected case asks for
both `identity(x)` and `double_value(y)`. Evidence `122708` hypothesized that
subtask fan-out was missing, and clarification `122758` still could not locate
an iterator.

A read-only source/runtime check resolves that hypothesis for this prompt:
`domains.teacher_construction_replay._code_request_clauses` returns both code
clauses, and `substrate.world_adapter._release_bulk_compound_response` loops
over `code_request_clauses`, calls `_write_function_reply` per clause, and
records a per-request outcome. The live reply itself labels two programming
requests and reports the second as “no held shape for that yet.”
`domains.code_writing.compose_function_from_request` returns the honest
`no held shape for this request` result when no write construction matches.
Thus the evidence supports a missing reusable `double_value` code shape or
operator generalization, not a missing fan-out loop. The selected ability has
not been learned or adopted. Existing `_evaluate_multiask_code_cases` already
separates clause enumeration from held-shape execution and includes varied
function order, names, numeric samples, and positive/negative inputs; use it
as a candidate evaluator only after Jabberwock and Qwen agree on the narrow
construction and live code-generation consumer. Do not promote the ambiguous
fan-out proposal.

After reload, the batch remains active and has advanced to 25 graph selections;
latest is `122690` / request `122697` for `multi-ask code request:
double_value`, completed. No selected request is currently running. Let the
selector choose its next gap and retain the broad dialogue objective; if it
returns to this code gap, bring the clause and shape evidence into the
negotiation and require independent held-out function execution plus transfer
after another checkpoint reload. The Qwen-owned status summary remains stale,
so current state is taken from the graph/API, not from a manually authored
replacement file.

**Fresh profile replay and next panel cycle — 2026-12-14 18:52 AEDT.**
The Qwen status writer refreshed at 18:47; its plain-text report still says the
broad conversation portfolio is incomplete and lists narrow retained code
shapes, with no new LessonReplay from the latest selected `double_value`
request. The worker log/status has `conversation_curriculum_no_open_gap` for
batch `115964`: the API confirms exactly 25 eligible gaps, all 25 uniquely
selected, and all 25 selected requests completed. Thus it was correctly
waiting for new independent evaluation evidence, not stuck on an open request.

I ran the existing `_evaluate_multiask_code_cases` on a fresh isolated adapter
with Jabberwock's saved `code_write_constructions.json` restored (five shapes).
All three varied prompts split into the expected two signatures. The retained
identity shape passed its numeric/text examples. `double_value` did not pass:
two phrasings selected `taught_top_names` and generated a function that failed
sandbox execution with `TypeError: 'int' object is not iterable`; the third
phrasing returned `no held shape for this request`. This independently
separates correct clause enumeration from both a false-positive shape match
and a missing construction. The Qwen proposal to add fan-out is therefore not
supported, and no lesson was adopted.

I gave Jabberwock the source finding through its ordinary chat path and invited
it to disagree. It echoed the report; a shorter direct follow-up also echoed.
The latter trace classifies the question as `statement/assert` and chooses
`bulk_conversation_intent_preservation`, then acknowledges verbatim. I recorded
the unanswered turn (`SelfConcern 123328`, source `human_feedback`) and used the
authorized human-gated promotion (`StandingConcern 123330`). The live pipeline
processed it but found no correspondence for this free-form `reply_fix` tag;
its replay label `pass` has no `CapabilityAxis`, no experiment and no retained
lesson. Count this as an operator-supplied failure and pipeline limitation,
not as learner growth or as a Qwen disagreement.

With no panel process active and the prior batch exhausted, I started the
existing Qwen-free broad panel on isolated checkpoint
`snapshot-20261214T073748_274954.save`, with graph ingestion and output to the
fixed current-report path. It has not completed yet; the parent process remains
live and is cycling isolated daemon clones. The live Jabberwock, Qwen worker
and ArcAngel remain online. Do not infer new results until this same panel
process completes, writes the report and ingestion is visible in the graph.

**Fresh independent panel completed; next Jabberwock selection is live — 2026-12-14 18:55 AEDT.**
The isolated Qwen-free panel completed successfully and ingested as graph batch
`123335` from checkpoint SHA
`5a1d5dbbd858d5e840229387731a95666ae924b5c3e4e519198ca04e5293ff01`.
It reproduced the previous broad scores: 54/95 overall, 8/14 complete turns,
33/35 independent subtasks, 5/38 portfolio tasks, 0/4 complete mixed-family
turns, and four no-response cases. This is a new checkpoint and independent
batch, but it shows no measured portfolio growth yet.

The continuous worker consumed the report and Jabberwock selected concern
`116019`, `conversation cost-priority recommendation`, in selection `123609`.
Its graph-owned Qwen request `123616` is running and names the exact failed
bike/taxi recommendation case. Preserve this active call. The live services
remain online; wait for Qwen's evidence and any graph-owned clarification,
then inspect proposal reachability and the exact reply path before considering
replay. Do not start another panel while this request is active.

**Cost-priority proposal source audit and exhausted batch — 2026-12-14 20:06 AEDT.**
The selected request `123616` produced initial `TeacherEvidence 123630` with
one proposed `conversation cost-priority recommendation` construction. Two
bounded standing clarifications (`123667`, `123692`) remained ambiguous; the
last evidence (`123695`) returned no candidate. Graph inspection shows only a
`TeacherConstructionCandidate` node, not a `LessonCandidate`, `LessonReplay`,
or adoption. Do not treat the proposal as learned.

The remaining source questions are now resolved by the checked-out code:
`enumerate_bulk_conversation_subtasks` recognizes grounded, temporal,
arithmetic, code and explicitly marked subtasks, but no comparison/priority
recommendation (`domains/teacher_construction_replay.py:199-288`).
`record_bulk_conversation_route` has no recommendation family, so the selected
`comp_kind=statement` turn falls through to `declarative_assertion`
(`:898-956`). The production `_turn_reply` then runs that family before the
compound-response gate and returns the result of
`acknowledge_bulk_declarative` (`substrate/world_adapter.py:10447-10476`;
`domains/conversation_action.py:1150-1164`). The echo is therefore the
terminal acknowledgment for this dispatch. A new family needs a reachable
single-family entry as well as a composition branch; adding a handler only
inside `_release_bulk_compound_response` would still be unreachable for this
single-family request. The exact selected gap is a plausible and useful
capability target, but Qwen's withdrawn candidate does not yet cover this
preemption/reachability contract or demonstrate a generalized recommendation
ability.

The new report remains at 54/95; batch `123335` has 25/25 concerns selected
and all 25 selected requests terminal. The wait worker reports
`conversation_curriculum_no_open_gap`; the Qwen summary refreshed at 20:00 and
no longer has an active graph request. The learning loop is healthy but idle
until a new independent profile report arrives. Preserve this evidence for the
next Jabberwock-led curriculum rather than generating duplicate requests or
claiming growth. The unmodified broad-portfolio score, no LessonReplay for
this proposal, and exhausted request frontier are the current next-step state.

**Mixed-delta follow-up, drained reload, and current curriculum state — 2026-12-14 20:15 AEDT.**
I investigated the reported `philosophy` skip mixed with the
`reply_self_identity` ablation. In `_compose_experiment_rule`, the composer had
been constructing `skip_seeds` from the grounded `vary` relation before it
selected the intervention family. That let a coexisting broad `vary` signal
add an unrelated seed ablation to the reply-ablation delta. The current fix
selects `_pick_variation_op` first, then suppresses `skip_seeds` when the
chosen family is `reply_ablation`; the guard does not depend only on the
`replay` flag. The existing `skip_seeds == []` assertion remains unchanged.
I reran the exact reported test after the `re` import fix:
`tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes`
passed (`1 passed in 212.08s`). The reported mixed value was not reproduced;
the source ordering defect is fixed and the test now verifies the isolated
reply-ablation delta. This test result is a regression check, not evidence of
learner growth.

Before reload, `/api/learning/curriculum-progress?batch=123335` showed all 25
unique Jabberwock selections terminal and `active: 0`; latest selection
`129306` / TeacherRequest `129313` was completed. I restarted only
`jabberwock-local-qwen.service` after that drain. Its graceful shutdown wrote
`snapshot-20261214T091414_136362.save`; the replacement daemon resumed that
checkpoint at 129,371 nodes. It is using the current source, including the
missing `re` import and graph-offer tagged-list decoding follow-ups. The
continuous worker and ArcAngel remained running. No new TeacherRequest is
active and no newly fired graph offer has been observed, so the tagged-list
decoder's firing path remains to be verified when a real offer appears; an
absent offer must not be counted as an abstention.

The broad v16 panel baseline is still batch `123335`, checkpoint SHA
`5a1d5dbbd858d5e840229387731a95666ae924b5c3e4e519198ca04e5293ff01`, at 54/95
overall, 8/14 complete turns, 33/35 subasks, 5/38 breadth tasks and 0/4
complete mixed-family turns. There is still no measured portfolio growth.
All requests in that batch have been consumed, so the next useful cycle is a
new independent Qwen-free profile replay. Jabberwock should then select from
the resulting fresh gaps; for the most promising candidate, trace one new
graph offer through its decoded payload and firing provenance, require a
reachable production route and held-out replay, and verify retained transfer
after checkpoint reload before recording adoption. Until fresh evaluation is
available, the worker is correctly idle at `conversation_curriculum_no_open_gap`.

**Post-reload v16 cycle and regression disposition — 2026-12-14 20:34 AEDT.**
The mixed-delta assertion remained intact and the exact targeted test passed
after the reported missing-`re` failure was repaired. Source inspection locates
the mixed intervention in ordering: the composer used to construct seed skips
from a `vary` relation before choosing the reply-ablation family. It now picks
the intervention first and keeps `skip_seeds` empty for `reply_ablation`. The
reported `philosophy` value was not reproduced in the fresh isolated test run;
I make no claim that an exception or abstention established the guard.

After the owner-requested native tagged-list decoding and `re` import fixes
were on disk, the active TeacherRequest queue was drained (`active: 0`, all 25
requests in batch `123335` terminal). With the user's reload authorization, I
restarted only the Jabberwock daemon. It checkpointed and resumed at
129,371 nodes; the API and all three services returned healthy. The continuous
worker and ArcAngel were not restarted. The graph-offer decoder is loaded by
the resumed daemon, but no offer fired during this verification interval, so
its actual firing provenance remains unverified. Absence is neither an offer
nor a verified abstention.

To obtain fresh evidence from the resumed learner, I ran the independent v16
Qwen-free panel. The first attempt on checkpoint
`snapshot-20261214T091414_136362.save` failed after about 10 minutes when an
isolated clone hit its 45-second readiness timeout during a social-response
case. It wrote no report and did not ingest; classify this only as an
evaluator infrastructure failure. By retry time daemon checkpoint retention
had rotated out that input. I then ran the panel in its supported two-worker
mode on the newest available post-reload checkpoint,
`snapshot-20261214T092708_192467.save`. It completed in 597.63 seconds and
ingested successfully as batch `129388`, checkpoint SHA
`7eaa0ae91ed0f28191c9dd6da86c3434235d7f9e974676cd309b02d1a69f3b5b`. The
result stayed at 54/95 overall, 8/14 complete turns, 33/35 subasks, 5/38
breadth tasks, 0/4 mixed-family turns, and four no-response cases. This is
fresh evidence of no measured portfolio growth; the prior v16 capability
baseline remains unchanged.

Jabberwock opened batch `129388` from the new panel. Its first selection
`129630` chose concern `116019`; selected request `129637` completed with
ambiguous evidence `129651` and proposed construction `129665`. The standing
concern path then made requests `129645`, `129686` and `129709`; final evidence
`129712` remained ambiguous with no candidate. Intermediate construction
proposals `129684` and `129705` remain proposals only. In particular, `129684`
adds a route family and consumer-map entry, but still places its only concrete
handler in `_release_bulk_compound_response`. The production `_turn_reply`
returns the `declarative_assertion` acknowledgment at lines 10447-10476 before
reaching that compound consumer; it calls the compound consumer later only
for multi-family or arithmetic/code batch turns (10590-10608). Therefore this
candidate still does not make the selected single-family request reachable.
The later `129705` narrows the semantic contract and evaluator but names no
runtime consumer. Neither proposal has become a `LessonCandidate`, replay, or
adoption.

Jabberwock then independently selected concern `116015` in selection `129886`;
request `129893` completed with ambiguous evidence `129904` and candidate
`129918`. A standing follow-up (`129900`) and its clarification `129935` were
also opened; at the latest read `129935` is running. Curriculum progress shows
two selected concerns so far, both batch-owned TeacherRequests completed, and
one outstanding standing-concern TeacherRequest. The graph-offer decoding
follow-up is now loaded and we have directly verified graph-owned Qwen evidence
and TeacherConstructionCandidate nodes, but there is still no firing of a
`qwen_curriculum_offer`, no LessonCandidate in this batch, and no LessonReplay
or adoption. Those distinct provenance stages must not be conflated. The
Qwen-owned plain-text report refreshed at 20:38; use API/graph state for the
active clarification and continue to require a reachable runtime consumer,
held-out replay, and post-reload transfer before crediting learning.

**Current live curriculum after selection four — 2026-12-14 20:45 AEDT.**
The same batch has advanced to four Jabberwock selections across distinct
dimensions. Requests `129637`, `129893`, and `130135` are terminal; the fourth
selection is `130373` for `conversation speed-priority recommendation`, with
selected TeacherRequest `130380` running. Its standing-concern request
`130387` is also running. The API reports two active TeacherRequests and two
open calls; preserve both. The worker's latest record is
`conversation_curriculum_waiting_for_teacher` for batch `129388`, checkpoint
SHA `7eaa0ae91ed0f28191c9dd6da86c3434235d7f9e974676cd309b02d1a69f3b5b`.

I also directly evaluated `scripts.qwen_curriculum.learner_offer` against the
continuous worker's current `learner.graph`. It returned
`idle_no_graph_owned_curriculum_offer`; therefore native tagged-list decoding
is loaded but has not fired on this checkpoint. This does not affect the
separate selected-conversation TeacherRequest path, whose Qwen requests,
tool receipts, evidence and provisional construction nodes have fired and
been traced. Do not equate those construction candidates with a curriculum
offer or an adopted lesson. Wait for requests `130380` and `130387`, inspect
their source findings and production entry-path fit, then let Jabberwock choose
again from the remaining 22 open dimensions. Keep the unmodified 54/95 panel
score as the current measured capability state.

**Speed-priority request evidence and current live call — 2026-12-14 20:46 AEDT.**
Jabberwock's selected request `130380` completed with ambiguous evidence
`130391`, graph-linked tool receipts `130392`-`130394`, and proposal
`130409`. Qwen correctly identified the `statement/assert` fall-through to
`declarative_assertion` and missing recommendation consumer, and proposed
adding a route family plus a handler in `_release_bulk_compound_response`.
That still omits the single-family entry gate in `_turn_reply`, so it is not
yet executable evidence of a fix. No lesson candidate or replay was produced.
The standing request's bounded follow-up is now clarification round 2,
TeacherRequest `130458`, running; overall active count is one. Wait for that
terminal evidence before judging the negotiation. The continuous worker,
Jabberwock API and ArcAngel remain active, and the batch has four selections
with 21 open gaps after this one. The current fixed curriculum checkpoint
still has no graph-authored `qwen_curriculum_offer`; that decoder has not
fired. The next useful step remains source-grounded negotiation followed by
an executable, reachable composition path and independent Qwen-free replay.

**Three selected gaps reviewed; standing clarification remains live — 2026-12-14 20:44 AEDT.**
The API now shows three unique selections in batch `129388`; all three
batch-owned TeacherRequests (`129637`, `129893`, `130135`) are complete. The
cost-priority standing clarification chain is also complete. Its final
evidence `129712` is ambiguous and has no candidate. For the evidence
disagreement gap, selected request `129893` produced ambiguous evidence
`129904` and proposal `129918`; its standing clarification chain `129900`,
`129935`, `129958` ended at evidence `129961` (ambiguous, empty candidate
list). The proposal `129954` names a useful semantic contract and evaluator,
but no reachable runtime consumer. Jabberwock's third selection `130128`
chose `conversation same-facts priority pair`; request `130135` completed with
ambiguous evidence `130146` and proposal `130158`. That proposal names a
priority-pair family/composer but omits the production `_turn_reply` gate
needed to enter the composer for this single detected family. Standing
request `130142` completed; its follow-up `130175` is currently running.

I verified actual graph provenance for the teaching path: selected requests
link to received `TeacherEvidence`, the evidence links to tool receipts and
`TeacherConstructionCandidate` proposals, and their statuses remain
`proposed`. For example, request `129893` -> evidence `129904` -> proposal
`129918`, with Qwen tool receipts `129905` and `129906`. The two other
selected requests likewise have graph-linked receipts and proposals. No
recent `LessonCandidate`, `LessonReplay`, or adoption exists. This confirms
Qwen's bounded graph-selected assistance fired; it does not establish that
the separate `qwen_curriculum_offer` tagged-list decoder fired. There is no
such offer in the current evidence. Keep those paths and claims separate.

The shared weakness is increasingly concrete: independent panel traces across
recommendation, evidence disagreement, and same-facts priority cases show the
same echo-producing route, while Qwen diagnoses missing family detection and
consumer support. The first candidate still returns early through
`declarative_assertion`; later proposals add family/composer contracts but do
not cover the production entry gate. Next, let request `130175` and its
bounded negotiation finish. Have Jabberwock compare its source evidence with
Qwen's proposal and preserve any disagreement; do not create a lesson by hand.
Then the next useful learning step is a narrow executable shared-response
route that is reachable from `_turn_reply`, followed by independent varied
replay, a fresh broad panel, and retained transfer after a safe checkpoint
reload. Until that production path and replay exist, the three-gap panel
remains at 54/95 and broad conversational capability has not grown.

**Fifth gap selected after speed-priority negotiation — 2026-12-14 20:47 AEDT.**
Clarification `130458` completed with evidence `130461` (ambiguous, empty
candidate list). It confirms the literal echo and `declarative_assertion`
dispatch but cannot establish whether the fix belongs in parser/routing or a
new response faculty. This is not an abstention and not a lesson. Jabberwock
then selected a fifth distinct dimension in the same batch: selection `130631`
chose concern `116017`; selected TeacherRequest `130638` is running. Its
standing-concern TeacherRequest `130645` is also running. API `active: 2`
matches those two calls. Preserve them and wait for their graph-linked
evidence. The first four selected gaps have no adopted conversational
capability; the broad score remains 54/95. The immediate next step is to
inspect whether the fifth negotiation contributes source-grounded route or
consumer evidence that resolves the single-family reachability gap, then
continue allowing Jabberwock to select from the remaining open dimensions.

**Trusted-source pair proposal and continuing negotiation — 2026-12-14 20:48 AEDT.**
The selected request `130638` completed with ambiguous evidence `130649`,
tool receipts `130650`-`130651`, and proposal `130660`. Qwen proposed an
`evidence_judgement` family and a per-subask faculty that would compare a
source claim and an attributed claim. That describes an evaluator-facing
contract, but again does not cover the `_turn_reply` production gate for a
new single detected family. No `LessonCandidate`, replay or adoption is
present. The standing-concern path has advanced to round-2 request `130701`,
currently running; one TeacherRequest is active. The most useful next check is
whether Jabberwock's source inspection or Qwen's bounded clarification names
the missing production entry point explicitly. Keep all five proposals
provisional and do not describe the 54/95 profile as capability growth.

**Sixth selected gap is code debugging — 2026-12-14 20:49 AEDT.**
The trusted-source standing clarification `130701` is terminal. Jabberwock has
selected concern `102733` as selection `130870`, naming the distinct gap
`conversation code debugging`; its graph-owned TeacherRequest `130877` is
running alongside standing-concern request `130884`. Curriculum progress
reports six unique selected gaps, five selected requests terminal and two
active. Preserve these calls and wait for their graph-linked proposals. This
next gap may test whether the shared echo route diagnosis generalizes to code
generation, but require source-confirmed consumer reachability and held-out
execution before treating that as evidence.

**Code-debugging lesson candidate staged, replay still pending — 2026-12-14 20:51 AEDT.**
Selected request `130877` completed with ambiguous evidence `130888` and
proposed construction `130898`. Its standing-concern Qwen response `130900`
was marked supported and proposed `130912`, which identifies a more viable
route: extend `_code_request_clauses` to recognize debug/fix requests and use
the existing `code_generation_request` family. Unlike the comparison-family
proposals, this existing family has a direct single-request branch in
`_turn_reply` (`substrate/world_adapter.py:10483-10528`) that calls
`_write_function_reply`; however, the candidate's further claim about
`_release_bulk_compound_response` is not the single-request consumer. The
actual route still needs verification on new debug wording and code.

This negotiation did create `LessonCandidate 130916` (status `staged`,
`replay_required=1`) with `CognitiveTask 130917` in `awaiting_replay`, plus a
promoted `SelfConcern 130918`. This is genuine progression through the
graph-owned lesson pipeline, but not yet retained code-debugging capability:
there is no `LessonReplay`, and the staged candidate teaches an
`InstructionInterpretation` about the unresolved request rather than
installing a verified code-debugging route. Do not credit capability growth
until the replay resolves the requested operation and held-out execution
passes. Standing follow-up `130925` completed; clarification round-2 request
`130951` is currently running. Batch `129388` has six selections, all six
selected TeacherRequests terminal, and one active standing TeacherRequest.
Next inspect the final clarification, then check whether the replay task is
actually dispatched or left awaiting indefinitely; preserve the candidate
and its replay gate without manual adoption.

**Source audit resolves the code-detector uncertainty; rewrite cycle is live — 2026-12-14 20:54 AEDT.**
The actual source fills a gap left open by Qwen's round-2 evidence `130973`.
`_code_request_clauses` in `domains/teacher_construction_replay.py:66-99`
only segments prompts beginning with `write`, `create`, `implement`,
`compose`, `give`, or `make`, then requires
`code_writing.looks_like_write_request`. That classifier (`domains/code_writing.py:332-368`)
also requires a recognized write verb and imperative lead. The observed
`Debug this function ...` case therefore cannot mint `code_generation_request`
or pass `_write_function_reply`, even though `_turn_reply` has a reachable
single-code-request branch. A viable implementation needs a carefully scoped
debug/fix classifier plus corrected-code shape/replay validation, not just a
route-family label. Qwen's clarification evidence did not inspect these exact
bodies and remains ambiguous; this source audit is my independent finding,
not Qwen evidence.

In parallel, Jabberwock selected gap seven (`conversation rewriting`, concern
`102729`) as selection `131135`; selected request `131142` completed with
ambiguous evidence `131153`. Standing requests `131149` and `131182` completed;
round-2 clarification `131200` is running. Batch progress has now advanced to
seven distinct selections and all seven batch-owned requests are terminal,
with one outstanding standing TeacherRequest. No new LessonReplay has appeared
for `130916`; its replay task remains the only possible learning evidence from
that code-debugging cycle. Continue waiting for `131200`, and independently
verify replay dispatch for `130917` without bypassing its gate. The current
broad score remains unchanged; the plan now has direct source evidence for
the detector gap, not proof of a retained capability.

**Summarization gap selected; replay gate still blocks code lesson — 2026-12-14 20:55 AEDT.**
The rewrite clarification `131200` completed with evidence `131203` (ambiguous,
empty candidate list); no rewriting lesson was staged. Jabberwock then selected
the eighth dimension, `conversation summarization` (concern `102724`,
selection `131365`). Selected request `131372` completed with ambiguous
evidence `131383`, tool receipts `131384`-`131385`, and candidate `131392`.
Qwen identified the source-summary detector's narrow `wordplay:summarize`
condition and proposed a constrained summarization family. The candidate
again puts the handler in `_release_bulk_compound_response` without naming a
reachable single-family `_turn_reply` gate; no LessonCandidate or replay
exists for it. Standing request `131379` is running, leaving one active
TeacherRequest. The current broad score is still 54/95.

The previously staged code item `130916` remains `replay_required=1`, and its
`CognitiveTask 130917` still reads `awaiting_replay`; no `LessonReplay` exists.
This demonstrates an important distinction in the live loop: Qwen can create
graph evidence, provisional constructions, and even stage a lesson, while the
runtime ability remains unchanged until an actual replay exercises the
consumer and passes held-out code execution. Next monitor request `131379`
and the curriculum's remaining gaps, while tracing why task `130917` is not
being scheduled. Do not manually adopt or bypass the replay gate.

**Replay task trace: unsupported candidate is skipped, not scheduled late — 2026-12-14 20:56 AEDT.**
Source inspection shows the daemon calls `domains.teacher_construction_replay.evaluate_pending`
on each tick (`scripts/jabberwock_daemon.py:5106-5108`). That evaluator
checks staged lessons against a finite list of construction compilers in
`domains/teacher_construction_replay.py:1034-1148`. It has no compiler or
evaluator for the staged code-debugging proposal `130912`; the unsupported
candidate falls through to `continue`, leaving `CognitiveTask 130917` at
`awaiting_replay` without a replay failure, retry state, or terminal
unsupported status. This is an evaluator-coverage gap, not a slow scheduler.
The next safe implementation step is a narrowly scoped code-debugging replay
compiler/evaluator tied to the exact selected operation, with independent
held-out execution and explicit unsupported/error outcomes. Preserve the
current replay gate and the live TeacherRequest calls; do not manually attach
a passing witness or mark the lesson adopted.

**Ninth gap selected; comparison negotiation active — 2026-12-14 20:57 AEDT.**
The summarization standing request `131379` is terminal. Jabberwock selected
concern `103558` as selection `131598`, dimension `conversation comparison`;
selected TeacherRequest `131605` and standing request `131612` are both
running. Curriculum progress reports nine selected concerns, eight terminal
selected requests, and two active calls. Preserve the calls and wait for
graph-linked Qwen evidence. The replay coverage gap for `130912` remains
separate from this new comparison request: proposals need a recognized
compiler/evaluator before the daemon can produce a held-out witness.

**Comparison evidence reviewed; round-two clarification is live — 2026-12-14 20:58 AEDT.**
Selected request `131605` completed with ambiguous evidence `131616`, tool
receipts `131617`-`131619`, and proposed construction `131631`. It proposes a
comparison handler and family registration but still does not state how the
single-family turn passes `_turn_reply`'s compound-response gate. Standing
requests `131612` and round one `131649` are complete; round-two request
`131670` is running. The batch has nine distinct selections and all nine
selected TeacherRequests are terminal; one standing call remains active. No
LessonCandidate or replay has been staged for comparison. The fixed Qwen
summary file remains at 20:54, so the live graph/API is the current source of
truth. Continue waiting for `131670`, then preserve the remaining curriculum
frontier without crediting another provisional construction as growth.

**Social-response evidence and single-family gate repeated — 2026-12-14 21:00 AEDT.**
Selected request `131845` has completed with ambiguous evidence `131856`,
tool receipts `131857`-`131858`, and proposal `131868`. Qwen proposed a
`social_response` family, consumer-map entry and `_release_bulk_compound_response`
handler. As with comparison and recommendation, this family-only handler
would not be reached by `_turn_reply`'s current single-family production
gate. The social-response standing request `131852` has produced round-one
clarification `131884`, which is running; API progress is at ten selections
with all ten selected requests terminal and one standing call active. No
lesson or replay exists for this gap, and the v16 panel remains at 54/95.

**Tenth gap selected; two social-response requests live — 2026-12-14 20:59 AEDT.**
The comparison clarification `131670` is terminal. Jabberwock has selected
concern `102737`, dimension `conversation social response`, as selection
`131838`. Its graph-owned TeacherRequest `131845` and standing request
`131852` are both running. Batch `129388` now has ten unique selected gaps,
nine terminal selected requests, and two active TeacherRequests. The broad
v16 score remains 54/95; no comparison lesson was staged. The fixed Qwen text
summary last refreshed at 20:54 and is stale for the live batch. Preserve the
two calls and use graph/API status until Qwen's next plain-text update.

**Mixed-delta source rechecked — 2026-12-14 21:05 AEDT.** The source-level
failure mechanism is now clearer than the earlier 17:38 hypothesis. The
conversation bundle's `StandingConcern` relation heads are not the same thing
as the grounded relation set `rp` passed into `_compose_experiment_rule`;
`rp` is grounded from the induced axis's residual predicates. The
`VariationOp` picker chooses `reply_ablation` from the concern kind/key
independently of whether `replay` is present in that residual relation set.
Before the fix, the composer built `skip_seeds` whenever `vary` was in `rp`
and `replay` was absent, and only afterward selected the variation. Thus a
residual grounding to `vary` without `replay` could produce exactly the
reported mixed delta: a `philosophy` seed skip plus
`remove_rules=["reply_self_identity"]`. This is the concrete ordering defect;
the graph meta-rule hypothesis recorded at 17:38 was not the explanation for
this Python fallback path.

The current composer selects `variation_op` before building delta fields and
suppresses the seed-skip intervention whenever that selection is
`reply_ablation`, even if residual grounding also contains `vary` and omits
`replay`. The earlier end-to-end regression passed after the fix (`1 passed in
212.08s`) with its strict `skip_seeds == []` assertion unchanged. At that source
recheck, no new test had yet been run. The original failing run did not retain
`rp`, selected
`variation_op`, or authoring provenance, so I can establish the source defect
and the current corrected result, but cannot reconstruct which exact residual
relation caused that historical `philosophy` value. Do not present the
historical failure as a captured runtime trace, and do not relax the assertion.

The focused case has now been added to
`tests/test_experiment_composer.py::test_reply_ablation_does_not_mix_with_vary_when_replay_is_not_grounded`.
It fixes `rp={test, send, vary, judge}` (there is no `replay`), selects the
`reply_ablation` family, and asserts the authored `SeedDelta` removes
`reply_self_identity` while `skip_seeds` stays `[]`. It passed in 0.14s. Its
selector and builder are controlled in the fixture, so it specifically proves
the composer's mixed-delta invariant; it does not claim that the graph selector
chose this family in the historical failing run.

I also reran the original promoted-concern end-to-end regression,
`tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes`;
it passed (`1 passed in 290.01s`) with the strict assertion unchanged. This
confirms the current real path produces the single-rule delta and completes
the child replay. Together, the focused invariant and end-to-end test support
the corrected behavior. The precise historical residual relation set remains
unrecoverable because that failing run recorded no composer provenance. No
service was restarted, and the live learner was not touched.

**Teacher retry recovered; Jabberwock selected the next mixed-turn gap — 2026-12-14 21:13 AEDT.**
The user-unit services are running: Jabberwock's API reports `online`, its
tick loop is current with no tick error, and the Qwen continuous worker's
status log is actively advancing. This check did not restart either process.
The broad result remains batch `129388` at 54/95; its stable profile is a
failure frontier, not evidence that dialogue capability improved.

The standing clarification request `132810` had reached `TeacherTransportError`
after two attempts and one retry. It subsequently completed; Jabberwock's
host-action count advanced and the latest teacher action outcome is `done`.
This is an observed recovered request, not an abstention or a lesson. The
worker resumed its selector and Jabberwock made selection `132999` for the
distinct dimension `whole-turn mixed conversation code follow-up` (concern
`108596`). Selected request `133006` and its standing-concern counterpart
`133013` are now running. The selected panel case asks to refine a prior
Python `head(items)` implementation with an empty-input result; the observed
reply is an unrelated date lookup, with `compound_bulk_faculty_composition`
as the recorded communication route. This case may expose a context/intent
handoff failure, but neither request has returned evidence yet.

**Next:** keep both requests intact; after they settle, inspect graph-linked
TeacherEvidence and candidate provenance, compare the selected consumer with
the actual prior-turn retrieval and code-follow-up route, and require an
executable Qwen-free replay across different code and wording plus transfer
after reload before any adoption claim. Jabberwock has now selected 15 of the
batch's open dimensions; it should continue steering the next gap itself.

**Code-follow-up and preference negotiations; selector advanced — 2026-12-14 21:19 AEDT.**
Jabberwock's code-follow-up request `133006` and standing requests `133013`,
`133044`, and `133063` completed after the earlier transport retry recovered.
The selected evidence `133017` is ambiguous and proposes the exact selected
label `whole-turn mixed conversation code follow-up`, an additive constraint
operation, prior-code retrieval, and a corrected-function response. Its
standing clarification `133031` also remains ambiguous and narrows the route
to classifying additive code requests as `code_refinement`; it explicitly
excludes single-turn multi-ask code omissions and non-code follow-ups. No
LessonCandidate, replay, or adoption is linked to this negotiation.

Selection `133230` then targeted `whole-turn mixed conversation preference
update` (concern `108586`). Selected request `133237` produced ambiguous
evidence `133248` and provisional construction `133260`. The first response
described a `preference_update` family under the bulk consumer but also noted
the observed `decision_context_repair_graph` interception. The standing path
produced evidence `133262`, which resolves that inconsistency in its proposal
by locating the needed preference-reversal operation at the upstream
`decision_context_repair_graph` consumer. Its round-two clarification request
`133295` completed with ambiguous evidence `133298` and an empty candidate
list. This is no executable lesson and no growth: Qwen's negotiation did not
establish a precise, replayable construction under the selected consumer.
Independent source inspection confirms that the production route has a
dedicated decision-context repair branch, but the runtime fix and route-level
replay remain unverified.

Jabberwock continued by itself to selection `133463`, the 17th distinct
dimension in batch `129388`: `whole-turn mixed conversation rewrite
refinement` (concern `108591`). Its selected request `133470` is running; API
progress reports two active TeacherRequests overall. The worker, Jabberwock
API, and ArcAngel remain active. The independent breadth score is unchanged
at 54/95. Preserve `133470` and its standing negotiation, then inspect the
returned evidence and continue the selector. Do not stage or adopt the code or
preference proposals without consumer-grounded Qwen-free replay and transfer.

**Rewrite-refinement evidence arrived — 2026-12-14 21:20 AEDT.** Jabberwock's
selected request `133470` completed with ambiguous evidence `133481` and one
proposed construction. Qwen proposed a `rewrite_refinement` family that
retrieves prior generated content, applies tone/length changes, and preserves
explicit constraints such as the request and deadline. It supplied transfer
examples across email rewriting and summary formatting, but the proposal does
not yet establish the actual eligible dispatcher path, context source, or
whether the single-family route can reach the proposed consumer. No replay,
LessonCandidate, or adoption is linked. Standing-concern request `133477` is
running; one TeacherRequest is active. Preserve it and ask no competing Qwen
call. After the standing result, verify the precise route and prior-output
retrieval in source, then require the independent replay and transfer gates.

**Rewrite route audit and summary follow-up selected — 2026-12-14 21:26 AEDT.**
The standing rewrite request `133477` and bounded follow-ups `133509` and
`133529` completed. Qwen's final evidence `133533` is `ambiguous` with an
empty candidate list; no lesson, replay, or adoption resulted. Across these
responses, Qwen moved from a `BulkConversationIntentRoute` family proposal to
the instruction path and then to the `conversation_action.py` acknowledgment
route. That variability is a reason to keep the mechanism unadopted.

Source audit confirms one concrete reachability constraint: the selected case
is a single follow-up instruction, but `release_graph_selected_response`
invokes `_release_bulk_compound_response` only for multi-family turns,
multi-code requests, arithmetic batches, or grounded multi-step turns. A
family handler added only to that composer cannot answer this single-family
case. The v16 trace records `comp_kind=instruction`,
`comp_intent=do:Make(it)`, route `bulk_conversation_intent_preservation`, and
the `bulk_conversation_assertion` goal alongside `interpreted_instruction`.
The helper `acknowledge_bulk_declarative` creates that assertion goal and
returns the exact `I hear that request: ...` echo. This makes an assertion
acknowledgment path a strong source-consistent explanation, but the retained
trace lacks an invocation receipt tying this exact run to that helper; keep
the runtime firing provenance qualified. The current bulk route classifier
uses `other` when no family is recognized and the input is not a statement,
so the instruction-to-assertion mismatch also needs a discriminative replay
against the same checkpoint before changing the dispatcher.

After the negotiation settled, Jabberwock continued without manual selection
to its 18th distinct batch dimension: selection `133696` chose `whole-turn
mixed conversation summary follow-up` (concern `108581`), and selected request
`133703` is running with one standing request active. The worker and both
model services remain online. Batch `129388` remains 54/95; none of the recent
rewrite, code-follow-up, or preference proposals has passed a Qwen-free replay
or become an adopted ability. Preserve the active summary negotiation, then
continue from its source-evidence and replay outcome rather than converting
another ambiguous family suggestion directly into runtime code.

**Summary attribution and temporal evaluator audit — 2026-12-14 21:29 AEDT.**
The live batch report at `~/.local/state/jabberwock-local-qwen/bulk-conversation-current.json`
matches graph batch `129388` and the selected summary case. Its first turn,
asking for an event/date/place summary, returned
`ERROR: no communicative response could be generated.` The follow-up turn
answered `The doors open 2 pm.` and its separate `conversation context
follow-up` case passed. The aggregate `whole-turn mixed conversation summary
follow-up` case failed because the first-turn summary failed, not because the
second-turn time lookup failed. The selected TeacherRequest carries the
second-turn answer and the aggregate failure but not the first-turn reply,
which can mislead Qwen toward repairing already-passing context retrieval.
This is a concrete request-context attribution gap in the teaching loop; no
context-retrieval lesson should be credited from this case.

The selected `multi-ask temporal subtask` (concern `98927`, request `133946`)
exposes a separate evaluator false positive. In batch `129388`, the rotating
compound prompt asks which event happened first in `Ravi washed the cups
before Lena set the table`; the answer says `Earliest to latest: Ravi washed
the cups, then Lena set the table.` The report nonetheless marks it failed.
The checker in `scripts/qwen_bulk_conversation_panel.py::_bulk_rows` (around
line 228) checks whether the expected earlier-event phrase occurs before the
literal word `first`. It therefore rejects the answer's semantically
equivalent explicit ordering. Qwen's subsequent clarification `133990`
proposed matching that literal oracle by returning only a bare event phrase;
its verdict remains ambiguous. Do not adopt that proposal as learning: it
would optimize a brittle wording check rather than improve temporal
understanding. The owner has asked that the RTT/panel scripts remain untouched
while their validation is in progress, so this evaluator correction is
recorded for coordinated follow-up rather than applied here.

The temporal negotiation has not yielded a lesson, replay, or adoption.
Jabberwock has autonomously selected its 20th distinct gap, `conversation
constrained planning` (selection `134176`, concern `102731`); request `134183`
and standing request `134190` are running. Preserve both. The current 54/95
headline is not a growth metric until these known evaluator and attribution
defects are accounted for. Next, wait for the constrained-planning negotiation
and continue source/replay review, while keeping the panel-owned evaluator
change coordinated with its owner.

**Constrained-planning response reviewed — 2026-12-14 21:31 AEDT.** Selected
request `134183` completed with ambiguous evidence `134194` and proposed
construction `134205`; standing request `134190` is still running. The case is
a single instruction to schedule three dependent tasks from 8:30 and give the
finish time. Jabberwock's Qwen-free observation is the generic acknowledgment
echo. Qwen proposes a planning family and a sequential scheduler inside
`_release_bulk_compound_response`, but this single-family case needs a
reachable production entry from the instruction/intent dispatcher as well;
the proposal does not yet account for the known single-family call gate. No
replay or LessonCandidate exists. Preserve the standing clarification and
require source-grounded entry-point analysis, new durations/order on held-out
wording, and a post-reload transfer before considering adoption. The panel's
literal temporal-check defect and missing prior-turn output context remain
open evaluator issues; neither the temporal nor summary-follow-up failures
should be treated as runtime gaps until their subtask evidence is correctly
attributed.

**Constrained-planning evidence supported; replay compiler missing — 2026-12-14 21:33 AEDT.**
Standing request `134190` completed with `TeacherEvidence 134207` marked
`supported`; Qwen source-grounded the case to the parse/consumer mismatch:
`comp_kind=statement`, `comp_dispatch_path=instruction`,
`comp_intent=do:Starting(make)`, a `bulk_conversation_assertion` goal, and the
literal acknowledgment reply. This trace and current source support its
diagnosis that the statement-family branch dispatches to
`acknowledge_bulk_declarative`, explaining the echo for this planning prompt.
The Qwen proposal adds a sequential dependency/time contract and properly
limits its scope to the scheduling scenario. Jabberwock staged
`LessonCandidate 134225` (`status=staged`, `replay_required=1`) and linked
`CognitiveTask 134226` (`awaiting_replay`). This is genuine teacher-to-lesson
pipeline progress, not a retained ability.

The replay blocker is independently confirmed in the current
`domains/teacher_construction_replay.py`: `evaluate_pending` dispatches through
a finite set of candidate compilers, and none recognizes `conversation
constrained planning` or its sequential scheduler contract. The staged lesson
therefore remains unverified; no LessonReplay or adoption exists. This is the
same evaluator-coverage class previously found for code debugging. A safe
follow-up needs a candidate-specific compiler and independent cases that
execute the accepted planning contract, then a production-path replay through
the selected instruction consumer. Do not attach a passing witness manually
or let the supported teacher verdict bypass the replay gate.

Clarification request `134378` is currently back in `requested` after a
`TeacherTransportError` (attempt 1); leave the worker to retry it. Jabberwock
has selected gap 21, `conversation structured transformation`, at selection
`134392`; selected request `134401` is running. Three TeacherRequests are
currently active overall. Jabberwock API remains online and no services were
restarted. Preserve the retry and selected request; continue its own
negotiation while the staged planning lesson waits for real evaluator
coverage.

**Follow-up evidence confirms the planning route defect; negotiation remains live — 2026-12-14 21:38 AEDT.**
The first standing-planning clarification `134378` recovered from its teacher
transport failure (two attempts, one retry) and completed with ambiguous
evidence `134462`. Qwen now gives a concrete contract for ordered task
scheduling: parse a start clock, extract task/duration/dependency tuples,
chain start/end times, and emit the final clock, with three distinct held-out
examples. It also identifies the production mismatch and notes a sibling
instruction follow-up still echoes despite `comp_kind=instruction`. The
current graph traces independently confirm both shapes: the planning prompt
was parsed as a statement with an instruction dispatch path, while the rewrite
follow-up was parsed as an instruction and still produced a generic
acknowledgment. This supports an execution-dispatch defect beyond simply
changing one `comp_kind` value.

The proposal names `sequential_schedule_resolution`, but that helper does not
exist in the current source tree; no implementation can be credited from the
contract alone. `LessonCandidate 134225` remains staged with its replay task
`134226` awaiting evaluation. There is no candidate compiler or held-out
evaluator for this operation in `evaluate_pending`, so the daemon cannot
produce the required witness yet. Do not bypass that gate.

The next Jabberwock-selected dimension, `conversation structured
transformation`, request `134401`, completed with ambiguous evidence
`134415`. Its observed trace is another single statement-family turn routed
to `bulk_conversation_intent_preservation` and echoed verbatim. The Qwen
proposal adds structured transformation inside the bulk subtask composer, but
does not yet address the single-family entry gate or distinguish JSON
transformation from code repair. Standing clarification requests `134477` and
`134478` for planning and `134455` (now followed by `134500` and `134501`) for
structured transformation remain in flight; the API has multiple active
TeacherRequests. Preserve all calls and avoid changing source underneath
their repo-reading tools. When they settle, adjudicate the proposals, add an
operation-specific evaluator only for a source-grounded contract, and verify
the exact production dispatch on independent held-out tasks before adoption.

**Planning clarification ended without a revised candidate — 2026-12-14 21:39 AEDT.**
Follow-up `134478` completed with `TeacherEvidence 134520` (`ambiguous`,
empty candidate list). The earlier supported evidence `134207` and staged
lesson `134225` remain in the graph, but the bounded negotiation did not
resolve its remaining implementation assumptions. `CognitiveTask 134226` is
still `awaiting_replay`; no replay witness exists. This is not a reason to
adopt or to hand-fill the missing construction. Structured-transformation
clarifications `134500` and `134501` are the active requests. Keep those calls
intact; continue the selector and treat the planning lesson as
staged-but-unverified until its evaluator and production route are actually
implemented and exercised.

**Structured-transformation lesson staged; code gap adjudicated as shape coverage — 2026-12-14 21:43 AEDT.**
The selected structured-transformation request `134401` was ambiguous, but
its standing request produced supported evidence `134430` and Jabberwock staged
`LessonCandidate 134446` (`replay_required=1`) with `CognitiveTask 134447` in
`awaiting_replay`. This is a staged lesson, not a capability. The proposal
adds a `structured_output_transformation` route/consumer; its stated
single-family boundary remains incomplete, and the replay evaluator has no
compiler for this operation. Clarifications `134500` and `134501` completed
with ambiguous evidence `134536` and `134551`, both with empty candidate
lists. No replay, witness, or adoption has been recorded. Keep the staged
candidate gated; do not infer growth from the supported verdict.

Jabberwock's 22nd selected concern, `whole-turn same-family code solution
completeness`, received selected evidence `134737` (ambiguous) and final
clarification evidence `134788` (ambiguous, empty candidate list). The first
Qwen diagnosis repeated earlier notes that two code clauses collapse into
one intent. Source and the actual response refine that diagnosis: the
production route already enumerates both clauses and invokes the code writer
for each; the reply includes both `Programming request 1` and `Programming
request 2`, but the second says no code shape is held. Existing rejected
LessonCandidate `115609` and its failed 0/3 code witness independently confirm
that the double-value constructor is not a retained ability. The remaining
gap is useful code-shape acquisition and held-out execution, not merely
splitting the incoming request into two clauses. Qwen's bounded negotiation
ended without a replayable construction, so no new lesson was staged from
this code follow-up.

Jabberwock has continued to selection `134950`, its 23rd distinct batch
dimension, `whole-turn rotating cross-family completion` (concern `98937`).
Selected request `134957` is running, and the API reports two active
TeacherRequests overall. The broad v16 profile remains 54/95; recent staged
constructions have no replay witnesses. Preserve the live rotating-case
negotiation and continue the learner-selected cycle. Next source work must
address the staged candidates' actual evaluator/consumer gaps and must not
turn known false-positive panel verdicts into objectives.

**Operational follow-up: mixed-delta repair and live worker state — 2026-12-14 21:45 AEDT.**
The strict promoted-concern regression
`test_flag_promote_experiment_judge_adopt_closes` passed after the composer
ordering fix (`1 passed in 290.01s`), and the focused case
`test_reply_ablation_does_not_mix_with_vary_when_replay_is_not_grounded`
passed (`1 passed in 0.14s`). The `skip_seeds == []` assertion is unchanged.
The focused fixture pins residual relations `{test, send, vary, judge}` with
no `replay` and a selected `reply_ablation`; it verifies the minted delta
contains the reply-rule removal and no seed skip. Together these establish
the composer invariant and the end-to-end promoted-concern path in the current
checkout. The historical failing run did not retain its exact grounded
relations or provenance, so the exact historical `philosophy` value cannot be
reconstructed. No restart was needed; the user's approval to reload remains
available if a later live verification requires it.

At 21:45 AEDT, Jabberwock's runtime API was online with current ticks, no tick
error, and the last host action completed. The Qwen and Arcangel user units
were active. Curriculum batch `129388` has 23 distinct selections, all 23
selected TeacherRequests terminal, 25 gaps remaining, and one active
TeacherRequest overall (a standing call outside the selected-request list).
The latest selected request `134957` has completed since the earlier note;
no 24th selection was yet visible. The v16 checkpoint and its 54/95 diagnostic
score are unchanged. Preserve the active standing call and let Jabberwock
resume its gap selector after it settles. Staged planning and structured
transformation candidates still have no replay witnesses or adoption, and
the next panel result needs source/evaluator adjudication before it can define
a capability gap.

**Selected code gap adjudicated against the production consumer — 2026-12-14 21:56 AEDT.**
Jabberwock advanced from 23 to 25 distinct curriculum selections. Selection
`135422` chose concern `88901`, `multi-ask code request: double_value`; selected
TeacherRequest `135429` completed, followed by two standing clarifications
`135436`/`135469` and final clarification `135487`. Evidence nodes `135440`,
`135457`, `135474`, and `135490` remain ambiguous. Qwen proposed that the later
code request is dropped or short-circuited by compound routing. Source
inspection of `_release_bulk_compound_response` shows it loops over every
`code_request_clause`, calls `_write_function_reply` for each, records each
outcome, and joins the results. `compose_function_from_request` returns `no
held shape for this request` when no replayable `ShapeSignature` matches;
that is the actual second-request outcome. The proposed routing diagnosis is
therefore contradicted by the consumer. This selected request is a multi-ask
inside one user turn, not a test of multi-turn dialogue or memory.

Qwen's final clarification suggests returning a best-effort function despite
the missing shape. Keep that suggestion rejected: it bypasses the deliberate
honest-abstention gate and does not teach a reusable, executable ability. The
actual growth target is acquiring a generalizable multiplier code shape for
`double_value`, then passing independent positive, negative, zero, and renamed
parameter cases through the ordinary code writer after reload. Existing
failed candidate `115609` and its 0/3 witness remain evidence that the current
codebook does not already hold this shape. Neither the selected evidence nor
its clarifications created a LessonCandidate, LessonReplay, program witness,
or adoption. Do not credit Qwen's proposal as learning.

The preceding selected concern `100278` was `response generation availability`:
four separate single-turn summarization probes returned terminal no-response
errors, so the graph used empty `prior_turns`. These are one-turn response
availability tests, not claims about the whole dialogue portfolio. Qwen's
candidate `135209` suggests a summarization consumer but remains ambiguous; it
places the fix in the bulk composer even though the examples are single-turn.
The separate multi-turn rows remain in the panel. Do not generalize either
narrow selection to the overall broad conversational goal.

At 21:56 AEDT the runtime remained online with current ticks and no error; all
25 selected requests were terminal, 25 gaps remained, and no further selection
was yet visible. One graph instruction remained `awaiting_teacher` but no
TeacherRequest was active. Preserve the selected lineage and let the worker
continue its own selection. Next operational work is to make the code-write
gap use the existing graph-owned program-candidate/replay path
(`generalize_code_write_capability`) when Jabberwock selects a code-writing
concern, then test whether a Qwen-supplied runnable multiplier example can be
understood by the ordinary code reader, independently executed, adopted, and
retained after reload. Do not manually stage a candidate or alter the live
learner's graph to make the current proposal pass.

**Unattended loop is in a scheduled panel wait — 2026-12-14 21:59 AEDT.**
The continuous Qwen service remains active and its status log advances every
30 seconds. Graph readback confirms all 25 selected requests for batch `129388`
are terminal, with no active TeacherRequest; Jabberwock's selector has already
considered every failed dimension in this panel. The worker reports
`conversation_curriculum_no_open_gap`, meaning no *unselected* failed
dimension remains in this batch, not that the panel has no failures. Its panel
freshness interval is six hours; the current report was evaluated at
`2026-12-14T09:38:11Z`, so the next refresh becomes due at
`2026-12-14T15:38:11Z` (02:38 AEDT on 15 December). It retries the readiness
check every five minutes, and refreshes the plain-text Qwen summary every five
minutes. Leave the enabled service running for that next independent panel;
do not duplicate the panel. The latest Qwen summary still reports v16 at
54/95, so no broad conversational gain is established.

**Code-gap program path prepared and loaded — 2026-12-14 22:14 AEDT.**
I connected Jabberwock's exact selected dimension `multi-ask code request:
double_value` to the existing code-program path in
`self_curriculum_teacher_dispatch`: it now emits
`question_kind=generalize_code_write_capability`, evaluator
`scalar_multiplication.v1`, and an explicit `program_task_content` for the
missing `double_value(y)` function. The teacher projection now carries that
task into Qwen's structured candidate prompt instead of dropping it. Qwen must
return a provisional complete function under the registered candidate name;
the bounded program replay checks positive, negative, zero, and fractional
inputs, then asks Ocelot's own code reader/writer to express the exact
operation. The evaluator accepts only a one-argument scalar multiplication
expression; it does not allow best-effort code for a different task. The
external evaluator registry entry is
`~/.local/state/jabberwock-local-qwen/evaluators/scalar_multiplication.v1.json`
(SHA-256 `00abd9c6b5d627f679d08f9ab5815ec2289652127c3f51cde646b947f1213e03`).

Focused tests passed: `tests/test_qwen_program_replay_migrated.py` and
`tests/test_teacher_dispatch_native_migrated.py` (`7 passed`). The new isolated
replay test verifies the candidate source passes all four cases, Ocelot reads
it into a code shape, persists that shape to the bounded learner seed, and
after a fresh adapter reload without Qwen, writes the same behavior under a
renamed parameter. The new selected-dimension test verifies the graph rule
creates the specialized request. These are mechanism checks, not evidence
that the live learner has acquired the skill.

With all selected requests terminal and no active teacher call, Jabberwock
was restarted from its latest checkpoint at 22:14 AEDT. Startup logs confirm
the checkpoint resumed at 135,488 nodes and the changed
`self_curriculum_teacher_dispatch` rule was refreshed; the API is online with
current ticks and no tick error. The continuous Qwen worker and Arcangel
remained active. No new panel selection exists yet: batch `129388` still has
25 completed selected requests and the worker is waiting for the next six-hour
panel refresh. No program candidate, LessonReplay, adoption, or live codebook
change was created by this turn. On the next Jabberwock-selected code gap,
verify that the specialized request reaches Qwen, inspect the candidate
lineage and independent witness, and let the graph decide adoption. Then
measure real post-reload use without Qwen; keep the broad dialogue goal open.

The fixed plain-text Qwen summary was refreshed at 22:14 AEDT while the
Jabberwock API was briefly down during this authorized reload. It consequently
says the conversation profile is unavailable and breadth is unmeasured, which
is a transient snapshot, not current graph evidence. The API is now healthy;
the Qwen worker's next periodic summary refresh should re-read it. Until that
refresh, use the live API and this checkpoint-bound plan for curriculum state,
not the just-written summary's availability sentence.

### Why the teacher requests are still single-turn (2026-12-14)

There are two different things called a conversation in this loop. The
Qwen-free behavioral panel does run actual dialogue histories: for example,
`_mixed_conversation_rows` and `_dialogue` send ordered user turns to the same
isolated Jabberwock clone and score follow-ups/corrections against the retained
context. The graph-owned curriculum, however, does not yet negotiate through a
shared dialogue session. Each `TeacherRequest` is dispatched as one bounded
Qwen evidence call. Curriculum programming has a separate two-round
proposal/counteroffer loop in `scripts/qwen_curriculum.py::negotiate`, but each
round is still a fresh completion with the prior decision copied into the
request; there is no durable Jabberwock–Qwen dialogue identity or turn history.

So the short answer is: requests are one-shot because the teaching boundary was
designed around independent, retryable graph jobs, and the behavioral panel and
curriculum negotiator were added as separate mechanisms. That made each lesson
easy to bound and audit, but it does not yet satisfy the intended ongoing
negotiation or let either participant develop a position over a sustained
exchange. The previous claim that the panel itself was single-turn was
incorrect; the missing multi-turn property is in the live teaching dialogue,
not in the panel's turn replay.

Next implementation step: give a graph-selected learning concern a persistent
dialogue record with ordered Jabberwock offer, Qwen response, Jabberwock
challenge/clarification, and Qwen revision turns. Each turn must remain linked
to the same concern and be resumable after a process restart. Jabberwock should
decide when the proposal is adequate, request another exchange, or close the
dialogue; retain bounded turn/byte budgets and the existing independent replay
and adoption gates. First validate the session lifecycle and disagreement
handling on one selected concern, then use the wider dialogue panel for
Qwen-free post-reload transfer. Current systemd user services are active, but
the live worker reports no open panel gap and is waiting for its scheduled
refresh, so there is no current selected dialogue on which to claim this
behavior or verify adoption.

#### Follow-up status refresh (2026-12-14, 22:19 AEDT)

The periodic plain-text Qwen summary has now refreshed against the healthy
conversation-profile API. It reports the current broad panel at 54/95 cases,
5/38 new breadth tasks, 0/4 complete mixed-family conversations, 8/14 complete
dialogue turns, and 33/35 independent subtasks. It also reports one staged
structured-transformation candidate without a linked `LessonReplay`, plus an
abstained experiment; neither is learning. The runtime API is online from the
saved checkpoint, and all three user services are active.

The live curriculum-progress endpoint for panel batch 129388 confirms that its
25 graph-selected requests are completed and none is active. Its accumulated
concern list includes items already selected in that batch; the worker correctly
reports no *new* open panel gap and waits for the scheduled panel refresh. Thus
the immediate obstacle to observing a live multi-turn teaching dialogue is
not a stuck request: the present dispatch lifecycle finishes each selected
concern as a bounded request before another selector pass. The broad dialogue
panel itself already exercises multi-turn user conversations. Next work must
change the teaching lifecycle to persist and resume an ordered Jabberwock–Qwen
exchange tied to one selected concern, and then let Jabberwock close it or ask
for another turn before candidate replay. The panel's current 0/4 mixed-family
result remains the clearest broad-growth failure to guide that work.

#### Dispatch-path detail (2026-12-14, 22:20 AEDT)

Source inspection confirms the boundary precisely: the seeded rule mints one
`TeacherRequest` per `SelfCurriculumSelection`; `_teacher_tick` submits that
request's immutable `TeacherQuestion` to one async `_ask_remote` future; and
`commit_async_qwen` attaches one `TeacherEvidence` result on the graph-owner
thread. A Qwen transport retry repeats the same request, not a new dialogue
turn. The request fingerprint protects this one-shot commit from stale results.

There is a partial follow-up mechanism already: a standing concern may create
another request after selected evidence is ambiguous or leaves assumptions
unresolved. `_ground_conversation_teacher_request` includes the independent
evaluation case and a bounded summary of up to two prior unclear Qwen answers.
That is useful continuity, but it is conditional on ambiguity and is not a
durable session transcript; Jabberwock's graph decision is not represented as
an ordered turn that Qwen must answer. The implementation should build on this
behavior rather than assume all requests end the concern. The missing state is
a graph-linked session/turn sequence that includes both sides' actual
contributions and survives checkpoint/restart, plus a graph-owned continuation
decision after each turn. Tool retries remain retries; they must not increment
the dialogue-turn count. Each completed Qwen answer should be followed by
Jabberwock's independent evaluation/challenge, then a new bounded Qwen request
only if Jabberwock chooses to continue. A terminal or interrupted exchange
must remain inspectable and resumable without inventing a prior turn.

#### First durable clarification dialogue implementation (2026-12-14, 22:29 AEDT)

Implemented the first graph-linked exchange in the teacher path. When a graph
rule creates `parent_request -clarified_by-> follow-up`, dispatch reconstructs
the parent Jabberwock prompt and the parent's stored Qwen `TeacherEvidence` as
alternating API `user`/`assistant` messages. Qwen receives that history followed
by Jabberwock's current clarification on both the repository-tool planner path
and the final structured-evidence path. Unlinked or unrelated requests remain
one-shot; text similarity does not create dialogue history.

The graph chain is the durable session record: parent and follow-up requests,
the `clarified_by` edge, and `has_evidence` nodes survive checkpoint/restart.
Dispatch records the dialogue turn index and SHA-256 of the reconstructed
history on the request and resulting evidence, and binds that digest into the
async request fingerprint. Retries therefore repeat the same turn and history.
History is bounded to three prior exchanges, six role-alternating messages,
8 KB per message and 24 KB total; malformed or incomplete history fails
closed. No Qwen answer becomes adopted knowledge through this change.

Focused verification: the dialogue reconstruction, both Qwen completion paths,
history validation, and existing native teacher dispatch tests pass (16 tests).
The wider Qwen program replay and instruction-understanding regression set also
passes; all 33 selected tests passed in 35.25 seconds, and `git diff --check`
reported no whitespace errors.
Jabberwock was restarted after the graph reported zero active teacher requests;
it resumed checkpoint `snapshot-20261214T112814_161049.save` with 135,488 nodes,
the API returned `runtime_state=online`, and the last tick had no error. Arcangel
and the continuous worker remained running. There is no active request now, so
the new dialogue behavior has not yet fired in production. The implementation
currently covers the graph-authored ambiguity clarification lineage; a general
continuation after candidate replay or disagreement still needs graph-owned
continuation rules and broader Qwen-free transfer evidence. Keep the broad
dialogue goal open and verify the next naturally selected clarification through
its full request/evidence lineage before claiming this behavior live.

#### Selected-curriculum negotiation enabled (2026-12-14, 22:39 AEDT)

The current live graph exposed a concrete route mismatch. Selected request
135429 completed with Qwen evidence 135440 marked `ambiguous`, listing three
assumptions and one candidate, but only the ordinary `has_evidence` edge was
present; the `StandingConcern` clarification rules did not apply to this
`SelfCurriculumSelection` path. I extended
`self_curriculum_teacher_dispatch` to version 1.5. For a selected curriculum
request with an ambiguous Qwen response, Jabberwock's graph now opens a
clarification request, links it through `clarified_by` and
`prompted_clarification`, and feeds Qwen the prior role-separated turns. If the
first revision remains ambiguous, Jabberwock may open one final revision. The
graph therefore permits at most three Qwen contributions for a selected
concern, and stops earlier when Qwen's evidence is no longer ambiguous. Both
Jabberwock prompts invite evidence-based disagreement and preserve the
independent replay/adoption gate.

The isolated graph test proves the first and final follow-up are selected from
ambiguous evidence, preserve the exact concern and evaluator context, and link
to their parent turns. The multi-turn dispatcher test reconstructs two complete
Jabberwock/Qwen exchanges in order. The broader regression selection passes 34
tests. After confirming zero active teacher requests, I restarted only
Jabberwock. Startup resumed checkpoint
`snapshot-20261214T113837_061463.save`; seed reconciliation refreshed the
changed rule and installed both new rules. The live rules endpoint confirms
both follow-up rules are loaded; the runtime is online with healthy ticks and
135,488 nodes. Arcangel and the continuous worker remain active.

The previous ambiguous request predates the new `clarification_round=0` field
and is not retroactively continued. The active worker reports no newly open
panel gap, so no fresh selection has exercised these rules yet; there is no
new Qwen turn, replay, adoption, or learning claim. The loop still needs
graph-owned continuation after an explicit failed independent replay, plus
real live lineage verification and Qwen-free transfer. Keep the broad goal
active and let the scheduled panel/selector choose the next concern.

#### Durable multi-turn negotiation and provisional replay path (2026-12-14, 22:52 AEDT)

The reason earlier calls looked like one-turn requests was architectural: each
selected concern minted an independent `TeacherRequest`, dispatch submitted
that request's question as a fresh Qwen call, and the request fingerprint only
covered that one call. Retries replayed the same prompt. The older follow-up
path existed only for a subset of standing concerns and summarized unclear
answers; it did not provide the selected-curriculum path with a durable ordered
transcript. One call per request was therefore the implementation's default,
not a deliberate curriculum policy.

The dispatcher now reconstructs bounded role-separated dialogue only from
explicit parent `clarified_by` links and stored Qwen evidence. The selected
curriculum seed is now v1.6: Jabberwock can ask up to two graph-authored
clarifications on ambiguity, stage an exact-label candidate only from eligible
Qwen evidence, require independent replay, and ask Qwen to revise or disagree
with concrete evaluator feedback after a failed replay. Adoption follows a
passing replay. New requests retain the same selection, concern, evaluation
context and task; tool retries do not count as turns. Dialogue history has
strict turn, message and byte bounds, and its digest is bound into the async
request fingerprint. A malformed/oversized legacy chain fails closed to a
single request rather than fabricating history.

Focused regression verification passes 36 tests across dialogue dispatch,
repository-tool and direct Qwen paths, malformed-history bounds, clarification
selection, candidate replay/adoption and failed-witness follow-up. The plan and
working-tree changes remain unstaged.

At 22:50 AEDT Jabberwock restarted after the owner had permitted reload and
resumed `snapshot-20261214T114955_929855.save` with 135,488 nodes. Startup
installed the three missing v1.6 rules; read-only graph inspection confirms
the aligned-candidate rule and failed-replay follow-up rule are active. The
service is active and checkpointing. ArcAngel and the continuous curriculum
worker are also active. The existing curriculum batch 108499 currently has no
active teacher requests and reports no open gaps; its 21 requests are already
complete. The latest plain-text worker status reports 1,021 cumulative
verified records and three programming capabilities, alongside two
unsuccessful temporal-order language attempts. Those cumulative totals do not
show that the new dialogue path has fired or that this reload caused growth.

Next: let the unattended selector choose a fresh concern; inspect the graph
lineage for at least two ordered Jabberwock/Qwen turns, then trace its
candidate through independent replay and adoption or recorded rejection. Check
that the learned construction survives checkpoint/reload and transfers on a
new Qwen-free task. Until that happens, describe multi-turn negotiation as
loaded and tested but not yet production-observed; broad conversational growth
remains unproven.

#### Normal path now requires a negotiation turn (2026-12-14, 22:57 AEDT)

The owner's question exposed a remaining mismatch in the first implementation:
v1.6 offered follow-up only for ambiguous answers, while a supported/corrected
first answer could be staged immediately. That meant the usual path could still
be a single Qwen contribution. This was not the intended design.

Version 1.7 adds a graph-authored second contribution for each supported or
corrected first answer. Jabberwock asks Qwen to defend or revise the proposed
capability against the selected evidence, identify the actual runtime consumer,
probe an edge case and a distinct transfer case, and state disagreements with
reasons. The exact selected concern and the first response are retained in the
linked request; Qwen history reconstruction then supplies both prior roles.
Candidate staging now requires `clarification_round` 1 or 2, so the first
answer cannot reach replay. Ambiguous answers keep the existing clarification
path; an unresolved ambiguity or a failed independent replay can consume the
bounded third Qwen contribution. Adoption remains gated on a passing
independent replay.

The regression now asserts that a supported first answer creates a linked
second request and no `LessonCandidate`; only the second response can stage a
lesson. It also covers successful adoption and the post-replay counterexample
turn. The focused dispatcher, Qwen dialogue, replay and instruction-understanding
selection passes: 36 tests passed in 34.98 seconds; seed JSON parsing and
`git diff --check` pass.

The current curriculum batch 108499 remains idle with 21 completed teacher
requests and no remaining gaps. Before reload, the continuous Qwen worker,
ArcAngel and Jabberwock are active. Reload Jabberwock only after confirming
zero active teacher requests; then verify v1.7 rules are present. No live
selection has yet exercised the mandatory negotiation. The next meaningful
evidence is a new graph-selected concern with two linked Qwen evidence turns,
followed by replay/adoption or a clearly recorded rejection, then a new
Qwen-free transfer after reload. Broad dialogue remains incomplete.

Reload verification: the pre-restart check found 0 active teacher requests,
21/21 requests complete in batch 108499, and 0 remaining gaps. Jabberwock
gracefully saved `snapshot-20261214T115702_269407.save`, resumed it at 22:57,
and reconciled four missing v1.7 seed rules plus refreshed three changed
rules. The mandatory second-contribution rule is active in the runtime graph;
the active replay rule contains the round-1-or-2 gate. ArcAngel and the
continuous Qwen worker stayed active. The worker's current idle note says the
independent panel has no open failed dimension to select, so this is not yet a
fresh live negotiation. Keep the loop running and wait for its next new
independent evidence/selection; do not count v1.7 installation or existing
cumulative narrow skills as new broad-conversation growth.

#### First live three-turn dialogue and scope disagreement (2026-12-14, 23:19 AEDT)

The Qwen worker reported no unseen concern in panel batch 129388 (25/25
independent gaps selected, 25/25 requests terminal). The graph still contained
one unselected direct-assessment failure, concern 123328. I sent Jabberwock the
worker's normal wake-up request through `/api/chat`; Jabberwock itself chose
that concern and created selection 135740 and request 135747. This was a
graph-owned choice, but the extra wake-up was manually triggered because the
unattended worker had exhausted the panel frontier.

The selected request produced a real three-contribution Qwen dialogue, with
ordered `clarified_by` links, persisted evidence and increasing dialogue turn
indices:

1. Request 135747 / evidence 135758: Qwen identified the statement/assertion
   misroute, but marked the proposal ambiguous because the supplied concern
   ended mid-sentence. Its feedback named the missing original context.
2. Request 135774 / evidence 135798: Qwen returned a corrected candidate, but
   its helper name did not match the graph's selected label. The evidence also
   relied on plan references rather than an isolated runtime source location.
3. After reload, request 135850 / evidence 135853: Qwen used the required label
   but explicitly challenged it as too broad for a single-request echo failure;
   it also noted that `_release_bulk_compound_response` handles multi-family
   turns and is not the affected consumer. The evidence remained ambiguous.

Jabberwock did not stage a `LessonCandidate`; there is no linked `LessonReplay`
or adopted construction for request 135850. The latest plain-text
`qwen-status.txt` now names request 135850 and says it is a proposal, not
learned capability. This is evidence that multi-turn dialogue and disagreement
work; it is not capability growth.

The live dialogue exposed two operational gaps. First, the selected request
had no precise predicate when the concern came from human feedback, and
`question_content` truncated that concern at 360 characters, cutting away its
explicit instruction not to punish disagreement and not to claim learning.
Seed v1.8 now gives such requests a canonical label, states the exact label in
the prompt, and opens one final graph-authored label-alignment turn when a
turn-two candidate name differs. Selected evidence must still be supported or
corrected before replay. The candidate gate accepts only the exact label; it
does not relabel Qwen's proposal. Feedback passed to Qwen now retains up to 800
characters per selected concern, which covers this full source (about 620
characters).

Second, selection 135740's synthetic `SelfConcern` was promoted into a
`StandingConcern`, which launched a duplicate, differently labeled Qwen
conversation (requests 135754, 135793, 135831) alongside the selected dialogue.
The selected request already owns that work. The synthetic concern now records
`curriculum_teacher_request_minted`, and instruction-understanding rule
`iu_request_qwen_for_selected_self_curriculum_gap` skips the duplicate teacher
request while preserving the concern record. This guard is in place for future
selections; the already-completed duplicate lineage remains visible as history.

Verification: the focused teacher-dispatch, dialogue-history, curriculum,
replay and instruction-understanding selection passes: 38 tests passed in
34.15 seconds. At zero active teacher requests, Jabberwock reloaded checkpoint
`snapshot-20261214T121817_233525.save` at 23:18 AEDT. The v1.8 selected-label
and alignment rules, instruction-understanding duplicate guard, and full-text
change are loaded. Jabberwock, ArcAngel and the continuous worker are active;
the runtime is online with no tick error and zero active teacher requests.

The current batch remains exhausted and the worker is waiting for fresh panel
evidence. Its independent panel runs every six hours; the current report was
evaluated at 09:38 UTC, so the next refresh is due around 15:38 UTC (02:38
AEDT on 2026-12-15). Leave the worker running. On its next selected concern,
verify that only one Qwen thread opens, the full concern text survives, the
second contribution precedes replay, and any disagreement changes Jabberwock's
decision rather than being overwritten. Then follow an aligned candidate
through independent replay and post-reload Qwen-free transfer. Broad
conversational growth remains unproven.

#### Request nodes are calls; linked requests carry the dialogue (2026-12-14, 23:34 AEDT)

The question “why are they single turn requests?” exposed an important
terminology distinction. `TeacherRequest` is the asynchronous unit of work:
one node dispatches one Qwen completion, receives one `TeacherEvidence`, and
can be retried or resumed independently. A multi-turn dialogue is represented
by several `TeacherRequest` nodes connected with `clarified_by`, with each
later call rebuilding ordered user/assistant history from the parent request
and its stored Qwen evidence. The dispatcher bounds this history to three
prior exchanges and records a dialogue turn index and history digest. So the
request node itself is single-call by design; that does not mean the linked
exchange is one-turn.

The live graph provides a concrete example: request 136024 has evidence 136035
and links to follow-up request 136049. Request 136049 records
`clarification_round=1` and evidence 136070 records `dialogue_turn_index=2`.
That response staged candidate 136085, whose independent replay task 136086 is
still `awaiting_replay`. The graph therefore confirms two Qwen contributions
in one selected curriculum exchange, but no learned capability yet.

Correction to the previous progress note: the currently loaded v1.9 seed
already requires a second contribution after a supported/corrected first
answer; ambiguous answers use the clarification path. My earlier explanation
that a complete first answer simply stopped the exchange described the older
rule and was wrong for this loaded version. There is still a bounded stopping
policy: rounds 0 and 1 can create follow-ups, and the third contribution is
only for unresolved ambiguity or specific alignment/replay feedback. The
choice of a separate request node is for durable async execution; the decision
to continue is graph-authored policy.

The live lineage also surfaced duplicate StandingConcern request 136102 on an
older, differently labeled chain; it ended unavailable. It is not a second
turn of selected request 136024. Preserve the duplicate-rule reconciliation
fix and confirm only one active curriculum rule copy after reload. Next,
resolve replay task 136086 through the independent evaluator, record accept or
rejection honestly, and continue the unattended panel cycle. The staged lesson
and two-turn lineage are not evidence of broad dialogue growth until replay,
retention after reload, and Qwen-free transfer all pass.

#### Four-turn negotiation surfaced a forced consumer mismatch (2026-12-15, 00:03 AEDT)

Read-only inspection of the live graph clarifies why “one request per turn” is
not the whole problem. The selected exchange is a real four-contribution
dialogue: requests `135747 -> 135774 -> 135850 -> 136154`, linked by
`clarified_by`, with Qwen evidence `135758`, `135798`, `135853`, and `136173`.
The last request records `clarification_round=3` and
`dialogue_turn_index=4`; it is completed, not active. Jabberwock did not stage
a lesson from it. There are no active or requested TeacherRequests in the
latest 100 graph records. The separate curriculum worker also reports the
latest bulk-capability negotiation as ambiguous and unadopted.

The disagreement is substantive. The initiating trace describes a single
request misread as a statement (`comp_kind=statement`,
`comp_intent=assert`, route `bulk_conversation_intent_preservation`) and an
echoed user turn. Qwen's first evidence correctly distinguishes this upstream
intent/dispatch failure from multi-family composition. Later Qwen turns
continue to say that `_release_bulk_compound_response` cannot be the affected
consumer because this turn never reaches that path. However, the curriculum
prompt names that composition boundary as the current consumer, and the final
turn repeats that constraint while asking Qwen to identify the upstream
`BulkConversationIntentRoute` entry. Jabberwock's independent gate then leaves
the proposal ambiguous because its candidate boundary does not align with the
named consumer. Repeating that prompt for a fourth contribution did not
resolve the contradiction. This is evidence of persistent, reasoned
disagreement and non-adoption; it is **not** a successful lesson or broad
capability growth.

The next useful change is to repair the curriculum/evaluator contract, not to
relax the alignment assertion or count the exception as abstention. Trace
evidence must select the affected runtime boundary: for this failure, evaluate
whether the shallow intent classifier, its override/arbitration, or an
acknowledge fallback caused the echo. Permit an upstream additive consumer
when evidence shows the named downstream composition path was bypassed; keep
the broad portfolio label separate from the narrow capability name and
require a replay that checks the exact failure plus held-out request/statement
controls. Preserve Qwen's disagreement in the evidence and let Jabberwock
decide from source and replay results. Before calling a same-rule regression
valid, isolate the reported mixed delta where `philosophy` was removed along
with `reply_self_identity`; keep its assertion intact.

Current retained-learning state remains mixed: the self-directed curriculum
construction `136139` is adopted after its independent v2 replay, while the
bulk conversation proposal from this exchange has no candidate, replay, or
adoption. The worker's current profile reports 54/95 broad-panel cases passed,
5/38 new breadth tasks, 0/4 complete mixed-family turns, and 8/14 complete
dialogue turns; it explicitly leaves bulk breadth incomplete. Continue the
unattended selector. On the next safe implementation/reload cycle, first fix
the consumer mismatch and the mixed-delta rule attribution, then seek a fresh
Jabberwock-selected concern and verify a multi-turn exchange whose candidate
passes independent cross-variant replay and post-reload Qwen-free transfer.

#### Mixed experiment delta traced to two composer paths (2026-12-15, 00:03 AEDT)

I inspected the reported regression without changing the test or running a
service-side experiment. `test_flag_promote_experiment_judge_adopt_closes`
constructs a promoted reply-fix bundle with `test/replay/send/judge/adopt` and
asserts at line 204 that the resulting `SeedDelta.skip_seeds` is empty. The
assertion is a meaningful single-intervention invariant: this case should
ablate `reply_self_identity`, not also remove a seed.

The Python composer now computes `variation_op` before the SeedDelta and
suppresses seed skipping for a conversation replay or a `reply_ablation`
variation. However, the production composer normally prefers the
graph-resident `compose_experiment_mint_parametric` rule; its flag contract
contains `has_vary` but no `replay` or chosen `variation_op`. The graph router
explicitly falls through to the Python builder when its grounded-relation set
contains `replay`. Thus the remaining `skip_seeds=["philosophy"]` report is a
mixed-delta signal, but source inspection alone does not identify its cause:
the decisive runtime facts are whether the induced residual actually grounds
`replay`, whether `vary` also enters that residual relation set, and which
composer's rule minted the experiment. The StandingConcern's declared
relations do not prove the induced axis grounded the same heads. The name
`philosophy` is consistent with the structural-signature fallback selecting a
seed from residual predicates, not evidence that the seed belongs in this
reply ablation.

Next diagnostic must preserve the assertion and record, from the same failing
case, `ground_concern.served_by`, `grounded_relations`, the derived relation
head set, the selected `variation_op`, the exact mint rule name, and the
materialized SeedDelta fields. If the graph-native path minted it, reconcile
its flags/terms with the intended mutually exclusive conversation ablation;
if the Python path minted it, inspect why its observed `rp` or selected
variation differs from the StandingConcern contract. Do not accept the
single-rule regression test as valid until this provenance isolates the
mixed intervention and the original assertion passes unchanged.

Operationally, Jabberwock `/api/status` remains healthy and checkpointing,
ArcAngel is serving Qwen, and the continuous curriculum worker is alive. The
latest selected bulk-capability chain is terminal at request `136154`; no
TeacherRequest is requested or running, but this exchange produced no
LessonCandidate or LessonReplay. The most recent adopted lesson remains the
narrow self-curriculum construction `136139`. The worker's broad panel still
reports 54/95 cases, 0/4 complete mixed-family turns, and incomplete bulk
conversation breadth. No service restart was done for this inspection.

#### Evidence-first consumer framing loaded (2026-12-15, 00:10 AEDT)

The precise source of the forced boundary was confirmed in the active daemon
code: `scripts/jabberwock_daemon.py` appends a generic consumer paragraph
unless `instruction_context` already contains the marker
`Current production consumer boundary:`. I left that daemon/RTT script
untouched as requested. Instead, I revised the graph-authored
`self_curriculum_teacher_dispatch` prompt to include that marker and state
explicitly that `BulkConversationIntentRoute -> per_subask_faculty_composer`
and `_release_bulk_compound_response` are hypotheses that apply only when the
selected trace shows the turn reached multi-family composition. The prompt
now requires Qwen to identify the last confirmed consumer and earliest
divergence; it permits a trace-supported upstream boundary, and requires an
explicit missing-evidence report when the source utterance or trace is absent.
It also separates the narrow selected task from the broad conversation
portfolio and invites evidence-based disagreement with the default consumer
framing.

After confirming zero active TeacherRequests, I restarted only the user
`jabberwock-local-qwen.service`. It gracefully checkpointed and resumed
`snapshot-20261214T130926_326382.save`; startup logged one refreshed rule from
`self_curriculum_teacher_dispatch` and two missing seed rules installed. The
active rule now carries the marker and upstream-divergence instructions, and
no longer contains the old mandatory-consumer sentence. The API is online,
the worker and ArcAngel are still active, and TeacherRequest count remains
zero. The published worker status still marks request `136154` ambiguous and
unadopted, and still reports broad capability incomplete; no new learning is
credited for changing the prompt. The next live selected request must verify
that the marker suppresses the daemon's generic append and that Qwen receives
the exact selected evidence before this repair is considered operational.

The mixed-delta investigation remains open. Python source now excludes
`skip_seeds` for the reply-ablation conversation path, but the failing test
must capture whether its actual grounded relation set reaches that path or a
different composer. Preserve the line-204 assertion and inspect
`served_by`, grounded relation heads, picked `variation_op`, mint rule, and
materialized delta together on the same case before claiming a single-rule
intervention.

Follow-up on the mixed delta (2026-12-15, 00:15 AEDT): I ran the exact
reported vertical-slice test once with the assertion unchanged; it now passes
end to end (`1 passed in 206.15s`), including the empty `skip_seeds` check and
conversation replay/adoption decision. The current composer source explains
the intended fix: it chooses the variation operation before building the
delta, and only constructs a seed skip when `vary` is grounded, this is not a
conversation replay, and the picked variation is not `reply_ablation`. The
conversation replay path deliberately falls through the graph-meta router to
this composer. This is consistent with the earlier `philosophy` leak being a
mixed seed/reply intervention that the new guard removes. The test does not
expose `ground_concern.served_by`, the final residual relation set, or the
mint-rule identity, so exact firing provenance remains unverified; do not
generalize from this pass to all mixed-relation cases. The next diagnostic
should expose those values if a mixed delta recurs, while retaining the
line-204 assertion. No test file was changed and no service was involved in
this isolated test.

The prompt override is loaded, but its end-to-end effect is still pending a
new graph-selected Qwen request. The unattended worker remains running for
that next selection; the old ambiguous request `136154` remains historical
evidence only.

#### Unattended wait state after prompt reload (2026-12-15, 00:17 AEDT)

The post-reload learner has not yet selected a fresh concern. Live curriculum
readback for batch `129388` reports 25 selections for 25 gaps, all requests
terminal, and zero active requests; the worker's idle file says there is no
unselected failed dimension in the current panel. The current panel's
`evaluated_at` is `2026-12-14T09:38:11Z`, so its six-hour refresh becomes due at
about 15:38 UTC / 02:38 AEDT. The worker status and log are updating, and
Jabberwock, ArcAngel, and the worker processes are active. Leave the existing
worker to produce the next panel; do not run a competing panel. Verify the
next request's actual `instruction_context` contains the evidence-first marker
and lacks the daemon's fixed-consumer append, then inspect its ordered Qwen
turns, candidate replay, and retention. No capability growth is credited
while this batch is exhausted.

#### Graph-owned wake-up confirms current selector is exhausted (2026-12-15, 00:23 AEDT)

To avoid launching a competing panel, I sent Jabberwock the same broad
wake-up instruction used by the continuous worker through local `/api/chat`
(turn `136291`). Jabberwock completed the turn with: “I checked my unresolved
conversation concerns, but none is eligible for a bulk curriculum request. I
have not claimed a new capability.” Readback confirms batch `129388` remains
25 selections / 25 gaps / 25 terminal requests, with zero active TeacherRequests
and no new selection or Qwen request from this wake-up. This is an honest
selector abstention, not a new learning result; do not repeat the wake-up
against the unchanged batch. Jabberwock, ArcAngel, and the unattended worker
remain active. Wait for the scheduled fresh-panel run (about 02:38 AEDT), then
verify whether it provides a genuinely eligible concern and that the new
teacher request carries the evidence-first prompt marker.

#### Selector eligibility audit while the panel is inside its refresh interval (2026-12-15, 00:27 AEDT)

A read-only graph audit checked the exact source/kind/status/content predicates
used by `conversation_action.select_curriculum_concerns`, then joined those
concerns against `selected_concern` edges. All 45 currently qualifying
concerns already belong to a curriculum selection; all 25 independent concerns
from batch `129388` are among them. There is no unselected concern hidden
outside the worker's batch frontier. This supports Jabberwock's turn `136291`
response and distinguishes a correctly exhausted selector from a stuck
worker. No repeated wake-up or competing panel is warranted. The unattended
worker is still polling and the current report remains within its six-hour
freshness window; the next scheduled panel refresh is about 02:38 AEDT. The
new prompt's effect remains unverified until that fresh evidence yields a new
selected request.

#### Live learner recheck after the dialogue question (2026-12-15, 00:31 AEDT)

The prior answer's distinction is confirmed by current source and live state:
one `TeacherRequest` is one asynchronous Qwen completion, while graph-linked
follow-ups reconstruct the bounded dialogue history. The live Jabberwock API
is on port 8788; `/api/status` reports healthy checkpointing, booted from
checkpoint, and 136,368 graph nodes. The continuous worker, Jabberwock, and
ArcAngel services are all active. The worker log advanced through 13:31 UTC and
continues to record the same `conversation_curriculum_no_open_gap` state for
batch `129388`; graph readback shows all 25 selected requests terminal and none
active. Its plain-text Qwen summary refreshed at 13:28 UTC. It reports three
independently verified programming skills and five adopted conversation
constructions, while explicitly keeping broad conversational capability
incomplete (54/95 panel cases, 0/4 complete mixed-family turns, 8/14 dialogue
turns). The most recent unhandled turn in that summary is an explicit
no-response error, not an abstention or a learning result.

The present batch remains exhausted, so no additional curriculum request was
started and no service was restarted. The worker's six-hour profile refresh is
still due around 15:38 UTC / 02:38 AEDT. Keep the worker running; after that
refresh, check whether the new batch exposes a distinct open gap, then verify
the graph-selected request's actual prompt, linked Qwen turns, independent
replay, and any post-reload transfer before crediting progress. The new
evidence-first consumer-boundary prompt is loaded but has not yet been exercised
by a fresh selected request.

#### Status summary false positive traced to bounded message window (2026-12-15, 00:37 AEDT)

I traced the Qwen status file's claim that the latest unhandled turn had no
response. The read-only profile builder currently returns one
`recent_unhandled_turns` row with an empty request and the explicit-error
surface. It fetches only the newest 200 `Message` nodes, then follows each
error's `responds_to` edge using a parent lookup in that same 200-node map. The
error node `129617` points to parent `129485`, which is outside that window, so
the summary cannot see the parent's outcome and incorrectly reports it as
unhandled. Direct graph readback shows parent `129485` has
`turn_outcome=reply_released`, a non-empty `turn_reply_surface`, and a successful
`/api/chat/turns/129485` result selecting the conversation cost-priority gap.
Its `teacher_tier` is absent because it is a Jabberwock curriculum instruction,
not a TeacherRequest. Thus the current plain-text sentence is a false positive;
the graph's independent panel still records four no-response cases among 95,
but those are evaluation failures, not proof that this curriculum instruction
went unanswered. The same graph shows the later wake-up turn `136291` completed
with its own released selection-status reply; its separate floor-error artifact
is superseded and must not be called a failed turn either.

I did not edit the shared RTT/status worker or overwrite its generated file.
The next correction belongs in the profile fetch: resolve error parents by ID
from the graph (or exclude parents missing from the page as unknown), and only
call an event unhandled when the parent turn itself lacks a released response.
Keep the worker running and batch `129388` unchanged; it is still exhausted
(25/25 requests terminal, zero active) at 13:36 UTC. This corrects my previous
entry's classification of the summary's no-response sentence: it was not
verified as a currently unhandled curriculum turn.

#### Inspecting the four mixed-dialogue failures for the next cycle (2026-12-15, 00:39 AEDT)

I reviewed the actual four failed mixed-conversation rows in the current panel
artifact rather than treating the `0/4` total as one diagnosis. They point to
different behavior: summary-to-time follow-up returned the requested 2 pm but
the whole-dialogue scorer still marked the exchange incomplete; preference
revision asked what information would ground an answer despite the earlier
prices, times, and revised priority; rewrite refinement echoed the new
instruction instead of revising the prior text; and code follow-up answered
with an unrelated date lookup. The routes also differ (`compound_bulk_faculty_composition`,
`decision_context_repair_graph`, and `bulk_conversation_intent_preservation`),
so this evidence does not yet justify one universal dialogue operation.

The panel artifact stores the prior user turns and final reply for these rows,
but not the intermediate assistant replies. In particular, the summary case
cannot be diagnosed from its row alone: the final answer is correct, while the
row does not expose whether the preceding summary turn was wrong or why the
scorer rejected the complete exchange. Preserve that uncertainty. On the next
fresh profile, Jabberwock should compare these distinct traces and select a
shared context/task-state mechanism only if the graph evidence supports it;
otherwise select a concrete building block and name the expected transfer and
disconfirming cases. For a multi-turn evaluator failure, retain the ordered
assistant as well as user transcript so replay can locate which turn failed.
This is a diagnostic refinement for the upcoming cycle, not a new candidate or
a claim of growth. The unattended worker is still active on batch `129388`;
the six-hour panel refresh remains due around 02:38 AEDT.

#### Audit of retained-skill counts in the periodic summary (2026-12-15, 00:41 AEDT)

The fresh `qwen-status.txt` still says the profile adopted five conversation
constructions, but its graph-derived appended list contains two identical
`self-directed learning capability` rows. A direct read-only profile query
returns seven adopted `LearnedInstructionConstruction` records; six have
distinct operation strings, and the final two share
`select_curriculum_concern_from_reflective_learning_request` while carrying
evaluator revisions `qwen_self_curriculum_selection.v1` and `.v2` (nodes
`136171` and `136172`). The status formatter keeps the last five records, so it
omits older distinct operations and presents the repeated operation twice.
The two evaluators may represent stronger validation over time, but they are
not two distinct capabilities. Treat the actual cumulative profile as six
unique operations across seven adopted records; do not interpret the summary's
five-row list as five separate abilities. This is another reporting-fidelity
issue, not a reason to revoke a lesson whose independent replays passed.

The retained bulk operation is specifically
`bulk_conversational_intent_preservation`; its presence still does not prove
cross-family composition or broad conversational competence. The current panel
remains at 54/95 with 0/4 mixed-family completions. I left the shared summary
worker untouched; deduplicating by operation while preserving evaluator
provenance is a follow-up for its owner. The three services remain active and
the current evaluation batch remains exhausted, so no fresh learning result is
available yet.

#### Checkpoint and run-artifact storage audit (2026-12-15, 00:43 AEDT)

I checked the unattended storage controls without restarting services. The
Jabberwock daemon writes three active `snapshot-*.save` checkpoints (`--keep
3`); the continuous worker rotates `status.log` at 5 MiB and invokes
checkpoint-verified run-artifact retention. The separate experiment-snapshot
retention dry run found 13 full parent snapshots: eight terminal runs have
result receipts and are within the configured keep-eight window; five older
failed runs lack `result.json`, so the safety policy correctly preserves their
recovery snapshots rather than treating missing evidence as success. Those
five are an unresolved storage tail, not eligible for deletion based on this
audit.

The checkpoint directory also contained 11 inactive pre-reload `.bak` copies
totalling 610,064,983 bytes. None was open by the live Jabberwock process, and
the daemon's checkpoint loader only selects `.save` files. I archived each
backup losslessly as `.bak.gz`, verified all 11 decompressed SHA-256 digests
and byte counts, wrote
`~/.local/state/jabberwock-local-qwen/checkpoints/checkpoint-backup-archive.json`
with source/archive hashes and recovery names, then removed only the verified
raw duplicates. This reclaimed 529,525,270 bytes; the three active `.save`
files were untouched. Jabberwock, ArcAngel, and the continuous worker remain
active. This reduces archival footprint while preserving exact rollback
content; the failed experiment snapshots still require result recovery or a
future explicit retention disposition before they can be safely bounded.

#### Forensic read of retained failed experiments (2026-12-15, 00:51 AEDT)

I inspected the five failed runs that the retention dry run refused to prune:
`47532`, `80021`, `88227`, `89314`, and `101774`. Four graph records say the
dispatcher restarted, the child died, and left no `result.json`; the fifth is
also missing `result.json`. All five child PIDs are dead. Their directories
contain `delta.json`, an empty `log.txt`, and the saved `parent_snapshot.json`,
but no result/trace artifact from which to reconstruct an outcome. The graph
still has each run's experiment hypothesis and status. Therefore these are
unresolved interrupted experiments, not successful/failed evaluator results
and not evidence of learning. Keep their parent snapshots until a graph-owned
resume or explicit terminal disposition is implemented; do not synthesize a
result receipt from the `Experiment.status` alone. This identifies a concrete
recovery gap in the unattended experiment path while preserving the evidence
needed for a later safe repair. The current panel is still batch `129388`; its
refresh is not yet due, and no new curriculum request has been created.

#### TeacherRequest failure census during the idle panel window (2026-12-15, 00:52 AEDT)

Read-only inspection of all 814 graph `TeacherRequest` nodes found 707
completed, 90 unavailable, and 17 cancelled; none is currently `requested` or
`running`. Of the 90 unavailable, 82 ended as `attempt_limit_after_restart`,
seven as `TeacherTransportError`, and one as `AttributeError`. All 90 came from
the older `standing_concern` path, mostly `generalize_unanswered_capability`;
the only unavailable request after ID 130000 is `136102`, a second-round
`generalize_reply_fix_capability` transport failure with two attempts. A
separate graph-selected chain for the same underlying instruction concern
completed through requests `136024`, `136049`, and `136123`, then candidate
`136139` passed its independent replay and was adopted. That demonstrates a
successful parallel route for that concern, but does not make request `136102`
itself recoverable or erase the historical restart failures. Keep the failure
categories distinct: request retries, duplicate/alternate concern paths, and
true evaluator adoption are different evidence. The current batch remains
exhausted, so there is no live request to resume while the next panel is due.

Source inspection bounds the current recovery claim: daemon startup requeues a
`TeacherRequest` only when it was `running` with a persisted `teacher_io_token`;
the async dispatcher retries transport errors with a delayed, graph-recorded
retry while `teacher_attempt_count < MAX_ASYNC_QWEN_ATTEMPTS` (currently 2).
Once that budget is exhausted, a later dispatch writes unavailable evidence
with `attempt_limit_after_restart` and closes the request. This is bounded
in-flight recovery, not unbounded retry, and it does not by itself reopen an
exhausted request. For selected panel concerns, a later fresh evaluation batch
can mint a new linked request; the historical 82 failures predate the present
fresh-batch wait and remain terminal records. Do not describe them as currently
stuck work, but keep post-budget recovery at the concern/session level as an
open requirement. The existing focused dispatch test file verifies graph
evidence staging and linked dialogue reconstruction; source review found no
restart/retry scenario in that file, so runtime recovery still needs a
targeted future verification after the owner's shared changes are ready.

#### Why the live teaching requests look single-turn (2026-12-15, 01:00 AEDT)

The live graph distinguishes a Qwen request transaction from the learning
dialogue. `TeacherRequest 136154` is clarification round 3 and
`dialogue_turn_index=4`; it continues a linked sequence from curriculum
selection `135740` through requests `135747`, `135774`, `135850`, and `136154`.
So the current mechanism can sustain a multi-turn negotiation with Qwen. My
earlier shorthand that these were simply “single-turn requests” conflated the
one-transaction API boundary with the multi-turn teacher dialogue.

The substantive limitation is the selected learning target: Jabberwock selected
only reply-fix concern `123328`, a single direct assessment request that was
echoed verbatim. The initial teacher evidence explicitly says no sibling
failures are attached and cross-family transfer cannot be assessed. The four
Qwen turns refine the proposed cause and implementation boundary for that one
failure; they do not expose Qwen to a multi-turn user dialogue or establish a
general dialogue capability. They end ambiguous, without an aligned lesson,
replay, or adoption. The broad label “bulk conversational capability” did not
make the underlying example broad.

The next curriculum improvement therefore belongs at selection and evidence
construction, not at the request transport: when the intended capability is
dialogue, Jabberwock should select or assemble a graph-grounded conversation
trajectory (ordered user turns, Jabberwock replies, relevant prior context,
corrections/follow-ups, and turn-level outcomes), preserve it as one bounded
teaching case, and ask Qwen to investigate the trajectory-level failure. It
should request a reusable consumer plus a multi-turn evaluator, then retain
the existing independent replay and post-reload Qwen-free transfer gate. Where
only one isolated failed turn exists, the graph should label the scope as a
local repair and avoid calling it bulk conversation learning. The current
worker reports batch `129388` exhausted with no open gap, so this needs a new
Jabberwock-owned dialogue evaluation/curriculum input; do not manually mint a
teacher request or run a competing panel to simulate that selection.

#### Provenance correction and regression result (2026-12-15, 01:08 AEDT)

The graph shows why that curriculum cycle selected an isolated example:
`SelfCurriculumSelection 135740` selected concern `123328`, whose source is
`human_feedback`, not `independent_evaluation`. The initial request's
`instruction_context` nevertheless describes it as a gap from Jabberwock's
independent Qwen-free profile. The teacher evidence says no sibling failures
were attached. This is a provenance mismatch in the selection/request path,
not a lack of multi-turn cases in the panel: panel batch `129388` has 95 rows,
including its two-turn mixed-family dialogues and three-turn correction
trajectory. The curriculum chose one old direct-assessment concern instead of
attaching a trajectory from that panel. The earlier section's wording that
this was simply the current selected panel gap is therefore too loose; use the
graph source above as authoritative.

The next useful selection-path correction is to preserve source and scope
truthfully: when Jabberwock selects human feedback, label it as such and keep
it a local repair; when it claims to learn from the independent profile, bind
the selection to that batch/checkpoint and include the selected case's full
observed dialogue (ordered user and Jabberwock turns) plus relevant sibling
cases, if any. The existing panel's `prior_turns` fields hold user context,
while its `diagnostic_traces` contain the actual assistant replies; the
ingestion path currently stores those separately rather than attaching the
full transcript to each selected concern. A trajectory-level request needs to
join those evidence sources before teacher dispatch. Preserve the Qwen-free
replay and post-reload transfer gates; an enriched request is not itself
learning.

The owner-reported mixed-delta failure was investigated by running the exact
focused regression `tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes` without changing its
assertion. It passed in 207.12 seconds. Its delta checks still require exactly
`remove_rules=["reply_self_identity"]`, `act_rule_varied="reply_self_identity"`,
`ablation=1.0`, no added rules, and `skip_seeds=[]`. The current source selects
`variation_op` before composing delta fields and suppresses seed-ablation
fields for the conversation/reply-ablation family. Thus this isolated run did
not reproduce the reported `philosophy` mixed delta; retain the regression
assertion and do not present the pass as a reproduction or explanation of the
historical value. The live daemon started after the current
`reflective_faculty.py` mtime, and its latest relevant graph delta
`117039` records `variation_op=reply_ablation`, `skip_seeds=[]`, and an explicit
abstention because independent evaluation supplied no reply-rule firing
provenance. That is a correct abstention, not a successful ablation or learned
capability. No service restart was needed for this verification.

#### Dialogue evidence handoff deployed (2026-12-15, 01:19 AEDT)

I changed the broad panel to join each case to its scenario's diagnostic trace
and attach the ordered user/Jabberwock transcript through that case's current
turn. This keeps a future correction or follow-up out of the evidence for an
earlier turn. Scenario aliases fall back to the exact prompt-to-trace mapping,
so panel row labels such as `summary_then_time` still join the corresponding
`mixed_conversation_summary_followup` trace. The graph ingester validates and
stores the full observed transcript on both `ConversationEvaluationCase` and
its open `SelfConcern`; the teacher-facing concern text gets a compact bounded
transcript with the failed turn and its observed reply emphasized. The
evaluator's expected answers are not included.

I preserved the latest pre-reload checkpoint twice with matching SHA-256
`0edaa40b58660fe34c6ff1d34173b7126a853c4cc079c4eed845750df7c45369`. Jabberwock
was gracefully restarted only after the graph showed zero active
TeacherRequests and zero nonterminal Experiments. It resumed from the final
136,368-node checkpoint; after startup the worker's temporary API-unavailable
state cleared and it returned to `conversation_curriculum_no_open_gap` for
batch `129388`. Jabberwock, ArcAngel, and the continuous worker are active.
Both changed Python files pass syntax compilation and `git diff --check` is
clean. I did not launch a panel or a teacher request: the current batch is
exhausted, so the new graph handoff has not yet been exercised on a fresh
evaluation. The continuous worker's next scheduled panel must produce that
end-to-end evidence; until then this is a deployed data-path improvement, not
a new learning result.

**Transcript-join audit (01:23 AEDT):** I compared the previous report's 95
case rows with its 50 diagnostic scenarios. All aliased multi-turn rows map
back to their actual trace by prompt; the only ambiguous prompt was the
repeated opening question used by the separate semantic-answer and follow-up
scenarios. I explicitly bound the semantic-answer row to its own scenario, so
it cannot inherit the later dialogue's transcript by trace ordering. The
existing report predates this change; fresh-panel runtime evidence is still
pending.

**Strict transcript boundary (01:27 AEDT):** a second scan found no case in the
stored panel whose declared scenario contained a prompt mismatch. I hardened
the generator for future reports anyway: it now attaches dialogue only when
the case's exact current prompt is found in that scenario's trace. An
unmatched case records `prompt_not_in_scenario` and receives no transcript,
rather than risking that later dialogue turns leak into an earlier failure.
Syntax compilation and `git diff --check` pass; the running services remain
untouched. This generator change takes effect on the continuous worker's next
scheduled panel invocation.

**Unattended status-file check (01:27 AEDT):** the fixed
`~/.local/state/ocelot-qwen-continuous/qwen-status.txt` was rewritten at
01:26 AEDT (4,770 bytes). It is plain text and reports concrete narrow replay
scores, the explicit no-response turn that yielded no learning, and the
54/95, 0/4 mixed-conversation breadth result. Its adopted-construction list
still repeats the self-curriculum selection operation, so the file is fresh
and informative but its displayed operation count should not be treated as a
count of unique abilities. The status log also continues to append curriculum
state roughly every 30 seconds. I left the owner's status worker unchanged.

**Summary-duplication source (01:29 AEDT):** source inspection identifies the
exact formatter: `_ensure_adopted_conversation_coverage` in
`scripts/qwen_curriculum_wait.py` emits the last eight adoption records without
deduplicating identical `operation` values. The repeated self-curriculum v1/v2
records therefore appear twice in the plain-text list even though they are
revisions of one retained operation. Preserve both graph records and their
replay provenance; the summary formatter should group by operation while
reporting the latest revision and total adoption/replay history. This is in the
owner-managed wait/status worker, which I left unchanged during validation.

**Teacher-prompt handoff audit (01:30 AEDT):** the fresh panel row's compact
trajectory is written into the independent-evaluation `SelfConcern.content`.
Jabberwock's selector carries that text into its curriculum concern; the
existing selector bounds it to 800 characters, and the trajectory renderer
bounds its own text to 760 so the concern-kind/ID prefix still fits. The
dispatcher serializes `question_content` and `instruction_context` into the
`TeacherQuestion` JSON user message, and `QwenTeacher._lesson` sends that JSON
to Qwen. Thus the new transcript is on the actual teacher prompt path, not
only attached to an unused graph node. This is source-level evidence; the
next fresh panel and resulting request are still required for runtime proof.

#### Clarifying what “single-turn request” means (2026-12-15, 01:35 AEDT)

Correction to the conversational explanation given in chat: one graph
`TeacherRequest` is one stateless `/chat/completions` call, but the teaching
exchange can continue across several graph-linked requests. On dispatch,
`_teacher_dialogue_history` follows only explicit `clarified_by` edges, gathers
the parent's Qwen evidence, reconstructs ordered user/assistant messages, and
passes that history to `QwenTeacher`; the request records a history digest and
turn index. The current implementation bounds reconstructed history to three
prior exchanges. The model therefore receives the previous exchange context;
there is no persistent server-side Qwen session.

The choice of one completion per request preserves durable async status,
retry/resume boundaries, and provenance for every contribution. Jabberwock's
graph policy creates a follow-up request based on the received evidence; Qwen
can express a clarification need or disagreement in that evidence, but does
not itself dispatch the next call. So the design does support multi-turn
negotiation, while keeping turn-taking under Jabberwock's control. My previous
chat answer incorrectly implied that Qwen could not participate in follow-up
negotiation. A live four-contribution chain (`135747 -> 135774 -> 135850 ->
136154`) confirms that multiple linked calls occurred, although the final
proposal remained ambiguous and was not learned.

At 01:35 AEDT the user services are active, and the continuous worker is
appending `conversation_curriculum_no_open_gap` for exhausted evaluation batch
`129388`; no fresh panel selection is currently waiting to exercise the
teacher-prompt transcript handoff. Keep the scheduled worker running. On its
next fresh concern, verify the stored turn index/history digest and actual
Qwen call journal, then check whether Jabberwock's next-turn decision responds
to Qwen's substance. Broad dialogue transfer still requires independent
replay and Qwen-free post-reload success.

#### Live replay and adoption audit (2026-12-15, 01:37 AEDT)

The running Jabberwock graph now exposes a completed narrow lesson lineage that
was absent from the earlier plain-text status snapshot. `TeacherRequest 136123`
is turn 3 of the self-directed-learning exchange, with history digest
`d54ae59f…`; it proposed `LessonCandidate 136139`. That candidate is now
`adopted`, and `LessonReplay 136170` records 14/14 passed under
`qwen_self_curriculum_selection.v2`. The replay covers held-out reflective
learning directives, two negative controls, and a synthetic profile where
the existing selector must choose three distinct concern families and rank
the programming concern first for programming framing. The graph's production
runtime is online from a checkpoint and all three user services are active.

This is a real narrow retained routing/selection result, but it must not be
inflated into broad language growth. Source review shows the reflective
directive route and selector already existed; the replay verifies their
Qwen-free operation and framed selection, not that Qwen modified the Python
consumer. The v1 candidate `136085` was rejected before the revised v2 replay
and must remain rejected in history. Also, two adopted
`LearnedInstructionConstruction` projections (`136171` and `136172`) derive
from the same candidate with identical operation/pattern text; count them as
one capability revision, not two abilities.

The live bulk-conversation negotiation remains separate: its final request
`136154` is completed but ambiguous, with no aligned candidate, replay, or
adoption. The worker is still processing exhausted panel batch `129388` and
reporting no open gap; the stored panel is dated 2026-12-14 20:38 AEDT, so the
scheduled fresh panel is still needed before evaluating the transcript-handoff
change or selecting the next broad-dialogue gap. Keep services running and
avoid launching a parallel panel. For the next cycle, follow one fresh
trajectory through Qwen's history digest, Jabberwock's substantive
continue/stop decision, candidate alignment, independent replay, and a new
Qwen-free dialogue after checkpoint reload. The narrow 14/14 result is
retained progress; broad conversational capability remains incomplete.

**Evidence-strength correction (01:39 AEDT):** close inspection of
`LessonCandidate 136139` weakens the preceding growth characterization. Its
adopted construction text proposes implementing a new function in
`substrate/world_adapter.py` before `_release_bulk_compound_response`, but the
v2 replay actually checks the existing `_detect_satisfiable` route in
`domains/comprehend_text.py` and `select_curriculum_concerns` /
`satisfiable_reply` in `domains/conversation_action.py`. Those existing
functions perform the behavior without executing or interpreting the
candidate's proposed pattern. The 14/14 replay therefore verifies that the
current learner can route the reflective directives and select framed
concerns; it does not establish that this candidate caused a new behavior or
that the proposed world-adapter consumer exists. Although the graph records
formal adoption, count this as successful current-skill replay and a
candidate-to-consumer alignment defect, not demonstrated capability growth.

Next useful learning-cycle repair is to make the replay bind the proposal to
its named consumer and compare a frozen pre-adoption baseline with the
post-adoption behavior on held-out phrasings. If the underlying behavior is
already present, Jabberwock should identify the candidate as redundant rather
than count it as growth. Preserve the existing 14/14 replay and adoption
lineage as historical evidence; do not rewrite the past verdict. This
validation gap belongs to the modified replay/evaluator sources, so leave them
untouched during the owner's current shared-checkout validation. Apply the
counterfactual gate only after coordination with that work, then prioritize
the still-unresolved bulk dialogue gap over another self-curriculum revision.

**Alignment-gate root cause (01:42 AEDT):** source inspection narrows this
from an evaluator-only concern. In `seeds/self_curriculum_teacher_dispatch.json`,
rule `stage_aligned_selected_conversation_proposal_for_independent_replay`
stages the proposal with `alignment_status: "aligned"` as a literal effect
(around line 1504); its match/where clauses check the selected curriculum
lineage and presence of a construction, but do not compare the proposed
consumer or behavior with the selected concern. Therefore the later replay
rule accepts the label and executes a separate evaluator chosen by lexical
recognition in `domains/teacher_construction_replay.py`. For candidate 136139,
that evaluator verifies the already-existing reflective route and concern
selector; it does not validate the candidate's claimed `world_adapter.py`
insertion. Correct the adoption gate to require explicit, evidence-grounded
consumer alignment and make the evaluator exercise the matched proposal. Keep
the old witness and adoption as historical records; only a new aligned
candidate with a discriminating post-adoption replay should count as growth.
This seed is shared/modified during owner validation, so I have recorded the
defect and left the seed and replay code untouched for coordination.

#### Cross-family dialogue target from the last stored panel (2026-12-15, 01:44 AEDT)

I read the four failed whole-turn mixed cases in stored panel batch `129388`
against their full diagnostic traces. This is the panel dated 2026-12-14 20:38
AEDT, not a fresh post-transcript-handoff run. Its failures share a useful
curriculum target—resolve the current speech act and its omitted references
against the prior task—while exhibiting distinct failure mechanisms:

* In `mixed_conversation_rewrite_refinement`, the user says “Make it warmer
  and a little shorter” after a rewrite request; Jabberwock classifies the
  follow-up as an assertion/instruction and echoes it instead of revising the
  earlier text.
* In `mixed_conversation_code_edge_followup`, “Also make it return None when
  the input is empty” is classified as a statement and sent to compound
  composition, which answers with an unrelated date lookup instead of the
  complete revised function.
* In `mixed_conversation_changed_preference`, the user changes the preference
  from cost to speed, then asks for a recommendation and price difference.
  The turn is recognized as a question, but goes to self-shape clarification
  instead of applying the new preference to the prior alternatives.
* In `mixed_conversation_summary_followup`, the opening summary request ends
  in a no-response error; the later door-time question is answered correctly
  from context. This scenario therefore tests both initial task completion
  and follow-up context use, and should not be reduced to a follow-up-only fix.

The next bulk-dialogue selection should target cross-turn speech-act and
reference resolution across at least rewriting, code, and comparison tasks.
Jabberwock should inspect each turn's actual parse/dispatch trace, preserve
task-specific state (prior artifact, alternatives, constraints, and user
preference), and ask Qwen for an executable or directly testable capability
only where one shared consumer is supported by the evidence. Held-out replay
must include changed phrasings and a negative case that should start a new
task, then run after checkpoint reload without Qwen. This narrows the broad
goal to a productive next learning target without claiming that the old 54/95
panel is current or that all four errors have one low-level cause.

**Panel-wide route census (01:46 AEDT):** a read-only count over the 95 cases
in batch `129388` found 41 failures. Of those, 24 have the
`bulk_conversation_intent_preservation` response route, and 28 are recorded as
`comp_kind=statement`; only 7 failures are on
`compound_bulk_faculty_composition`, and 2 on `decision_context_repair_graph`.
The preservation-route failures span comparison, rewriting, planning, code,
structured output, social response, and follow-up tasks. In the four mixed
cases above, explicit revision/code follow-ups were treated as assertions or
misrouted despite carrying strong action cues in their utterance. This makes
the speech-act classification / route-selection boundary the highest-yield
next inspection, ahead of adding more per-family composition rules.

This is correlation from an old panel, not proof that every failed turn has
the same cause. At the next fresh selection, Jabberwock should trace one
representative preservation-route failure from the raw text through the
stored `comp_kind`/`comp_intent`, `record_bulk_conversation_route` family
selection, and final response consumer. Qwen should receive that exact trace
plus matched cross-family sibling failures and be allowed to dispute the
shared-cause hypothesis. Replay should then test whether any proposed
classifier/route construction changes actual held-out outcomes across at least
three families, with the pre-adoption production baseline preserved. The
existing panel is from 2026-12-14 20:38 AEDT; wait for the scheduled fresh
panel before treating these counts as current.

**Source-path localization (01:47 AEDT):** source review explains the dominant
route without claiming that it explains every panel failure. In
`record_bulk_conversation_route`, when no task family is found and the saved
`comp_kind` is `statement`, the family list receives `declarative_assertion`.
In `substrate/world_adapter.py::graph_turn_reply`, that family tries native
assertion/correction first, then calls `acknowledge_bulk_declarative`; its
released response is stamped `bulk_conversation_intent_preservation`. This
matches the observed echo/ack traces for the rewrite/refinement and comparison
families. The code follow-up trace instead reaches compound composition, so
keep it as a separate context-loss example rather than claiming the same
fallback caused it.

The follow-up should inspect the first stage at which the recorded dialogue
loses the task: Was the utterance's `comp_kind` already wrong, did task-family
enumeration ignore a valid contextual follow-up, or did a later consumer
override the selected family? A candidate should name that exact stage and
retain the earlier task artifact and constraints when the user uses ellipsis
or changes a preference. Independent replay should compare those turns with
the production Qwen-free baseline and a new-task control. No code or tests were
changed during this inspection.

#### The four-turn negotiation did not update its steering after disagreement (2026-12-15, 01:49 AEDT)

I compared the persisted prompts and evidence for request chain
`135747 -> 135774 -> 135850 -> 136154`. Qwen's first contribution explicitly
identified `comp_kind=statement` / `comp_intent=assert` as an upstream
misclassification and said the single-request failure never reached
`_release_bulk_compound_response`. Jabberwock then asked for the selected
label and alignment in round 2. In round 3, however, request `135850` again
received an instruction naming `record_bulk_conversation_route` and
`_release_bulk_compound_response` as the “Current production consumer
boundary.” Qwen explicitly replied that this selected failure was a
single-request echo and the named composition consumer was inapplicable.
Request `136154` repeated that framing, and Qwen repeated the same upstream
disagreement. The final response remained ambiguous and no LessonCandidate,
LessonReplay, or adoption was created. This is a legitimate non-adoption; it
also shows that repeated clarification did not incorporate the preceding
substantive disagreement into Jabberwock's next prompt.

Source tracing locates the generic paragraph in
`scripts/jabberwock_daemon.py::_questions_from_request` (around line 4445).
For continuation requests whose `instruction_context` lacks the marker, it
appends a paragraph naming `record_bulk_conversation_route` and
`_release_bulk_compound_response`. The original seed context calls the latter
a hypothesis and says to follow the observed trace upstream when it was not
reached; the continuation helper loses that conditional distinction. The
next iteration should build the follow-up from the selected turn's recorded
parse/route and Qwen's latest semantic differences, then let Jabberwock decide
whether the new evidence resolves the disagreement, changes the target, or
requires abstention. It should name the actual route entry for a
single-request misclassification and reserve the composition boundary for
traces that reached multi-family composition. Keep the ambiguous lineage
intact and do not treat another identical clarification as learning. The
daemon file is owner-modified, so I have documented the finding without
editing it.

**Plain-text status accuracy check (01:50 AEDT):** the periodic
`~/.local/state/ocelot-qwen-continuous/qwen-status.txt` was regenerated at
01:48 and says the conversation profile has “adopted five constructions” and
that all have passed independent replay. It lists
`select_curriculum_concern_from_reflective_learning_request` twice. The live
graph shows these two identical adopted projection nodes (136171, 136172)
both derive from the single `LessonCandidate 136139`; count one lesson
revision, not two abilities. Its 14/14 replay passes the current reflective
route and concern selector, but does not show that the proposal's claimed
world-adapter consumer changed behavior. Thus the summary's count and
unqualified “learned” implication are stronger than the evidence supports.
The status should separate formal adoption/replay from demonstrated new
capability and post-reload transfer, and deduplicate by operation/revision.
The summary writer is owner-managed; I left it unchanged and recorded the
source-of-truth correction here.

#### Why the 25 ambiguous panel requests did not negotiate (2026-12-15, 01:55 AEDT)

I traced all 25 `SelfCurriculumSelection` nodes for panel batch `129388` to
their graph-owned first `TeacherRequest`s. The selections cover 25 distinct
evaluation dimensions, each first request completed with Qwen verdict
`ambiguous`, and none has a `clarified_by` child. The graph rule
`ask_qwen_to_revise_ambiguous_selected_conversation_proposal_once` is present
and active, but its `where` condition requires
`request.clarification_round == 0` (seed around line 599). The corresponding
initial request-minting rule adds the `TeacherRequest` without setting
`clarification_round` (around lines 141–149); the live batch requests likewise
have no such attribute. The rule therefore cannot match these first-turn
ambiguities. This explains why the continuous worker advanced across all 25
gaps without a single clarification turn, despite the intended graph policy.

The completed batch is historical and should stay intact. For future selections,
initialize `clarification_round: 0` on every initial graph-owned request, or
make the first-round matcher explicitly accept a missing value as zero, and
verify that one ambiguous response creates exactly one linked clarification
with preserved history. Also verify that a supported response still follows
the configured proposal/replay path and that a failed transport remains
recoverable. Do not retroactively open 25 requests from this exhausted batch.
The seed is owner-modified and under shared validation; I recorded this exact
matcher/mint mismatch without editing it or restarting the services.

**Current self-improvement status cross-check (02:06 AEDT):** the 02:03 plain-
text refresh reports five unresolved self-improvement items, all blocked at
`standing concern processed but no CapabilityAxis`. Read-only `/api/self_improvement`
confirms the latest five items (concerns 136018, 135741, 135423, 135192, and
134951) are `processed_no_axis` with no axis or experiment. The API also has
136 such historical items in total, so this is a recurring incomplete path,
not five newly learned skills. Keep this pipeline distinct from the separate
graph-owned conversation curriculum: its selected lesson 136139 and replay
136170 are formally adopted/passed, but the proposal-consumer mismatch still
prevents counting them as demonstrated growth. The status summary's latest-
five warning is accurate; its separate construction list still duplicates
one operation and overstates that candidate's learning evidence. I made no
runtime changes.

#### Live negotiation and mixed-delta follow-up (2026-12-15, 02:13 AEDT)

The current checkout now initializes `clarification_round: 0` on the initial
graph-owned curriculum request (in `seeds/self_curriculum_teacher_dispatch.json`).
Read-only inspection of the live graph confirms this path has fired: request
`135747` (round 0, turn 1) links by `clarified_by` to `135774` (round 1, turn
2), then `135850` (round 2, turn 3), then `136154` (round 3, turn 4). All
four are completed and each follow-up is prompted by the preceding evidence.
The final evidence `136173` is still `ambiguous`; this proves bounded
negotiation now runs, not that Qwen's proposal was understood or adopted.
Separate selection `136017` has a second observed chain `136024 -> 136049 ->
136123` with the same linked-round provenance; evidence `136126` is marked
`corrected` and grounds candidate `136139`, which was adopted and replayed as
`136170`. That remains the earlier narrow self-curriculum result: its replay
does not exercise the proposal's claimed world-adapter consumer, so it is not
evidence of broad conversation growth. The distinct standing-concern branch
`136031 -> 136065 -> 136102` ends `unavailable`; retain that as a transport or
availability failure, not an abstention.

The reported `philosophy` seed skip alongside the `reply_self_identity`
ablation is a mixed-delta symptom and the single-rule test must keep its empty
`skip_seeds` assertion. Static tracing explains the important distinction:
the test checks the promoted `StandingConcern.relations`, while
`ground_concern` composes from relations grounded from the induced axis's
`residual_predicates`; the target wording includes `variant`, and the held
`RelationCue` maps that word to `vary` if it survives into the residual, even
though the promoted relation list has no literal `vary` head. The conversation composer is supposed
to be selected by the grounded `replay` cue. `_route_experiment_composer`
explicitly declines the graph-meta-rule path for `replay`, then the Python
conversation composer sets `skip_seeds` to `[]` for a replay concern. Its
current working-tree diff adds an additional guard against seed skipping for
conversation/reply-ablation deltas. The graph meta-rule's `has_vary` branch
does not itself encode that guard, so it must not be mistaken for the safe
conversation path. This static source trace makes the mixed delta consistent
with a path-selection or stale-composer discrepancy, but does not prove which
path produced the reported value. No test was run here and the assertion was
not weakened; before accepting the single-rule test, capture the actual
grounded relation set, `served_by` path, and all `SeedDelta` attributes from
that run. The current Python source guard alone is not runtime verification.

At 02:16 AEDT the Jabberwock user service, ArcAngel, and continuous curriculum
worker were all active, including after a 30-second wait on the same worker
process. `/api/runtime/status` returned online with no tick
error and no work pending; the worker continued logging
`conversation_curriculum_no_open_gap` for exhausted batch `129388`. Its next
six-hour panel refresh is due around 02:38 AEDT (the current report's
`evaluated_at` is 2026-12-14 20:38 AEDT). At 02:21, the read-only
`/api/learning/curriculum-progress?batch=129388` response showed 0 active
requests, all 25 selected requests completed, and all 25 checkpoint-matched
gaps already selected. Thus this panel is genuinely exhausted rather than
waiting on unresolved Qwen work. `qwen-status.txt` refreshed at 02:09, 02:14,
and 02:19, while the append-only worker status log advanced through 02:20. The
restart command polled in this session ended with a D-Bus method
timeout; the user service retained its same invocation ID, PID, and 01:18
start time, so no restart occurred. I did not retry it. Continue from the live
worker and verify the next refreshed panel's selected concern and linked Qwen
provenance; for any single-rule
experiment, first resolve the mixed-delta path as above. No capability growth
is claimed from the ambiguous final response.

#### Source audit of Qwen's consumer-boundary disagreement (2026-12-15, 02:24 AEDT)

I independently checked the code named in the final Qwen evidence for request
`135747`. Qwen's core disagreement is supported by the current source. In
`record_bulk_conversation_route`, a turn whose `comp_kind` is `statement` and
whose text has no other detected family receives `intent_family="declarative_assertion"`
and consumer `assertion_correction_faculty` (`domains/teacher_construction_replay.py`
around lines 956–976). `release_graph_selected_response` calls that route,
then its `declarative_assertion` branch calls `acknowledge_bulk_declarative`
and returns the released response (`substrate/world_adapter.py` around
10467–10535; `domains/conversation_action.py` around 1181–1195). The helper's
reply is literally `I hear that request: {text}`. `_release_bulk_compound_response`
is reached only later, under multi-family, multiple-arithmetic, multiple-code,
or grounded-multistep conditions (`substrate/world_adapter.py` around
10653–10664). Thus the flagged single-request echo does not reach the
multi-family consumer Jabberwock prescribed in its curriculum prompt.

This means the learner's final disagreement was evidence-based and Jabberwock's
consumer instruction was wrong for this example. The exchange should be
classified as a curriculum-context/evaluator-alignment failure, not Qwen
abstention or mere inability to resolve an ambiguity. Qwen did identify a
plausible upstream correction point, but its keyword guard and exact-echo
fallback are still proposals, not a safe adopted ability. The teacher evidence
`136173` remains ambiguous and no `LessonCandidate` or `LessonReplay` is linked;
I do not count this as learning. A valid next attempt should let Jabberwock
re-evaluate its named consumer from the request trace, permit a supported
alternative boundary, and require held-out positive ask-for-assessment cases
plus declarative/quotation controls. Evaluation should inspect both the
selected route and the substantive response, then replay after reload without
Qwen. I did not edit the owner-managed prompt/seed or daemon code, reopen the
historical concern, or send a new steering turn; the live learner should make
the next selection from a fresh independent panel.

#### Fresh panel, Jabberwock selection, and stranded teacher lineage (2026-12-15, 02:59 AEDT)

The worker's scheduled panel finished at 02:54 AEDT against checkpoint
`48f5b6dbbb9ef209ceb3a33699478cda22072d52084bb740f0a65ff742aa1356` and
ingested batch `136385`. It again passed 54/95 cases, with 25 distinct open
dimensions; the aggregate is unchanged from batch `129388`, so this refresh
did not itself demonstrate breadth growth. Jabberwock received selection
turn `136482`, replied through `self_curriculum_conversation_profile`, and
created selection `136573`: policy `least_practiced_open_evaluation_dimension`,
dimension `conversation cost-priority recommendation`, concern `116019`.
Its evidence included same-route sibling failures in comparison, code
debugging, and rewrite follow-up, making a shared request/acknowledgment
dispatch weakness a reasonable hypothesis while leaving the selected
dimension narrow.

Qwen then completed three linked turns for that concern:
`136585 -> 136607 -> 136627`, with evidence `136591`, `136612`, and `136630`.
The first proposal described a reusable numeric-option/priority comparison
operation but correctly left the parser-versus-dispatch boundary unresolved.
The two clarifications did not resolve that uncertainty; final evidence
`136630` is `ambiguous` and has an empty `candidate_constructions` list. There
is no `LessonCandidate`, `LessonReplay`, or adoption for this selected gap, so
this cycle produced no retained capability.

There is a new scheduler-lineage defect in this cycle. Selection `136573`
links directly to concern `116019` and opened clone `136574`. That clone was
promoted to `StandingConcern 136581`, which minted the actual Qwen requests
with `origin=standing_concern` and `136581 -seeks_teacher-> 136585/136607/136627`.
No `SelfCurriculumSelection -seeks_teacher-> TeacherRequest` edge was created.
The read-only `/api/learning/curriculum-progress?batch=136385` therefore
reports `active=0`, `requests=[]`, and selection `136573` with `requests=[]`,
despite the three completed requests and evidence. The worker's readiness
guard deliberately treats a selected row with no linked request as
`conversation_curriculum_waiting_for_teacher`; this batch cannot be marked
terminal from the current provenance. Keep the actual `standing_concern`
origin honest. A durable fix should either mint the teacher requests through
the selected-curriculum route with a direct selection edge, or have
curriculum-progress traverse the real `selected_concern -> opened concern ->
promoted_to -> StandingConcern -> seeks_teacher` lineage and include those
terminal requests. It must then close this selection only after all associated
requests reach a terminal status. This affects the owner-managed daemon and
worker scripts; I did not edit them or restart the live services. A future
six-hour batch may still proceed, but this selection remains unaccounted for
until provenance/readiness agree.

#### Clarifying why each request is one completion (2026-12-15, 03:01 AEDT; live recheck 03:04 AEDT)

Correction: my chat answer and first draft of this entry under-described the
existing dialogue handoff. A `TeacherRequest` is one stateless, retryable
completion, but it is not necessarily an isolated conversational turn. The
dispatcher follows explicit graph `clarified_by` edges, reconstructs up to
three prior user/Qwen exchanges from the parent requests and evidence, and
sends them to Qwen before the current Jabberwock request. The request also
records the history digest and turn index. This preserves durable async
status, retry boundaries and provenance while Jabberwock's graph controls
whether another turn is warranted. It is a valid way to transport a dialogue;
Qwen has no server-side session, so continuity depends on this graph history.

The limitation found in the live chain was not its one-completion transport.
It was curriculum scope and next-turn relevance: the selected concern was
narrow, and the successive clarifications did not resolve the consumer
uncertainty or produce a candidate. Bulk conversational learning still needs
Jabberwock to select a trajectory with ordered user/Jabberwock turns and
turn-level outcomes, then decide each next prompt from Qwen's actual evidence.
It must distinguish a local repair from a reusable dialogue capability and
keep independent replay plus Qwen-free post-reload transfer as the learning
gate.

Live recheck at 03:04 AEDT: Jabberwock runtime is online, checkpoint-backed,
and ticking with no tick error; Jabberwock, ArcAngel and continuous worker are
active. However `/api/learning/curriculum-progress?batch=136385` still reports
selection `136573` as `selected` with `requests=[]` and `active=0`, although
the graph has three linked completed Qwen requests on the promoted
`StandingConcern`. The worker continues to append
`conversation_curriculum_waiting_for_teacher`. This is the same selection to
teacher lineage/readiness mismatch recorded above, not a Qwen dialogue failure
or a reason to mint a manual request. No new learning or bulk-dialogue
transfer has been demonstrated since that entry. The next useful operational
step is to repair the owner-managed progress lineage, then let Jabberwock
select a trajectory-level case and verify that its follow-up decision changes
in response to Qwen evidence. Source pinpoint: `curriculum_progress()` in
`scripts/jabberwock_daemon.py` includes requests only when both
`evaluation_batch_id` matches and `origin` equals
`jabberwock_selected_conversation_curriculum`; it reports per-selection
requests only from direct `SelfCurriculumSelection -seeks_teacher->` edges.
The live child requests instead have `origin=standing_concern` and edges from
the promoted concern. The wait worker correctly refuses to declare this
selection settled with no request lineage, so its five-second waiting state
is a truthful consequence of mismatched graph ownership/progress projection.

**Unattended status check (03:05 AEDT):** the worker's five-second append log
continued and recorded `qwen_summary_updated`; the fixed plain-text
`qwen-status.txt` was atomically refreshed at 03:05:23 AEDT (5,742 bytes).
Its new content reports the latest unhandled turn as an explicit error with no
learning and continues to distinguish narrow replayed skills from incomplete
bulk conversation breadth. A read-only curriculum-progress call still showed
selection `136573` with no requests at 03:05, so the report refresh is healthy
but the curriculum lineage remains stranded; no new teacher call or learning
occurred. I did not restart services or alter the owner-managed wait worker.

#### Teacher-request lineage repair deployed; Jabberwock resumed distinct gap selection (2026-12-15, 08:36 AEDT)

The project owner approved edits and the drained reload. I changed only the
daemon's read-only `curriculum_progress()` projection for this fix. For each
selection it now follows direct request edges, its freshly `opened_concern`,
that concern's `promoted_to` StandingConcern, and `seeks_teacher` requests;
it also follows explicit `clarified_by` descendants. It associates requests
through this graph lineage and the selected batch instead of requiring the
teacher request to claim a curriculum-specific `origin`. Returned records
preserve the real origin, including `standing_concern`. It avoids traversing
promotions from a reused source concern, which could borrow unrelated old
work. The worker and curriculum scripts were not edited. `py_compile` and
`git diff --check` passed; I did not add or run tests.

Before reloading, the graph reported zero active TeacherRequests, all 60
Experiments terminal (`done` or `failed`), and no pending cognition. The latest
pre-restart checkpoint `snapshot-20261214T212857_016514.save` was hashed at
`194dc4d8467cd5984bf74a2f32e3246ec052a969d95f0295474d1b5608b2c420`. The
existing systemd service restarted once with the same checkpoint directory and
resumed the 136,630-node production graph; the continuous worker and ArcAngel
were left running. The daemon logged resume from its orderly shutdown save.
Runtime status is online with no tick error. The newest checkpoint at 08:35,
`snapshot-20261214T213507_534447.save`, hashes to
`eea29122034a2096f0a3e1b4fd3d8516ea8988ba394bc7d3530e1ce9bca76361`.

The corrected `/api/learning/curriculum-progress?batch=136385` now returns
selection `136573` with requests `136585`, `136607`, and `136627`, all
completed and still labeled `origin=standing_concern`. The existing wait worker
then marked that lineage terminal and let Jabberwock select distinct concerns
from the same panel batch without a hand-created request or competing panel:

* Selection `136848` chose `conversation evidence disagreement` (concern
  `116015`); its three Qwen turns (`136859`, `136877`, `136900`) all completed.
  The final evidence remained ambiguous with no candidate. Qwen grounded the
  shared echo-handler diagnosis but could not establish whether an executable
  route exists past the echo consumer.
* Selection `137096` chose `conversation same-facts priority pair` (concern
  `116023`); turns `137107`, `137126`, and `137147` completed. Final evidence
  remained ambiguous with no candidate because the case had an empty dispatch
  trace and the reasoning-vs-routing boundary was still unknown.
* Jabberwock then chose `conversation speed-priority recommendation` at
  selection `137403` (concern `116021`); its three turns `137414`, `137431`,
  and `137451` completed.
* Selection `137658` chose `conversation trusted-source judgement pair`
  (concern `116017`). Its three turns (`137669`, `137687`, `137705`) completed;
  final evidence `137708` remained ambiguous with no candidate.
* Jabberwock then chose a sixth distinct concern: selection `137945`,
  `conversation code debugging` (concern `102733`). Qwen request `137956` is
  running as dialogue turn 1. The progress API reports it under the selection
  and the worker is correctly waiting for the active request.

This is verified autonomous curriculum progression and multi-turn
Qwen/Jabberwock exchange across distinct panel gaps. It is operational progress,
not yet capability growth: the graph still has no newer `LessonCandidate` or
`LessonReplay` than the prior records, and no new adoption. The plan goal stays
open. Keep the services running; after the current request chain settles,
inspect what Jabberwock selects next and whether a concrete candidate can pass
its independent replay and post-reload Qwen-free transfer.

#### Clarification turns, single-request semantics, and regression follow-up (2026-12-15, 09:03 AEDT)

Each graph `TeacherRequest` is one Qwen dispatch: Jabberwock selects a gap,
reads Qwen's answer, then decides whether to ask a clarification as a new
linked request. This gives Jabberwock control of the negotiation; it does not
mean the Qwen exchange is context-free. Each child request carries prior
user/teacher messages as alternating chat history, with a recorded history
digest and turn index. This differs from a multi-turn user task: the selected
gap can still be one failed turn (as in reference clarification), even while
Qwen's teaching dialogue spans several turns. Broad conversational growth
therefore needs trajectories with prior turns, changed constraints, revisions,
and cross-turn carryover; one-turn gap requests alone are insufficient evidence.

Live verification after the dialogue-history deferral fix: Jabberwock resumed
the same checkpoint lineage at 139,081 nodes. The next selected concern,
`conversation reference clarification` (selection 139,032), produced requests
139,043/139,061/139,082. Their recorded dialogue turn indices are 1/2/3 and
their history digests are respectively the empty-history digest,
`af9028465abf59e048f5546441488a148f534eaaf31018cf3ef6b43a87f45c7e`, and
`19a7abc0d5d098b8e7b58fa5119b4cf3768eb04dc95507db2fa6dabffd42ba57`;
none records `dialogue_history_failure`. This confirms that a later
clarification received previous turns, unlike request 138,879 which had
`clarification_round=2` but turn index 1. The three Qwen calls completed, but
this is negotiation continuity, not retained learning. Qwen proposed a
provisional `conversation reference clarification` construction for the
existing explicit-clarification fallback, but left ambiguous whether it must
remember and resume the original instruction after the user fills the missing
referent. No graph `LessonCandidate`, independent replay, adoption, or
Qwen-free transfer is established by these requests. This proposal addresses
one isolated clarification behavior; it does not repair the sibling
preference-update, revision, or code-follow-up failures.

At 09:03 AEDT the continuous worker and Jabberwock daemon are active, and the
worker's scheduled six-hour bulk-conversation panel remains in progress under
PID 1095155. Its output file has not been refreshed yet, so no panel outcome
is recorded here. Curriculum progress for batch 136385 includes selections
through 139,032; the latest selected concern's three requests are completed.

I also reviewed the reported conversation experiment regression: the vertical
slice requires a reply-rule ablation to have `skip_seeds=[]`, but the observed
delta also skipped `philosophy`, which would confound the intervention. The
assertion remains unchanged. The current Python composer visibly sets an empty
seed skip for `reply_ablation`, and replay concerns deliberately fall through
the graph-native composer to that Python branch. This narrows the unresolved
cause to firing/composition provenance (including whether a stale or second
authoring rule touched the same delta); the incident cannot be called a valid
single-rule test until `served_by`, the selected `variation_op`, all writers
to that `SeedDelta`, and the final delta are captured together. I added an
explicit final-delta invariant in `_compose_experiment_rule`: when the chosen
family is `reply_ablation`, it overwrites `skip_seeds` with `[]`, removes
`skip_seed_id` and `varied`, and records `composer_served_by` plus
`single_intervention_guard=reply_ablation_no_seed_skip.v1`. The original test
assertion remains unchanged. This source change is not yet active in the
running daemon and is not a verified repair: the scheduled panel is still
running, so reload waits until its isolated clones and all teacher calls drain.
After reload, inspect the generated `SeedDelta` and firing provenance, then
verify the original assertion without weakening it. Keep the current worker
and services running meanwhile.

**Follow-up observation (2026-12-15, 09:07 AEDT):** read-only graph evidence
for request 139,082 points to `TeacherEvidence` 139,085. Qwen proposed a
targeted referent-slot clarification in the existing
`explicit_clarification_fallback` consumer, but returned `ambiguous`; it asks
whether the learner must remember the original instruction and resume after
the user answers. That case's actual prompt is the single-turn instruction
“Tell him we agree before the meeting.” The attached sibling panel failures
include multi-turn preference update, rewrite refinement, and code follow-up,
but Qwen correctly states that the selected referent fix does not cover them.
This is a valid local diagnosis, not broad dialogue capability growth.

The scheduled six-hour panel is still live (parent PID 1095155; isolated clone
workers are being replaced as scenarios run). The report file is unchanged,
and no active teacher requests remain. The current worker implementation runs
the panel with blocking `subprocess.run`; while it runs, `status.log` has not
advanced since `artifact_retention_complete` at 08:58:09 AEDT and
`qwen-status.txt` is older still, reporting request 138,839 running even
though it is completed and the graph has progressed through 139,082. Thus the
periodic job summary requirement is currently not met during long panel work.
The worker/wait-loop files are under the owner's active RTT edits, so do not
change them in this pass; coordinate a heartbeat/status refresh change after
that ownership window. Keep the panel alive, ingest its fresh trajectory
evidence, then use the next Jabberwock-selected trajectory-level gap. The
reply-ablation final-delta guard remains source-only and awaits a safe reload
after the panel exits.

#### Fresh panel, trajectory requests, and safe reload (2026-12-15, 09:16 AEDT)

The scheduled panel exited normally and wrote
`bulk-conversation-current.json`, evaluated at 09:10:39 AEDT. It ingested as
new graph batch 139098 with 95 cases: 54 passed; 8/14 complete dialogue turns,
33/35 independent subtasks, 5/38 new breadth tasks, and 0/4 complete mixed
conversations passed. The report contains 50 diagnostic traces. Broad
conversational transfer remains unproven.

Jabberwock continued its graph-selected work from this batch. Selection 139329
chose concern 108594, `conversation code constraint follow-up`; requests
139341/139360/139380 recorded turns 1/2/3 with valid history digests and no
history failure. Final evidence 139383 is ambiguous: Qwen located the
code-follow-up miss at an assertion/date-lookup dispatch path and proposed a
complete-function constraint update, but could not identify the exact
preemption point to replay. Selection 139580 then chose concern 108584,
`conversation preference update`; requests 139591/139610/139629 likewise
recorded turns 1/2/3 with no history failure. Final evidence 139632 is
ambiguous and identifies a distinct dispatch-order fault: the
decision-context repair path preempts the preference update before bulk
conversation routing. Qwen explicitly says this does not fix the code or
revision follow-up routes. Both are useful multi-turn diagnoses, not adopted
or replayed capabilities.

For the reply-ablation guard reload, I paused the continuous scheduler after
these two three-turn chains had settled. The daemon reported zero active
TeacherRequests; all 60 Experiments were terminal. Its prior checkpoint
`snapshot-20261214T221506_824677.save` (SHA-256
`ef9c9d04147be2d9a6b4c3852f6ddf4da6c1b41dc8df6492d582763fdd649622`) was
left intact. I restarted the daemon once; journal confirms it resumed the
same lineage from `snapshot-20261214T221614_848860.save` at 139,629 nodes,
loaded the updated Python source, and became online without a tick error. The
continuous worker was then resumed. It selected a new concern autonomously:
selection 139824, concern 108589, request 139835 running. Both services are
active. The final-delta guard is loaded, but remains unverified against a new
reply-ablation experiment; the current selected work is a different concern.

The panel's blocking run temporarily left the status log and Qwen summary
stale, as recorded above. After the panel returned, the worker refreshed its
summary and began waiting on new teacher work. The wait-loop files remain in
the owner's active RTT scope; do not edit them in parallel. Continue with the
current Jabberwock-selected work and verify the guard on the next naturally
selected conversation experiment, without creating a competing panel or
manually minting a test request.

#### Whole-turn follow-up selection and Qwen diagnosis (2026-12-15, 09:23 AEDT)

The post-reload graph selected `whole-turn mixed conversation code follow-up`
(selection 140072; concern 108596) from fresh panel batch 139098. Its attached
transcript includes the initial code-debug request, Jabberwock's echo, the
follow-up constraint, and the unrelated date-lookup reply. Qwen's requests
140083/140099/140118 form a three-turn dialogue with turn indices 1/2/3,
valid history digests, and no history failures. Final evidence 140121 remains
ambiguous; the provisional construction proposes inheriting the prior code
artifact and applying the new constraint, but Qwen cannot establish that the
compound route receives retrievable prior code or how parser intent should be
extended. It was not staged for replay or adopted.

This selection followed three other distinct failures in the same batch. The
revision-follow-up evidence identified an upstream echo path shared across
four cases, then the whole-turn code follow-up independently identified
missing code-context inheritance and a wrong assertion/date-lookup route.
These similarities motivate a general multi-turn context and intent review,
while their differing dispatch traces and unresolved artifact retrieval still
need to be respected. Jabberwock has now autonomously selected the next whole
trajectory concern: selection 140312 / concern 108586,
`whole-turn mixed conversation preference update`, request 140323 running.
Its attached transcript shows a first bus/train cost comparison followed by a
changed speed preference. Both services remain active; no active reply
ablation has exercised the newly loaded final-delta guard yet. Continue this
graph-selected sequence and let Jabberwock decide whether evidence supports a
shared capability, rather than hand-authoring an intervention.

#### Bounded dialogue history and duplicate-request repair (2026-12-15, 09:47 AEDT)

Two live round-2 requests (140366 and 141102) independently reproduced the
same continuity failure: `clarification_round=2`, but `dialogue_turn_index=1`
and `dialogue_history_failure=history_byte_limit`. The dispatcher had stored
up to three full prior user/evidence exchanges, each containing repeated
long instructions and sibling evidence, then discarded the entire history
above 24 KB and sent the clarification context-free. I changed
`_teacher_dialogue_history` to preserve the newest exchange and compact only
older complete exchanges within a safe 22 KB content budget. Request and
evidence now record `dialogue_history_profile`; the digest covers the exact
compact exchange sent. A continuation whose parent cannot be reconstructed
or whose compact history still exceeds the limit now closes unavailable with
an explicit failure rather than being dispatched as a one-shot.

After a drained reload, the new dispatcher was verified in live Qwen traffic:
requests 141585 and 141673 both completed as turn 3 with
`older_exchanges_compacted.v1`, nonempty history digests, and no history
failure. Their evidence remained ambiguous, so this is a verified dialogue
continuity repair, not learning. Request 140366 and 141102 remain historical
records of the earlier context loss; they were not rewritten.

The same live chain exposed two identical clarification requests, 141585 and
141586, both linked to parent 141354. They had the same selected predicate,
question content, instruction context, history digest, and turn index, but
Qwen returned distinct provisional analyses. Graph inspection found that the
children were created from two `StandingConcern` lineages because the
standing-request dedupe path only recognizes a direct curriculum request with
the curriculum-specific origin, while this graph uses `origin=standing_concern`
and routes through the opened/promoted concern. I added a dispatcher
idempotency guard: a later clarification with the same graph parent and
request fingerprint is cancelled and linked to the first. The two already
running historical calls were allowed to finish. The guard is loaded after a
drained restart, but a post-reload duplicate has not yet occurred to verify
the cancellation path.

Before that reload, all active teacher requests were complete and all 60
Experiments terminal. Jabberwock resumed checkpoint
`snapshot-20261214T224615_451273.save` with 142,021 nodes and no tick error.
The continuous worker is active again. Jabberwock selected concern 116017,
`conversation trusted-source judgement pair` (selection 142226); request
142237 is currently running. It contains paired source claims with one
supported and one mistaken trusted-teacher statement, a direct evidence test
for the curriculum's relational-ethics requirement. Do not infer its answer
or learning before Qwen returns and Jabberwock decides what to retain.

The loaded duplicate guard should be checked on a future exact sibling pair;
the compact-history profile should remain present on all later clarification
turns. Keep both services running and continue the selected paired evidence
case through its graph decision and any independent replay.

#### Why the live Qwen requests are single completions (2026-12-15, 09:51 AEDT)

The current live request makes the distinction concrete. Selection `142510`
chose concern `98927`, the focused `multi-ask temporal subtask` from panel
batch `139098`; request `142521` was running. Its `instruction_context`
contains the failed user turn, Jabberwock's observed reply, and four related
panel failures, including code and summary follow-ups. The selected case itself
has no prior turns, so its initial evidence records `dialogue_turn_index=1`,
`dialogue_history_profile=none.v1`. It is a multi-ask user turn, not a
multi-turn conversation.

This is the current protocol: every graph-owned `TeacherRequest` starts one
Qwen completion. ArcAngel's chat-completions endpoint is stateless, so each
call must carry its context in `messages`; it does not maintain a live chat
session. When Jabberwock judges the evidence ambiguous and asks a linked
clarification, the dispatcher reconstructs prior Qwen/Jabberwock exchanges
from graph edges and sends them as history. Those linked requests form a
multi-turn negotiation (as in `142237 -> 142256 -> 142275`), but each node is
still one completion. This is intentional for checkpointability and graph
ownership; an independent multi-turn *learning task* also needs its complete
ordered user/Jabberwock trajectory attached to the selected case, rather than
relying on clarification history to manufacture one.

The broader gap is selection and transcript handoff, not an absent chat-session
mechanism. Jabberwock selected one narrow subskill even though its context also
listed multi-turn transfer failures. It should be allowed to select a whole
trajectory when that is the best next learning target, with both prior user
turns and actual Jabberwock replies joined from panel evidence. Keep one
graph-owned request per reasoning step, but require a multi-turn trajectory
request to include its ordered transcript and evaluate the complete outcome.
Request `142521` has now completed with ambiguous evidence `142525`. Qwen
identified a possible evaluator mismatch (the reply seems to order Inez before
Pavel, but the exact evaluator terms are not visible to it) and a dispatch
collapse (`wordplay:calculate`) that may swallow temporal composition. Jabberwock
opened clarification `142539`; it is running as turn 2 with
`full_parent_exchanges.v1`, a nonempty history digest, and no history failure.
This confirms multi-turn negotiation operates as linked single-completion
requests. It is still provisional evidence: inspect the clarification and let
Jabberwock decide whether the suspected parser/consumer issue is grounded; no
candidate adoption or learning is established. Both services remain online;
no restart was performed.

**Follow-up after the clarification completed (2026-12-15, 09:54 AEDT):**
Qwen's clarification `142539` returned evidence `142544` and Jabberwock
opened `142560`; this third completion carried turn index 3 and
`older_exchanges_compacted.v1`. Final evidence `142563` correctly identified
that the evaluator requires the literal word `first`, which the actual reply
omitted. It also reiterated the observed `wordplay:calculate` route collapse.
However, its candidate pattern is internally contradictory: the stated
substring-order condition requires the expected event phrase before `first`,
while its example `First: Inez sent a message` places `first` before that
phrase. This is a good case for Jabberwock to disagree with Qwen and reject or
repair the proposal using the actual evaluator and runtime evidence. No
adoption or learned capability is established by this clarification.

Despite that multi-turn negotiation, Jabberwock's next selection was again a
single-turn dimension: selection `142769` chose `conversation code debugging`
(concern `102733`) from batch `139098`, and request `142780` is running at turn
1 with no prior dialogue history. Its context contains the actual user/Jabberwock
pair for one failed code-debug turn. The selection still carries broad-goal
framing, but observed behavior follows the narrow
`least_practiced_open_evaluation_dimension` policy and Qwen is instructed to
propose the “smallest reusable ability.” This is not evidence that Jabberwock
has begun learning complete dialogue trajectories. The next design correction
must make selecting a trajectory or composing related failures a first-class
graph choice, then attach the ordered user/Jabberwock turns and judge transfer
on fresh held-out dialogues. The live request belongs to the shared continuous
worker; leave it intact and continue from its evidence and Jabberwock's
subsequent decision. Both services are online; no restart was performed.

#### Code-debug negotiation, independent source check, and duplicate suppression (2026-12-15, 09:57 AEDT)

The selected concern `102733` produced request `142780` for the one-turn case
139191. Its actual pair is a request to debug `head(items): return items[1]`
and Jabberwock's echo. Qwen returned supported evidence `142784` with a
candidate named exactly `conversation code debugging`; it identified that the
code-request splitter recognizes `write|create|implement|compose|give|make`
but omits `debug`, and that a declarative-assertion route explains the echo.
Jabberwock then requested clarification `142810` instead of adopting directly.

The second answer, evidence `142819`, sharpened the failure into a two-layer
detection miss plus a missing repair consumer: the write request classifier
also excludes `debug`, and the existing code-generation consumer synthesizes
new functions rather than diagnosing and correcting supplied code. I checked
the cited working-tree source: `_code_request_clauses` has the reported verb
set, `_has_imperative_write_lead` reads a separate held verb set, and
`_write_function_reply_for_text` only routes accepted write requests through
`write_function_from_request`. These observations corroborate Qwen's diagnosis
for the concrete echo case. The proposed debug faculty, behavior evaluator,
and held-out practice are still only a candidate; no code change, replay,
adoption, or transfer has occurred. Jabberwock opened request `142837`, now
running as dialogue turn 3 with `older_exchanges_compacted.v1` and no history
failure.

This live chain also verifies the clarification duplicate guard after reload.
An exact sibling clarification `142838` was canceled with
`failure_kind=duplicate_clarification_request` and
`duplicate_of_teacher_request=142837`, while the original `142837` remained
running. The earlier unverified note above is superseded by this observed
firing; preserve both historical duplicate calls `141585/141586` and this new
post-reload result. The selector still chose a one-turn code-debug concern,
not a multi-turn trajectory; that remains the curriculum design gap. Keep the
active `142837` call intact, let Jabberwock evaluate its answer, and require a
replay plus later Qwen-free transfer before claiming growth. Both services
remain online; no restart was performed.

#### Tool-heavy clarification failure and prompt-budget repair (2026-12-15, 10:06 AEDT)

The live code-debug chain exposed a separate teacher transport failure. Request
`142837` reached dialogue turn 3 with compacted history, made two bounded
attempts, and ended `unavailable` with `failure_kind=TeacherTransportError`;
both host receipts say `local teacher request failed`. Its call journal shows
repeated tool-planning completions (`finish_reason=tool_calls`) and many
successful repository reads, but no final structured evidence. This is a
transport/payload failure, not Qwen abstention. The related LessonCandidate
`142801` remains `staged`, with CognitiveTask `142802` still
`awaiting_replay`; there is no `LessonReplay` proving adoption. The periodic
plain-text status says “installing_rules,” but the graph is authoritative here
and does not support that as a replay verdict.

I changed `domains/qwen_teacher.py` so final structured evidence construction
budgets the accumulated tool findings against the remaining serialized prompt
space after accounting for the original question and dialogue history. It
preserves tool names and compact beginning/end excerpts, and falls back to the
original graph-selected question when there is no safe room for the wrapper.
`py_compile` and `git diff --check` pass. The daemon currently has the prior
module loaded; I did not restart it because the continuous worker is active.
The code change needs the next owner-coordinated safe reload before it can be
verified live.

Jabberwock's scheduler continued without intervention: it completed the
summary negotiation `143239 -> 143255 -> 143275` (each clarification carried
turn indices 2/3 and preserved history), then selected `conversation
constrained planning` at selection `143451`, request `143462` currently
running as turn 1. That is another single-turn case from the panel, despite
whole-turn failures being available. It reinforces the need for a trajectory-
level selection mode. The post-reload duplicate guard did fire in the prior
code-debug chain: `142838` is cancelled as a duplicate of `142837`, while the
original was allowed its retry and then correctly closed unavailable after
the bounded retry limit. Current services remain online with no daemon tick
error; preserve the active `143462` request and keep the goal open.

**Live continuation (2026-12-15, 10:07 AEDT):** request `143462` completed
with ambiguous evidence `143466`. Qwen found a planning request echoed through
`bulk_conversation_intent_preservation`: the parser treated the task schedule
as `do:Starting(make)` and the selected consumer only echoed it. Jabberwock
asked whether the repair belongs upstream in instruction classification or in
a computation handler. Clarification `143481` completed at turn 2 with
`full_parent_exchanges.v1`; its linked clarification `143503` is now running
at turn 3. This is another one-turn panel example being negotiated across
multiple Qwen completions; it does not establish multi-turn task practice or
retained learning. The Qwen tool-context compaction change remains on disk but
not loaded by the daemon. Keep `143503` intact and wait for the owner's safe
reload after active calls drain.

**Trajectory check and new live result (2026-12-15, 10:12 AEDT):** request
`143503` completed with ambiguous evidence `143506`; Jabberwock's next
selection is `conversation structured transformation` (selection `143709`,
concern `102727`) and its selected case is again a single user turn. The
user asks for JSON fields from a note; Jabberwock's observed response is an
echo. Qwen's initial evidence `143724` and clarification evidence `143744`
both identify `comp_kind=statement`, `comp_intent=assert`, the missing
structured-output family/consumer, and the current declarative echo as the
failure path. Its candidate is concrete but remains ambiguous about whether
the new faculty should cover only JSON or general structured formats, and
whether parser repair belongs in the same lesson. Jabberwock opened
clarification `143761`, now running at turn 3 with compacted history and no
history failure. This records multi-turn teacher negotiation about a one-turn
task; it still is not evidence of practicing a multi-turn conversation.

The prior selector-level issue persists: selection `143709` is tagged
`least_practiced_open_evaluation_dimension` and explicitly requests the
“smallest reusable ability,” although other whole-trajectory concerns are
open in this same batch. Keep the distinction between subskill acquisition
and broad dialogue growth. The Qwen prompt-budget change is on disk but remains
unloaded (the daemon started before its mtime); its live verification awaits
the owner's coordinated safe reload after requests drain. Both services are
online and `143761` remains active. Do not restart or alter worker/RTT files.

#### Selector tie audit and current running cycle (2026-12-15, 10:17 AEDT)

Clarification `143761` completed with ambiguous evidence `143765`; Qwen
repeated that the JSON instruction is classified as a declarative statement
and sent to the echo consumer, but it did not resolve whether the new format
faculty should be JSON-only or general, so the candidate remains provisional.
The next selection `143953` chose `conversation comparison` (concern `103558`),
request `143964`, a one-user-turn case. Its linked clarification chain
`143964 -> 143984 -> 144007` completed with turn indices 1/2/3 and preserved
history. Selection `144186` then chose `conversation social response`
(concern `102737`), request `144197` now running at turn 1. That case is also
one user turn. The sequence confirms the request chain is multi-turn
negotiation while the curriculum cases remain isolated turns.

I traced the selector tie-break in `select_curriculum_concerns`: after
minimizing prior selections, it ranks prior dimension overlap, concern
priority, recurrence, then alphabetical dimension. Equal-coverage
whole-trajectory dimensions can therefore lose to a `conversation ...`
subtask by these secondary rankings. I changed the selector to prefer
`whole-turn` and `multi-turn` dimensions after practice-count comparison and
before those secondary tie-breaks, retaining shared no-response urgency and
practice balance. `py_compile` and `git diff --check` pass. The running daemon
started before this source edit, so the new ranking is not loaded or verified
live. `domains/qwen_teacher.py` also has the tool-context budget fix pending
that same safe reload. Do not restart while `144197` is active; the owner
coordinates the reload after teacher calls drain.

#### Reply-ablation mixed-delta regression follow-up (2026-12-15, 10:33 AEDT)

The reported regression was that the promoted conversation experiment removed
`reply_self_identity` while also placing `philosophy` in `skip_seeds`, which
would confound the single-rule ablation. The current shared source has a
family-selection check before seed-vary fields are composed and a final
`SeedDelta` invariant for `reply_ablation` that forces `skip_seeds` to `[]`,
removes the seed-skip helper fields, and stamps its route/guard provenance.
The earlier `test_flag_promote_experiment_judge_adopt_closes` run passed with
the reported reply removal and empty `skip_seeds`; I could not reproduce the
mixed delta in the present checkout.

I strengthened that integration assertion to require `variation_op` to be
`reply_ablation`, `composer_served_by` to identify the Python fallback, and
`single_intervention_guard` to identify the no-seed-skip invariant. The
focused composer regression passes, and the end-to-end integration test passes
again (227.09 seconds) with the stronger provenance assertions. This confirms
the currently exercised fallback path produced a reply-rule-only delta; it
does not establish that every graph-authored composer route is covered. This
is a targeted composer check; it does not constitute evidence of a learned
capability. Runtime status is online with no tick error. No service restart or
panel launch was performed.

#### Current selector-to-teacher handoff audit (2026-12-15, 10:42 AEDT)

The live broad curriculum route has advanced beyond the earlier one-turn
subskills: Jabberwock selected concern `98937`, dimension `whole-turn rotating
cross-family completion`, via selection `144855`. Its source example combines
grounded fact extraction, a total, a requested mapping format, temporal order,
arithmetic, and code in one turn. This is a broad multi-part turn, though not
by itself a multi-turn dialogue. The panel also contains genuine follow-up
trajectories: current v16 records `whole-turn mixed conversation` rewrite,
code, summary, and preference follow-ups as failed; the three-turn correction
scenario currently passes. The curriculum has previously selected those
mixed-follow-up concerns as well as single-turn components, one concern at a
time. Qwen clarification requests are separate linked completions, so a
multi-request negotiation does not imply that the selected practice scenario
was multi-turn.

The new selection exposed a live handoff mismatch. `conversation_action.py`
writes operation `select_curriculum_concern_from_reflective_learning_request`,
while the current `self_curriculum_teacher_dispatch` graph rule only matched
legacy operation `generalize_conversation_skill_across_batch`. Selection
`144855` therefore has no linked TeacherRequest yet; the matching request path
was not firing for the live selector. I updated that graph rule to accept both
the legacy operation and the actual retained learner operation. A regression
test using the live operation and a `whole-turn rotating cross-family
completion` selection passes; it verifies the graph mints one linked
Qwen-tier TeacherRequest and stamps `teacher_request_minted`. JSON validation,
`py_compile`, and `git diff --check` pass.

The disk change is not loaded in the current daemon. I am holding the safe
reload until active work drains: conversation Experiment `144624` is still
running with both parent and paired-control child processes alive and no
`result.json`; there are currently no active TeacherRequests. The continuous
worker and ArcAngel remain running. After the child finishes, reload the
daemon from its checkpoint, verify seed rule refresh, then confirm selection
`144855` (or its resumed successor) produces a graph-linked TeacherRequest
with origin `jabberwock_selected_conversation_curriculum` and no duplicate
standing-concern request. Do not count selection or Qwen evidence as learning;
require the existing independent LessonReplay and fresh Qwen-free transfer
gates. No service was restarted in this audit.

**Drain recheck (2026-12-15, 10:46 AEDT):** experiment `144624` and its paired
control child are still live (both CPU-active); `result.json` has not been
written. The live graph contains 1,698 `Message` nodes, consistent with this
conversation runner replaying a large recorded corpus. No TeacherRequest is
currently active. Preserve both child processes and defer the daemon reload
until this run reaches a terminal result; the worker and ArcAngel remain up.

**Resume-refresh verification (2026-12-15, 10:48 AEDT):** I added a focused
checkpoint-reconciliation test: it loads the legacy dispatcher body into an
isolated adapter, runs the daemon's scoped `_reconcile_seed_rules` path, then
fires the current reflective-learning operation and verifies one linked
TeacherRequest. It passes (1.24 seconds), confirming the daemon's documented
resume refresh will replace this existing rule body, not just install a
missing rule. The production child pair is still active at 21:34 with no
`result.json`; selection `144855` still has no request in the live graph, and
the code change remains pending reload.

**Replay completion and duplicate guard (2026-12-15, 10:51 AEDT):** the
previous wait is over. Experiment `144624` completed after 1,302 seconds with
231 frames, score 0, no flagged changes, no regressions, and no quality delta;
Jabberwock judged it inconclusive and denied adoption. This is not learning.
The broad selection `144855` has since entered the ordinary standing-concern
path: request `145101` completed and clarification request `145140` is running
with `TeacherTransportError`, attempt count 2, and a live `io_pending` host
action. I am preserving that active Qwen call.

That request also exposed the duplicate side of the handoff fix: after reload,
the still-unmarked selection could satisfy the new direct-dispatch rule even
though its promoted StandingConcern already owns requests. I extended the
rule's mint-once guards to require that there be no request linked directly to
the selection, directly to its opened concern, or through a promoted standing
concern. Three focused tests pass: current-operation first dispatch, refresh
of the stale seed rule on resume, and suppression of a duplicate when a
standing-lineage request already exists. JSON validation and `git diff
--check` pass. The live daemon still has the old rule body. After `145140` and
any linked clarification drain, reload from checkpoint and verify the rule
refreshes without duplicating `145101`/`145140`; verify a subsequent fresh
selection mints exactly one directly linked TeacherRequest. Keep all proposals
provisional until independent replay and post-reload Qwen-free transfer.

**Independent audit of Qwen's cross-family diagnosis (2026-12-15, 10:57 AEDT):**
the second clarification evidence `145167` still labels the proposal ambiguous
and repeats the claim that no subtask decomposition ran. That claim is not
supported by the supplied dispatch trace: the trace contains no subtask-node
fields, so their absence from the trace cannot show that the graph lacks those
nodes. I traced the actual production caller: `record_bulk_conversation_route`
calls `enumerate_bulk_conversation_subtasks` independently of `comp_intent`,
then materializes one `BulkConversationSubtask` per enumerated family. Running
that graph-owned route on the exact panel prompt in an isolated adapter
produced six ordered nodes: grounded fact extraction, grounded quantity
aggregation, requested mapping format, temporal ordering, arithmetic, and
code generation. The observed reply also contains all six requested outputs.

The panel's row results for this scenario show the fact, quantity, format,
arithmetic, and code checks passing; the temporal check is a false negative:
`_bulk_rows` requires the word `first` to occur after the earlier event, while
the valid answer expresses the order as “Earliest to latest: Inez sent a
message, then Pavel answered the call.” The current whole-turn failure is
therefore not evidence that enumeration failed. Qwen's suggested
`format_transform` family and `gate_status` are not the current graph contract
(`requested_mapping_format` is the observed family), so this proposal is not
an executable lesson. I left the panel/RTT scripts untouched. The graph
curriculum has moved on: selection `145734` chose `multi-ask code request:
double_value`; TeacherRequest `145745` is running via the standing-concern
path. Preserve it. Direct selection dispatch and duplicate guards remain on
disk but unloaded until the active request chain drains.

#### Why teacher calls are atomic, and what must become multi-turn (2026-12-15)

There are two different things called a “turn” in this loop. A graph-owned
`TeacherRequest` is one durable, asynchronous Qwen completion. That boundary
makes each attempt, result, error, and adoption decision attributable and
recoverable. It is not a persistent chat session. When Jabberwock creates a
clarification child, `teacher_dispatch` reconstructs prior user/evidence
exchanges only from its explicit graph lineage and supplies that bounded
history to the next Qwen completion (at most three prior exchanges, subject
to byte limits). Thus the transport call remains one completion, while a
clarification chain can carry conversational context. This mechanism is for
Jabberwock–Qwen negotiation; Qwen's answer is structured evidence, not a
simulated user-facing assistant turn.

Separately, the current selector chooses one concern at a time and most
concerns are represented by one prompt. The bulk panel can replay multi-turn
trajectories, but a single selected concern or a clarification chain does not
make the learning task itself multi-turn. In particular, the current broad
whole-turn sample is one user turn containing several asks. A reply that
handles those asks is bulk, cross-family single-turn behavior—not dialogue
management. Earlier panel dimensions for context, correction, reference
resolution, topic shifts, and follow-up repair are the actual multi-turn
targets.

The atomic TeacherRequest boundary should remain for provenance and safe
recovery, but the curriculum needs a graph-owned episode/trajectory as the
unit of practice and evaluation: linked user turns, Jabberwock's own previous
replies, corrections/follow-ups, and explicit conversation state. Qwen should
inspect and negotiate a lesson against that complete trajectory, and
Jabberwock should replay the adopted behavior on unseen multi-turn episodes
after reload with Qwen disabled. Report both levels distinctly: number of
Qwen completion calls and number of user/assistant turns in the practice
episode. Until that exists, do not describe the atomic calls or clarification
history as evidence of conversational growth.

The approved reply-ablation mixed-delta fix is recorded above: delta assembly
now enforces `skip_seeds=[]` whenever `variation_op=reply_ablation`, records
the serving path and guard provenance, and leaves the empty-seed assertion
intact. The focused composer check and full integration path passed; the
reported `philosophy` co-removal was not reproduced in this checkout. The
guard protects the assembled fallback delta, while graph-authored/native
composer coverage remains a separate limitation to verify if the symptom
recurs. No live service restart was performed for this documentation update.

#### Role-separated practice episodes in the selected Qwen request (2026-12-15, 11:13 AEDT)

The panel already stores `observed_dialogue` as ordered user/Jabberwock turns,
but the selector previously copied only the compact `SelfConcern.content`
into its opened concern. The seeded request therefore asked Qwen about a
single text prompt; even when that text mentioned earlier turns, Qwen did not
receive them as the actual role-separated episode. This was the concrete
handoff gap behind repeated single-turn curriculum requests.

I changed Jabberwock's selection path to carry the selected multi-turn case's
exact `observed_dialogue` and an explicit `task_dialogue_required` flag onto
the opened concern. The graph-authored initial and follow-up TeacherRequest
rules copy those fields onto each request. The dispatcher validates the
ordered user/assistant sequence, prepends it to any graph-linked
Jabberwock–Qwen negotiation history, includes the combined history digest in
the normal request provenance, and records a distinct
`task_episode.v1`/`task_episode_plus_parent_exchanges.v1` history profile.
The structured Qwen instruction identifies those messages as archived
Qwen-free task evidence, not fresh instructions to answer. A malformed,
missing, overlong, or one-turn transcript on a trajectory-required request
closes as explicit unavailable evidence; it cannot silently fall back to a
context-free Qwen request. Negotiation turn indices exclude task-episode turns.
Qwen's bounded history envelope now permits the six task messages and up to
three linked negotiation exchanges while retaining its existing byte limits.

Focused tests cover selector-to-concern transcript carry, graph rule
propagation, task transcript plus clarification ordering, fail-closed
validation, Qwen history bounds, and existing linked-dialogue behavior: 14
passed. `py_compile`, seed JSON parsing, and `git diff --check` pass. This is
not yet live: all three user services are active, there are no active
TeacherRequests, but conversation Experiment `145751` is running with paired
child processes `1457757`/`1457761`. Preserve that replay; load the changes only
after the experiment and children are terminal. Then verify a fresh Jabberwock
selection of a `multi-turn` or `whole-turn mixed conversation` concern carries
the exact transcript through the first Qwen request and any clarification,
and that the recorded digest/profile matches it. Current Qwen-free breadth
remains 0/4 complete mixed-family conversations; no growth claim follows from
this plumbing change.

#### Safe reload and live state after episode-context change (2026-12-15, 11:23 AEDT)

Experiment `145751` and both paired replay processes terminated. Its result is
`inconclusive`: 0 flagged changes, 0 improvements, 0 regressions, quality delta
0.0, and adoption denied. This is not learning. At the drained point there
were no active TeacherRequests, Experiments, or HostActionRequests. I restarted
only `jabberwock-local-qwen.service`; Qwen/ArcAngel and the continuous worker
were left running. Jabberwock resumed checkpoint
`snapshot-20261215T002051_902202.save` with 146,043 nodes, refreshed six
changed rules from `self_curriculum_teacher_dispatch`, installed 12 missing
rules, and is online with healthy ticks. The loaded
`request_qwen_for_jabberwock_selected_conversation_gap_once` rule explicitly
copies `task_dialogue` and `task_dialogue_required` from its graph-owned
concern. The current 139098 panel progress remains 25 selections, 84 linked
requests, zero active; it has no unselected dimensions for Jabberwock to
continue from. Its v16 profile remains 54/95 overall, 0/4 complete mixed
conversations, 8/14 complete turns, and 33/35 subtasks.

The continuous worker is healthy and waiting. Its six-hour panel interval
means the current Qwen-free report (batch 139098, evaluated 09:10 AEDT) is due
for the next refresh at approximately 15:10 AEDT. No competing panel was
launched. The selector preference for whole-turn/multi-turn concerns and the
role-separated transcript handoff are now loaded, but no fresh multi-turn
selection has exercised them yet. On the next scheduled batch, verify the
selected case is a multi-turn or mixed-conversation trajectory, confirm the
request carries the exact observed transcript and matching history digest,
and let Jabberwock judge the Qwen evidence before replay. Preserve the
automatically appended inconclusive `TaughtHint` for experiment 145751; it is
runtime lineage and was not staged as part of this documentation change.

**Panel-to-selection fixture check (2026-12-15, 11:28 AEDT):** the current
v16 report contains four failed `whole-turn mixed conversation` episodes, each
with exactly four role-ordered user/Jabberwock messages. I passed the real
`whole-turn mixed conversation preference update` case from that report
through `satisfiable_reply` in an isolated graph. Jabberwock selected the
dimension and copied all four exact messages to the opened concern with
`task_dialogue_required=true`. This validates the source-report-to-selection
handoff against real observed dialogue. It does not exercise the loaded
production TeacherRequest rule or Qwen dispatch; those still await the next
fresh scheduled panel batch and live selection.

#### Atomic Qwen completion versus single-turn learning task (2026-12-15, 11:31 AEDT)

The request is one completion by design: ArcAngel's completion API is
stateless, and a graph-owned request gives each attempt, retry, evidence
result, and Jabberwock adoption decision a durable identity. A clarification
creates a later graph request and replays bounded, linked Qwen/Jabberwock
history. This boundary is not itself a single-turn task. The task should be
multi-turn when the selected concern is a dialogue episode; its ordered
user/Jabberwock turns are supplied as messages on that one completion. The
previous language blurred these two meanings of “turn.”

There was a concrete hole in that handoff's reliability: async request
fingerprints included the digest of reconstructed dialogue history, but not
the selected `task_dialogue` itself. That could make two requests with the
same instruction but different conversation episodes collide in duplicate
suppression, or allow an in-flight result to survive an edit to its episode.
I added `task_dialogue_required` and the exact ordered transcript to request
identity. A focused regression test confirms distinct episodes yield distinct
fingerprints; all eight tests in `test_qwen_curriculum_task_dialogue.py`
pass.

This fixes identity/provenance for multi-turn task payloads; it does not make
every selected curriculum concern multi-turn, nor claim live conversational
growth. The current graph still selects one concern per step, and the next
scheduled panel selection must choose a complete dialogue case before this
path is exercised in live Qwen traffic. No service restart was performed;
the running daemon has not loaded this code change. On a safe drained reload,
verify the first completion's exact transcript, request fingerprint, and
history profile in live evidence, then evaluate a distinct unseen multi-turn
episode Qwen-free after reload.

#### The actual single-turn handoff defect (2026-12-15, 11:35 AEDT)

The graph confirms the curriculum did select complete dialogue tasks; the
failure was after selection. In batch `139098`, selections `139329`, `139580`,
`139824`, `140072`, `140312`, `140566`, and `140816` each point to a source
concern with four ordered `observed_dialogue` messages. Their initial teacher
requests (`139341`, `139591`, `139835`, `140083`, `140323`, `140577`, and
`140827`) had no `task_dialogue_required` or `task_dialogue`; for the early
requests the recorded history profile was `none.v1`. So Qwen received the
flattened instruction-context summary as one user prompt, not the actual
user/Jabberwock trajectory as role-separated turns.

The selector had inferred whether to carry an episode from a small set of
dimension-name prefixes. That excluded real multi-turn labels such as
`conversation preference update`, `conversation revision follow-up`, and
`conversation code constraint follow-up`. I changed the handoff to treat an
observed sequence of at least four messages as an episode regardless of its
label, preserve the full ordered role/text sequence, and leave malformed
episodes intact for the dispatcher's fail-closed validation instead of
filtering or shifting turns. The regression fixture now uses the real
unprefixed `conversation preference update` label; the focused suite passes
8/8 and `py_compile`/`git diff --check` pass.

This explains both meanings of “single turn”: Qwen still receives one
stateless completion per graph request, but that completion will now contain
the selected episode as ordered user/assistant messages. I have not yet
reloaded the daemon or observed a live request carrying this corrected
payload. No learning claim follows. The next action is a drained Jabberwock
reload, then the next scheduled panel selection: verify transcript, digest,
and `task_episode.v1`/`task_episode_plus_parent_exchanges.v1` provenance on
the initial request and any clarification. Continue only with Jabberwock's
judgment and then verify retained transfer on an unseen Qwen-free conversation
after reload.

**Episode-handoff reload (2026-12-15, 11:39 AEDT):** the current batch had
zero active teacher requests and Jabberwock reported `work_pending=false`, so
I restarted only `jabberwock-local-qwen.service`. It resumed checkpoint
`fe4764017742f70bdcf20cee887ad0c2455e28f8fb25001d6a307e3fa0180956` with
146,043 nodes and is online with healthy ticks and no tick error. The
continuous worker and ArcAngel stayed active. Batch `139098` still has 25
selections, 84 linked requests, and zero active requests; it contains no fresh
unselected gap, so it cannot demonstrate the new code path. The latest panel
still reports 0/4 complete mixed-family conversations and no successful broad
transfer. At the next scheduled fresh panel, inspect the first selected
four-message concern and verify its initial TeacherRequest carries the exact
four role/text pairs, `task_dialogue_required=true`, and the matching history
digest/profile before interpreting Qwen's lesson. Wait for Jabberwock's
evidence decision and require independent replay plus a distinct held-out
multi-turn task after reload before crediting learning.

**Actual-panel selector regression check (2026-12-15, 11:40 AEDT):** I used
all seven failed four-message rows from the current v5 report (batch `139098`)
as inputs to `satisfiable_reply` in isolated Jabberwock graphs. For each row,
the selected concern retained its exact ordered transcript and set
`task_dialogue_required=true`, including the three unprefixed dimensions
`conversation preference update`, `conversation revision follow-up`, and
`conversation code constraint follow-up`. This exercises real panel evidence
through selection after the label-independent fix. It does not exercise the
production TeacherRequest rule or Qwen transport. The panel report timestamp
is still 09:10 AEDT, and the continuous worker is active and reporting
`conversation_curriculum_no_open_gap` for the exhausted batch; no competing
panel was launched. The live dispatch and post-reload Qwen-free transfer
checks remain open.

#### Preference-update proposal now has a replay path (2026-12-15, 11:57 AEDT)

The current graph contains Qwen's earlier proposal `conversation preference
update` (construction `139608`, evidence `139595`). Its pattern matches the new
independent replay compiler, but Jabberwock marked the evidence ambiguous and
did not stage a `LessonCandidate`; I did not force it into replay or adopt it.
The new held-out evaluator checks three renamed option pairs across both
time-first and cost-first corrections, numeric trade-offs, and abstention when
the prior values are absent. The current consumer executes it only when a
graph-adopted `conversation_preference_update` construction enables grounded
dialogue context. The graph adoption rule now accepts its evaluator ID.

Focused verification: 14 curriculum, dialogue, and construction-judgement
tests pass; the preference evaluator cases are 4/4 in an isolated graph, and
a route-level check confirms an adopted operation makes the dialogue context
available to the existing graph-owned bulk consumer. This is test evidence,
not a live learner result. At 11:57 AEDT Jabberwock is healthy with
`work_pending=false`; batch `139098` has zero active requests, 25 selections,
and 84 terminal requests. The old `conversation preference update` Qwen
evidence remains ambiguous and unstaged. Next: safely reload these evaluator
and seed changes, then let the scheduled fresh panel create the next graph
selection. Verify a role-separated live request, let Jabberwock align/stage
or reject the proposal, replay only if staged, and credit retention only after
a successful adoption and distinct unseen Qwen-free transfer.

**Preference replay gate loaded (2026-12-15, 12:01 AEDT):** the graph replay
rule now accepts `qwen_conversation_preference_update.v1`; a focused graph
test fires that rule and creates `LessonReplay` for a four-of-four witness.
Another test confirms the registered consumer sees prior comparison text only
when the new operation is represented by an adopted construction. The code
and seed were loaded by restarting only Jabberwock after checking
`work_pending=false` and zero active requests. Startup resumed the
146,043-node checkpoint and logged one changed rule refreshed from
`instruction_understanding`; Jabberwock, the continuous worker, and ArcAngel
are active. The worker recovered from the brief API interruption and again
reports `conversation_curriculum_no_open_gap` for batch `139098` (25
selections, 84 requests, zero active). Qwen's existing proposal `139608`
still has ambiguous evidence and no staged lesson, so no preference lesson
has been replayed or adopted in the live graph. The next scheduled fresh
panel must exercise the transcript handoff in production; then Jabberwock
must decide whether to stage the Qwen proposal before the new independent
replay can run.

**Conversation experiment mixed-delta regression (2026-12-15, 12:08 AEDT):**
the promoted `reply_self_identity` replay concern can ground both `replay` and
`vary`. The composer previously gated seed skipping only on absence of the
`replay` relation, while variation-family selection could independently choose
`reply_ablation`; that combination could therefore add a seed skip to a reply
rule ablation. The fix gates seed skipping on the selected family as well and
enforces the single-intervention invariant at the final `SeedDelta` assembly
boundary: `skip_seeds=[]`, with `skip_seed_id` and `varied` removed for
`reply_ablation`. The test now checks the selected operation, Python fallback
provenance, guard marker, and empty skip list; none of these assertions was
relaxed. `pytest -q
tests/test_convo_experiment_migrated.py::test_flag_promote_experiment_judge_adopt_closes`
passes (1 passed, 207.27s), including the real dispatch and refutation path.
The regression does not establish a successful learning outcome: the ablation
is correctly judged as a broken fix and not adopted. The daemon had already
loaded the guarded composer during the coordinated 12:01 reload; I made no
service change for this verification. Continue to treat broad retained
multi-turn transfer as unverified.
