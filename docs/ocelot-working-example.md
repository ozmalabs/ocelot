# Continue a change from the working file

27 December 2026. Starting at `ed960919`. The [worked line study](ocelot-worked-edit.md)
asked someone to retype two versions of the line. The Ozagia instruction
alone took 207 bytes. [GitHub Next's account of next edit suggestions](https://githubnext.com/projects/copilot-next-edit-suggestions/)
uses recent changes as context. Try the smallest useful version here.
A person edits one line, names the file and asks for a preview of the
remaining edits. Only compare two local snapshots. No editor history
service or background monitoring is needed.

## Plan before trying the interface

```mermaid
flowchart LR
 A[Pin inputs and tests] --> B[Check one changed line in Rust]
 A --> C[Select single-change controls]
 B --> D[Preview against the working file]
 D --> E[Replay the 55 known examples]
 C --> F[Check unwanted suggestions]
 E --> F
 F --> G[Review the limits and rerun earlier checks]
```

* Leave the editor rules at `55ee2734` unchanged for this comparison.
  Ask for one named, regular UTF-8 Python, JavaScript or Rust file.
  Use the selected commit as the original. Preserve the working line,
  indentation and line endings. Refuse ambiguous diffs, including two
  changed lines. No staging, writes to source, test execution or
  automatic confirmation. Check for stale or invalid input in tests.
* On the 55 opened files replay the actual CLI against an isolated
  working copy containing only the first changed line. Compare every
  remaining proposal to the same request typed out. Apply each patch
  separately, check the original user's line and repeat the explicit
  instruction to verify stability. Check the two previously answered
  questions too. Count the instruction bytes saved, omitting common
  options such as the file name. This measures text, not time.
* As a separate control, what would the same command suggest after
  a file's only change? Use the five histories, order, window and
  exclusions from the [worked line selection](ocelot-worked-edit.md#plan-before-inspecting-cases)
  with these differences. Exclude earlier IDs cited through `ed960919`
  and all 55 paths from the first study within each project. Require
  exactly one removed and one added line in the file. Take up to 25
  separate paths and commits per project. Freeze the selection and
  editor before checking their responses. Report suggestions,
  requests for clarification and unchanged results. An extra line
  disagrees with Git but could still be useful.
* The control is deliberately unlike the intended use, where a
  developer already suspects that more sites need changing. Report
  it separately. It tests the danger of offering changes too broadly
  and gives no credit for finding more real changes.
