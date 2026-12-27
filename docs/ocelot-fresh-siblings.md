# A second set of sibling changes

27 December 2026. The first [transfer study](ocelot-coding-transfer.md)
included eight sibling commits. A later fast-forward brought 41 more
SDK commits and 10 more Studio commits. The terminals showed the tips
and some aggregate file names during the update. The following plan
precedes inspecting individual subjects, diffs or new checks.
The editors never receive future Git history.

## Freeze and order

| Project | Last previously seen revision | New inclusive tip | First-parent changes |
| --- | --- | --- | ---: |
| ozma-sdk | `83fbca9419e943aa5746b320dc470bf4544e106b` | `1b7fbe3f85a761b1271b1e9d7bedf9be6e263891` | 41 |
| ozmastudio | `805e3949e3739e7e486c21e04e598c496faf96ae` | `d95aa38a6561f064ea1bacdba1b0de3108298541` | 10 |

Use the editor from `11e3489a7ce84d6c78c4bc91e937c8406d61e218`.
The saved debug binary has SHA-256
`d0009bb04e8ffe48ef2d003f7c6c7711900fae1faf82d8807885ec060655538d`.
Both histories are linear. OzmaOS, Ozma and Ozagia had no newer commits
at this pull. Keep the previous study and all library comparisons closed.

```mermaid
flowchart TD
  A[Freeze both ranges and the editor] --> B[Save each subject-only response]
  B --> C[Compare leads against the paths touched]
  C --> D[Choose a production change with checks in each project]
  D --> E[Try explicit guidance on the frozen editor]
  E --> F[Address missing operations and repeat the same request]
  F --> G[Compare exact edits and independently run the checks]
  G --> H[Publish costs, controls, omissions and test results]
```

1. Process all 51 revisions in chronological first-parent order within
   each range. Give a new native repair process only the subject and
   the standard eligible parent files, including HTML. Do not supply
   tests, prior repairs, instructions or tools to run code. Use the
   earlier 300-second limit and subject exclusions. Keep failures and
   unavailable entries in the denominator. Save the raw responses
   privately and commit their hashes before reading any reference diff.
2. Measure whether any changed parent path appears in the first ten
   leads. Report the denominator with at least one such input separately
   from all 51. Also measure the first editable production path in
   `python/ozma_sdk/`, `rust/src/` or `graph/studio/`. Count a proposed
   diff separately. Check that it applies and compare bytes. No output
   earns automatic correctness credit on this survey.
3. For supervised development take the newest non-excluded change per
   project that modifies one or two existing production files under
   those paths and also changes a test. Use `.py` and `.rs` for the SDK,
   `.mjs`, `.js` and `.html` for Studio. Count tests under `conformance/`,
   `rust/tests/`, `python/tests/` and `graph/tests/`. Limit the production
   diff to 64 added plus deleted lines. Record any outside files and
   check their role. If a project has no matching change, report that
   and study its closest available example separately.
4. Inspect the selected changes. Write one production request of up to
   1,024 UTF-8 bytes for each. It can name files, data, conditions and
   messages. Avoid supplying a whole implementation. Record its length
   and what it specifies. Keep the request fixed on the old and revised
   editors. Keep any failed first instruction. Count only production
   files explicitly handled. Never count a fixture or a separate test as
   generated unless the editor produced it.
5. Check the actual patch on the parent and compare production bytes
   with the selected revision. Require a relevant check to fail before
   the change and pass afterwards. Preserve at least one prior pass.
   Exercise a renamed or perturbed case when possible and test a
   conflicting input or a missing prerequisite. Keep the distinction
   between assisted reproduction, measured transfer and a first answer.
