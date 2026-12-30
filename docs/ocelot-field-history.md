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

## First responses

[Selection](../evaluation/reports/ocelot_native_20261229/field-history-selection.json)
covered 4,205 first-parent revisions across the five projects. The
scan considered 2,910 Python file changes after the initial limits.
659 lacked paired lines, 1,288 were unavailable under the file,
content and parsing checks, and 961 lacked a matching read. Only
two examples qualified. **Both revision IDs had appeared in earlier
studies.** There is no unlisted sample and no basis for estimating
success on a new task.

The [response hashes](../evaluation/reports/ocelot_native_20261229/field-history-responses.json)
were saved before [grading](../evaluation/reports/ocelot_native_20261229/field-history-grades.json).
Neither control produced a patch. No condition matched a complete
file.

| Revision | Instruction | Names | Names and location | Every matching read |
| --- | --- | --- | --- | --- |
| Ozma `7e0c325f` | `choose _http_server over _runner on seat` | Exact | Exact | Exact |
| Ozagia `a0b39324` | `choose project_link_ids over project_links on state` | Asked for a site | Exact | Extra changes |

In Ozma the graph changed the read in the final assertion and
left the assignment alone. The actual commit also changes the
assignment, mock setup, cleanup check and method name. In Ozagia
several operations still require the active link records. Only the
check for earlier use of an identifier should look in the new set.
The selected replacement depends on adding and maintaining that set.
It would be an incomplete repair in isolation.

## Repeat

Use the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The [driver](../evaluation/repository_coding/call_history.py) uses
`--fields` when preparing the sample. Subsequent runs read that
choice from the manifest. Keep the folder private. It holds source
and reference copies. The published files contain counts, hashes,
revision IDs and scores.

```bash
folder="$(mktemp -d)/fields"
python -m evaluation.repository_coding.call_history "$folder" --prepare .. --fields
python -m evaluation.repository_coding.call_history "$folder" --run first
python -m evaluation.repository_coding.call_history "$folder" --grade first
```
