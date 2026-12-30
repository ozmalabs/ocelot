# Can two examples teach a change across a directory?

After [the supervised changes](ocelot-integration-review.md), how much
could Ocelot do with only two edited files? A directory can contain
several unrelated changes in one commit. The graph may have to ask a
question or leave files alone. A missed file need not have been predictable.

## Plan frozen before reading the selected examples together

1. Select by history metadata. Set aside the newest third of eligible
   commits per project, rounded up. Keep all groups of a commit together.
2. Freeze the initial learner at `cc13b469`. Run all four methods on both
   splits. Save predictions before grading. Keep the newer split closed.
3. Grade the older split. Investigate omissions, wrong changes and requests
   for guidance. If we find a transferable gap, express the skill in graph
   rules. Test on examples independent of these projects, including cases
   where superficially similar code must stay unchanged.
4. Freeze the revision and repeat under the same conditions. Then open
   the newer split. Keep first results and subsequent guided trials distinct.

These are historical examples. Earlier exercises and prior reading may
overlap even with the newer split. Count exact revision mentions in the
Ocelot evaluation and handoff record at `cc13b469` as one lower bound
on overlap. Do not infer an independent ticket success rate.

## Selection and information available

Use the five [pinned tips](../evaluation/repository_coding/mixed_history.py)
and the first 1,500 commits along each first-parent chain. Require one
parent. Use Git's line counts with rename detection off and the existing
[study exclusions](../evaluation/repository_coding/transfer/sibling_history.py)
on subject and changed paths. Group by direct directory and exact suffix
for Python, Rust, JavaScript and shell. Require at least three ordinary
files present at both revisions with at most six lines added and six
removed each, with some text change. Use the existing simple source path
alphabet and at most 256 KiB per file. No filtering by shared content,
similarity, test success or whether the edits can be taught.

Show the first two qualifying paths in byte order, complete before and after.
If the changed lines in a demonstration fall outside the study, record
the exclusion. Withhold all other changes, messages, target counts and
locations. Present every other eligible **parent** file in that directory
with that suffix in byte order, in pages of at most eight files and 128 KiB
(a larger file gets its own page). Reload the same saved lesson on each
page. A refusal, parse failure or unsupported lesson leaves the inputs
unchanged. Report these outcomes. Use a 60 second budget per teaching
request or page. No models, sibling working copies, builds or execution
of project code. Hide the separate Rust editor.

## Comparisons

- Run the existing working file API with lines, automatic syntax units
  and automatic windows within units as three separate learners.
  Give no answers or locations. Record questions separately. Also measure
  the effect of approving the first offered group where that question
  exists. This is a simulated answer, never an automatic success.
- For a text baseline trim the longest common prefix and then the longest
  common suffix from each pair. Require the identical nonempty removed
  string and identical replacement, and require replacing all occurrences
  to reproduce both examples. Apply that replacement to every input.

Count remaining small edits reproduced in full, wrong changes to those
files, changes to untouched files, and changes to other edited or deleted
files separately. Credit a complete group only if every remaining small
edit matches and the method leaves all other files alone. Break down by
project and group so one large batch cannot stand in for generality.
Report location and exact content separately. Matching a historical
file is evidence of reproduction only. We do not know whether a different
edit would have been acceptable.

[TRACE](https://arxiv.org/abs/2604.12220) distinguishes syntactic from
semantic reasons for subsequent changes. Our question is how far two
examples alone carry the former. The [VS Code account of distant edit
suggestions](https://code.visualstudio.com/blogs/2026/02/26/long-distance-nes/)
motivates keeping location and content separate.
[Time-consistent repository evaluation](https://arxiv.org/abs/2603.26137)
motivates fixing the parent snapshot and holding the prompt constant.
The two demonstrations here deliberately reveal part of the later change.
