# Jabberwock: understanding an unfamiliar account

19 December 2026. The deliverable is a conversation through the daemon. Count a complete dialogue only when its released replies and evidence agree. A successful isolated learner, parser match or graph write alone does not pass.

## Frozen starting point

`~/.local/state/ocelot-conversation-development/baseline-20261219/parent.save` is a private byte copy of the live conversation checkpoint `snapshot-20261219T114224_023688.save`, SHA-256 `0fa4482098494d7572bf872d32ac2f554ad4450bf228eb2afa95e1c18d8fd2cd`. It matches the last post-wordplay artifact. Keep it read-only. Use disposable copies, private sockets, separate history, teacher transport denied and no external actions. Keep private state and unrelated prior messages out of reports.

## Execution order

### Evidence checkpoint — 20 December 2026

Phase 3 remains open. The four-hour OMP run timed out without a final report.
The following are independently reviewed, teacher-free `_Clone` releases from
different snapshots, not one cumulative candidate score. Paths are relative to
the private development directory above; inspect `sources.json` and the matching
transcripts before reusing evidence. These are engineered rules, not acquisition.

| Snapshot / run | Scope and first loss |
| --- | --- |
| `source-transfer-release-review-4` | 15/15 questions on duration, schedule and capacity. Only capacity was new at this point. |
| `source-transfer-roundtrip-4` → `source-transfer-roundtrip-5` | The reader lost the shared speaker across coordinated clauses. After repair, 12/12 answers from previously released explanations. Self-consistency only; disagreement itself can imply uncertainty. |
| `source-omitted-history-v1` → `source-omitted-history-v2` | `included:4`, `omitted:4` missed the price paraphrase. After repair 10/10, including abstention on omitted history. `qualified:4` still released the previous object's location. |
| `source-qualified-v3` | 8/8 questions across coats, swapped cases and notice control after graph arbitration. Generic receipts excluded. |
| `source-clarify-return-v1` | `Alice:3`, `Grace:3` guessed Alice; `Alice:4`, `Grace:4` did not resolve the choice. Both dialogues incomplete. |
| `source-clarify-return-v2` | Both ten-turn replays asked which source was intended and answered the selected branch. 14/14 scored releases (3–5 and 7–10 per branch), including post-interruption revision history and unknown repairer. Development prompts; no claim of unseen transfer. |
| `clarification-phrases-v1` | 10/10 scored releases (3–7 per branch). “I meant Julia” retrieved Monday; “Sarah, please” retrieved Thursday. Both retained Sarah's prior Thursday after revision to Friday. |
| `source-restart-v1` | From `source-qualified-v3`, an actual shutdown checkpoint loaded by a second daemon retained the `sc_` rule names. 4/4 post-restart releases: Clara cabin, Daniel workshop, Clara originally barn, unknown maker. This did not exercise pending clarification or verify rule bodies. |
| `clarify-across-restart-v1` | `clarification-phrases-v1` asked Helen or Lucy before shutdown. Two copies of that checkpoint answered all 8 follow-ups correctly, including different first answers and Lucy's original Friday. Exact rule survival failed: `match-order-review.json` shows 16/45 `sc_` rules reordered on initial load, zero changes on shutdown save, 17/45 reordered on resume. Only `match` order and `content_hash` differed. Sorting match edges proves equal multisets, not equivalent execution. |
| `clarify-restart-order-v2` | Isolated adapter copy using `import_rules_preserving_match_order`: all six saved/loaded `sc_` digests in `survival.json` identical across initial load, shutdown and both forks. Both branches answered 4/4 after restart. This verifies the 45 situation rules on this checkpoint, not all profiles. The shared loader was not changed. |
| `polarity-transfer-v1` → `polarity-transfer-v2` | `denied:3,5,6` lost the negation. Repaired releases 12/12 (turns 3–6), including a new conflicting departure-date pair. |
| `negative-revision-v1` | 6/6 (turns 5–7). Denying the original location withdrew it; excluding a different location retained both facts. A subsequent move exposed a separate ambiguity bug in a graph probe. |
| `report-scope-v1` | 6/6 (turns 2, 4, 5). Denial of a speech act left Maya's position unknown, whereas denial within her report excluded Monday. Both persisted across Owen's report. |
| `multi-revision-v1` | 6/6 (turns 6–8). Both suitcase branches preserved Peter's account and Nadia's original location. Only the studio branch retained the compatible exclusion. |
| `source-clarify-v2-panel-replay` | 58/61 parent releases identical across 50 scenarios. `12:2`, `13:2`, `13:3` lost requested calculations and mappings to a partial situation acknowledgment or abstention. Exact release replay, not a fresh 95-case score. |
| `mixed-request-replay-v1` | All 61 turn IDs, released replies and statuses matched the frozen parent across 50 scenarios after the mixed-request fix, including `12:2`, `13:2`, `13:3`. This snapshot predates choice learning and multi-topic comparison. |

Before promotion, verify clarification and restart on the same candidate, replay
the protected panel, and complete the controls below. Snapshot-specific results
do not establish a deployable upgrade.

### Phase 4 experiment — learning a choice from repair

`ordinal-clarification-parent-v1`: both named controls passed. All four indirect
choices (`Laura-former`, `Laura-latter`, `Emma-former`, `Emma-latter`, turn 4)
received “understood” without an answer. The scoring key uses the released
order. `choice-spoken-repairs-v1` captured one unadmitted example per reversed
dialogue after “The latter” → “I meant [name]”. Both examples survived reload;
the bare-name control answered the question but captured no example. Turn 4
still said “understood” in all three runs; this is not successful comprehension.
The binary position representation, repair grammar and evidence gate are
engineered. The phrase-to-position mapping is the proposed acquisition. Check
transfer, inconsistent feedback, withdrawal and restoration before claiming it.

`spoken-choice-transfer-v1`: the two captured examples (only phrase, names,
selection and origin) were imported into a separate disposable graph. With
checked feedback edges admitted, both released orders selected the second
source (Sarah/kitchen, Julia/barn); both succeeded again after restoration
and reload. Observed-only and withdrawn forks each returned “understood”
for Julia-first; the untaught “the former” did likewise. No false selection,
but no useful repair request either. This is evidence-dependent transfer in a
binary choice, not autonomous adoption. The structured shuffled-feedback
control and broader regression gate are separate experiments.

`ordinal-choice-forks-v1`: structured feedback from reversed Ivy/Kim pairs
yielded positions `[0,0,1,1]`; inconsistent pairings yielded none. Released
choices after teaching: 4/4 indirect, 2/2 named and 1/1 new compass transfer.
Empty, shuffled and withdrawn each made no choice in 2/2 trials (“understood”
is still a dialogue failure); restoration answered 2/2. Both restoration
probes targeted Laura, so use the reversed-order trained cases and the separate
spoken-repair restoration above for evidence against a fixed-name shortcut.

`choice-retry-v1`: with only the two admitted “the latter” examples, the
daemon answered Diana/study. Both “the former” branches asked for a name
and then answered Clara/pantry. Only “I meant Clara” left a new unadmitted
example on reload; “Clara” alone did not. All three retained exactly the two
admitted examples. A single repair does not yet establish the new mapping.

`choice-second-lesson-v1`: a second “the former” repair in reversed order
provided a second sample. After explicit admission both derived positions were
zero. In the concert transfer, former selected Anna/Wednesday and latter
Maria/Saturday. Withdrawing only former restored its clarification request
and left latter working. Neither fork returned the training parcel facts.

### Phase 5 — sustained dialogue

`sustained-choice-restart-v1` used `ordinal-choice-forks-v1/trained.save`.
10/10 scored releases (before 3–5, 7–8; after 1–5) across 13 turns. The
second clarification survived shutdown: “the latter” retrieved Diana's barn,
then historical recall retrieved her cottage. The exported situation/choice
rule digest and admitted phrase/position pairs matched after restart. This
was one disputed topic; a separate two-topic probe failed to isolate a named
disagreement, motivating explicit subject scope in `paired_reports`.

`two-topic-transfer-v1`: 6/6 releases (5–10), alternating camera and suitcase
disagreements, uncertainty and original location. A separate polite-question
probe returned every account, so the imperative result does not establish
paraphrase invariance.

`pending-topic-switch-v1`: 8/8 releases across two topic orders (turns 5–8).
The bare name answered only the latest question, then a named query retrieved
the other subject. `polite-topic-transfer-v1`: 6/6 releases (5–10), including
a speaker-specific rehearsal summary and abstention for an unknown inspection.

`cause-retelling-v1`: the speaker released a single corrected causal sentence
about Maya's museum account. A fresh reader recovered cause and Tuesday,
abstaining on the omitted prior date and unknown repairer (4/4). In
`embedded-choice-v1`, both orders handled the two positive embedded choices
and subsequent named selection, but `Rachel:8` and `Sophie:8` returned errors
on negation. Not selecting a name is insufficient without a useful reply.

`embedded-choice-v2`: 14/14 releases across both orders, including a request
for the intended speaker at turn 8. Both saves retained just the four admitted
examples. `property-switch-v1`: 6/6 (turns 5–10); the unnamed follow-up carried
the price and later duration across speaker switches. A separate probe omitting
the reporter from the initial question returned unrelated facts for a missing
start time and lost uncertainty when two properties were disputed.

`property-disputes-v1` lost nominal durations at cruise turns 6, 8, 10, 11.
`property-disputes-v2` recovered 7/7 cruise and 5/5 course releases, including
the shift from two disagreements to one. `time-place-switch-v1` turn 11 let
the prior notice override the original venue. `time-place-switch-v2` passed
9/9 ceremony, 3/3 clock and 3/3 calendar releases. `combined-spoken-panel-v1`
matched all 61 parent replies and statuses across 50 scenarios with “the
latter” admitted; it predates the later wording and temporal changes.

`integrated-profile-v1`: 10/10 scored releases (before 5–8, 10; after 1–5)
in a 15-turn recital dialogue, using the repository's opt-in exact loader.
The same four admitted positions survived; the pending second choice retrieved
Emma's Tuesday after restart. Each saved rule list matched its own reload
exactly. Between saves, slot 342 was retired and a replacement appended for
`mint_self_improvement_concern_confident`. `reconcile-review.json` isolates
this to one seed refresh shared with the parent: one active current body and
no further growth on a second reconciliation. Saved slot counts 1213 → 1214
therefore do not mean identical rule sets across conversation time.

`integrated-replay-v1`: verified the complete turn-ID → (reply, status) map
against the frozen parent, 61/61 across 50 scenarios. Candidate `351e657f…`
is the earlier integrated profile, not the later opt-in checkpoint below.

`integrated-isolation-rollback-v2` (candidate `ffbaa8f64e30a8005f96fb988317566f8e62bf0679a340de869cc48f3a3a8d4b`): the latest available conversation snapshot
`snapshot-20261219T204114_043873.save` matched the protected parent digest.
Installed `situation_choice_learning` via `load_seeds_into` with dependency
closure; repeat installation preserved the rule list. Session A left a choice
open. B's “the latter” received a generic receipt, no choice; the location
question retrieved neither A location. B established warehouse. Returning
to A after reload selected Grace/courtyard and recalled Laura/conservatory.
These are explicit host-selected session boundaries, not automatic user
identification. The first rehearsal stopped on copying over a read-only
disposable file. In v2, a staged file and atomic replacement restored the
parent digest, both notice replies/statuses/routes, and zero situation turns
and policies. This is a disposable checkpoint rollback, not a live switch or
a test of preserving post-upgrade writes during rollback.

`opt-in-acceptance-v1` verified that same `ffbaa8f6…` checkpoint against the
frozen panel digest and full turn-ID map: 61/61 replies and statuses identical
across 50 scenarios, no changed IDs. The recital dialogue passed 10/10 scored
releases (before restart 5–8 and 10; after 1–5). Each checkpoint's exported
rules matched its own saved list and admitted positions were [0,0,1,1] on
both loads. This does not cover later loan changes. The earlier B-session
fallback cited ambiguity; two locations alone cannot exclude disclosure of
a unique prior fact. Test that case separately before promotion.

`single-fact-isolation-v1` on `ffbaa8f6…`: the unique synthetic location
was recalled before and after switching sessions. B disclosed it in 0/3
replies. Two B replies asked what “sculpture” meant and one declined a
context lookup; this tests disclosure, not the usefulness of those replies.

`loan-role-transfer-v1` lost the recipient and missed the reporter question
in both directions (`Alice` and `David` turns 3, 4, 6). `loan-role-transfer-v2`
answered 14/15, failing `inverse:6`: after an interruption the parser tagged
both “Who” and “Julia” as subjects of “lend”, and the reply named the lender
instead of the borrower. The resulting inverted-question repair is a new
candidate, not part of the opt-in checkpoint under acceptance testing.

`loan-role-transfer-v3`: 20/20 scored releases across four dialogues, including
the inverse replay and the new double-object guitar account. A subsequent
passive-voice probe lost both participants; active-voice transfer alone did
not demonstrate recovery of roles from passive constructions.

`passive-role-transfer-v1`: 15/15 scored releases (turns 2–6). Both passive
word orders preserved Simon as borrower, Anna as lender and Lucy as reporter.
With no “by Anna”, the answer and retelling left the lender unknown. None of
the three accounts established ownership. This snapshot predates cross-voice
correction and dated-event changes.

`loan-event-binding-v1`: 14/14 scored replies across two ten-turn dialogues
with swapped borrowers (turns 3–6, 8–10). The mismatched borrower, unrelated
lender and missing owner were not asserted. A separate correction probe then
found the recipient span included the rejected name and both reports stayed
current; the original event-binding test did not exercise revision.

`recipient-revision-v1`: 12/12 released responses (turns 3, 5–9 in each
dialogue). Swapping which instrument was corrected preserved the other loan
and the original borrower. These were active-voice reports. In a separate
probe, changing the initial wording to either passive or “borrowed from”
left both borrowers current and returned both for “originally”. The revised
graph compares the named lender, item and time within one source and session
instead of matching grammatical subjects. This is an engineered mapping;
it does not establish event identity for repeated undated loans.

`cross-voice-revision-v1`: 18/18 releases (turns 3, 5–9 in each of three
dialogues). The same active correction replaced the borrower in both passive
forms and the inverse “borrowed from” form. The earlier borrower and other
instrument remained retrievable. A separate “explain what changed” probe
returned only the current account; successful direct recall did not establish
that a spontaneous explanation included the correction history.

`dated-loans-v1`: 10/10 scored releases across two swapped-borrower dialogues
(3, 5–8). Both reports included their dates; the unsupported Monday was
unknown. The broad summaries also included the intervening weather statement.

`explain-revision-v1`: 6/6 releases (4–6, two swapped borrowers). Both
explanation prompts elicited earlier and current reports and excluded the
camera. This snapshot did not explicitly reject the earlier borrower in its
wording; a fresh graph receiving the text retained both as current. The
shorter “What changed?” also failed in a separate probe.

`revision-reader-v1`: 10/10 reader answers (2–6 on both forks). Fresh
daemons received only the writer's released explanation including “not
[old borrower]”. They distinguished current and earlier borrowers, lender,
reporter and the unknown camera borrower. Both use the same graph language
rules. Writer turns 1 and 3 still mislabelled an assertion as a request.

`short-revision-v1`: 6/8 useful replies. `camera:5` and `telescope:6` echoed
the previous question for an unchanged item. Both general and matching-topic
explanations worked. An unrelated probe also found that a report followed
by a question in one turn supplied context but never materialized the claim.

`short-revision-v2`: 8/8 original checks (turns 4–7, two item swaps), 4/4
attributed receipts (1 and 3 on each branch), 4/4 combined dialogue turns.
The unchanged topic elicited “I don't have a recorded correction for that
topic.” The report and question in one message retrieved Oliver immediately,
then Julia as lender on the next turn, with Sam still bound to the guitar.
No spoken feedback was admitted on this snapshot.

`loan-integrated-acceptance-v1` (`54ab0802f7d5f6b14b378730d78e20556c940371a83f4beb398bd1dbc2e583d4`):
the same source with four admitted examples matched all 61 frozen parent
reply/status entries across 50 scenarios. The complete 15-turn recital and
18 loan turns matched the reviewed `opt-in-acceptance-v1` and `short-revision-v2`
transcripts respectively (10 and 16 scored answers). Each saved rule list
matched its reload; the four feedback records and positions survived restart.
This snapshot predates embedded-source and give/receive changes.

`transfer-integrated-acceptance-v1` (`dd5047a5d2caa8f431b91875509d41cde4eebb5edd5043781e562db177d87ab0`):
61/61 frozen reply/status pairs matched across 50 scenarios. The 15 restart
turns and 108 turns across 14 targeted dialogues matched their reviewed
transcripts exactly (10 restart checks plus 16 short-revision, 18 transfer
revision, 17 give/receive, 15 embedded-source and 8 comparison checks).
Both loads preserved their own rule lists and the four admitted examples.
This is the pre-contextual-reference snapshot; exact reproduction includes
unscored receipts and is not a fresh independent comprehension benchmark.

`loan-selective-withdrawal-v1` on `54ab0802…`: 12/12 releases (turns 3–6
in each fork). Removing only the two second-position admission edges left
“the former” selecting Olivia/chapel. “The latter” selected Emma/theatre
before withdrawal, requested a name after withdrawal and selected Emma again
after reattaching the original evidence. Rule bodies were unchanged. This
is reversible evidence admission, not deletion of the underlying records.

`embedded-source-v1`: 8/10 released answers. `Grace:6` and `Helen:6` both
abstained on “Who does Grace say lent the violin?” regardless of which loan
Grace described. The parser tagged the source as NN in this construction
and NNP in the borrower question. No wrong source was asserted.

`embedded-source-v2`: 15/15 released answers (3, 4, 6–8 on three forks).
Both Grace/Helen swaps recovered, and Rose/Faith transferred to a compass.
Simon remained unknown on all forks. This tests named-source selection in
the inverted question construction, not reconciliation of competing reports.

`loan-account-comparison-v1`: 8/8 scored releases (4–7 on both swaps).
The violin comparison kept both attributed accounts, explicitly left event
identity open and excluded the guitar. Subsequent questions selected the
requested reporter. A single guitar report did not produce a comparison.
This is a loan-specific graph rule; transfer to other events is untested.

`gift-role-transfer-v1`: 6/12 before extending the grammar. `Grace:4,5`
missed the inverse roles, both `:7` answers substituted a notebook for a
guitar, and both `:9` comparisons abstained. The loan rules did **not**
transfer spontaneously. The follow-up explicitly engineers give/receive as
another pair of perspectives and requires separate evidence for “as a gift”.

`gift-role-transfer-v2`: 12/12 replay plus 5/5 qualifier releases. The camera
was explicitly a gift with unknown giver; receiving a compass from Anna did
not establish gift status or a loan. `transfer-revision-v1` then passed 9/12.
`Oliver:3,5,9` failed: “not Oliver” was tagged as an adjectival apposition,
losing the contrast. Both recipients stayed current despite correct earlier
recall. The Sam branch passed all six checks.

`transfer-revision-v2`: 18/18 scored releases (3, 5–9 across three forks).
Both compass swaps and the new camera account recovered the original and
corrected recipient, preserved the separate loan and left gift status unknown.
This used the v1 checkpoint with a changed adapter; no learned choices were
admitted for this test.

`transfer-choice-v1`: 10/10 releases (4–8 in each reporter swap). Both
offers excluded Rachel's give/receive report about the same violin. “The
former” selected the first reporter's borrower and “the latter” the second
reporter's lender. Reporter order reversed but the underlying roles did not.
In a separate probe adding “originally” bypassed the clarification; the
follow-up preserves the adverb and applies the prior-report lookup after
selection. Restart verification is separate from these ten releases.

`historical-choice-restart-v1`: 8/8 scored releases (before 3–4 and both
three-turn restarts). The same pending offer yielded Olivia/Sam for “former”
and Emma/Oliver for “latter”; Olivia's current borrower was Peter. The saved
rule list reloaded exactly and the four admitted positions survived. A
separate “before the correction” probe had no situation reply after selecting
Emma, whose original account had never been revised.

`missing-transfer-history-v1`: 12/12 scored releases (4–9 on both forks).
The unrevised reporter's original borrower was retrievable, but asking for
a superseded account elicited an explicit abstention. The corrected source
was first in both offers despite swapping names, so this alone does not
exclude a position-dependent result.

`history-source-control-v1`: 12/12 scored releases (4–9 on both forks).
The two initial accounts were identical except for reporter; both offers
were Olivia then Emma. Changing only the reporter of the correction reversed
which selection retrieved prior Sam versus abstained, and which current
answer named Peter versus Sam. This rules out an always-first correction
shortcut in this pair, not every possible shortcut.

`history-session-control-v1`: B did not retrieve A's borrowers or consume
its choice; B recalled Rachel and A-return recovered Emma/Sam, Emma/Peter,
Olivia/Sam. B:2 and B:3 nevertheless echoed the previous messages through
`conversation_memory_recall`. Nondisclosure did not imply useful abstention.

`history-session-control-v2`: B:2 and B:3 explicitly abstained. B recalled
Rachel, and A's pending choice, earlier Sam and current Peter were preserved.

**Referents are recent contextual items, not the last answered question.**
An interruption does not end a topic. Statements can introduce referents,
corrections alter them, and a later mention can bring them back into focus.
Constrain by the current utterance and session before considering recency;
keep equally supported alternatives open. Adjacency alone is neither
necessary nor sufficient. Test with distractors and statement-only context.

`context-referents-v1`: 10/10 scored releases (statement 3, 5–7; return
4–7, 10–11). A report remained accessible without a preceding question;
equally recent accounts led to clarification. Returning to Olivia recovered
the violin borrower after weather and a camera lender question. A separate
recital/picnic probe exposed an older adjacent-turn gate outside transfers.

`context-properties-v1`: 18/18 scored replies, including the ten replays.
Only the initial question word differed between the two property branches.
After an intervening picnic location question, “What about Emma?” recovered
Tuesday versus hall; after weather, Olivia recovered Monday versus chapel.
This did not cover object pronouns: a separate loan/transfer probe offered
Julia and the violin as alternatives for “Who lent it?”.

`context-item-pronouns-v1`: 16/16 releases across four dialogues. Report
order reversed; event type or named reporter distinguished the two items
after a weather interruption. A same-reporter, same-event-type probe still
selected the newer camera for “Who borrowed it from Julia?” before checking
the lender, losing the older violin account.

`context-participant-v1`: 12/12 released answers (4–9 on both orders).
With one reporter, two lenders and two dates, the specified lender, recipient
or day constrained “it” before recency. Both the crossed Anna/Monday query
and the unattested Emma query were unanswered explicitly, without combining
claims. This experiment did not require an unqualified subsequent pronoun.

`context-refocus-v1` (earlier `context-item-pronouns-v1` source): 8/8
releases, turns 3, 5–7. With identical statements, changing the named
reporter reversed which item “Who lent it?” recovered after weather and
again after switching reporters. This did not test “the other one”.

`contrastive-item-v1`: 3/8, only the initial focus questions. `violin:5,6`
and `camera:5,6` abstained then retained the old item, and `ambiguous:5`
abstained without offering the two remaining items.

`contrastive-item-v2`: 14/14 scored releases (3, 5–6 on the two-item
forks; 4–7 on both three-item forks). After focusing the violin the offer
excluded it. “The former” selected camera/David, “the latter” compass/Peter;
“Who lent it?” retrieved Anna and Grace respectively. Both offers put the
camera first. This snapshot predates later explicit-role changes.

`contrast-reverse-restart-v1`: 6/6 (before 4–5, both branches 1–2).
The same checkpoint offered compass then camera. After restarting separately,
former yielded Peter/Grace and latter David/Anna. The saved rule list and
admitted positions survived. Restart did not add an intervening utterance.

`explicit-contrast-v1`: 10/10 scored releases (3, 5–8, both focus orders).
The explicit lender question switched item and role despite a newer compass
transfer. Substituting “What about the other one?” in a separate probe lost
the older borrower focus because the compass lacked a requested role.

`contrast-role-pair-v1`: 20/20 releases (3, 5–8 on four forks). Changing
only the follow-up from an explicit lender question to an elliptical one
changed the requested role to borrower while preserving the alternative
item. This did not test an interruption between an offer and its selection.

`interrupted-item-choice-v1` (pre-fix): both `former` and `latter` offered
camera/compass at 5, but 7 merely acknowledged the choice and 8 returned
to the violin. `newer:8–9` violated the frozen expected order and answer:
the actual offer was Olivia/Emma, so Emma/hall was correct for “the latter”.
Turn 10 did not revive the old reference. Keep that fixture unchanged and
use actual released order in v2, with reversed item-order controls.

`interrupted-item-choice-v2`: 15/15 (four forks 5,7,8 and newer 8–10).
Both offer orders survived the aside. The newer Olivia/Emma offer selected
Emma/hall and did not revive the earlier item choice. `cancel-choice-v1`:
only standalone “Never mind” closed the offer; reported and quoted versions
left it open. All three retained the facts and accepted a new offer. The
quoted and reported asides were still mislabelled as requests. Separately,
quoting a learned answer consumed the offer in a minimal graph probe.

`quoted-choice-v1`: 12/15 (3–7 on three forks). A quoted name, learned
phrase or cancellation kept the offer open, but `named:7`, `learned:7` and
`cancel:7` gave only “understood” for “I meant ‘Emma’.” The quoted name
was tagged `npadvmod` instead of `dobj` as in the Laura control.

`quoted-choice-v2`: 18/18 released replies (three original forks 3–7,
whole-sentence quotation 3–5). A quoted utterance kept the choice open;
an explicit first-person selection with a quoted name retrieved its location.

`described-source-v1`: 15/15 releases (6–10 across first, second and both).
Changing who reported the chapel switched the selected date. The unrelated
recital did not identify the concert reporter. Missing and shared details
both kept the offer open but gave identical wording. No learned positions
were admitted on this snapshot.

`descriptive-retry-v1`: 8/8 releases (6–9 on both forks). The unrelated
park produced a no-match explanation and the shared chapel a multiple-match
explanation. The same question remained pending through both retries;
“the former” yielded Olivia/Monday and “the latter” Emma/Tuesday.

`historical-description-v1`: 10/10 scored releases (7–11 on each fork).
The former chapel identified the corrected reporter, whose current date
was Friday or Saturday. The new theatre did not qualify as the original
venue. These dialogues did not reuse the chapel for another speaker.

`crossed-description-time-v1`: 6/8 on the earlier snapshot. Both speakers
swapped venues and independently corrected dates. Original chapel → Olivia
worked for both dates. Current chapel → Emma failed at `current:10,12`:
“understood” rather than Saturday and Tuesday. The explicit `now` modifier
was not admitted in the identifying clause.

`short-description-restart-v1`: 9/9 scored releases (before 9–10, original
and current 1–2, cancel 1–3). After the same weather aside and restart,
“Originally” selected Olivia/Friday and “Currently” Emma/Saturday. Cancelling
prevented retrieval from the fragment alone and preserved explicit recall.
Saved rules reloaded exactly. The retry still offered names on this build.

`crossed-description-time-v2`: 12/12 releases (9–12, three forks), including
both failed current-description turns and the hall control. `unqualified-mention-v1`:
12/12 (9–14 on both forks). Both speakers had mentioned the chapel so the
unqualified description kept both open. The qualified follow-ups selected
Olivia or Emma independently of the requested date. These results precede
adding time labels to the clarification itself.

`timed-offer-v1`: 16/16 releases (9–14 chapel/hall and 6–9 shared).
Time labels reversed with the venue, name order stayed Olivia/Emma, and
positional choices retrieved Friday/Saturday. The shared venue got no
misleading labels. A separate probe left “The original report.” pending.

`timed-label-selection-v1`: both chapel/hall forks 9–14 selected by label
even when the labels reversed. Shared 6–10 preserved the offer for “the
latter”, but `shared:9` only acknowledged an unavailable label. In
`negative-description-v1`, both forks 5,8–10 clarified and retrieved the
correct dates. `Emma:6,7` and `Olivia:6,7` avoided false attribution but all
four said only “understood”: 0/4 useful clarifications for negation.

**Release correction:** a generic acknowledgment standing in for a response
is an error, including when the old transport reported `completed`. Earlier
exact replays measure agreement only. In particular `interrupted-item-choice-v2`
`newer:10`, `short-description-restart-v1` `cancel:2` and `timed-label-selection-v1`
`shared:9` did not provide successful replies. Retain the original transcripts.

`negative-description-v2` (before release guard): 17/17 targeted releases
(Emma and Olivia 5–10, shared 6–10). All four negated descriptions asked for
names; the unavailable time label also prompted clarification. Later selections
still answered the pending date question. This does not validate the generic
handling of the preceding statements.

`no-ack-release-v1`: rejecting the register acknowledgment alone failed.
`cancel:5` still completed with “I hear that request: The latter.” The
same bulk echo mislabelled `cancel:1,2` and `negative:1–4`. All seven are
release failures. Require error status for the unsupported selection and
attributed, field-bound replies for the six reports on the next build.

`no-ack-release-v2`: 17 substantive or coordinating replies, one explicit
error (`cancel:5`) in 18 daemon turns. All six reports bound the right
speaker, topic and date/location. After cancellation “The latter” returned
`error`, then explicit recall and a new choice succeeded. This verifies
error propagation; it does not count `cancel:5` as conversational success.

Retrospective audit of `context-integrated-acceptance-v1`: 34 bare receipts
and 19 request echoes among 259 targeted turns, plus echoes at frozen
`12:1` and `13:1`. The old exact matches include these failures. The
per-turn list for contextual replay is `fallback-audit-v1/manifest.json`
in the private evaluation root. Other surfaces still need semantic review.

`transfer-confirmation-v1`: Julia/Rachel 1–6 (12/12) confirmed the attributed
roles, including date and explicit gift qualifier, and retrieved each swapped
participant. Both forks 7–8 avoided invented names, but gave the same generic
unknown for missing lender and giver. These four abstentions do not establish
that the answer identified the relevant evidence or missing role.

`missing-transfer-party-v1`: 12/12 grounded releases (1–4 and 7–8 on two
forks). The missing lender and giver explanations followed the exchanged
reporters. `Emma:5,6` and `Maya:5,6` avoided names but said “not stated in
the account” even though no matching loan or dated account was established.

`missing-transfer-party-v2`: 20/20 releases across swapped reporters. Turns
5,6,9 distinguished missing event, date and source matches from missing
participants at 3,4,10. A separate probe failed to bind statement “it” when
the reporter later supplied the lender after an incomplete loan report.

`statement-fragment-restart-v1`: 16/16 releases, including four setup turns
and three independent four-turn resumptions. The item fragment supplied
Julia only for the chosen item; cancellation left both lenders unknown.
The intervening gift remained available and saved rule order was exact.
A separate same-reporter probe lost the pending choice when a different
loan (guitar, David and Oliver) intervened.

`statement-completion-v1`: 27/27 released turns (first and second 1–8,
tie 1–11). Exchanging the borrowers changed which item “it” completed;
Maya's violin stayed separate despite sharing Alice. The tie left both
lenders unknown until an explicit restatement. This earlier build required
the full restatement; the restart result above tested short selections.

`same-reporter-interruption-v1`: 22/22 released turns (two 8-turn fragments
and a 6-turn restatement). The separate guitar loan remained David's while
the chosen item alone gained Julia as lender.

`fallback-audit-v1` on `no-ack-release-v2`: **14/55 grounded**, all attributed
date/place reports. Of 36 transport completions, 22 were `instruction_pending`
messages for transfers, not answers. The 19 explicit errors were 17 timed
statements and two remember-note requests (`panel-12:1`, `panel-13:1`).
IDs and transcripts are in the private audit directory. This snapshot predates
the transfer confirmations; none of the 41 failures count as recovered here.

`fallback-audit-v2`: 53/55 grounded releases after inspecting input/reply
pairs (14 attributed schedule/place reports, 22 transfers, 17 dated
statements). `panel-12:1` and `panel-13:1` were explicit errors. The 40
changed non-target releases were attributed transfers and scoped unknowns;
IDs in `comparison.json`. This build predates the deferred-note fix, so
the later two successes cannot be added to this snapshot's score.

`clarification-integrated-acceptance-v1` (pre-guard `71b072f3…`): exact
agreement on 438 targeted turns and 61 frozen turns, changed IDs `[]` for
each. Rule order and four admitted examples survived restart. **91/499
were fallback replies**, including the previous 55 and another 29 echoes
and 7 bare acknowledgments among 179 added turns. The 36 added IDs are
frozen in `clarification-extension-replay-v1/manifest.json`; the extension
uses a separately saved candidate and disjoint dialogues from the 320-turn
replay. Treat agreement as reproducibility, not correctness.

`deferred-note-v1`: all three first releases confirmed both entries without
calculating; four follow-ups had the requested numbers. Comparison wording
at `13:2` and `novel:2` used the larger inventory's unit for a difference
across categories. Arithmetic can reread the original text, so this is not
evidence of graph-only recall. Direct probes returned both owners for one
person and answered a question about notebooks with a count of folders.

`note-direct-recall-v1`: 10/10 positive turns (1–3,6–7 on both forks).
Turns 4–5 in both withheld counts but gave a generic unknown. A same-owner
probe then found that correcting 4 yellow folders superseded 4 green folders
too. Distinct owners had masked a revision identity failure.

`same-owner-note-v1`: 10/10 turns across two colour orders. Correcting 4
to 7 preserved the other colour's 4 or 14 and recalled the original 4.
Separate counterexample: targeting the 14 with “not 4” left both 14 and 7
current. Matching the predecessor alone did not prevent premature admission.

`conflicting-count-v1`: 14/14 releases across two colours and old values 14
and 24. The mismatched 7 stayed out of recall, a full correction to 8 took
effect, and both initial and unrelated counts survived. The shorter answer
“Replace 14” was not yet understood in a separate probe.

`count-review-restart-v1`: 19/19 releases (3 setup, 4 × 4 resumed turns).
The weather aside and exact-rule restart preserved the pending change.
“Replace 14” and “14” yielded 7, cancellation retained 14, and a newer edit
yielded 8. Each fork retained green 4 and initial yellow 14. These were
single-field queries, not totals over the corrected inventory.

`count-retry-v1`: 16/16 releases, including mismatched old and proposed
counts, confirmation and dismissal. `count-total-restart-v1`: 9/12, with
`replace:2`, `cancel:2`, `supersede:2` listing both correct components but
omitting 11, 18 and 12 respectively. A separate first aggregation probe
added “14 folders” and “4 green folders” without evidence of disjointness.

`count-total-restart-v2`: 15/15 releases (three setup and three four-turn
restart forks). Confirming gave 7 + 4 = 11, cancelling 14 + 4 = 18, and
superseding 8 + 4 = 12. This snapshot predates overlap handling.

`inventory-overlap-v1`: 15/15 releases. Separate groups yielded 18, an
unspecified overlap withheld the total, cancellation closed the question,
and green 4 remained available. A later graph probe computed 16 given two
shared items but asked again on the next identical query.

`inventory-intersection-v1`: 21/21 releases. Each fork rejected an overlap
of 5 against a smaller count of 4. After an aside the two valid sizes gave
16 and 14, while cancellation left the total open. Separate graph probe:
a numeric overlap reply also confirmed a prior disputed count. The displayed
total was correct but later recall showed the unintended change. A newer
overlap question now displaces that earlier offer; a plain total does not.

`overlap-memory-restart-v1`: 16/16 releases (5 setup, 2 repeated, 5 changed,
4 other-owner). Exact rule reload preserved the 16-item result. Replacing
one entry required fresh clarification and yielded 14. Ravi's separate
groups gave 18 without changing Nina's 16. This predates the competing
clarification guard.

`competing-count-clarifications-v1`: 13/13 turns. In `overlap:5–7`, 4
specified the intersection, green stayed 4 and the repeated total was 14.
In `plain:4–6`, 4 confirmed the replacement, green became 7 and the total
became 21. Same numeric input, independently verified state changes.

`disputed-session-restart-v1`: 13/13 releases across explicit host-selected
A1/B1/A2/B2 sessions on one checkpoint lineage. B rejected “Replace 41”
using its own recorded 4, then confirmed 9 (total 17); A retained 41 and
confirmed 13 (total 19); B resumed at 9 and 17. No other session's facts
appeared. This isolates single-field edits and totals, not automatic user
identification or compound arithmetic. This candidate had no admitted choice
examples and predates refreshing the optional choice manifest.

`compound-dispute-v1`: `cancel:4` returned Ravi ahead by 2, total 16 and
Nina=7, but `cancel:5` recalled 14. The text reader treated a withdrawn
proposal as a fact. Replace and supersede gave correct numbers; all three
comparisons attached the larger group's colour to a cross-colour difference.

`compound-dispute-v2`: 20/20 releases. Cancellation restored 14 + 9 = 23;
confirmation yielded 16, supersession 20, tie 18. All agreed with direct
recall. A separate two-note probe showed an older compatible note lost to
the latest note regardless of predicate or intervening explicit lookup.

`split-comparison-v1`: 23/23 releases (cancel and replace 1–9, novel 1–5).
Across an aside the differences were 5 and 2, totals 23 and 16. The fruit
note used “brought”, difference 5 and total 11. Separate same-predicate
probe: “Who has more folders?” listed both folder and book entries.

`note-refocus-v1`: 18/18 releases in both note orders. Possession and
bringing selected different groups; explicit lookup followed by an aside
restored the older group's total. This did not distinguish two groups
sharing a predicate, nor preserve a missing colour on “How many more?”.

`note-item-focus-v1`: 14/16 releases. `forward:8` and `reverse:8` returned
four unrelated counts for pencils. Separately, a newly supplied green-folder
count was directly retrievable but did not complete the partial comparison.

`note-missing-focus-v1`: 16/16 releases. Both partial green-folder and absent
pencil counts remained unresolved through the weather aside, difference and
total questions. Explicitly returning to books recovered Alice by 6. The
repeated negative replies did not identify which counts were available.

`note-supply-comparison-v1`: 20/20 released turns across swapped names. A
full statement supplied the missing green count after an aside; 12 versus 9
gave 21 total. Correcting 9 to 15 reversed the comparison and left yellow 14
intact. This snapshot did not ask for, or accept, a bare numeric answer.

`note-number-restart-v1`: all 16 turns met the frozen quantity expectations.
12 led by 3 (total 21); explicit 0 trailed by 9 (total 9). Cancel left the
count unknown but `cancel:2` gave a generic unknown. Extending that branch
with “How many more?” silently compared yellow and green instead of checking
the intended item. The frozen cases did not test that continuation.

`cancelled-comparison-v1`: 20/20 releases. The unknown identified the right
person and colour, and no cancelled count was inferred. Repeating the full
question reopened the comparison in both name orders. A separate probe
showed “Green folders.” alone did not answer “Which items do you mean?”.

`resume-comparison-fragment-v1`: 22/22 releases with reversed participants.
After a weather aside, “Green folders.” and “The green folders.” both
restored the missing-count request; 12 led by 3, total 21. In a separate
graph probe, presenting the two facts as ordinary statements instead of a
deferred note produced no confirmations, a list instead of a comparison,
and generic unknowns on the difference and total.

`clarification-extension-replay-v1` (candidate `838b9ebad01f7bce703fefdb7e5e7ab8848fb44bbfd34ea1ef633b7a08cc0f3a`):
179 releases in 22 dialogues, 100 unchanged. Reviewed 79 changes: 72
grounded confirmations, six explicit gift mismatches, and one error at
`interrupted-item-choice-v2-newer:10`. Of 36 prior fallback targets, 35
were grounded; “The former.” after resolving the newer speaker pair did
not retrieve a stale item but yielded no communicative answer. This replay
predates the ordinary-statement comparison work.

`ordinary-comparison-v1`: 20/22 releases. Separate statements with an
intervening weather report established comparisons for both possession and
bringing. Corrections reversed both rankings and changed totals from 23
to 16. `have:11` and `bring:11` listed all three counts without ranking
them. The 131-test suite passed on the initial ordinary-statement build;
its check against stale pairs did not require a useful three-person answer.

`closed-position-retry-v1`: 22/22 releases. Both prefixes matched the
original nine turns exactly. Turn 10 asked which pair was intended rather
than silently reusing an older offer. Repeating the full question recovered
Olivia's chapel or Rachel's account of David borrowing the camera.

`named-position-retry-v1`: 37/37 releases. All three nine-turn prefixes
matched the earlier replay. After a weather statement, “Olivia.” recovered
the chapel, “The camera.” recovered David and Rachel, and dismissal left
Emma's hall intact. A subsequent graph probe found “Where does she say
the concert is?” immediately re-asked which speaker after naming Olivia.

`group-tie-v1`: 18/18 releases. Both possession and bringing identified
Alice at 20, gaps 13 and 11, and total 36. Correcting Nina from 7 to 20
produced two named leaders and total 49. This tested the upper extreme only.

`ordinary-reverse-v1`: 28/28 releases, including the two previously failed
turns `have:11` and `bring:11`. Alice led with 20 in both. The corrected
7 was lowest, the other counts exceeded it by 2 and 13, and both totals
were 36. Each dialogue used one count per person and one common item noun.

Separate graph probe: after “Who has more?”, “How do you know?” had no
situation reply and “Why?” gave a generic unknown, including after the
ranking reversed. The new rule saves a rendered basis with the calculation
and links the follow-up to that result. This covers direct follow-ups, not
general causal inference or independently verified observations.

`explain-comparison-v1`: 18/18 releases for possession and bringing. Both
explained 14 − 9 = 5, then 9 − 7 = 2 and 9 + 7 = 16 from the corrected
claims. The scoped 135-test run was on this explanation build. A separate
source-focus probe distinguished “When does she say the concert is?” from
“When does she say it is?”: the latter resolved the topic but prematurely
asked which speaker. The explicit-topic test did not establish both forms.

`named-source-refocus-v1`: 34/34 releases (identical 11-turn prefixes,
speaker selection, rain aside, same place, competing report, clarification,
Laura's park). `reporter-property-switch-v1`: 22/22 with the concert named;
selecting Emma or Olivia for location recovered Tuesday or Friday after an
aside. Laura's Saturday prompted a fresh choice. Separate snapshots.

`reporter-double-pronoun-v1`: 22/22 releases matched the explicit-topic
transcripts exactly with “When does she say it is?” on turns 8 and 10.
A separate missing-time probe withheld Olivia's date. It did not borrow
Emma's Tuesday but returned a generic unknown. The next change identifies
the missing slot and quotes the selected source's available detail.

`reporter-missing-slot-v1`: 20/20 releases with speakers reversed. The
selected reporter's time was unknown, the chapel was retained and the other
reporter's Tuesday stayed separate. A fully named Friday report completed
the account. A graph probe replacing it with “She says it is on Friday.”
failed to bind the event and speaker together; the single-reporter control
even confirmed “it” with an empty subject key.

`reporter-pronoun-supply-v1`: 44/44 released turns. After weather, the
missing Friday report was grounded to the selected speaker's concert.
After Laura's competing report, the graph requested speaker and event,
left Friday unassigned and retained the other speaker's Tuesday. A separate
follow-up probe showed “Olivia, the concert.” did not resolve that request.

`reporter-schedule-selection-v1`: 19/19 releases (10 before checkpoint and
three branches of three turns). Accepting Olivia assigned Friday; assigning
Emma requested an explicit correction; cancellation left the report open
to neither. Emma retained Tuesday throughout. A separate extension found
“Friday, not Monday” admitted a second current day despite Emma's Tuesday.

`schedule-role-order-v1`: `speaker:1–10` passed. `event:1` timed out on
the initial POST (15s); `schedule-role-order-tail-v1` retries only the 26
uncaptured turns from the identical candidate with a 90s POST timeout.
Separate graph probe: “Actually, Laura.” with no prior Laura account left
Olivia selected and a subsequent event fragment incorrectly assigned Friday
to Olivia. An unmatched explicit repair must withdraw that pending binding.

`schedule-role-order-tail-v1`: 26/26 retry releases, giving 36/36 across
the same candidate with the original POST timeout retained. Event first and
speaker first both bound Friday to Olivia's concert; a single name sufficed
where just one event fit. Cancellation left all three date slots unknown.

`schedule-role-repair-v1`: 20/20 releases. Both “Actually, Emma.” and
“I meant the recital.” changed the intended role across an aside. Friday
was recalled only for the corrected pair. Separate probe: repeating Emma's
Tuesday report during disambiguation incorrectly elicited a correction
request because the existing-slot check ignored value equality.

`schedule-wrong-prior-v1`: 16/16 releases. Using Olivia's date or place as
Emma's prior elicited a mismatch and preserved Emma's account. A correctly
restated edit changed only Emma's current value and retained her original.
Short “Replace Tuesday.” was not understood in a separate graph probe.

`schedule-short-replacement-v1`: 25/27. `place:6` and `place:7` said “the
concert is the garden in the park.” The rejected garden was also parsed as
an object, contaminating both confirmation and recall. Date replacement,
cancellation, the other speaker and original values met expectations.

`schedule-confirmation-v1`: 16/16 releases. Resolving a repeat of Emma's
Tuesday or hall confirmed the existing value; a conflicting report required
explicit correction. A separate probe found repeated fully named statements
still generated duplicate current answers without any clarification step.

`schedule-repeat-evidence-v1`: 14/16. `When:3` and `Where:3` duplicated
the confirmation even though recall and revision were correct. The second
evidence node used the Agent's `situation_turn` edge type, giving the release
rule two matches for the same turn. Use `evidence_turn` for provenance and
check confirmation multiplicity independently of stored claim count.

`schedule-repeat-evidence-v2`: 16/16. Only `When:3` and `Where:3` changed,
each now confirming once. The other 14 turns matched exactly. A separate
location probe showed the same mismatch as dates: a question about Nora's
hall elicited her park report, even though only Emma mentioned the hall.

The scoped 158-test run passed on the short-replacement build, before
exact-report reinforcement. A separate uncertainty probe found “Emma says
the concert might be on Friday” rendered as “the concert be on Friday” in
both confirmation and recall. The missing auxiliary erased the distinction
between a tentative date and a definite report.

`schedule-modality-v1`: 18/18 releases. “Might”, “might not” and “could”
survived confirmation, recall and the separate Tuesday → Wednesday edit.
A polar follow-up exposed a different defect: “Does Nora say the concert
is on Friday?” returned her Tuesday report without answering the Friday
question. The date and reporter must both match.

`schedule-date-source-v1`: 20/20 against the frozen expectations with
reversed speakers. Named mismatches were rejected, Tuesday was attributed
but not independently verified, and Friday remained tentative. Both turn
9 replies treated a superseded Tuesday as simply absent. The gate checked
that Tuesday was not current, not whether its history was explained.

`schedule-polar-repair-v1`: 19/19 releases. The rejected garden is absent
from both corrected replies. Friday stayed tentative for both “might” and
“might not”; Saturday had no matching account. A separate location probe
found that matching the place noun alone confused inside and outside the
same hall. The single-slot check now requires the complete folded phrase;
paraphrase equivalence is not established.

`schedule-location-source-v1`: 14/14 releases. Swapping inside/outside
preserved the named reporter, location relation and modal qualifier. A
separate two-edit probe found the one-edge history check explained Friday
but missed Tuesday after Tuesday → Friday → Sunday.

`schedule-superseded-slot-v1`: 16/16 releases for single-step date and
location edits. After a weather aside, Emma's former value was distinguished
from Nora's still-current one. A separate joint query listed Emma's Tuesday
and Nora's hall without identifying that neither report contained both.

`schedule-lineage-v1`: 16/16 releases across date and place revision
chains. The first and current values remained attributable after two edits;
reinstating the original value restored a current-only answer. Joint reports
exposed a separate loss: changing the date erased the venue. In the ambiguity
control the parser attached “on Tuesday” to “garden” and classified the
venue as temporal, hiding a second candidate for the correction.

`schedule-joint-edit-v1`: 16/16 releases across an interrupted checkpoint
and hall, garden and cancellation branches. Only the selected report moved
to Friday. Reversing the roles in a separate probe, “On Friday.” selected
a report but “On Sunday.” received no retry. The next transfer check uses
the existing person-choice evidence with reversed date orders, no new
date-specific feedback and a disconnected-evidence control.

`schedule-position-transfer-v1`: 33/33 releases. After a rejected Sunday
and weather aside, “the latter” moved Friday in forward order and Tuesday
in reverse; “the former” moved Tuesday in forward order. Without the four
admitted examples the graph re-asked, then accepted explicit Friday. The
report-selection path is engineered; only the phrase-to-position mapping
was acquired. Next check: restart after the reversed offer, withdraw the
latter examples only, verify former still works, then restore the edges.

`schedule-position-withdrawal-v1`: 15/15 releases. After the Friday–Tuesday
offer and restart, removing only the two second-position feedback edges
made “the latter” request clarification. Explicit Tuesday worked and “the
former” still selected Friday. Restoring the edges recovered Tuesday for
“the latter”. This tests loss of evidence, not contradictory evidence.
`schedule-position-contradiction-v1` adds one conflicting selection for the
same phrase and ordering on a disposable restored copy. Require a retry,
both venues unchanged, the other mapping retained, and recovery on removal.

`schedule-position-contradiction-v1`: 9/9 releases. The conflicting
example blocked “the latter” and both venues stayed unchanged. “The former”
still selected Friday. Removing the conflicting edge restored Tuesday for
“the latter”. This is selective use of admitted evidence, not autonomous
judgment of which conflicting example to trust.

`schedule-joint-report-v1`: 16/16 releases. Both speaker orders separated
partial evidence from a single joint report. The follow-up “Where does
Emma say the concert is on Tuesday?” still listed Friday's venue as well;
the polar check did not constrain open questions.

`schedule-field-lookup-v1`: 12/14 releases. `Emma:6` and `Nora:6` both
returned “The location is the garden.” for Sunday, despite only Tuesday
and Friday reports. A `conversation_reply` release-level repro confirmed
the prior-notice lookup displaced the graph's correctly scoped unknown.

`schedule-field-lookup-v2`: 14/14 releases, with only `Emma:6` and `Nora:6`
changed to the named Sunday unknown. A release-level extension then found
that an unknown speaker without a date or an unknown event could still
inherit the previous report's venue. These are separate negative controls.

`schedule-unmatched-release-v1`: 12/12 releases. Unknown speaker and
unknown event both yielded a scoped absence, then the newly named report
was retrieved without changing Emma's Friday venue. The 177-test scoped
suite passed on the build before these extra controls. A separate graph
probe found that “And on Friday?” lost the speaker and event after a dated
location lookup. The follow-up must also work after a missing date.

`schedule-day-fragment-v1`: 24/24 releases. Both speaker orders retained
event and source through a weather aside, a missing Sunday and a subsequent
date fragment. A separate probe lost the date and speaker on an event
fragment (“And the recital?”), motivating single-field substitution.

Restart interruption: `context-grounding-499-v1` retained 284 releases
from 44 complete scenarios. The two changed rows were the required pair
clarification (`interrupted-item-choice-v2-newer:10`) and `panel-13:2`
(Asha leads by 6; total 10; Cora=2, Asha=8). The earlier and resumed
graphs both retained [0,0,1,1]. This is partial evidence on an older build.
`schedule-alternating-focus-v1`, `schedule-three-field-v1` and
`schedule-venue-fragment-v1` retained 13, 12 and 4 turns respectively.
Recovery uses each original checkpoint, compares partial prefixes exactly
and writes separate transcripts under `restart-recovery/`.

`schedule-refreshed-claim-v1` (isolated): after a Tuesday venue lookup,
stating Friday's venue blocked “And on Friday?” even for the same event
and speaker. A correction also blocked “And Friday?”. Check whether
preserving the lookup across same-account updates retrieves the corrected
venue while keeping Tuesday intact.

The pre-update scoped run passed 181 tests and failed
`tests/test_situation_source_revision_migrated.py::test_retrieval_preserves_qualified_subject_and_rejects_absent_objects`:
the named absence for Nora's gold key did not contain “don't know”. The
test now requires the exact named absence, retains the separate bicycle
unknown and excludes all three recorded locations. Eight focused checks
passed including the same-account update and correction. The generated
seed matches the isolated `schedule-refreshed-claim-v1` seed byte for byte.

`schedule-refreshed-claim-v1`: 14/14 releases. Both speakers' independent
dialogues returned garden before the correction, park after it and hall
when returning to Tuesday. A different speaker intervening with a competing
Friday venue still caused “And on Friday?” to return a generic unknown.
`schedule-competing-fragment-v1` tests both attributed venues, followed by
explicit speaker refocusing and a missing Tuesday control in both orders.
The two scoped files passed 183 tests on the refreshed-claim build, before
the competing-source change. The inverse probe changes the venue and asks
for the date, using a rehearsal and a different pair of reporters.

`schedule-competing-fragment-v1`: 16/16 releases. Both Friday venues were
attributed correctly in both speaker orders. A named speaker restored a
single account and the missing Tuesday did not borrow the other venue.
“Do they agree?” after the paired reply still gave a generic unknown.

Restart recovery: `schedule-venue-fragment-v1` 20/20, `schedule-three-field-v1`
24/24 and `schedule-alternating-focus-v1` 20/20. Partial prefixes matched
exactly. Reversing the names reversed the attributions with no other changes.
These are separate snapshots. A new probe after the two Friday accounts
returned all three claims, including Tuesday, for “Who said it was in the park?”

`schedule-competing-venue-v1`: 18/18 releases. In both speaker orders,
the weather aside preserved the garden lookup, the two rehearsal dates
remained attributed, and the missing hall answer did not borrow a date.
Moving the aside between the paired answer and “Do they agree?” exposed
a separate failure: the comparison depended on the immediately prior turn.

`schedule-cited-agreement-v1`: 21/21 releases. Same venue, inside versus
outside and different dates all yielded the expected comparison and retained
the named follow-up. Changing Maya's Sunday to Ben's Friday then asking
“Do they agree now?” failed separately: the cited version was superseded.

`schedule-who-said-v1`: 20/20 released turns across both speaker orders.
The park and Tuesday questions retrieved only the matching reporter. After
the move, asking about the park returned that speaker's earlier park and
current studio report; asking about the studio returned only the current
report. This did not test two reporters initially stating the same venue.

Revision comparison probe: a later correction appended a third evidence
edge to the already answered two-report lookup. Guarding answer creation
after emission preserves the original citations. New comparisons follow
`situation_supersedes` to the current versions, with the original set
checked unchanged through three corrections in the focused test.

The first `schedule-group-agreement-v1` attempt released the nine unanimous
turns correctly, then timed out on `split:1` before recording a reply.
`schedule-revised-agreement-v1` timed out during boot and the 499 replay
retained 315 turns before a boot timeout at `panel-40`. Recovery serialized
the remaining scenarios. In a separate shared-history probe, both speakers
reported the park before Nora revised to the studio. “Who said ...?” dropped
Nora because Emma's matching current report took precedence over all history.

The two scoped files passed 190 tests on the revision-comparison build.
`schedule-shared-history-v1` was a graph probe only. The v2 build also
excludes a lone superseded report from present-tense “Who says ...?”. Six
focused checks passed. The 22-turn `schedule-shared-history-v2` gate swaps
speaker order and checks one revision, two revisions, and reinstatement.

`schedule-shared-history-v2`: 22/22 releases. Both orders distinguished
current from historical reporters through two revisions and reinstatement.
A mixed-domain probe found that “Do Ben and Maya agree about the rehearsal?”
after a flute loan was split at the coordinated subject, losing Ben from
the question. A named pair should recover just their reports from the
relevant lookup, even when a third speaker was cited.

Preserving the coordinated subject alone released only Ben's account.
Restricting the comparison to a prior lookup then failed before any summary
had been requested. Explicit names now scope current attributed schedule
reports directly. Seven focused checks passed. `schedule-named-return-v1`
tests missing evidence, switching pairs across a flute loan, correcting
one report, comparing again and returning to the borrower in both orders.

`schedule-named-return-v1`: 22/22 releases. Pair selection, the missing
speaker, revised agreement and the borrower all survived the topic changes.
Replacing the repeated names after a correction with “Do they agree now?”
elicited “Do you mean Ben or Maya?”: the resolver treated the group as a
choice of one person. The next check requires collective reference without
leaving a pending clarification behind.

`schedule-plural-revision-v1`: 18/20. Both comparisons tracked the named
pair through the date and venue edits. `Ben:10` and `Maya:10` repeated the
earlier date correction in addition to the garden-to-park change. Compare
the evidence actually used at the two checkpoints of the same lookup.

`schedule-plural-revision-v2`: 24/24 releases. Turns 1–9 in each order
matched v1 exactly; turn 10 isolated the venue edit, 11 repeated the
verdict at 9, and 12 reported unchanged evidence. A separate loan probe
found that revising the borrower then asking “Do they agree now?” still
prompted a choice between the reporters instead of comparing both.

Phase 5 transfer probe: “Do Ben and Maya agree about the flute?” produced
“I have no schedule report ...” despite two attributed loans. Named comparison
now uses the item and participant roles already used for transfer retrieval.
Five focused checks passed. A direct probe distinguished a missing lender
from a shared borrower and kept a gift separate. This is engineered role
comparison, not learned transfer. `plural-session-restart-v1` independently
tests the preceding build with host-selected sessions A/B/A/B and the same
speakers and rehearsal in both sessions, with distinct dates and venues.

`transfer-named-agreement-v1`: 20/20 releases across both reporter orders.
The named pair excluded a third reporter, revised the borrower, distinguished
a loan from a gift and did not infer Emma's omitted lender. Dating the loan
exposed an omission: both dates were quoted but only the people compared.
The temporal comparison can be reused; the spatial comparison cannot be
applied blindly because “from Julia” occupies a place field in this parse.

`transfer-plural-restart-v1`: 11/11 releases. The resumed comparison
named David and Helen, and “What changed?” isolated Maya's David-to-Helen
edit without Peter. Both individual recalls were correct. A dated probe
then left both Peter and David current and released no acknowledgement
when a recipient correction omitted the original Friday.

`transfer-dated-agreement-v1`: 14/14 releases. Both speaker orders
distinguished the dates before correction, agreed on Friday afterwards,
and omitted the time verdict when Nora's report was undated. No lender
was interpreted as a venue. Next check: selecting a dated transfer without
restating the complete correction.

`transfer-date-selection-v1`: 24/24 releases. An unmatched Monday prompted
another offer. After the aside, explicit Sunday or learned “the latter”
in Sunday–Friday order changed only the selected loan. Cancellation left
both intact. A wrong-prior probe (“Helen, not Peter” when Maya reported
David) admitted Helen as an additional borrower without a response.

`transfer-rejected-prior-v1`: 14/14 releases. A wrong name or date left
Maya's Friday account intact, a fully restated correction changed David
to Helen, and Ben's Sunday account stayed independent. In a shorter probe,
“Replace David.” after the rejected name did not resolve the correction.

`transfer-short-repair-v1`: 17/17 released turns. Immediate yes and the
explicit “Replace David.” after a weather aside selected Helen for Friday;
no and cancellation kept David. This change postdates the frozen 201-test
candidate in `phase5-grounding-499-v2`.

`transfer-item-focus-v1`: 22/22 releases. Both speaker orders retained
Friday and the borrower role when switching instruments after a weather
aside, retrieved the other reporter's violin borrower, then switched from
Julia to Grace when the requested role was lender. `transfer-absent-account-v1`
tests an edit made before the target speaker has supplied any account;
supplying the original must not silently apply the rejected edit.

`transfer-absent-account-v1`: 16/16 releases across both orders. The first
edit requested the missing report, the original was recalled as David on
Sunday until the edit was repeated, and Friday remained independent.
The two scoped test files passed 201 tests on this build.

Serialized recovery results: `schedule-group-agreement-v1` 18/18; the
split case did not imply all three disagreed. `schedule-revised-agreement-v1`
18/20: `Ben:8` and `Maya:8` appended a choice of speaker to a correct
comparison. Replay the same cases against the collective-reference repair.

`schedule-revised-agreement-v2`: 20/20 released turns. Only `Ben:8` and
`Maya:8` changed, removing the extra speaker choice after the comparison.
Separately, the negative control for delayed “Yes.” kept the borrower
unchanged but produced no response. Require the exact proposal again and
test opposite fresh replies to rule out acting on the delayed answer.

`transfer-delayed-repair-v1`: 12/12 releases. Delayed no then immediate
yes selected Helen; delayed yes then immediate no kept David. Both retries
named Maya, Friday and the two borrowers. `transfer-repair-rollback-v1`
compares the first branch across four disposable checkpoint replacements.
Another probe left the original flute loan unchanged after a newer violin
repair, but “Replace David.” then produced no reply. The displaced offer
must not silently reopen.

`transfer-displaced-repair-v1` checks an explicit name after a newer
proposal. When the name belongs only to the displaced offer, request the
full correction. When both offers name David, only the newer live one may
change. Eleven focused tests passed including delayed and quoted replies;
the 15-turn daemon check is separate from the frozen integrated replay.

`transfer-displaced-repair-v1`: 15/15 releases. A displaced David elicited
a closed-offer explanation; two offers naming David changed only the violin.
The refusal “No, I meant Rachel.” in a separate probe got no response and
left Helen available for a later confirmation. A new name alone does not
specify which side of the replacement it belongs to.

`transfer-quoted-refusal-v1`: 16/16 releases. Reported refusal and quoted
assent preserved the offer, while direct refusal closed it. The follow-up
“Rachel should replace David.” had been ingested as a separate proposition
without a reply. `transfer-restated-direction-v1` checks both word orders
and their reversals against the prior loan. Ten focused checks passed.

`transfer-restated-direction-v1`: 20/20 releases. Both active and imperative
forms changed David to Rachel, while reversing either kept David. A weather
aside between the clarification and the two-name response exposed an
adjacency restriction. Test continuity alongside cancellation and supersession.

`transfer-restatement-context-v1`: 18/18 releases. A weather aside allowed
the two-name reply, cancellation retained David, and supersession retained
Nora. A graph audit then found a divergence invisible in the transcript:
the current proposition named Rachel, but its `expresses_role` recipient
still pointed to Helen on the original draft. Verify the replacement role
and its confirming message separately from the surface.

Ten focused checks passed after linking the corrected role to its confirming
turn. `transfer-role-restart-v1` tests the original David, proposed Helen
and confirmed Rachel across a daemon save. An independent audit also found
that a carried Friday was present in the claim but absent from the role
edges. The subsequent build links carried time and place roles to the prior
role with `inherited_from_role`, retaining the original message. Eight
focused checks passed including two successive edits each for loan time
and rehearsal venue. The restart snapshot predates that second change.

`transfer-role-restart-v1`: 9/9 released turns. The resumed graph retained
David on the prior claim, Helen only as the rejected draft recipient and
Rachel on the current claim and recipient role. The role linked back to
the current claim and its message matched confirmation turn 5. After restart
the daemon recalled Rachel, original David, the change and Julia as lender.

The carried-role build passed 227 checks (the two situation suites and
`test_qwen_panel_failure_taxonomy.py`, two warnings). `mixed-role-lineage-v1`
interleaves borrower and rehearsal corrections before restart. The graph
gate requires three versions per role with the original message retained;
the dialogue gate separately checks current, original and changed values.

`mixed-role-lineage-v1`: 12/12 releases. After restart the loan's Friday
roles linked 5→3→1 and rehearsal garden roles 6→4→2, each retaining the
original message. A new probe returned both David and Helen for “Who
borrowed the flute before Helen?” A correction establishes report order,
not successive actual loans.

`transfer-named-before-v1`: 18/18 releases. In each order the graph
identified the direct predecessor, distinguished no predecessor from an
ambiguous name, and answered a fully restated source-specific question.
Short replies “Maya.” and “On Friday.” to the clarification were silent.

`transfer-history-fragment-v1`: 28/28 releases including the short speaker
and date replies after an aside, Ben's missing history and cancellation.
An unmatched date and a shared date still elicited silence. The next build
keeps the matching evidence IDs after a partial selection and asks for the
remaining distinction. Six focused checks passed; `transfer-history-narrow-v1`
tests both selection orders and attempts to switch to an excluded report.

`transfer-history-narrow-v1`: 20/20 releases. Both orders retained the
first constraint across a conflicting reply and recovered David as the
earlier name and Helen as current. A combined “Maya on Friday.” was silent.
Eight focused checks passed after matching both constraints against one
offered version. `transfer-history-pair-v1` checks both word orders, a
nonexistent speaker/date pairing and a report without a predecessor.

`transfer-history-pair-v1`: 24/24 releases. Both orders selected Maya's
Friday history; Ben on Sunday was rejected despite both details occurring
separately. Ben on Friday had no predecessor. `transfer-history-cross-kind-v1`
reuses the same frozen candidate with a camera loan and gift that share
both reporters, dates, sender and current recipient but differ in prior
recipient. Reverse the order of the accounts to check for recency bias.

An answered rehearsal question between “Which report?” and “Maya.”
blocked the outstanding flute-history selection. The history rule now
checks for a competing clarification or same-topic query rather than any
later question. The older pending record must remain unselected after a
newer offer resolves. This guard alone does not provide a reply to a
standalone name once all applicable offers have closed.

`transfer-history-detour-v1`: 16/16 releases after an answered rehearsal
question. `transfer-history-cross-kind-v1`: 24/24 releases in both orders;
the previous gift recipient was Alice, the previous borrower Grace, and
both current accounts named Daniel. After selecting Maya, “And Ben?” lost
the historical question and “What about Ben?” gave his current report.
Resolve the selected question before ordinary transfer context. Six scoped
checks passed; `transfer-history-switch-v1` checks both forms and a return
to the current account after switching back to Maya.

`transfer-history-switch-v1`: 20/20 releases. Both “And Ben?” and
“What about Ben?” returned Ben's missing predecessor, “And Maya?” recalled
David on Friday, and a current question retrieved Ben's Helen on Sunday.
This checks a history question resolved by selecting a report, not every
possible historical follow-up.

Naming Maya directly in the original question bypassed the selection
edge. “And Ben?” returned an unscoped unknown and “What about Maya?”
returned the current account. The direct path now anchors an unambiguous
version, allowing a speaker substitution while retaining the other query
constraints. Five focused tests passed. `transfer-direct-history-switch-v1`
checks distinct prior borrowers in both speaker orders. The wider suite
started before this edit and cannot certify this snapshot.

`transfer-direct-history-switch-v1`: 16/16 releases, including the return
to current Helen after switching between prior David and Grace. Adding
“on Friday” exposed an incorrect current Sunday answer for the second
speaker. Four focused tests passed after keeping the question attached
on a miss. `transfer-dated-history-switch-v1` checks the missing Friday
report, return to the first speaker and explicit removal of the date.

`transfer-dated-history-switch-v1`: 18/18 releases. In both orders the
Friday miss preserved the question; removing Friday explicitly allowed
the Sunday history. With two matching dates for Ben, “What about Ben?”
instead listed current reports and “On Sunday.” was silent. Seven focused
checks passed after separating the reporter-switch scope from the dates
offered for Ben. `transfer-history-switch-choice-v1` checks both dates,
the rejection of Maya's Friday and the return to Maya.

The three-file scoped run launched at the 158-rule revision passed 238
tests (two warnings). The working manifests changed during that run, so
it is not evidence for one fixed revision. `history-161-scoped-v1` copies
the tests and checks the source digests against the 161-rule daemon
snapshot before running the same three suites.

After “What about Ben?” found no Friday history, “And on Sunday?” lost
Ben. The next build retains the requested speaker even on a miss and
stores a changed day on the follow-up turn, leaving the original query
intact. Eight focused checks passed. `transfer-history-alternating-v1`
tests both speaker orders across two misses, two date changes and a
return to current recall. This build also has 161 rules but different
bodies from `history-161-scoped-v1`; identify it by the source digests.

`transfer-history-switch-choice-v1`: **18/20** despite 20 completed turns.
`Monday:10` and `Sunday:10` each repeated the entire Maya answer twice.
Both the clarification and selection linked the same history question;
only the latest such link should supply context. Six focused tests passed
with a single-fragment assertion. The v2 replay freezes turns 1–9 exactly
and requires turn 10 to equal the single earlier reply from turn 6.

`transfer-history-alternating-v1`: 20/20 releases. Both orders retained
the speaker across a date change and the date across a speaker change.
“How do you know?” after a historical answer was silent. The next build
links the answer turn to the direct predecessor and selected version, and
the explanation to that answer. Six focused tests passed. The 15-turn
`transfer-history-explain-v1` checks David→Helen despite a later Rachel
revision and a competing Ben report, then asks for current recall.

Recovery boundary: `phase5-grounding-499-v2` stopped at clone readiness
for `timed-offer-v1-shared`. All 490 saved rows matched the recovered v1
reference exactly, including 86/91 former fallback targets. Learning was
`[0,0,1,1]` before and after restart. `transfer-history-switch-choice-v2`
saved Sunday; Monday timed out on POST with zero rows. Both explanation
scenarios were uncaptured after a readiness timeout. Resume these four
scenarios serially from the corresponding frozen checkpoints; preserve
the empty temporary file and completed transcripts.

`history-161-scoped-v1`: 242 passed, two warnings on the frozen earlier
snapshot. This predates the single-fragment guard and history explanations.
An independent probe after selecting Ben's report without a predecessor
found “How do you know?” silent and “And Maya?” ungrounded. Five focused
checks passed after tying the absence explanation to Ben's selected
version and keeping the originating question accessible across the
explanation. `transfer-history-missing-reason-v1` is frozen for serial
daemon evaluation after recovery (nine turns each for a loan and a gift).

Serial recovery completed. `phase5-grounding-499-v2` candidate
`6ed10505e8d3bfc6431c7c36a71a20c2b195bc3f0e00ac2037b1463f5a8aa881`
matched all 499 recovered v1 rows exactly, including 91 former fallback
targets, with `[0,0,1,1]` before and after restart. This is replay
agreement on an older build, not a new semantic score. Both 10-turn
`transfer-history-switch-choice-v2` transcripts matched their corrected
expectations exactly. `transfer-history-explain-v1` passed 15/15: direct
and clarified answers explained David→Helen and recalled current Rachel.

`transfer-history-missing-reason-v1`: 18/18 releases. For both loan and
gift, Ben's Sunday report supported no earlier named recipient, without
excluding an earlier event. Switching to Maya explained the Friday
David→Helen correction and returning to Ben preserved the missing history.
`phase5-grounding-499-v3` uses this frozen source snapshot with the four
approved examples for the restart and integrated replay.

A missing requested date differs from a known report with no predecessor.
After a Friday miss, “How do you know?” was silent and “And on Sunday?”
lost Ben. The 166-rule build links an alternative only when exactly one
other dated version fits all remaining constraints. Five focused checks
passed, including refusal to pick among two dates. `transfer-history-date-reason-v1`
checks 19 releases, including continuation after the explanation. This
change postdates the frozen 499-v3 candidate.

`transfer-history-date-reason-v1`: 19/19 releases. The explanation cited
Sunday only in the unique case; both dialogues continued to Grace on
Sunday and rejected Maya on Sunday. In a new probe “Which days did Ben
mention?” got a generic unknown. The date list now uses the evidence IDs
retained on the miss, with one label per day in report order.

`transfer-history-date-list-v1`: 21/21 releases. One or two dates were
listed correctly and the historical lookup resumed on Sunday. Seven
focused checks passed after connecting the rendered date order to learned
positions, including reversed presentations and a withheld mapping.
`transfer-history-date-learning-v1` uses the four admitted examples and
tests former/latter, reversed order, and an unknown phrase followed by an
explicit date. The selection gate requires exactly two unambiguous reports.

An intervening weather statement made the learned position silent. The
date-list rules now allow an unrelated statement, while cancellation,
a new transfer or a completed selection closes the old list. A learned
reply after closure requests a restatement. Seven focused checks passed;
`transfer-history-date-interrupt-v1` freezes four nine-turn cases for
serial daemon replay after the initial date-learning evaluation.

`transfer-history-date-learning-v1`: 37/37 releases. Reversing the listed
days changed “the latter” from David on Monday to Grace on Sunday.
“The former” selected Grace from Sunday then Monday. Untrained “the dax”
elicited a date request and “On Monday” retrieved David. This demonstrates
transfer of the admitted positional mappings to these two-date lists.

The interruption guard initially closed the date list for any new
transfer, including a violin loan unrelated to the flute. Reuse the
transfer matcher with the listed reporter, preserving item and kind while
allowing a new day. Ten focused checks passed. `transfer-history-date-scope-v1`
freezes four 11-turn contrasts: change item, transfer kind, reporter or
only the date. Only the last should close the list. Check current Monday
recall separately after each positional reply.

`transfer-history-date-interrupt-v1`: 36/36 releases on the earlier guard.
After the weather aside, “the latter” retrieved David on Monday. After
cancellation, an additional matching Wednesday loan, or a prior Sunday
selection, the daemon requested a fresh question instead. This does not
test unrelated transfers; those are the separate scope contrasts above.

`transfer-history-date-scope-v1`: 44/44 releases. A violin loan, flute
gift or Nora's loan retained the pair; Ben's new flute loan closed it.
All four current lookups returned Helen on Monday. An unrelated answered
question still erased the pair. Twelve scoped checks passed after allowing
a single grounded answer on a different topic. `transfer-history-date-detour-v1`
contrasts that detour with a new Laura/Emma choice in 25 turns.

`transfer-history-date-detour-v1`: **23/25**. Both selections and final
recalls were correct, but `pair:9` and `pair:10` returned explicit errors.
The claims were stored and queried correctly; the confirmation rule only
handled “is”, not “opens”. V2 requires exact agreement elsewhere and
attributed Tuesday and Thursday confirmations at those two turns.

Eighteen focused checks passed on the confirmation build. A subsequent
probe lost London when correcting the train's arrival day. The next build
extends exact report-slot matching to simple unqualified event predicates.
Eight focused checks passed: a jointly reported location carries its
original message, a separate London statement is not fused into the date,
and Ben's York is excluded. A separate parse gap remains: in “Maya says
the train leaves on Sunday” the parser labels train as a compound and
the resulting claim has no subject. The confirmation rule requires one.

`transfer-history-date-detour-v2`: 25/25 exact against the corrected
expectations (12 single, 13 pair). The following build recovers a missing
subject from the adjacent determiner and compound span attached to a
subjectless finite complement. Nine focused checks passed, including
train, bus and red train, with the subject role linked to the message.
`schedule-motion-events-v1` tests the three subjects across arrival and
departure, a second reporter, an arrival correction and separate recall.

`schedule-motion-events-v1`: 24/24 releases. A mixed red/blue probe then
lost “And the blue one?” and answered “When does it leave?” with the red
train's departure. Seven focused checks passed after binding the selected
subject across the predicate change. The parser reads “blue train leaves”
as a noun phrase without a draft; ask for a rephrase, then ground “will
leave”. `schedule-qualified-sibling-v1` tests both known and absent blue
departures. The clarification is not direct understanding of this misparse.

`schedule-qualified-sibling-v1`: 16/16 releases including the rephrase
and the unknown departure. Switching back via “And the red one?” after
“When does it leave?” lost the reporter because the pronoun query had no
explicit source. Use its single cited answer's attribution. Four focused
checks passed. `schedule-sibling-return-v1` tests the switch in train and
bus accounts with Ben's conflicting departure and a final explicit lookup.

`schedule-sibling-return-v1`: **21/22**. `bus:11` returned an unknown;
“leaves” was tagged as noun `leaf` despite having a grammatical subject.
The graph now checks a regular third-person form against a verb attested
for that subject and speaker. Seven focused tests passed, including the
absent blue account. V2 freezes all replies except `bus:11` (Ben Thursday).

`schedule-sibling-return-v2`: 22/22 exact, including “Ben says the red
bus will leave on Thursday.” The 21 previously correct replies were
identical. `schedule-173-scoped-v1` uses this snapshot's source digests
and isolated copies of the two situation suites and panel taxonomy tests.

An intervening weather statement made “When does it leave?” silent after
selecting the blue train. The initial guard fix passed weather but still
left the new ferry departure unanswered. A unique intervening report of
the requested event now supplies the subject and a `resolved_from_event`
link. Seven scoped tests passed, then the three interruption cases passed
after adding that link. `schedule-sibling-interruption-v1` checks 26 turns
across known, missing, and displaced blue-train focus. The 173-rule suite
predates this change.

`schedule-sibling-interruption-v1`: 26/26 releases. Weather preserved
the blue train (Wednesday or unknown); a new ferry departure supplied
Monday. Two intervening departures instead produced silence. Seven focused
checks passed after offering the distinct subjects in report order and
binding the selection to offered evidence IDs. `schedule-competing-departures-v1`
checks explicit ferry and coach replies and return to the red train.

Removing the train preamble left both “When does it leave?” and “The
ferry.” silent. The offer now considers session reports before the first
question and new reports since a prior query. Seven scoped checks passed;
after binding “And the coach?” to the resolved offer, four focused checks
passed. `schedule-direct-departures-v1` freezes both orders for a ten-turn
daemon replay after the competing-departures run.

`schedule-173-scoped-v1`: 271 passed, two warnings. `schedule-competing-departures-v1`:
22/22 releases, including distinct ferry/coach selections and return to
the red train. The direct version handled one switch but “And the ferry?”
after “And the coach?” lost the question. Reuse the original offer link
on each consecutive switch, checking its offered reports remain current.

`schedule-direct-departures-v1`: 10/10 releases. Reversing the reports
reversed the clarification order; selecting the ferry and then asking
about the coach gave Monday and Thursday in both runs. Four focused checks
passed on the repeated-switch build. `schedule-departure-restart-v1` saves
the pending coach/ferry offer and checks learned selection and three
subsequent switches on a resumed daemon.

`schedule-departure-restart-v1`: 7/7 releases. The saved pending offer
retained coach/ferry order and both evidence IDs; the four admitted
examples retained `[0,0,1,1]`. “The latter” selected Monday and the
following switches gave Thursday, Monday, Thursday. A corrected departure
then exposed an exact-ID-only lookup. Five focused checks passed after
following `situation_supersedes` and binding the answer to that version.
`schedule-departure-lineage-v1` tests two edits plus independent reports
from both the original and another speaker in reversed subject orders.

Changing the predicate after “And the coach?” exposed a false answer:
“When does it arrive?” returned the ferry's Friday because only the ferry
had arrival evidence. Both direct and switched selections now reuse the
qualified-subject reference link. Eight focused tests passed, including
the query's resolved subject when the arrival is unknown. The 24-turn
`schedule-departure-arrival-v1` is frozen for serial daemon replay after
the lineage evaluation.

`schedule-departure-lineage-v1`: 20/20 releases. In both subject orders,
the follow-up retrieved Tuesday via Thursday→Wednesday→Tuesday rather
than Ben's Friday or Maya's independent Saturday. The other subject
retained Monday. The departure-to-arrival replay uses the subsequent build.

`schedule-departure-arrival-v1`: 24/24 releases. A second pronoun after
unknown coach arrival time then incorrectly retrieved the ferry's York
location. Carry the selected subject independently of answer evidence.
Eight focused checks passed; `schedule-missing-continuity-v1` adds the
arrival location and return to departure to all three dialogues.

Supplying “Maya says it arrives in London on Saturday” after an unknown
coach arrival stored an empty subject and later recalled the ferry. The
new rule binds the matching report to the selected subject, keeping the
new message and reporter as evidence and tracing the role to the query.
Eight focused checks passed, then five after excluding duplicate refocus.
`schedule-learn-missing-arrival-v1` freezes two ten-turn dialogues with
the same or a different reporter supplying the missing arrival.

`schedule-missing-continuity-v1`: 30/30 releases. Both unknowns retained
the coach, followed by Thursday departure and explicit Friday ferry recall.
The two unknown replies were indistinguishable. The subsequent build names
the selected subject and missing property (“when” versus “where”) for simple
event questions. Eight focused tests passed including subsequent grounding.

The immediate-fragment rule lost “On Saturday.” after a weather aside.
The 184-rule build allows completed unrelated statements, but asks for
the full statement if another arrival report immediately precedes the
fragment. Six focused tests passed, checking no claim was created on
either competing report. `schedule-short-arrival-detour-v1` freezes three
ten-turn cases for serial replay after `schedule-short-arrival-v1`.

`schedule-short-arrival-v1`: **24/26**. `time:12` and `place:12` were
empty HTTP error replies to the Maya-specific lookup. Both teaching orders
otherwise retained the speaker's own reports. Extend the scoped missing
answer and prior-notice precedence to attested timed event predicates.
Eight focused checks passed. V2 freezes the 24 other replies and requires
the explicit absence of Maya's coach arrival report at both turn 12s.
Run the prepared detour cases serially after this recovery.

`phase5-grounding-499-v3` (`c31c348a023aed0bb9484b80c75fd371c1bbb4a1d63afbd0b49c26a03ca69d8e`):
all 499 rows identical to recovered v1 including 91 former fallback targets,
no flagged errors, `[0,0,1,1]` before and after restart. This snapshot
predates the later event and date-list changes. `schedule-184-scoped-v1`
freezes the newer build. **`schedule-short-arrival-v2` still fails** at
`time:12` and `place:12` (empty error replies); the graph test alone did
not establish release. Capture a synthetic turn trace and checkpoint on
the frozen v2 candidate before making another arbitration change.

Independent graph probe: the Maya-specific answer existed locally, but
the following “When does it arrive?” was silent. Preserve the already
selected subject on an explicit same-subject source miss, without copying
that source into the next question. Six focused tests passed on the
185-rule build, including recall of the speaker's Saturday after Maya's
miss. This does not resolve the daemon's empty error at turn 12.

`schedule-short-arrival-trace-v1`: HTTP returned empty error for synthetic
turn 216543. Its trace already had the intended answer (216601); the saved
graph showed `reply_released`, a matching situation reply and an earlier
explicit error (216598). The HTTP read now defers an empty error only while
the turn is pending. The HTTP test passed for pending repair, terminal empty
error, surfaced error, no-response and completion. V3 reuses the v2 candidate
and expected rows with the daemon change isolated.

`schedule-short-arrival-v3`: **26/26 exact** on the unchanged v2 graph
checkpoint. Both turn 12s now released “I have no report from Maya about
when the coach arrives.” The other 24 replies were byte-identical. This
isolates the transport fix on this replay. The prepared detour evaluation
uses its original frozen pre-fix daemon and a different dialogue.

After the request to restate an ambiguous Saturday, a full first-person
report of a planned event was stored but silent. Extend the timed speaker
confirmation to explicit `will` with its stored time and optional location.
Ten focused checks passed, then the three fragment cases passed after a
wording change. `schedule-restated-arrival-v1` freezes 22 turns in both
subject orders for serial evaluation after the detour replay.

`schedule-184-scoped-v1`: 288 passed, two warnings. The 184-rule
snapshot predates the HTTP status repair, same-subject continuity after
a source miss and the scheduled-statement receipt. `phase5-grounding-499-v4`
is prepared against the frozen `schedule-restated-arrival-v1` sources to
test those changes together with the four admitted examples and restart.

`schedule-restated-arrival-v1`: 22/22 releases. Both subject orders
confirmed the restated Saturday arrival in London, recalled the user's
time and place, and retained Ben's separate Wednesday report. The
disposable `schedule-rollback-185-v1` compares all 11 coach rows across
replacement and restoration with the same frozen source and teacher-off
control. This candidate does not include v4's four choice examples.

`schedule-short-arrival-detour-v1`: 30/30 released turns. After weather,
Saturday grounded as the user's coach arrival. After Ben's coach or ferry
report, Saturday elicited a clarification, Ben retained Wednesday and
Maya's ferry retained Friday in York. This run ends before a restatement.

After recalling a speaker-supplied Saturday, “Actually, on Sunday, not
Saturday.” was silent. Short corrections now target the single cited
speaker fragment by evidence ID, retaining the superseded claim. Nine
focused checks passed; `schedule-short-revision-v1` checks date and place
revisions, a mismatched old date and an attributed report in 36 turns.
The 189-rule build postdates both the rollback and integrated v4 snapshots.

`schedule-short-revision-v1`: 36/36 releases. Saturday became Sunday and
London became Paris after recall; a rejected Friday and an attempt to
change Ben's report both left Saturday intact. Without intermediate recall
the correction was silent. The 193-rule build also follows the supplied
draft's link to the question. Four focused checks passed; the strengthened
chain check verified both direct predecessors, no claim on mismatch and no
retroactive citation on the unanswered question. `schedule-direct-revision-v1`
freezes two 11-turn dialogues testing consecutive date and place corrections
and separate recall of the current and original values.

`schedule-direct-revision-v1`: 22/22 released turns reviewed. The daemon
rejected Tuesday and Rome as mismatched old values, accepted Saturday →
Sunday → Friday and London → Paris → Berlin without intervening lookups,
then returned Friday and Berlin as current and Saturday and London as
original. These dialogues do not test competing reporters for arrival.

“When did I say the coach would arrive?” and its “originally” variant
both retrieved Ben's Tuesday when he was the only source. The 194-rule
build binds the subject of “say” to the interlocutor before matching the
embedded event. Five focused checks passed including missing, competing
and corrected first-person reports. `schedule-first-person-v1` freezes 14
turns covering date and location for serial daemon replay. A separate
probe of “before Friday” returned both earlier revisions; the phrasing
can refer to event time or report order, so this remains unresolved.

`schedule-first-person-v1`: 14/14 reviewed releases. Neither lookup
borrowed Ben's Tuesday in York; after the user supplied Saturday in
London, current and original recall returned the user's account and Ben's
remained separate. The unambiguous “before my last correction” returned
both older reports. The next build requires a direct link to the current
revision for that wording. Five focused tests passed, including the exact
Sunday citation. `schedule-last-correction-v1` tests current, previous
and original dates and locations over 24 turns.

`schedule-last-correction-v1`: 24/24 reviewed releases. Current, previous
and original were Friday/Sunday/Saturday and Berlin/Paris/London. Shortening
the next question to “And originally?” lost the event; “And now?” then
returned Maya's departure. The 195-rule build carries the speaker, event
and property across those perspective changes and looks up fresh evidence.
Five focused checks passed, including a weather interruption and separate
transfer and ambiguity controls. `schedule-perspective-v1` freezes 26 turns
for daemon verification of date and location follow-ups.

`schedule-perspective-v1`: 26/26 reviewed releases. “And originally?”
returned Saturday and London; after the clouds cleared, “And now?”
returned Friday and Berlin, not Maya's departure. `schedule-perspective-restart-v1`
uses the same frozen candidate and requires exact replay across a restart
between the weather statement and the final question in each dialogue.

`schedule-perspective-restart-v1`: all 26 rows exact, including both
post-restart “And now?” replies. Teacher disabled in all four saved graphs.
Next probe: “What about me?” lost the arrival question after switching to
Ben. The 196-rule build switches the source of a current first-person
event lookup, retaining subject and property. Seven focused checks passed,
then four after improving missing-source wording. `schedule-reporter-return-v1`
freezes 26 turns with and without Ben's coach report and a newer ferry report.

`schedule-reporter-return-v1`: 26/26 releases reviewed. Both time and
location switches returned Ben's York/Tuesday or an explicit missing coach
account, then the user's London/Saturday. Explicit ferry questions recovered
Paris/Friday in all four cases. These reports each supplied both properties;
the transcripts alone cannot establish selection between separate property
claims. `schedule-196-scoped-v1` freezes this build for the three-file suite.

Separate date and place messages exposed two silent location receipts.
The attributed and direct future confirmations now accept a place alone;
`will` without a calendar anchor does not set `scheduled`. Five focused
checks passed after that distinction was fixed, including six lookups
with exact source-message citations. `schedule-separate-fields-v1` freezes
20 turns in both field orders. This change postdates `schedule-196-scoped-v1`
despite the same rule count.

`schedule-separate-fields-v1`: 20/20 reviewed releases. Both teaching
orders kept each receipt and lookup to one supplied field. A complementary
partial report probe found that the user's London-only report elicited a
generic absence on time queries. The next build identifies the known field
and the gap without citing it as the answer. Five focused tests passed;
`schedule-partial-speaker-v1` checks both directions in 16 daemon turns.

`schedule-partial-speaker-v1`: 16/16 releases reviewed. Each speaker's
partial answer named only that speaker's known field. Supplying the missing
field as a fragment was still silent. The 198-rule build reuses the unique
first-person future report's subject and records new evidence on the
fragment itself. Six focused checks passed; `schedule-fill-partial-v1`
tests both teaching directions over 24 turns including reporter switches.

`schedule-196-scoped-v1`: 296 passed, two warnings on the earlier
reporter-return snapshot. The later partial-answer path accepted Saturday
but silently ignored its correction without a sibling selection. Reuse the
supplied or cited claim as the correction subject, requiring matching
first-person context or selection. Eight focused checks passed, including
the supersession link and separate location citation. `schedule-correct-filled-v1`
freezes 42 turns with and without an intervening lookup for serial replay
after `schedule-fill-partial-v1`.

`schedule-correct-filled-v1`: 42/42 reviewed releases. Both direct and
post-lookup corrections preserved Ben's report, the independent property
and the original value. The wording “According to the speaker, The coach”
was awkward. Future event recall now addresses the user directly; the
receipt names the supplied field rather than repeating the recall. Ten
focused checks passed. `workshop-correct-filled-v1` transfers all four
dialogues to a workshop starting, with no workshop-specific rules.

`workshop-correct-filled-v1`: 42/42 released replies reviewed. Both
immediate and delayed edits returned Sunday or Paris, preserved Ben's
Tuesday or York, and recalled Saturday or London as original. This tests
a different subject and predicate within the same dialogue structure.
`workshop-198-scoped-v1` freezes these sources for the three-file suite.

“Saturday.” without “on” was silent in the same workshop dialogue. Added
weekday cues for single-token answers to open time questions. Ten focused
tests passed, including no claim for a quotation, question or wrong slot.
`bare-weekday-transfer-v1` changes only the teaching utterance in two
workshop cases and freezes all 21 original rows for comparison. The scoped
workshop snapshot predates this change.

`schedule-fill-partial-v1`: 24/24 released replies reviewed. After a
switch to Ben and back, “On Friday.” and “In Paris.” supplied the user's
missing field. The user retained London and Saturday respectively; Ben
retained Tuesday and York and still lacked the complementary field. The
receipts carried sentence-initial “The” into “You said The coach …”.

`schedule-rollback-185-v1`: exact replay of 11 outcomes per profile.
Control and rollback reproduced explicit errors on 1, 2, 4, 6, 7, 8 and
unresolved context lookups on 3, 5, 9, 10, 11. Installed and restored
matched the 11 frozen coach responses. Checkpoint hashes matched within
each pair, exported rule order matched the saved order, teacher off in
all four loads, active situation rules 0→185→0→185. This verifies
disposable replacement for that candidate only, not a production rollout.

`schedule-learn-missing-arrival-v1`: 20/20 releases. Both speakers' full
reports grounded the coach in London on Saturday while the ferry stayed
in York. Bare “On Saturday.” and “In London.” were silent. The next build
accepts a directly following matching fragment as the interlocutor's own
claim, retaining the subject link and a distinct message per detail.

`transfer-repair-rollback-v1` stopped before dialogue: the protected
parent had its teacher flag set. V2 retained the parent bytes and used a
separate teacher-disabled control with identical rules. `control:1–3`
were explicit terminal errors; `control:4` (“No.”) timed out at the
180-second completion deadline. No installation or rollback ran in v2.
V3 reuses the frozen control and candidate with one bounded extension on
the same submitted turn. Incomplete controls cannot establish rollback.

V3 reproduced the six installed and restored rows exactly. Both control
and rollback stopped at turn 4 after 363 seconds: `no_response_expected`.
The daemon maps graph outcome `not_expected` to that terminal HTTP status;
the panel waited for completed/error/failed only. V4 records terminal
silence as an empty reply and preserves its status. It is a conversational
failure even if rollback reproduces it exactly.

`transfer-repair-rollback-v4`: exact replay of all six outcomes on each
side. The disabled control and rollback had explicit errors at 1–3 and
5–6 and terminal silence at 4. Installed and restored both reproduced the
six substantive frozen replies. Digests, exported order and teacher-off
state checked at every replacement (0/143/0/143 active `sc_` rules).
This is disposable profile replacement on the delayed-repair build only.

`context-grounding-499-v1` (candidate `aebffc4d74d9bf9ee0f1c5fee8ec9ebbd901de48c1724c574141321a58a9c561`):
499 releases recovered, 497 identical to the previous integrated reference.
Use `restart-recovery/` before the original path (empty `panel-9` prefix).
The two changes are the repaired pair clarification at
`interrupted-item-choice-v2-newer:10` and the correct 8−2=6, total 10 and
mapping at `panel-13:2`. All 91 former fallback targets had substantive
replies (35 distinct surfaces). Of 61 original panel replies, 58 matched;
the changed IDs were `panel-12:1`, `panel-13:1`, `panel-13:2`. No flagged
errors. This is replay evidence, not a 499-turn semantic score. The current
adapter, builder, conversation and choice seeds differ from this snapshot.

`phase5-grounding-499-v2` targets the 201-test build, before the isolated
short-repair experiment. Freeze the tracked source digest map and four
approved examples, verify the daemon checkpoint and idempotent rule order
on both sides of restart, then compare against the recovered v1 rows,
preferring its recovery directory. Review all changes and 91 former fallback
targets separately. A matching replay alone is not semantic acceptance.

Transfer date follow-up probe: after identifying Friday's borrower,
“And on Sunday?” lost the loan role. The graph now carries the requested
participant, named source and item constraints into the ordinary transfer
matcher. Four focused checks passed. `transfer-day-focus-v1` varies the
lender as well as the borrower and includes a competing violin, a missing
Monday and reversed speakers. 26/26 releases passed, including the return
from missing Monday to Sunday and the switch from borrower to lender.
An additional probe showed that a correction for an absent speaker still
created an unsupported transfer: only Ben had reported the loan, but a
“Correction: Maya says …” produced no reply and later recalled Helen.

`transfer-implicit-date-v1`: 20/20 releases in both date orders. A unique
recipient edit retained its date; two possible dates prompted clarification,
and the dated restatement changed only the intended transfer. A separate
probe found that “And the violin?” lost the Friday borrower lookup.

`plural-session-restart-v1`: 16/16 releases on the pre-transfer candidate.
After A/B/A/B host-selected switches, A retained Friday and only Ben's
garden-to-park change, B retained Monday/studio. No cross-session answers
in these probes. All eight checkpoint hashes matched the audit; the four
loads retained [0,0,1,1], exact saved order and idempotent seed installation.
All 148 `sc_`/`choice_` records were identical across the candidate and four
daemon saves. The complete graph was not static: A1 deactivated rule 342
and appended an active `mint_self_improvement_concern_confident` replacement
(one active copy). A2 added three active experiment author/judge/mark rules.
B1 and B2 had no rule deltas. This verifies scoped recall and rule survival,
not isolation of all agent learning or authorization to promote.

`schedule-unfamiliar-repair-v1`: 20/20 releases. With an unfamiliar speaker
or event, the earlier partial selection was withdrawn. After a weather
aside the fully named report supplied Friday only for Laura's concert or
Olivia's exhibition; Olivia's concert time remained unknown. This required
restatement, not induction of a new person from the fragment alone.

`mixed-account-return-v1` preregistration: hold a loan and two accounts of
a rehearsal, interrupt a disputed date correction with a loan lookup,
restart before the short replacement, then recall both sources, the old
date, and the inverse loan roles. Revise the borrower and return to the
schedule. Require every named role, date and place to stay attached to its
own account; no credit for a generic acknowledgment, error or unqualified
claim that a reported event was independently verified.

`mixed-account-return-v1`: 18/18 releases, seven before restart and eleven
after. Maya's Wednesday became Saturday after the loan interruption and
restart. Nora retained Thursday. David became Peter as borrower; Julia was
the lender. Both rehearsal venues and both former values remained available.
This was one frozen mixed dialogue on the short-replacement build.

`grounded-integrated-acceptance-v1`: POST timeout at `panel-28:1` after
293/320 releases. `prefix-comparison.json` records all 15 changed IDs
(13 loan confirmations and two deferred notes), no screened errors and
55/55 matches to reviewed fallback repairs. Rule order and admitted positions
0,0,1,1 survived restart. Candidate and tracked source digests match
`clarification-extension-replay-v1`: together 90/91 fallback repairs on that
snapshot, with `interrupted-item-choice-v2-newer:10` still an error there.
The separate tail retry uses fresh clones and a 90s rather than 15s POST
timeout. Neither this prefix nor subsequent focused repairs are a complete
acceptance run of the latest candidate.

`grounded-integrated-tail-v1`: 27/27 replies and statuses matched the
frozen panel (28–50). The original timeout stays recorded. With the prefix
and disjoint 179-turn extension, this accounts for 499 releases from the
same earlier candidate. Of 61 frozen turns, 59 matched the original panel;
`panel-12:1` and `panel-13:1` matched the reviewed deferred-note repairs.
This measures replay agreement, not a 499-turn semantic pass. The new
`context-grounding-499-v1` snapshot changes the situation adapter, builder,
conversation and choice manifests. `context-rollback-v1` separately tests
disposable profile replacement, rollback and restoration on the same runtime.

`context-rollback-v1`: all four control releases and statuses reproduced on
rollback, including errors at `control:1`, `control:2`, `control:4`. Installed
and restored profiles both confirmed two counts, chose Nina and explained
14 − 9 = 5. Checkpoint bytes, exported rule order, teacher-off state and
feedback counts were checked at each replacement. This tests reversible
replacement of a disposable profile, not migration of intervening live turns.

`context-integrated-acceptance-v1` (candidate
`7763fc37043b1d4c0003e09b9abe5e2029a60a8bc6a18537fd17e2b46ad431c2`):
259/259 turn IDs, replies and statuses matched the reviewed restart dialogue
and 30 targeted cases; 61/61 frozen parent turns matched across 50 scenarios.
Changed IDs: `[]` in each comparison. Exact saved rule order and all four
admitted examples (positions 0,0,1,1) survived restart. This is replay
agreement on the participant-context build, before contrastive item choices
and descriptive clarification, not a fresh semantic score.

### Phases

1. **Baseline.** Freeze development dialogues, separate unseen scenario families, semantic keys and scoring criteria before changing the runtime. Run through `_ingest_daemon_chat_turn`, normal daemon scheduling/comprehension, arbitration and `release_graph_selected_response`. Preserve raw new prompts and actual replies, including timeouts. Trace each failure to input, binding, situation update, retrieval, inference, intention or release. Distinguish pre-existing checkpoint state, current code and newly installed seed.
2. **Shared situation.** Inspect the held proposition/evidence, mention, episodic and goal structures first. Link entities, events, participant roles, source, modality, time, intent and unknowns to a session and an original turn. Resolve only supported references. Retain prior versions on correction, distinguish reported belief from observation, and preserve unrelated claims. Reuse the same representation after interruption and full-rule reload. Decisions are graph data executed by Rust; Python translates I/O. Test on the actual parent profile with dependencies reconciled, not a minimal graph only.
3. **Conversation and reconstruction.** Use the graph to choose whether to answer, clarify, revise, or ask a useful question. Realise from bound roles, not copied turns. Feed an independently worded account back through comprehension in a separate session; compare meaning including omitted and invented claims. A self-round-trip is a consistency check; independently specified world events are the correctness check.
4. **Learn from a misunderstanding.** Record the prediction before evidence. Use one real baseline discrepancy and separate contrastive examples to propose a change via existing shape learning and admissibility rules. Replay on disposable conversation forks, reject shuffled feedback, and verify gain, withdrawal, restoration and restart. Report engineered capabilities separately from acquired ones. No new learning daemon.
5. **Extended dialogue and integration.** Run sustained grounded conversations, including a change of topic, later return, corrections, genuine ambiguity and resolution. Start with a deterministic independent world. A bounded local Qwen interlocutor may supply new wording only after offline gates and local availability are verified; no private history, teacher verdicts, or runtime answer generation. Log costs and retain a disconnected rerun. Produce a reversible, dependency-checked upgrade for the conversation profile. Verify on a recent daemon copy and preserve human promotion and rollback controls.

## Gates and evidence

- Preserve per-turn semantic expectations outside the graph. Freeze speaker, topic, role swaps, polarity, chronology and missing facts. A copied prompt, generic acknowledgment, ungrounded certainty or accidental substring cannot count. Score appropriate silence separately from answers. Require an actual clarification and a successful next turn for ambiguity. Check paraphrases by inspecting all asserted roles, not word overlap.
- Compare parent, same runtime without the change, installed graph, interrupted/reloaded graph, targeted withdrawal and restoration. Include transcript-only, disjoint-session, negative and no-teaching controls where relevant. Verify that new messages cannot recover another session's private facts. Withhold fresh cases from tuning; version any revised test. Report denominators by dialogue and turn, exact failure IDs, unsupported claims and leaks.
- Run touched-module tests and retain the frozen conversation panel as regression evidence. Recheck profile/rule survival and ordinary reply release. No promotion on a leak, unsupported factual promotion, lost prior capability, unverified checkpoint or failed rollback. If blocked, record the smallest repro and continue independent work.
