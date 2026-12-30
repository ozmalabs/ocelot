# How often does an instructed field change match real history?

31 December 2026. Freeze the learner and demonstration at
`836a78df`. The [field experiment](ocelot-field-transfer.md) measured
repairs to deliberately altered files. Here, keep the same lessons
and try actual changes that people committed. Supply the object and
both words. Use no execution evidence. Historical files are data
only. Do not import or run them.

## Plan before selecting examples

```mermaid
flowchart LR
 A[Compare paired lines in all five histories] --> B[Set aside the edited line and whole file]
 A --> C[Give the parent file and instruction]
 D[Restore four demonstrations] --> E[Preview one edit per revision]
 C --> E
 E --> F[Save and hash responses]
 F --> G[Grade and try a supplied address]
 B --> G
 G --> H[Compare with replacing every equivalent read]
 G --> I[Repeat on the completed isolated edit]
```

1. Use the [call comparison](ocelot-call-history.md) inventory and
   ordering. Inspect up to 2,000 first-parent revisions at each
   frozen tip. All five histories fit. Keep the existing size,
   contents, single-parent and changed-line limits. Use Python,
   the language of the four demonstrations.
2. Pair corresponding lines in replacement hunks of equal size.
   Keep a change of exactly one plain key or member on the same
   named object at the same byte column. Require a simple read on
   each side, using the same rule as the field experiment. Replacing
   the name alone in the parent must produce the corresponding line
   byte for byte and leave it a read. Retain the rest of the parent.
3. Choose at most one per revision. Use the first eligible file and
   the smallest digest of the instruction, address and isolated
   result in it. Exclude duplicate versions across all projects.
   Separate earlier mentions of a full revision ID from unlisted
   revisions using the [existing scan](../evaluation/repository_coding/transfer/sibling_history.py).
   This distinction cannot certify that the latter are unseen.
4. Save the first response to the instruction after restoring the
   session for each file. Keep the address, expected isolated edit
   and committed file out of the request. After saving all responses
   use the address in a separate fresh request. Repeat the original
   request on the isolated result as a control. Any further patch
   counts as a repeated edit.
5. Compare both conditions against the mechanical result of changing
   every eligible read with the same object, spelling and kind. It
   has the same names and no address. Score each on the isolated
   edit and the whole historical file. Distinguish withheld answers
   from other edits. A match on the isolated edit says nothing about
   the correctness of that edit outside the rest of the commit.
