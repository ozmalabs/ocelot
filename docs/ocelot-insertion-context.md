# Which statement tells us where to insert code?

30 December 2026, starting at `5d4f8566`. In [the version
exercise](ocelot-select-by-checks.md#checking-a-proposed-second-example)
Ocelot left eleven failures. Five refer to the VM module. Take
only `scripts/qemu_vm_lifecycle.py` at the parent of OzmaOS
`fdcdb357`. Can a teacher demonstrate the other five insertions
in smaller files and recover the entire module? Grade the file
and run the upstream unit tests. Do not start QEMU or edit the
sibling checkout.

[Getafix](https://software-lab.org/publications/oopsla2019_Getafix.pdf)
retains surrounding syntax when generalising changes.
[Blue-Pencil](https://www.microsoft.com/en-us/research/publication/on-the-fly-synthesis-of-edit-suggestions/)
considers edits at several levels and can suggest a useful part
of a larger change. Ocelot can already learn a [change inside a
body](ocelot-contained-edits.md). Here the missing ability is to
learn **which neighbour stays the same** when the teacher inserts
one more statement.

## First attempts

The teacher saw the commit and supplied each addition literally,
its syntax unit and two small examples. We used `--within` and no
target sites in the first pass. The separate editor was hidden.

| Lesson | Observation on the parent |
| --- | --- |
| Module setting | `need_complete_sequence` with a final newline. Without it the graph learned a change but found no site. |
| Set of report fields | Located the field before `qemu_version`. |
| Launch list | Missing context. Showing both examples inside a `with` statement exposed the right list. |
| Report dictionary | Located the key before `qemu_version`. |
| Validation | Located the event check. |

For the setting, insert an environment lookup after
`QUALIFICATION = "none"` in two files. The next statements are
`STOP = alpha` and `STOP = beta`. A final newline belongs to the
module but it has no terminal node. The observation omitted the
module's closing boundary. Without a newline, the graph kept
`STOP = …` and everything needed to insert before that statement.
The VM file instead continues with a list. Both whole module
representations (children and terminals) missed it too.

## Plan

```mermaid
flowchart TD
 A[Expose complete syntax including a trailing gap] --> B[Repeat both demonstrations]
 B --> C[Compare the whole neighbours before and after the addition]
 C --> D[Try a stable preceding neighbour when the next varies]
 D --> E[Recheck the same fields and groups on both sides]
 E --> F[Try new surroundings and remove evidence]
 F --> G[Compose six reviewed lessons on the VM module]
 G --> H[Apply the patch and grade against the pinned history]
```

Preserve the following neighbour when it stays fixed. With one
observation, conflicting additions, multiple occurrences or broken
group boundaries, do not infer a new location from agreement.
Use the ordinary graph and parser. Exercise non-code records,
another grammar, repeated application, unrelated settings,
partial edits and restart. Report what the teacher has to supply
and which tests actually detect the changes.
