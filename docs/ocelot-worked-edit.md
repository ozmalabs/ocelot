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
