# What can Ocelot learn from a call that never entered its target?

31 December 2026. In the [frozen comparison](ocelot-native-library-transfer.md#results-at-34c94d11)
three calls supplied new keyword arguments. Their Python functions
never began. Reading body coverage again cannot identify them.
The test knows a name missing from the source. Can the graph use
that word in a lesson, including in the body of the function?

## Research and decision

[Python's call semantics](https://docs.python.org/3.14/reference/expressions.html#calls)
require a formal parameter or a keyword collector to receive the
name. The [monitoring API](https://docs.python.org/3.14/library/sys.monitoring.html#callback-function-arguments)
can report the actual callable. In a small CPython 3.14.10 run,
the CALL event and the innermost traceback shared the frame and
offset 18. The exception event used offset 24. The compiled
[CALL_KW](https://docs.python.org/3.14/library/dis.html#opcode-CALL_KW)
had an explicit tuple of names, even though the call was rejected.
Use the call and traceback, without parsing exception messages.

[PyTER](https://prl.korea.ac.kr/papers/fse22.pdf) uses runtime
and static evidence together to narrow repairs. Here a much narrower
check is feasible. Compare the actual call with the callable's
signature, then with a declaration in the pinned file. Keep the
decision about a missing word in the graph. The [fault localization
study](https://arxiv.org/abs/2610.25826) cautions against using better
location alone as a repair score. Following the [validation
evidence study](https://arxiv.org/abs/2607.28871), require a failing
original and repeat the comparison. A newly accepted call can
still compute the wrong result.

## Plan

```mermaid
flowchart TD
 A[Record the failing call in the guest] --> B[Compare independent readings]
 B --> C[Derive the one extra keyword in the graph]
 C --> D[Check all failures agree on function and name]
 D --> E[Report the declaration or explain the refusal]
 E --> F[Read a missing output word in a demonstrated edit]
 F --> G[Try eligible operations on that function]
 G --> H[Check successful behavior twice]
 H --> I[Test old callers and an unseen value separately]
 D --> J[Measure location on the ten now exposed changes]
```

1. Opt in with `--compare-lessons --rejected-keyword` on one
   Python file and a trusted suite. Keep ordinary traces, frame
   restrictions and comparisons unchanged. Report only names,
   arities and code identity from the guest. Do not transmit live
   objects, test source, argument values or diagnostic text.
2. Start with module functions and direct calls using literal
   keyword names. Reject unsupported call shapes, missing required
   arguments, duplicate bindings, multiple extra names, ordinary
   exceptions inside a function, disagreement and changes of source
   or test inventory. Reproduce the observation through an alias.
3. Given two examples per operation and a restarted session, compare
   different uses of the missing word. The graph must withhold a
   preview on a tie, stale evidence or insufficient budget. Test
   another function of the same shape in the file.
4. Score a correct diagnosis separately from a repair. Reuse the
   exposed library cases with the old teaching unchanged. Check
   at least one concrete sibling change, where suitable. Any new
   teaching from inspected changes is a supervised exercise. Never
   revise a frozen answer.
