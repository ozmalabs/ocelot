# Can one learned change protect an identifier across files?

31 December 2026. The [historical comparison](ocelot-field-history.md)
gave Ocelot enough information to change a membership lookup in
Ozagia. Applying only this lookup would refer to a set that does
not exist in the parent. Can we teach the connected change on
other code and use it on real files?

## Before the attempt

Start with Ocelot `7f691e80` and Ozagia
`5a08c8b49f50984150bcf7d18a5b23126e16d533`. The instructor
has inspected the three-file change at
`a0b393243b5cd0b0c60c77c6609655d53d61c430`. This is a supervised
exercise. File choices, the idea of using a set, error wording,
types, the test scenario and the order of the edits are guidance.
Do not supply the resulting files to Ocelot.

```mermaid
flowchart TD
 A[Teach changes on unrelated identifiers] --> B[Try the same lessons after restart]
 B --> C[Declare a set beside the mapping]
 C --> D[Reject recorded IDs when replaying an event]
 D --> E[Remember a successful insertion]
 E --> F[Reject recorded IDs when accepting a request]
 F --> G[Exercise reuse after removal]
 G --> H[Compare all three files against the inspected change]
 H --> I[Measure which omissions the checks can detect]
```

* First try the existing graph. Record where it needs help.
  Check that variable words and surrounding statements really
  change. Preserve nearby operations that use the active mapping.
* Start with a new set and a duplicate check. Use small examples
  and the existing interpreter. Any new ability should work on
  another operation and survive a restart. Test incomplete evidence,
  conflicting names and repeated use.
* Score each edit, the complete parsed files, the new test, prose
  and exact bytes separately. Keep a patch and verify that Git can
  apply it. Record any sites supplied or decisions made by hand.
* Keep assessment separate from prediction. Only run inspected
  versions in an isolated checkout. Compare the original and new
  tests and remove parts in turn. A passing suite alone may overlook
  a missing change. A matching diff cannot show that Ocelot designed
  the change or selected its implementation independently.

## What transferred

On the original parent, [one instruction](../evaluation/repository_coding/reused_ids.py)
produced one patch across all three files. Git applied it in a
temporary directory. **Both implementation files and the updated
test matched their historical syntax trees.** The store and test
also matched byte for byte. The state file lacked two comments.
A separate run with their exact wording in both demonstrations
reproduced all three files byte for byte.

The instructor supplied this phrase after teaching it on a desk
booking example and a library card example.

```text
protect project_links with project_link_ids on intent request link conflict OutcomeConflictError retry unlink_project link_project project:three key link_id
```

The saved graph expanded it into the following requests on restart.
The instructor supplied no positions.

```text
track project_links in project_link_ids
reject project_links via project_link_ids
remember project_links in project_link_ids
check link in project_link_ids after intent raising OutcomeConflictError
retry unlink_project via link_project for project:three using link_id expecting OutcomeConflictError
```

There were ten small before-and-after examples, two checked
demonstrations of the sequence and five structural checks from the
instructor. Each check records the presence of a construct, such
as a membership test on the named set in the store. Preview required
11 observations across the three files. The [record](../evaluation/reports/ocelot_native_20261229/reused-ids.json)
includes both patches and the outcome of every omission. The completed historical
files and project tests entered the comparison after preview.

The examples supply the data structure, the error and test wording,
the ordering and the operations to insert. The receiving code
provides other details. For example, Ocelot preserved `_reserved`
where the examples had used `tag` and `pin`. It learned to keep the
object on which to update the set. Changing the set name and the
value in the retry changed those roles throughout the preview.
Giving a conflicting set in step four, naming an absent local or
repeating the completed change produced no patch. The altered
wording was checked as text only.

This demonstrates reuse of an inspected change. The work of
teaching it once was greater than the work of typing it. How
often this same sequence would be worth reusing is unknown.

## What needed fixing

The whole function bodies had different layouts. Asking to learn an
instruction inside a function was initially rejected. The
[graph](../scripts/gen_binding_transfer_seed.py) now compares the two
complete readings of an insertion. If they differ, the name in the
instruction has to identify a unique neighbour. The learner keeps
the word positions separate from the positions in the source. The
same rule can apply inside non-code records. It also works for
substitution where the two readings agree.

The first checked example of the guard exposed two problems.

* A word naming a local was initially withheld even when each
  example supplied a parameter at that position. The graph checks
  which instruction words supply new local references and whether
  the same roles hold in the destination.
* Six nested functions called `state.intent(intent_value)` as a
  statement. Four lacked `link`. In the unlink function, `link`
  was first assigned later. Addressing the other function at
  `1771:13` worked, but supplying that address should be
  unnecessary. The adapter exposes compiler locals and parameters.
  A non-parameter local in the current scope must have been
  mentioned earlier to introduce it in this way. This left one
  site. An earlier mention cannot establish assignment on every
  control-flow path.

The adapter checks the rendered groups of the edited child and
all enclosing groups, allowing positions to move. It also observes
named grammar extras including comments in this mode. Without
their boundaries the graph refused the demonstration with comments.

## Which tests caught the omissions?

The original 30 Ozagia tests passed on the parent. With just the
test change, the project-link test failed because reuse succeeded.
Both full previews passed these 30 cases plus two separate checks.
One presents a new valid event for a previously removed identifier
to journal replay. The other checks that the store rejects reuse
when preparing a write, before replay can reject it later.

| Omitted part | Project tests failed | Extra checks failed |
| --- | ---: | --- |
| Declare the set | 1 | Both |
| Reject during replay | 0 | Replay |
| Record the used ID | 1 | Both |
| Reject before writing | 0 | Before writing |
| Add the retry assertion | 0 | Neither |

The two guards can mask one another in the upstream test. Even the
extra checks accepted a missing test edit. Comparing the files
separately matters.

## Reproduce it

With the [history environment](ocelot-native-learning.md#environment-for-the-history-exercises),
use the following commands for the synthetic tests and a fresh
comparison. Omit `--check` to compare source only. Use it only for
trusted history. It executes project code in temporary directories.
The [project replay script](../evaluation/repository_coding/replay_native.sh)
adds Linux isolation and hides the separate editor.

```bash
python -m pytest -q tests/test_practice_inner_words_migrated.py tests/test_reused_ids.py
out=$(mktemp -d)
python -m evaluation.repository_coding.reused_ids ../ozagia "$out/reused-ids.json" --check
cmp "$out/reused-ids.json" evaluation/reports/ocelot_native_20261229/reused-ids.json
```

For one edit, use `--within --unit 'function_definition.body/*'`
with `--learn-edits --describe-edit` and a small before-and-after
example. Teach the next example with the same lesson ID. Use
`--within --ask-edit` when loading that session. The
[CLI exercise](../tests/test_practice_inner_words_migrated.py) shows the full flow.
A taught sequence records this scope with each step.
