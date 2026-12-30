# Can an edit change a local name together with all its uses?

31 December 2026. Start at `ed961f24`. In the
[field history](ocelot-field-history.md), renaming a single
attribute in a test left the mock and its assertions inconsistent.
Try to teach the entire test change. The inspected target is
`tests/multiseat/test_seat.py` in Ozma `7e0c325f`. Start from
`503508f6eb0bcb26facfa575f5cc44c622582b75`. Supply the method,
mock, factory, attribute and callback names. This is one of five
changed files. The server implementation is outside the exercise.

## Before trying it

Use the [existing declaration exercise](ocelot-named-declarations.md)
for the method name. In the body, a variable changes in its
assignment and in two later statements. Demonstrate those changes
on different receivers. Keep the intervening operation and the
setup from the parent file. Use the
[inner instructions](ocelot-reused-identifiers.md#what-needed-fixing)
and record what happens before adding any rules.

```mermaid
flowchart TD
 A[Two smaller examples per operation] --> B[Save the graph and restart]
 B --> C[Locate the whole affected region]
 C --> D[Check what names enter or leave the scope]
 D --> E[Verify every use in the supplied sources]
 E --> F[Ask to review the proposed change]
 F --> G[Parse again and confirm the binding effect]
 G --> H[Apply both previews and compare the complete file]
 H --> I[Check which omissions fail the test]
```

1. Try an unrelated use outside the edit, an occupied name, partial
   demonstrations, a changed question, a second file, a nested
   binding, a second application and a non-code record. A location
   cannot resolve a conflict in what the name denotes.
2. Keep names and code from Ozma out of the graph rules. Measure
   instruction words, confirmations and locations. Give the learner
   neither the finished file nor a program for making these edits.
3. After recording the proposed patches, compare the whole file
   and run the affected test in isolation with the old and new
   implementation where available. This cannot assess the omitted
   server changes, Windows compatibility or the full project suite.

## What the graph did

The first attempt found no matching region. One empty line carried
the indentation from the demonstrations. In a method the indentation
was eight spaces, in a top-level function four. The source reader now
presents the final indent of such a gap relative to the enclosing
block. Empty lines stay empty. With that fixed, the graph stopped on
a change of binding. Permitting this as an ordinary text replacement
could have left another use referring to a missing variable.

The [graph rules](../scripts/practice_local_names.py) compare the
whole example before isolating its changed part. Both demonstrations
have to remove one local name and add one, agree on the instruction
words that supply the names, and change every use at the same
positions. The two spellings must vary across examples. A keyword
label, literal or final member of a dotted expression cannot stand
in for a local. The source reader supplies compiler scope observations
and counts in both literal and normalized spelling. A third name
cannot change its binding as a side effect of this exchange.

At use time the old name has to be local to this function and
cannot be a parameter. The expected number of occurrences must
account for all supplied text. This conservative check also rejects
some safe changes, including a comment or longer name containing
the same spelling. It cannot see other files unless you supply them,
nor can it establish the behaviour of dynamic lookups. Inspect the
displayed region before answering. Approval is specific to the
lesson, question and file version. The revised syntax, subject and
compiler names have to match the proposal before a patch is released.
The [tests](../tests/test_practice_local_names_migrated.py) include
changing two occurrences of a mark on a pass without a source parser.

## Try it

The [exercise](../evaluation/repository_coding/seat_cleanup.py) teaches
two method-name examples and two function bodies about a locker and
a shelf. Save the graph, restart and request the two changes. The
exercise tries each order from a fresh copy of the lesson.

```text
rename test_stop_cleans_up_runner as test_stop_cleans_up_http_server
replace mock_runner AsyncMock _runner cleanup by mock_server MagicMock _http_server shutdown
```

The first uses `--ask-edit`. The second uses `--within --ask-edit`
after teaching each body with `--learn-edits --within --unit
'function_definition.body/*' --describe-edit`. Save each question
with `--save-session`. Reload it with the same working file and
`--answer-edit REQUEST_ID use` to obtain the patch. Apply or reject it
before asking about the next change. No lines or test outcomes were
given. The instructor supplied all eight changing body values and
both method names. There were two approvals per order.

On trusted historical sources run this with the
[evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and `aiohttp` and `pytest-asyncio` installed. Omit `--check` to
compare text alone. Choose an unused output name.

```bash
OZMA_NO_LLM=1 python -m evaluation.repository_coding.seat_cleanup ../ozma /tmp/seat-cleanup.json --check
```

## Which changes did the tests detect?

Both orders reproduced the historical test file byte for byte.
The [report](../evaluation/reports/ocelot_native_20261229/seat-cleanup.json)
includes the four patches and the results of running 22 tests on each
combination. We excluded address discovery. These runs did not start
a seat, open a server or exercise Windows.

| Code under test | Original | Method name only | Body only | Both |
| --- | ---: | ---: | ---: | ---: |
| Earlier runner `daf3ebf3` | 22 | 22 | 21 | 21 |
| Immediate parent `503508f6` | 16 | 16 | 16 | 16 |
| New HTTP server `7e0c325f` | 21 | 21 | 22 | 22 |

The immediate parent was a surprise. All six lifecycle tests failed
on `self._stop_event.set()` before any mock assertion ran. Commit
`9269e3be` had deferred event creation until `start()`. To separate
that effect we added an older control with the identical test file
and an initialized event. It and the new implementation distinguish
the two mock behaviours in opposite directions. Neither requires
the method rename. The historical source comparison checks that
part of the instruction. A separate exercise can ask whether
Ocelot can fix the event failure itself.
