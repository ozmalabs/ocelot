# What makes a code change well-formed?

Review and proposed experiments, 26 December 2026

**Trace each requested effect from the input that triggers it to the place
a caller can observe it.** At `85f10987` Ocelot could edit a callback and
its caller correctly in isolation, yet a wrapper between them silently
discarded the new argument. This review uses that revision as its baseline.
The [coding guide](ocelot-coding-ability.md) records the implementation,
examples and limits of the subsequent work.
The [31 December review](#what-the-native-graph-transferred) examines what
Ocelot could infer from demonstrations and failed calls in its own graph.
The [independent repair study](ocelot-independent-repair.md) follows
the evidence from failing executions to a proposed patch. Two initially
successful submissions failed new checks for behavior that the listed
tests had missed.

The [subsequent transfer study](ocelot-coding-transfer.md) compares
repairs on fresh tasks. Its [SDK and Studio controls](ocelot-coding-transfer.md#m-check-whether-the-instructions-affect-the-result)
also ask whether each instructed change affects an observation. Changing
one expected value at a time exposed all six SDK assertions. Removing
each Studio effect in turn lost exactly the associated observation.
Both checks depend on an instructor specifying the intended result.

## What the project means by well-formed

In Graphic Equalisation, a graph is better formed when more of what it pays
for does useful work in its particular task. Four costs are graded separately.
The source is the sibling paper
`graphic-equalisation/papers/formal/01_law_of_graphic_equalisation_theory_referenced.tex`,
file revision `2e29e03`, definition `def:well-formed` and remark
`rem:well-formed-dynamics`. Ocelot’s [account of how the definition
arose](research/engine_substrate/LATE_DEFINITION_IS_THE_MINT.md) gives two
practical tests for an abstraction. Find distinct places that already need
parts of it. Then remove it and see which work breaks.

| Cost | Question for a coding agent | Measure |
| --- | --- | --- |
| Writes | How much did we change? | Changed regions, graph mutations and obligations per proposal |
| Retention | What must survive a restart to reproduce the decision? | Checkpoint bytes, unique demonstrations and links to prior uses |
| Search | Does selecting one example require reading every past request? | Bindings inspected, alternatives tried and lookup time as history grows |
| Silent, ineffective writes | Could the requested behavior still be absent after a successful edit? | Checks that fail before the change, pass after it and fail when the relevant edit is withdrawn |

Keep these measurements separate. A useful audit record costs bytes and can
make future diagnosis cheaper. The narrower [well-formed formula](../seeds/logic_propositional_predicate.json)
concerns syntax. Parsing alone cannot establish what a running program does.

## Observations at `85f10987`

[The Rust planner](../runners/coding/src/lib.rs) binds named sources, composes
operations in memory and resolves each operation again on the final source.
[Its evidence graph](../runners/coding/src/evidence.rs) records
`structural_checks = satisfied` and `behavioral_checks = unmeasured`.
This distinction matters because the same matcher can miss the same case
twice. The [replay harness](../evaluation/repository_coding/run.py) observes
behavior in the sibling tests. A reviewed write and a backup document
which source bytes changed.

**A lost flag.** I took `JS`, `FLAG` and `NOTICE` from the
[native test fixture](../runners/coding/tests/instructions.rs), called `load()`
at the end of `poll` and varied only the registration below. I ran this small
fixture under Node 26.13.1 with `offline = false`, a local `fetchPage` that
throws an object carrying `status`, a stub element factory, a no-op
`decorate` and a frame that records its appended children. The observable
was the second child’s text. No original version showed a notice. All three
proposals passed the structural recheck.

| Registration | Proposed result on 429 | Proposed result on 404 |
| --- | --- | --- |
| `poll(render)` | Try again. | Empty |
| `poll(items => render(items))` | **Empty** | Empty |
| `poll((items, flag) => render(items, flag))` | Try again. | Empty |

The middle wrapper discards the second argument. Matching the name `render`
on both sides supplies no evidence that the value gets there. Replacing the
call with `poll(other)` also received a proposal in a syntax-only probe.

**Partial matches.** In an earlier build, a correct `a.get("ok") is not True`
guard masked a second, parenthesized `b.get("ok") is False` guard. Ocelot
reported `already_satisfied` even though a missing key on `b` could pass.
At `85f10987` the [Python operation](../runners/coding/src/operations/python.rs)
corrected the second guard and asked for clarification on a compound test with
uncertain polarity. I also verified that examples whose only match followed
`return` or was under `if False` no longer yielded a reusable demonstration.
These local checks cannot establish general reachability.

**Repeated use.** I measured a deliberately repetitive workload in an empty
`WorldAdapter(seeds=())` on Python 3.14.10. I supplied `billing.py` containing
`def fee(x): return gross(x)` with a final newline. The first request was

```text
Teach adjust from `gross(y)` to `cost(y)` varying y.
Apply adjust in fee.
```

I then repeated only the second line 255 times with the original source and
first lesson ID. Each timing is the median of 51 calls to `read_lessons` on
that one ID. Checkpoint sizes are increases over the empty world.

| Implementation | Demonstrations after 256 requests | Added nodes / edges | Added bytes | Lookup at 1 / 256 requests |
| --- | ---: | ---: | ---: | ---: |
| Development snapshot, adapter SHA-256 prefix `aa847dae2ef98b87` | 256 | 3,840 / 7,167 | 858,945 | 6.1 / 93.0 µs |
| [Direct lookup and reuse](../domains/repository_coding.py) at `85f10987` | 1 | 3,585 / 6,657 | 792,893 | 5.7 / 5.7 µs |

The earlier snapshot was uncommitted. These timings describe one local run.
Reuse kept the declaration unique while the audit trail grew with requests.
Changed source still requires a fresh check.

## What changed after the review

The wrapper in the middle row now carries the second argument. At
`96857ba8` the editor started tracing a direct callback or a transparent
arrow from the caller to the view. A renamed, transforming or unrelated
path can still need clarification. The [Node test](../tests/test_repository_coding.py)
checks the notice a user sees, including a different status and a later
successful response.

The [first 11 changes](ocelot-coding-ability.md#what-the-evaluation-establishes)
fixed 27 failing checks and preserved 61 passing ones. Removing a single
instruction reintroduced a failure in 18 of 19 trials. The remaining
withdrawal broke a prerequisite, leaving no runnable patch. Passing checks
also missed two defects in synthetic sequence programs until the examples
were reordered. The extra probes now pass in native execution and Python.

Across the same candidate files, selecting by declarations and named
operands reproduced ten earlier proposals, up from seven using text
overlap. The comparison was used to improve the selector. A later
[window of 25 commits](../evaluation/reports/ocelot_coding_followup_20261226.json)
exposed the greater limitation. Even given the right files, the engine
could not translate a subject into a patch. The two workflow trials
showed partial transfer from precise instructions. Completing the remaining
work required new editor support.

A later [Ozma database comparison](../evaluation/reports/ocelot_coding_lifetime_20261226.json)
separated two effects that the aggregate test result concealed. The
factory change alone passed the seven new checks but left five fixture
connections without an explicit close. The second change affected those
five calls alone. Recording opens and closes by source made the additional
effect observable. This is one reason to ask which caller each check
exercises before discarding an edit.

## The next useful comparison

The [first pilot](ocelot-coding-pilot.md) has now run the historical
version of this comparison. The [execution plan](ocelot-coding-pilot-dag.md)
records what was frozen before sampling. No unassisted ticket produced
a patch. Five supervised plans passed after the solutions were known.
An independent task author and a timed human comparison remain open.
The proposal below describes the criteria used to design that pilot.

Use [the ast-grep comparison](ocelot-coding-ability.md#comparison-with-ast-grep)
as a baseline for repeated syntax changes. Ocelot first
declined three files with eligible edits. A single ast-grep pattern
discarded two bindings in compound contexts. After the scope and guards
were made precise, both matched all 61 expected syntax trees. That result
leaves the cost of devising the transformation open.

Freeze the editor and write the task packet before reading a new solution.
Use the same parent, public ticket, resource limit, allowed actions and
private acceptance checks for a scripted baseline, Ocelot and a general
coding agent. Give the script and Ocelot the same shortlist and compare
that condition separately from whole-repository discovery. Keep the first
response, then reveal the component, the relevant declaration, one example
and finally explicit edits. Charge for each intervention. A new operator
changes the version under test.

Count tasks that pass new and existing checks, meet review constraints
and leave unrelated code intact. Also report wrong proposals, useful
clarifications, unresolved tasks, edit and review time, interpreter or
test calls and changes to retained state. Compare the combined instruction
and review time with a developer making the same change directly. A
faster author can still cost the reviewer more time.

For a first pilot, take two previously unseen, well-specified maintenance
tickets from each of the five repositories. Include both familiar and
unfamiliar edits. Agree on the task selection and time budget up front.
One proposed milestone is five of ten accepted patches with just the
ticket and the repository, no operator changes and no regressions. Count
the time spent getting help and correcting failed attempts across all ten
tasks. The assisted workflow should also save developer time overall.
Ten tasks can reveal concrete failure modes. A reliable estimate of the
success rate would require more trials.

[SWE-Gate](https://arxiv.org/abs/2609.04167) found that 221 of 644 repairs
passing functional checks still missed review constraints. In the SDK
trial Ocelot initially selected all three new tests but omitted a fixture
trigger and an executable check. The [workflow report](../evaluation/reports/ocelot_coding_ci_20261226.json)
retains both results so later instructions cannot be credited to the first
proposal.

## Experiments in priority order

These proposals start from `85f10987`. The cited papers and preprints measure
their authors’ systems. Each experiment below can use the Rust graph with
host-supplied test observations and no language model.

### 1. Derive obligations from one requested effect

Give Ocelot the event, target, message and negative cases. Withhold helper
names and the sequence of edits. Work backwards from the visible notice.
What Boolean must the renderer receive? Which actual argument supplies it?
Which call path carries it from the exception? Bind the required behavior
early and local names late against each exact revision. Reject a dropped
argument or ask which of two paths to use. A unique existing registration is
stronger evidence than a shared identifier.

This applies the [PROSE witness function](https://www.microsoft.com/en-us/research/project/prose-framework/backpropagation/)
idea of deriving subproblem constraints from the parent specification.
[Parsel](https://proceedings.neurips.cc/paper_files/paper/2023/file/6445dd88ebb9a6a3afa0b126ad87fe41-Paper-Conference.pdf)
groups mutually dependent functions and connects untested helpers back to
their tested callers. Use that dependency structure to recheck the whole
group when an interface changes. Start with the most constrained unresolved
binding and compare against declaration order under equal expansion budgets,
inspired by [POPL 2026 work on hole selection](https://popl26.sigplan.org/details/POPL-2026-popl-research-papers/54/Inductive-Program-Synthesis-by-Meta-Analysis-Guided-Hole-Filling).

**Trial.** Compare explicit two-step instructions with one outcome instruction
on renamed direct calls, forwarding wrappers, dropped arguments and unrelated
callbacks. Count correct notices, false notices, unresolved bindings and
edits to unrelated code separately. The [existing bounded planner](../seeds/cognition_planner.json)
can search explicit, versioned transitions. Its outputs are advisory.

### 2. Use the first divergent observation to repair one part

On a disposable fixture compare parent, candidate and independently specified
expected behavior. Record the status, flag entering the relay, flag reaching
the renderer and final text. If the flag enters the relay and fails to
reach the renderer, reopen only that transfer. Preserve the unaffected edits.
If no observation separates candidates, choose an input on which they
disagree and obtain the expected answer independently. On exhaustion, return
the unresolved observation.

Ocelot already has [trace-guided program repair](research/program_synthesis/PROGRAM_SYNTHESIS_P7B.md)
and [selection of a distinguishing input](../domains/adequacy_probe_selection.py)
for bounded program terms. Extend their evidence model to repository edits.
[Prosecutor, OOPSLA 2026](https://2026.splashcon.org/details/oopsla-2026/95/Prosecutor-Bayesian-Counterfactual-Fault-Localization) tests suspected
branches by intervention. [Property-guided synthesis](https://arxiv.org/abs/2605.16142v3)
returns a violating example during planning. [Prompt, Prove, Patch](https://arxiv.org/abs/2612.08961)
adds confirmed counterexamples and distinguishes bounded search from proof.

**Trial.** Give local repair and fresh planning the same candidate budget.
Count repairs on fresh cases, repeated failures, candidate evaluations and
regressions. Reserve an untouched final set. A case shown during repair is
development evidence from that point onward.

### 3. Check necessity at the behavior boundary

For Ozagia, withdraw the explicit success check and exception delegation in
turn. For the SDK, withdraw forwarding and rendering separately. Rerun the
same named checks in each state. Report which checks distinguish each
withdrawal, which preserve existing behavior and which edits lack a witness.
Report build failures separately. An unchanged test result can mean weak
coverage or redundant edits. Investigate before removing anything.

[Validation Evidence in LLM Repair Agents](https://arxiv.org/abs/2607.28871)
found that 46% of comparable positive events in its sample could not
distinguish the defect. [Delta Residue Attribution](https://arxiv.org/abs/2611.34875)
tested one reverted block at a time and found that pruning on visible tests
also removed needed code. [CrossSWE](https://arxiv.org/abs/2611.01484) checks
whether partial changes across repositories suffice. Apply that last test
only to a task with a genuine producer and consumer in distinct repositories.

### 4. Measure transfer beyond a familiar diff

Freeze the operator library before selecting fresh revisions. Record how much
was supplied by the instructor. Compare a fully specified edit, a demonstration
with renamed operands, and an outcome-only request on the same source. Add
an example where the edit must stay out. Store dependencies and the reason
a demonstration applied. Reject stale or conflicting scope after reload.

[Feedback-driven synthesis](https://www.microsoft.com/en-us/research/publication/feedback-driven-semi-supervised-synthesis-of-program-transformations/)
uses positive and negative subtrees to constrain generalization.
[EvoGraph, 17 December](https://arxiv.org/abs/2612.28888) preserves history
and scope during skill updates. [FeatureArc](https://arxiv.org/abs/2610.37434)
tests later requirements against the agent’s own earlier work. Carry the
first patch forward and rerun earlier acceptance checks. Report retrospective
cases where the operator author saw the target separately from blind trials.


## What the pilot added to the review

Three observations refine the proposed definition of a well-formed change.

1. **A dependency needs an identity.** The initial plans outlived a
   second application but failed two renamed-source tests. An earlier
   step captured the value under a different name while the later
   step still used the demonstration’s spelling. The [linked run](../evaluation/reports/ocelot_coding_dependencies_20261226.json)
   checked each declared identifier against the earlier step in two
   passes. Ten of 21 single-step withdrawals then stopped at a missing
   prerequisite. A blocked edit establishes a dependency in the plan.
   It leaves the behavior of that partial program unmeasured.
2. **A passing suite can miss a requested effect.** Removing the
   continuity check left every original measurement green. Shifting
   all event numbers to simulate clipping preserved a valid stream.
   Changing only the final number then [distinguished the omission](../evaluation/reports/ocelot_coding_continuity_20261226.json).
   For the next repair experiment, record an input that distinguishes
   the proposed behavior from a plausible, incomplete solution before
   fitting the repair.
3. **Separate evidence for rechecking from a value needed later.**
   Only 26 of 136 exported identifiers in the five plans fed another
   operation. A digest of all captured operands still checks local
   agreement on the final source. Recording names only for declared
   inputs removed 110 nodes and 110 edges. The [checkpoint trial](../evaluation/reports/ocelot_coding_retention_20261226.json)
   measured 14.2% less growth while preserving all ten patches and
   reuse across the change. This is a reduction in stored evidence
   for these plans. It does not establish lower total memory use or
   more capable reasoning.

The [third-site experiment](ocelot-coding-pilot.md#can-two-examples-teach-a-third-edit)
also separates learning a replacement from selecting its scope. Keep
both costs when measuring a developer’s complete workflow.

The [follow-up](ocelot-coding-pilot.md#can-ocelot-plan-the-steps)
demonstrated a second kind of dependency. One operation preserved a
loop body whose contents another operation then edited. The operand
digest located the first disagreement. A separate digest showed that
all other captures were unchanged. Moving the preservation step within
the goal and repeating all checks resolved both failures without
changing any candidate bytes. This implements a bounded repair for
structural evidence. Repairing behavior still requires an independent
observation that distinguishes the alternatives.

## What a counterexample changed

The [playback trial](ocelot-coding-pilot.md#which-conditions-did-ocelot-infer)
illustrates the distinction between a test that fails and a test that
rules out a plausible explanation. One reading near a saved position
does not establish that two readings are close to each other. Two
readings on opposite sides of the saved position can each look plausible
and still be too far apart. Examples that put each pair at and just past
the limit selected a constraint over all three readings.

The [condition learner](ocelot-coding-ability.md#teach-an-integer-condition)
now keeps all consistent integer thresholds for each allowed relation.
If two possibilities disagree on a nearby input, it can ask for that
input. A separately supplied check can still refute the selected rule.
The complete program and its original tests remain separate obligations.

This covers one step of the second experiment. A person diagnosed the
fields and supplied the changes around them. A stronger test would give
the editor competing observations at different stages and see whether
it can localize the first difference, ask about it and repair that part
while preserving other behavior. Record the time and amount of new
information the instructor supplies as well as the test result.

The [ordered observations experiment](ocelot-observed-transfers.md#results)
tested that question on callback chains. The teacher supplied the
execution order and final readings, then answered 174 questions
over 70 exercises. Reversing two site labels on a separate example
redirected the edit to the wrong caller. This leaves a further
question. Can the learner use separate checks to recognise and
remember that mistake?

The [check replay](ocelot-check-feedback.md#result) found it
could. The agent rejected a second attempt at the same edit
and a broader repair that fixed the symptom but broke another
caller. It still relied on a human to correct the locations.

The [return-expression trial](ocelot-edit-examples.md#results)
let the agent compute the effects of individual edits and ask
where they disagreed. This eliminated position hints on generated
examples. The function grammar was too restrictive for a direct
comparison on the five histories.

The [Studio trial](ocelot-select-by-checks.md#result) used
outside measurements where the expression grammar could not
describe the program. The graph requested individual changes
and pairs. Only one pair passed. Changing every matching callback
lost previously passing behaviour.

## What the native graph transferred

31 December 2026, reviewed at `26c4d962`. **An unchanged failure count
can hide progress.** In the [Ozagia replay](ocelot-following-a-failure.md#result)
the same check failed after the first edit. The rejection moved from the
caller to the receiver predicted by the learned operation. The
[graph rules](../scripts/practice_dependencies.py) used that change to
request a second comparison. Only the pair passed twice. The graph recovered
the file in 16 runs from four demonstrations and two visible checks. Two
held checks passed. This was an inspected change.

In a [separate recall experiment](ocelot-recall-cost.md#result), linking
each use to a confirmed program cut checkpoint growth by 93.3% over
256 uses. That measures retention. The learner still checks each new use.

The [fresh library sample](ocelot-native-library-transfer.md#results-at-34c94d11)
exposed an earlier limit. Both conditions made **zero proposals on ten
changes**. In six cases the failing public check never entered the supplied
module. In four it reached the module without a usable binding. Neither
condition had an edited version to compare.

In a [separate parameter study](ocelot-teaching-ordinary-parameters.md),
two lessons added after inspection raised exact matches from zero to four
of 72 eligible functions, with no complete files. The examiner
deliberately failed every version to record attempts. Grouping the
[graded rows](../evaluation/reports/ocelot_native_20261229/ordinary-parameters/later-initial-grade.json)
by project and revision puts those four matches in three of 62 revisions
across just Cattrs and Joblib. The [Cattrs pair](ocelot-teaching-a-constructor.md#what-the-graph-did)
passed both visible checks and failed both held conversions.

**Next experiment.** Separate the evidence that identifies a site from
the checks that constrain the result. The [SDK case](ocelot-validating-a-new-option.md)
needs a caller that forwards an option and a receiver that validates it.
Give the graph two distinct demonstrated operations and one verified caller.
Compare that with supplying both instructions. Keep the same budget and
all seven checks in both arms. [Missing trace data](../scripts/ocelot_keyword_calls.py)
cannot identify a site. Test each edit alone and together, add a decoy
receiver and reserve unseen boundary values before teaching. Report
location, attempted changes and held behavior separately.
[Shi and colleagues](https://arxiv.org/abs/2610.25826)
found that better localization did not consistently improve repair.
[Yang’s paired experiments](https://arxiv.org/abs/2612.09483v2) separately
measured whether an input could distinguish competing edits.
