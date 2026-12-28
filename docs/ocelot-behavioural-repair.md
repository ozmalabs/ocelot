# From a failure to a coordinated change

Ocelot still needs a person to name most edits. On the
[previous ten library changes](ocelot-coding-transfer.md#results-on-the-next-ten)
it finished none. This phase tests two different questions.

* Given an unfamiliar request and a failing test, can Ocelot find a
  repair which survives checks it never saw?
* Given the intended effect of an option, can Ocelot work out which
  declarations, calls, state transitions and uses must change together?

Keep the answers separate. The SDK change below has been inspected.
The fresh library comparison has a fixed sample and a separate grader.
Success on the SDK cannot count towards five accepted first proposals
out of ten. Developer time saved still needs the
[paired human study](../evaluation/repository_coding/repair/README.md#measuring-developer-time).

## Design decisions

* [Ceka and colleagues](https://www.cs.columbia.edu/~junfeng/papers/apr-agents/)
  traced five repair agents and identified weaknesses in selecting
  regression checks. Give the editor a reproducible failure and passing
  controls. Set aside whole test functions before any repair work.
* [DebugRepair](https://arxiv.org/abs/2604.19305) uses observations of
  intermediate states to narrow the search. [Nopol](https://arxiv.org/abs/1811.04211)
  tests whether changing a decision could remove a failure, then
  synthesizes a condition. Try to distinguish a wrong decision from an
  error in the value reaching that decision. Never release a diagnostic
  override as the fix.
* [Getafix](https://arxiv.org/abs/1902.06111) learns patterns at
  different levels of specificity. Look for reusable relations between
  expressions and their surroundings. A coincidentally passing example
  needs a challenge from an alternative or an independent check.
* [Fattha and colleagues](https://arxiv.org/abs/2606.11976) distinguish
  finding all changed files from precision on individual suggestions.
  Follow the flow of an option from the public declaration to the
  affected operations. Count omitted files as well as extra edits.
  Check documentation separately.

These are design influences. Ocelot's graph in Rust owns the decisions,
trial order and release. The observer transports facts from disposable
Python processes. There is no model service or access to the live agent.

## Work order

```mermaid
flowchart TD
  A[Pin projects and scoring rules] --> B[Rehearse on open examples]
  A --> C[Collect fresh cases without showing fixes]
  B --> D[Obtain evidence about a wrong decision]
  D --> E[Synthesize and challenge an ordinary source change]
  B --> F[Follow an option across calls and effects]
  F --> G[Rehearse the SDK change and check omissions]
  E --> H[Freeze editor and observers]
  G --> H
  C --> I[Seal both editors' answers]
  H --> I
  I --> J[Grade full inventories including held out checks]
  J --> K[Report first results separately from further development]
  K --> L[Check integration and publish]
```

## Comparison rules fixed before opening the new examples

Start at `a58ee2b88c522fabd2797c3dd86d3fd1948856f2`. Use these Git tips
and local objects. Only setup counts and file layout may be inspected
before both editors have answered. Keep the inputs, source, test files
and individual outputs outside the checkout. Use
[Click](https://github.com/pallets/click/tree/fb0a8e1a6283e5267478120a6cc0a01909fff3b0)
for open calibration, alongside invented examples and previously opened
tasks. Never include them in the independent totals.

| Project | Last revision |
| --- | --- |
| [Boltons](https://github.com/mahmoud/boltons) | `d31d821d56c8f7756af9c30a864077f2e5855321` |
| [Toolz](https://github.com/pytoolz/toolz) | `451af60dec590a6010e2babdbf391ea8f815122f` |
| [Humanize](https://github.com/python-humanize/humanize) | `5455ef847853c62582bcb03092e85b042ab45ad8` |
| [PyDash](https://github.com/dgilland/pydash) | `462d2c1d962a12f5ac8be0aecfd17bbeae11ecb3` |

1. Take first-parent changes to one existing Python implementation
   module and one Python test module. Ignore documentation-only edits,
   changes outside the ordinary utility domain, and cases that cannot
   run with the local isolated Python and pytest observer. Record setup
   failures. Use the commit description as the request. A description
   can disclose the intended solution.
2. The primary sample has one added and one removed source line.
   A second, disjoint sample permits any other nonempty source change
   up to 16 additions and 16 deletions. Order within each by SHA-256
   of `ocelot-behaviour-1/` followed by the full commit ID. Take the
   first ten eligible changes in each group. If short, report the
   shortfall. No substitute for an editor failure or timeout.
3. Run the changed test module on parent and reference, holding the
   module constant. Require a real failure, three passing control
   functions and identical inventories with all cases passing on the
   reference. Expose the first failing function and two passing ones
   in lexical order, including their parametrizations. Confirm the
   reduced file reproduces those outcomes. Keep at least one other
   function private. No tests, history, changed paths or grading
   feedback as editable inputs.
4. Compare the old and revised editor on the same parent package and
   ticket, first alone and separately with just the public checks.
   Document any additional observation channels. Use a new process
   for each condition, a maximum of 128 trials and 300 seconds per
   task and condition. Freeze all answers before looking at any
   patches, scores or private examples.
5. Check each emitted patch against the parent and apply it independently.
   Count a first proposal automatically only if it passes the entire
   test module and matches the reference executable syntax, ignoring
   comments and docstrings. Report different passing alternatives
   separately, with losses, unresolved failures, refusals and timeouts.
   These small historical changes are from different authors but
   histories within a project overlap. This measures a limited kind
   of maintenance work. It gives no estimate of volunteer time saved.

## Sibling requests at the start

Both subjects required clarification on the published editor. The
SDK advanced from `5a5bf657` to `8754bc42`. Ozma advanced from
`c10d1d44` to merge `ad40c029`. Its one new side commit `024c4519`
has the same tree as the merge and the old tip as its only parent.
Use the author's subject from that commit. OzmaOS, Studio and Ozagia
were unchanged. The SDK option reaches two existing Python files,
one new test and prose. The Ozma feature spans composition, colour
and video planning in Rust. Count neither as independent after
examining the changes.

## Setup checkpoint

The [selector](../evaluation/repository_coding/behaviour/select.py)
used Python 3.14.10 and pytest 9.0.2. The original manifest hashes are
`ae615c17de5792d7349ae45820d7076648b66e26a8e1ebc1c15cf126b146bdc7`
for the two blind groups and
`0b7ae43d515e19c74ee5373b3517489ee4562b7401c8f9dcfc877030cab02cf5`
for calibration. The selector ends each group when full.

| Group | Eligible by file counts and domain | Tried | Setup error | Unchanged code | Already passing | Too few controls | Reference failed | Selected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One line | 78 | 60 | 40 | 4 | 1 | 4 | 1 | 10 |
| Broader | 389 | 101 | 82 | 1 | 1 | 2 | 5 | 10 |
| Click one line | 22 | 22 | 20 | 1 | 0 | 0 | 0 | 1 |
| Click broader | 114 | 114 | 100 | 2 | 2 | 2 | 1 | 7 |

The high setup exclusion rate limits how far to generalize. All tests
must collect and run without skips or additional dependencies in a
single file of at most 128 pytest cases. Each hidden test function is
removed from the public file with its decorators. Fixtures and helpers
remain. An entire parameter family can supply more than one public case.

## The guided SDK change

The [original two subjects](../evaluation/reports/ocelot_behaviour_20261228/sibling-subjects.json)
gave no patch. On SDK commit `8754bc42` the editor at `9a08da00`
also asked for clarification. After inspecting the change we supplied
[one 290-byte instruction](ocelot-coding-ability.md#carry-one-limit-across-two-modules).
It names two classes, an attribute, an entry point, an option,
the allowed range, error messages and two exceptional methods.
The editor had to find the two files among 1,052, trace the constructor
and cleanup, locate file growth sites and derive byte bounds. It
read no new tests to make that proposal.

The [recorded check](../evaluation/reports/ocelot_behaviour_20261228/sdk.json)
used the real CLI, saved the question, resumed with guidance, saved
and reopened the proposal and independently applied each file's diff.
Plan replay returned the same bytes. Another pass on those bytes found
both files satisfied. All eight original uses or policy decisions had a
corresponding observation after editing, including one reader asserted
by the instructor. The recorded verification survived a further restart.

| Change on top of the parent | New checks passed out of 5 | Previous passes retained out of 27 |
| --- | ---: | ---: |
| Published change | 5 | 27 |
| Guided proposal | 5 | 27 |
| API only | 1 | 16 |
| Writer only | 0 | 27 |
| Omit forwarding | 1 | 27 |
| Omit cleanup | 2 | 27 |
| Refuse an exact fit | 2 | 27 |
| Omit payload check | 4 | 27 |
| Omit catalog check | 3 | 27 |

The API-only variant broke eleven passing checks because it changed
a call without changing its target. The paired proposal implements
both production files. It leaves out the upstream docstring, prose
and new test file. It also checks header writes and the truncate
target, and counts bytes in a buffer. On three additional checks
of entry, abort and validation both implementations passed. An
extra internal-writer experiment passed only on the generated code.
It handed the writer four bytes stored as one element under a one-byte
allowance. This probes a stronger assumption than the public byte
interface warrants. A [second writer](../tests/test_repository_file_limit.py)
uses a different API, direct buffered writes and a separate descriptor.
The editor fixed its four failing checks and kept its one passing check.

To rerun on Linux with the local SDK Git objects, build the editor and
native substrate, install the test dependencies and choose a new output file.

```bash
python -m evaluation.repository_coding.behaviour.sdk --siblings .. --output /tmp/ocelot-sdk.json
```

This is an inspected, supervised maintenance task. The table measures
the exercised behavior, with no credit for omitted tests or prose.

## Replay of ten exposed library changes

These [ten More Itertools changes](../evaluation/reports/ocelot_transfer_20261227/holdout/selection.json)
informed development. We read the requests, source, outcomes and fixes.
They are useful regression tests. They cannot tell us how often a new
request will work. The [replay](../evaluation/repository_coding/behaviour/replay.py)
uses the same reduced checks and full inventory as the earlier exercise.
Each editor gets the original parent without access to the reference.
The grader checks the applied bytes and replays the full module.

| Supplied information | Revision | Accepted | Other patches passing all checks | Asked for clarification | Trials |
| --- | --- | ---: | ---: | ---: | ---: |
| Description | `a58ee2b8` | 0 | 0 | 10 | 0 |
| Description | `c2e04ca7` | 0 | 0 | 10 | 0 |
| Description and three checks | `a58ee2b8` | 0 | 1 | 9 | 274 |
| Description and three checks | `c2e04ca7` | 8 | 0 | 2 | 47 |

The [first answers](../evaluation/reports/ocelot_behaviour_20261228/replay/submissions.json)
and [grades](../evaluation/reports/ocelot_behaviour_20261228/replay/grade.json)
show that both editors ranked the correct file first in all ten cases.
The newer editor used the call error to add three optional arguments.
It used existing source relationships on five more cases, including
the iterator-length comparison where the older editor had changed one
operand. Neither supplied new exception wording across two functions
or changed how differing lengths are detected in an equality test.
There were no lost passes. Total trials count public checks inside
the editor, excluding subsequent full-module grading.

## Applying an option to later SDK work

Six more SDK commits arrived during the comparison, through `9eed0ed5`.
The published editor [asked on all six](../evaluation/reports/ocelot_behaviour_20261228/sdk-next.json).
The [frozen revision](../evaluation/reports/ocelot_behaviour_20261228/revised-subjects.json)
asked on all eight recent subjects including the first SDK and Ozma
changes. The existing workspace instruction could not extend an option
already installed by hand. Two of the newer changes give a test of
how much extra guidance is needed to use such an option.

1. On `a00f40af`, carry a checked keyword to three public entry points
   in two modules, through their shared helper where applicable.
   Reuse one validation routine. Check invalid input before estimates,
   callbacks and early returns. Keep old callers working. Check all
   three new failures and the 24 passing cases.
2. On `5e89dc8c`, follow a separate export path into a newly created
   file. Check both the inherited and explicit destination settings.
   Refuse unsupported combinations before opening a file. Check the
   first truncate as well as subsequent growth. Check both new
   failures and all 28 passing cases.
3. Exercise the complete sequence on a single starting tree. A solution
   to each change in isolation may still depend on the original author's
   choices for the preceding step. Keep this measurement separate.

## Independent first attempts

**The editor missed the target.** All selected changes came from Boltons.
The baseline and the revised editor both matched the reference and passed
the complete module on three one-line changes. Neither had a qualifying
broader repair. Extra condition observations cost eight additional trials
without changing any released patch. The two ticket-only runs asked for
clarification on every case. Both editors ranked the right file first on
seven of ten one-line cases and produced the same six public-check patches.

| Sample with public checks | Accepted | Different patch passed | Failed full module | Asked | Lost passes | Trials |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| One line, either editor | 3 | 2 | 0 | 5 | 0 | 305 |
| One line, new editor with conditions | 3 | 2 | 0 | 5 | 0 | 309 |
| Broader, either editor | 0 | 0 | 1 | 9 | 2 | 680 |
| Broader, new editor with conditions | 0 | 0 | 1 | 9 | 2 | 684 |

There were 437 test cases across the twenty full inventories, some reused
across revisions. Five clarifications per checked run exhausted the search
budget. No timeouts or setup errors occurred on these selected tasks.
The [results](../evaluation/reports/ocelot_behaviour_20261228/fresh-grade.json)
include the two original manifest hashes, revisions, runtime file hashes,
patch hashes and case-level outcomes.

We kept the original baseline answers. Its manifest covered the branch
observer before relative numeric comparisons were added. Neither baseline
condition loads that script. Before opening the answers, we also ran a
second copy of the same baseline on the final runtime. The grader checks
both inventories and the bytes of every submitted record against the
corresponding sealed manifest. Across 40 answers and 1,005 observations,
all edits, graph relationships, suite IDs, observations and reasons
agreed. The comparison excludes elapsed time and requires distinct
per-process trial IDs. An unexpected script or changed outcome fails
verification.

### What the reduced checks missed

We designed [three additional probes](../evaluation/repository_coding/behaviour/challenge.py)
**after** reading the six patches. Both the parent and the authors' fixes
passed all three. The [submitted patches](../evaluation/reports/ocelot_behaviour_20261228/fresh-extra.json)
failed in these ways.

* A slicing change inverted an empty-collection guard in the shared
  index translator. Single-item lookup after a removal returned the
  wrong item. This was also the proposal that lost two existing passes.
* A pluralization rule used lexical ordering to accept a new suffix.
  It also matched the final letter in `cat`.
* An insertion change routed every nonempty list through a fast path
  for a single segment. An insertion in the second segment went into
  the first.

### Open calibration on Click

[Eight open examples](../evaluation/reports/ocelot_behaviour_20261228/cal-grade.json)
yielded no baseline proposals. The frozen revision matched two fixes
from their descriptions and four when given tests. Two further patches
passed their entire modules. Two requests remained open. With condition
observations the counts were unchanged. The same baseline comparison
checked 16 answers and 901 observations.

[Additional checks](../evaluation/reports/ocelot_behaviour_20261228/cal-extra.json)
show why equivalent test results deserve review. A default program name
that raises was still handled inside the command runner, while the
published implementation lets that exception escape. A computed `name`
property was read once by the parent and the proposal, twice by the
reference. These observations distinguish behavior without assuming
which behavior an application needs.

### Additional sample planned after the first comparison

All 95 attempted PyDash setups failed before a score could be collected.
On a diagnostic rerun 66 lacked `typing_extensions`. Older code also
imported modules or names removed in the installed Python. Humanize
needed generated package metadata or missing dependencies. Five Toolz
changes failed the reference requirement, one lacked controls and three
had setup errors. No task will replace a result above.

Use the same PyDash tip, order, groups and grading rules for a **separate**
sample. Do not inspect its individual cases or any answers before both
editors have submitted. Supply the locally installed `typing_extensions`
4.16.0 as read-only test support. Allow the project test helper as a
pinned support file, with an explicit absolute import in the isolated
test module. Split large inventories into batches of up to eight whole
test functions. Each batch keeps the observer limit of 128 pytest cases.
Keep parametrizations together, reject collection failures, and require
the entire reference inventory to pass and the parent results to repeat.
Publish the setup counts and any shortfall. Compare `a58ee2b8` with a
new frozen revision after working on the Boltons failures.
