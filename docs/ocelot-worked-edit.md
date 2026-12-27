# Can Ocelot finish a change from one edited line?

27 December 2026. Starting point `718da96c`. This is a supervised
editing experiment. The [subject survey](ocelot-instruction-cost.md)
found useful file leads but no unaided proposals in 41 attempts. Here
a developer has picked the file and made the first edit. Can the
editor find the rest? Do not give credit for that first line.

## Motivation

[Refazer](https://www.microsoft.com/en-us/research/publication/learning-syntactic-program-transformations-examples/)
treats developer edits as examples of syntax transformations.
[Next Edit Prediction](https://arxiv.org/abs/2508.10074) studies
what can be inferred from interaction history. The
[VS Code account of long-distance suggestions](https://code.visualstudio.com/blogs/2026/02/26/long-distance-nes/)
separates choosing a location and proposing a replacement. Track
both. A Git commit gives us the final lines but no actual editing
order. We will use the topmost changed line as the example.
Developers may choose a different one.

## Plan before inspecting cases

```mermaid
flowchart TD
 A[Pin histories and eligibility] --> B[Separate development and review files]
 B --> C[Inspect development examples]
 B --> D[Implement literal comparisons and line grading]
 C --> E[Build and test a native syntax operation]
 D --> F[Freeze inputs and editor]
 E --> F
 F --> G[Seal all review proposals and refusals]
 G --> H[Compare remaining lines with Git]
 H --> I[Review mistakes and repeat earlier checks]
```

* Use the most recent 1,500 first-parent entries up to each of
  OzmaOS `79a23f6c`, SDK `7421a910`, Ozma `c10d1d44`, Studio
  `ad76155c` and Ozagia `bf25ddf6`, or all entries if fewer. Exclude
  merges, roots, commits already cited by full ID in the Ocelot study
  at the starting point, and nonordinary tasks under the existing
  [history exclusions](../evaluation/repository_coding/transfer/sibling_history.py).
  No test or source program in these snapshots runs during selection
  or grading.
* Take regular UTF-8 Python, JavaScript and Rust files up to 192 KiB.
  Look for 2 to 10 removed lines and the same number of additions.
  Require that each pair changes one nonempty line in place with
  unchanged indentation, up to 240 bytes per line. Skip comments,
  backticks, ambiguous line endings and changes to adjacent lines.
  Include tests but report them separately. Other files in the
  commit are outside the task. Do not preselect by the editor's
  supported operations or require all changed lines to look alike.
* Order by SHA-256 of `ocelot-repeat-1/`, revision, `/` and path.
  Keep at most 60 cases per project, one per commit and path. Do
  not reuse an identical parent file or initial pair. Within each
  project use the first third for development, the remainder for
  review. Commit the selection before studying development cases.
  This separates file paths. It cannot guarantee unfamiliar code
  given related files and earlier work on the same projects.
* Give the native editor only the path, parent bytes, example line
  number and old and new line text. No issue title, later edits,
  target count, test results or identity of the project. Use a
  fresh request, a 30-second limit and no retries per case. Keep
  raw answers private and commit digests before examining the
  remaining changes. Check that every diff applies and repeats
  without further edits.
* Compare a global replacement of the exact stripped line and a
  replacement of the shortest literal change after removing a common
  prefix and suffix from the example. For pure insertions the latter
  has no deletion anchor and must abstain. Report the cases where
  every line has the same literal change separately.
* Measure exact file matches, proposals with missing changes only,
  proposals with any unintended or incorrect line, and abstentions.
  At line level count correct locations, exact replacements and
  out-of-scope edits. Exclude the given line from those counts.
  Prefer fewer unintended edits at a comparable number of complete
  files. A match to Git establishes reproduction of a file only.
  No estimate of manual effort, autonomy or semantic correctness
  follows from it.

## Selection and development

We committed the [55 file inputs](../evaluation/reports/ocelot_transfer_20261227/worked/selection.json)
as digests in `f02d830f`. The script saved only the original file and the
first replacement privately for each request. The five projects
contributed 11, 22, 6, 15 and 1 files respectively in the order below.

| Project | Commits screened | Candidate files | Development | Review |
| --- | ---: | ---: | ---: | ---: |
| Ozagia | 688 | 37 | 3 | 8 |
| Ozma | 1,500 | 86 | 7 | 15 |
| SDK | 575 | 9 | 2 | 4 |
| OzmaOS | 1,028 | 57 | 5 | 10 |
| Studio | 66 | 4 | 0 | 1 |

The [native operation](../runners/coding/src/operations/worked.rs)
parses the example in context in both states. It compares syntax roles
and carries consistent local names. It can also propagate a prefix
within a qualified name family. An early version edited three unwanted
conditions in an Ozagia module. Checking the left operand of a
continuation removed those changes. One OzmaOS example required
[following an ID check](../runners/coding/src/operations/worked/records.rs)
between two records to find the related integer field. We inspected
all 17 development changes while designing the editor.

| Development method | Complete | Partial | Wrong | Abstain | Correct lines of 25 | Extra lines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ocelot | 5 | 2 | 0 | 10 | 8 | 0 |
| Same stripped line | 3 | 2 | 1 | 11 | 5 | 2 |
| Shortest literal | 1 | 2 | 4 | 10 | 4 | 175 |

The [development grades](../evaluation/reports/ocelot_transfer_20261227/worked/development-grade.json)
also record one incorrect replacement on an intended line for the
shortest literal method. A partial result changed at least one
additional line accurately but missed one or more changes. Any wrong
or extra line puts a file in the wrong column. All three methods get
the example free. A file with no further changes counts as abstained.

## Freeze before review

Use the [submission driver](../evaluation/repository_coding/transfer/worked.py)
and [grader](../evaluation/repository_coding/transfer/worked_grade.py)
with the same native editor as the development table. The editor at
`a908f3c0` has local SHA-256
`772a747cc4a390f9d7cb11cda9363be1d1c419d7a6933d676863d2e0727bfed0`.
The command is `Repeat line N from` followed by the original line in
backticks, `to` and the replacement in backticks. The optional match
count is never supplied. Preserve each result before checking the
reference file. Keep these grades closed after review.

## First results on the other 38 files

[Answers](../evaluation/reports/ocelot_transfer_20261227/worked/review.json)
were committed in `b13abd5b` before opening the
[grades](../evaluation/reports/ocelot_transfer_20261227/worked/review-grade.json).
All ten proposals applied to their parents and a second request made
no further edits. Three of those proposals still changed wrong lines.

| Method | Complete | Partial | Wrong | Abstained | Located of 71 | Correct | Wrong value | Extra |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Ocelot | 5 | 2 | 3 | 28 | 16 | 15 | 1 | 10 |
| Same stripped line | 4 | 2 | 4 | 28 | 18 | 14 | 4 | 16 |
| Shortest literal | 1 | 2 | 12 | 23 | 24 | 14 | 10 | 1,771 |

Of the ten test files, Ocelot and exact-line replacement each finished
two and made one wrong proposal. In 28 other files Ocelot finished
three, partially edited two and made two wrong proposals. The test
category uses path components such as `tests` and `conformance`.
Implementation files can also contain inline tests.

All five complete reproductions fell in the 12 files where every
line shared the same shortest literal change. Four were also exact
line matches. Ocelot picked up one more in Ozma `343aef06` by carrying
a different variable through a nested API call. On this sample that
is a gain of one file over repeating the line. The small sample and
the developer-supplied location do not support a general success rate.

### Errors to prevent

* In Ozma `fb7692a1` eight tests used the same setup line. The change
  introduced a missing device in just two. Ocelot edited all eight.
* In OzmaOS `f5554142` it reused one local variable name in other
  declarations and missed the later uses. The change needed two
  separate names.
* In OzmaOS `6a91711f` it reused the message for opening a backend
  at two other calls. Other messages depended on the operation.
  A human must supply or check that wording.

Keep this measurement separate from changes developed in response.
