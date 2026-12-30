# Can a saved lesson work inside another language?

30 December 2026. Start at `ffc7529b`. Two launch scripts
in [the wider directory](ocelot-locating-edits.md) need a
variable where the demonstrations use an inline expression.
A third needs a report field but no change to its launch. Part
of the work is in Python stored inside Bash. A source reader
that sees only shell commands should leave the Python alone.

[Tree-sitter](https://tree-sitter.github.io/tree-sitter/3-syntax-highlighting.html#language-injection)
describes parsing part of a syntax tree with another grammar.
[IntelliJ](https://plugins.jetbrains.com/docs/intellij/language-injection.html)
binds an embedded fragment to its host. [Bash](https://man7.org/linux/man-pages/man1/bash.1.html)
can expand a here document or remove tabs. Take literal bodies
only. Leave identifying the body and its language to the instructor.

## Plan

```mermaid
flowchart LR
 A[Teach a change in ordinary source] --> B[Save and reload]
 B --> C[Try the whole shell file]
 B --> D[Try a separate copy of its Python]
 C --> E[Read the literal section in place]
 D --> E
 E --> F[Use the original lesson and review its proposal]
 F --> G[Reparse both languages and verify the surrounding bytes]
 G --> H[Grade the complete file and each change]
 G --> I[Change just the teaching and repeat in another language]
```

* Use the parent of OzmaOS `fdcdb357`. The instructor has read
  both versions. First try the `cpu_model` field in
  `scripts/qemu-ozmad-guest-manager-smoke.sh`. Compare a lesson
  on two standalone dictionaries with the same lesson on a
  detached Python file and the full script. Keep the first
  response, including any failure.
* Then try `scripts/qemu-dev-initramfs-smoke.sh`. This is one
  of the two exceptions. The instructor may teach the six changes
  in order, including the name, default, argument position and
  report fields. Count demonstrations, locations, questions and
  complete historical bytes. Preserve every first result and
  report any extra help.
* Use the same graph, operations, saved examples and checks as for
  ordinary files. Read the literal section as an observation.
  Do not select a target, infer an edit or supply any project
  names in the reader. Keep proposals tied to the entire file.
  Refuse ambiguous boundaries and attempts to change a delimiter.
  Check a second inner grammar, a changed host, malformed input,
  another lesson and a second application.
* Use temporary copies, `git apply`, syntax checks and
  independent observations of the requested fields. No execution
  of a script, embedded code, emulator or historical checker.
  Record which errors syntax would have missed. These are
  supervised examples on already inspected code.
