# Can Ocelot finish a public Rust interface?

29 December 2026

In [the earlier working files](ocelot-working-check.md), seven Ozma
examples added names to a public import and moved other names between
lines. An eighth changed wrapping alone. In the example below a
developer has already written two public types in a private module.
The remaining instruction is short.

```text
Re-export PersistedSeatStatus, SeatStoreStatus.
```

The editor has to find the library, bind both names to live
declarations, identify the public route, preserve the old exports
and propose a change that survives another pass. A text replacement
on the first line may lose the old names. Adding the new types to
the wrong group may parse and still leave them inaccessible.

## Decisions before further sampling

[Next Edit Prediction](https://arxiv.org/abs/2508.10074) studies the
location and content of a subsequent edit using earlier interactions.
Here the first part of the work is visible as source. The developer
supplies the names to publish. The newer
[CrossSWE study](https://arxiv.org/abs/2611.01484) tests whether
partial changes suffice for a joint task. We can ask a smaller
question by leaving out the library edit and compiling a separate
client. [Delta Residue Attribution](https://arxiv.org/abs/2611.34875)
compares the effect of withdrawing units of a proposed patch.
A test that still passes after withdrawal may be incomplete. Keep
both the observed effect and what the test did not cover.

The [Rust Reference](https://doc.rust-lang.org/reference/items/use-declarations.html)
describes public imports, multiple namespaces, globs and aliases.
[Visibility](https://doc.rust-lang.org/reference/visibility-and-privacy.html)
and [module paths](https://doc.rust-lang.org/reference/items/modules.html)
matter separately. A public item can be re-exported through a private
module. A restricted item cannot be made public by editing an import.
Never change the provider's visibility to satisfy the request.

```mermaid
flowchart TD
    A[Fix input rules and observer] --> B[Build inputs without revealing the library changes]
    A --> C[Use seven reviewed edits and a formatting control]
    C --> D[Bind requested names to public declarations]
    D --> E[Find or decline an unambiguous export group]
    E --> F[Check preservation and replay in the native graph]
    C --> G[Compile clients with and without the requested exports]
    B --> H[Record first responses from the old and revised editors]
    F --> H
    G --> I[Check the first responses and report missing coverage]
    H --> I
```

### Inputs

Start with Ocelot `2e9506b3`. Search up to 2,500 first-parent
commits per project at the following tips.

| Project | Tip |
| --- | --- |
| ozagia | `1b954697225837a25aee27239e46eceafc8d1e99` |
| ozma | `2a2e877e8edba4709227b6e87e1311c10b6b91a5` |
| ozma-sdk | `f2a1d5615802fe67c6188db119092d7d4c4ddb9c` |
| ozmaos | `79a23f6cc4f7800079b5ab4be22eba131f2309a5` |
| ozmastudio | `ad76155ce4cff44302fac5e2946ccce6b2e59b67` |

Exclude merges, earlier subjects referenced by full commit ID in the
Ocelot studies, the 62 earlier working files and topics outside the
existing [sibling filters](../evaluation/repository_coding/transfer/sibling_history.py).
Consider a changed `src/lib.rs` at any depth. Require a single changed
`pub use` group, a direct child module, one to eight added plain
names and no removed or reordered names or other edits to that file.
Identify groups using the original and revised files. Accept both
a single name and braces. Reject comments or nested lists inside
the changed group for this study. Require the provider source to
exist. Do not require the editor to understand its declarations
during screening.

Sort by the SHA-256 of `ocelot-exports-1/<commit>/<path>` within each
project. Keep at most 20 per project, four per library path, one per
commit. Do not repeat the same starting file or the same set of new
names. Do not replace a project with few examples. Include the parent
library and the child versions of its immediate Rust source modules
(`name.rs` or `name/mod.rs`). This measures the next change in an
already edited crate. No reference library or requested line numbers
go to the editor. The primary instruction is `Re-export` followed by
the new names in lexical order, separated by commas, then a period.
Record subject-only results separately. Compare with the earlier
editor and a simple method that appends a public import when it finds
a unique provider by text search.

Freeze the selection digest and both editors' responses before
inspecting new examples or individual results. Allow 30 seconds per
proposal. Include errors, refusals and timeouts. Report the number
of correct export sets with other text preserved, exact file matches,
changes beyond the request, instruction size and stability on replay.
The target is correct sets on at least half the new examples without
unrequested exports. Fewer than ten cases are descriptive only.
Use independent consumer checks on the development examples first.
Report compiler coverage separately, including any dependency failures.
Never infer a project build from a syntax check or a reduced fixture.
