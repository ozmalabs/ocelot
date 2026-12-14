# Useful local Qwen learning curriculum

Status (2026-12-13): the separate fixed programming pilot is idle because its
saved graph has no open graph-owned curriculum offer. Its hundreds of repeated
comparison tasks remain historical practice, not new capability growth. The
conversation-profile Jabberwock has one adopted `after`-clause construction;
it now applies across two common question word orders and has answered fresh
name/verb pairs after a Qwen-disabled checkpoint reload. The original lexical
`before`/`after` pilot still does not establish broad English understanding:
Qwen reversed event roles in subordinate clauses and the initial evaluator
only checked whether the parser emitted a word label. Those 6/6 lexical-cue
scores were invalidated and their proposals remain failed attempts.

## What the previous run established

The previous run did not establish useful general learning. It retained two
exact `calibrate <sensor>` relations, replayed scalar programs for a canned
threshold task, and assigned the invented tokens `TAVIKX` and variants the
value 13. The quantity exercise was synthetic and is retired. Program replay
shows that saved programs still execute; it does not show that Qwen taught the
underlying programming skill. Qwen mostly selected among canned exercises.

Ocelot retains graph knowledge and executable programs. This is not a Qwen
weight update. A learning claim must identify a retained Ocelot artifact and
show a behavioral change after reload, with Qwen unavailable.

## First useful curriculum

The programming task is implemented and running. The English episode uses
Ocelot's retained language graph and grounded parser. Qwen must select semantic
relations and label both exact training sentences. Ocelot checks their labels
against independent event/reference times and rejects clause explanations
that invert main and reference events. Only an accepted Qwen proposal supplies
meanings stored on English `LexEntry` nodes. A fresh evaluator reloads the
checkpoint with Qwen disabled and network access denied, then checks six unseen
sentences. `QwenLanguageRecord` remains separate from programming's
`QwenCurriculumRecord`. This first evaluator establishes lexical relation
transfer; full two-clause event-order reasoning remains future work.

### Natural language: temporal order

The first step teaches the lexical meanings of **before** and **after** as
earlier than or later than a reference event or time. Qwen proposes the
relation mapping and uses Ocelot's two training scenes; Ocelot checks them
against their event times, retains accepted meanings and runs its grounded
English parser on fresh sentences. This demonstrates lexical transfer, not
full event-order reasoning.

The unattended loop alternates two six-sentence held-out sets so each later
lesson builds from retained learner state and tests new names, event words and
phrase positions. Questions, commands, reversed event clauses and missing
references remain future extensions.

### Programming: a useful boundary rule

Teach a small Python-style function such as `needs_restock(stock, reorder_at)`
that returns true when stock is at or below the reorder point. Qwen can explain
the boundary, propose contrasting examples and critique a candidate program.
Ocelot's bounded program learner must retain an executable representation;
Qwen's answer itself is never counted as the learner's solution.

Check below, equal to and above the boundary, then transfer to renamed
arguments and a different but equivalent specification such as
`should_reorder(available, minimum)`. Run the retained program in the bounded
interpreter with Qwen, network access, transcripts and teacher caches disabled.

## Curriculum negotiation

Ocelot and Qwen must jointly agree on each unit before a lesson starts. Qwen
must not simply pick from a list written by the host, and it must not control
Ocelot's priorities or evaluator.

1. Ocelot prepares a learner offer from its own retained graph, failed or
   uncertain probes, skill interests and remaining budget. It states what it
   wants to learn, why that gap matters, what lesson operations are available,
   and what independent evaluator can check the result. With no measured
   baseline, it says the skill is unmeasured rather than claiming a weakness.
2. Qwen proposes a learning objective, lesson approach, ordinary examples and
   a predicted misconception. It may suggest a different useful topic, but it
   must explain how it serves Ocelot's stated interests and use an evaluator
   that Ocelot can run.
3. Ocelot reviews the proposal against its graph-derived needs, task
   capabilities, held-out split, risk limits and budget. It can accept,
   counter with a changed objective or lesson, or reject with a reason.
4. Qwen can revise a counteroffer within a small fixed number of rounds.
   Ocelot makes the final admission decision. An unresolved disagreement ends
   the negotiation without consuming a teaching slot.
5. Persist both offers, revisions, decision reasons and the final curriculum
   contract. The negotiation function returns the full transcript for durable
   journaling by its caller. Only the agreed training material is shown to the learner. Keep
   held-out cases and scoring logic inaccessible to Qwen during teaching.

The contract should name the target skill in plain language, evidence for its
priority, approved lesson operations, training material, predicted failure,
evaluator ID, held-out split ID, resource limits and stop conditions. Qwen may
write explanations, examples and candidate repairs. Ocelot decides whether
those materials fit the contract and whether their effects survive independent
testing. No agreement or no runnable evaluator means no lesson.

## Attribution and promotion

For each family, use clones from one starting checkpoint: practice only,
Qwen-guided lessons and a fresh no-lesson control. Preserve the first unaided
attempt. Record Qwen explanations, examples and critiques as proposals, not
facts. A deterministic simulator or interpreter provides the independent
witness. Reject incorrect proposals and retain successful ones only through
Ocelot's normal graph adoption path.

After teaching, save and reload the learner checkpoint. Remove teacher access
and all lesson transcripts before scoring. Compare held-out accuracy against
the learner's own pre-lesson score and the practice-only clone. Also withdraw
the retained lesson in a clone; behavior attributable to that lesson should
revert where the system supports such a probe. Report the actual examples,
retained graph/program artifact, failures, and scores. Do not summarize
selected exercises or model claims as learning.

## Current unattended operation

The isolated continuous pilot preserves its bounded batch runner, atomic
checkpoint promotion, independent evaluators, append-only status log and
Qwen-written plain-text status summary. Its old three-skill ordinal curriculum
is retired. It now waits for an open graph-owned Goal, Concern or TeacherRequest
to carry a supported curriculum offer and registered independent evaluator;
with no such offer, it schedules no lesson. While idle it logs status every 30
seconds and refreshes `qwen-status.txt` through Qwen every five minutes. The
active conversation-profile Jabberwock separately runs the existing graph-owned
TeacherRequest → TeacherEvidence → LessonCandidate → LessonReplay path and can
continue processing real learner tasks. The stop marker is
`~/.local/state/ocelot-qwen-continuous/STOP`; the systemd unit remains active
until explicitly stopped.

The last pilot graph contains 1,021 verified records, mostly hundreds of
repetitions of three basic integer comparison tasks. Qwen's current plain-text
summary correctly says that these repeats do not represent new capability
growth. The current saved graph has no graph-authored curriculum offer, so the
continuous pilot is idle while the conversation learner remains available.
The pilot's run directory is 6.1 GB after integrity-checked retention; two
recent batches, the promoted checkpoint lineage, receipts, negotiations and
call journals remain. Status logs rotate at 5 MB while preserving one rotated
file.

For the first English episode, verify the retained lexical rule and six-case
offline transfer score before claiming language learning. For each new family,
compare Qwen-guided lessons with practice-only runs before claiming a Qwen
advantage.

Remove the invented-quantity lesson from all future curricula and status
summaries. Preserve its historical receipts as an explicitly synthetic
experiment; do not count them as language learning.
