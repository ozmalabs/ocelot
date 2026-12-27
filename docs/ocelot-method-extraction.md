# Sharing an existing implementation with a new method

27 December 2026. The SDK request `5f1e4965` was one of the
[eight first misses](ocelot-sibling-repairs.md#first-answers). The
unmodified test calls `History.invalidate`. That method is absent from
the parent. The request also changes how the program identifies findings
when a premise's contents change. The two upstream tests do not fully
specify this second behavior.

## Starting point and research

This is a development exercise after inspecting the answer.
At `d774990f` we supplied [three demonstrations and six steps](../evaluation/repository_coding/transfer/sdk-history.json)
alongside the subject. The old CLI needed the transition step serialized
as a single command with a quoted JSON argument. The
[baseline](../evaluation/reports/ocelot_transfer_20261227/history/method-before.json)
found the right file among 468 sources, bound the two demonstrations
in `assess`, then stopped on extraction. It released no partial patch.
Guidance took 1,148 UTF-8 bytes including separators. The historical
change added 1,053 bytes of production text, counting line endings
and excluding diff prefixes. Neither count measures developer time.

[PyCharm's Extract Function](https://www.jetbrains.com/help/pycharm/extract-method.html)
provides a useful reference for moving selected statements and
choosing the inputs of a new method. The [Python execution model](https://docs.python.org/3/reference/executionmodel.html#binding-of-names)
explains why examining one line at a time misses dependencies.
A binding anywhere in a function can change what a name means earlier.
Use a conservative subset of ordinary instance methods. Recheck both
the call and helper after subsequent edits.

## Work and acceptance

```mermaid
flowchart TD
 A[Retain original refusal and guided baseline] --> B[Check all dependencies crossing the selected boundary]
 B --> C[Move an intact tail behind an instance method]
 C --> D[Add a state transition with a stale-version check]
 C --> E[Reuse existing block lessons and report projection]
 D --> F[Compose on the original SDK inventory]
 E --> F
 F --> G[Apply the diff and verify the saved proposal]
 G --> H[Check lifecycle and identity changes on additional inputs]
 H --> I[Measure how much guidance can be removed]
```

1. Accept a named direct assignment at the start of the tail. Reject
   ambiguous declarations, overwritten or missing inputs and changes
   in control flow across the boundary. Allow an explicit repeated
   lookup from a mapping under its original guard. Name any new mode
   parameter and the value to use on the original route.
2. Derive the new method from existing state reads, a checked version,
   the worker's arguments and the returned fields. A caller specifies
   which prior values to retain and which to clear. Withhold incomplete
   transitions, name conflicts and attempts to change the checked head.
3. Verify that the original path remains intact on extraction alone.
   Keep both SDK tests, the applied diff, an independent recheck after
   restart and additional checks on different input histories. Test a
   renamed case outside the SDK and require a repeat to be idempotent.
4. Compare exact source bytes, supplied instruction bytes and preserved
   behavior. Keep all examples used to develop the operator visible.

## Can a smaller request specify the same job?

Before implementing shorter instructions, [the compact plan](../evaluation/repository_coding/transfer/sdk-history-compact.json)
took 575 UTF-8 bytes. The editor at `f77484a8` refused its first operation.
It could produce the full patch with the original 1,148 bytes. The smaller
request names the index to follow, the record to enrich, the original
method and the desired transition. It still supplies a fallback call,
documentation and error text. Both conditions use the same subject.
The compact instruction digest is
`37a6c6e25e754a0596c728e131f55d0ab3b30625a43a6fa7b5a64fcfc276d42f`.

[CODESTRUCT](https://arxiv.org/abs/2604.05407) describes selecting
syntax entities by name. In this experiment existing source supplies
the loop names, key projection and iteration order. Check the same
declarations again after composing the edits. Require the exact same
applied patch as the long plan and test a second domain with different
names. Keep the graph evidence for each source choice.

[Research on unnecessary edits](https://arxiv.org/abs/2611.34875)
suggests replaying the tests without part of a patch. Here we omit
groups of instructions and generate each variant afresh. This can
reveal holes in the tests. A passing subset alone gives insufficient
reason to discard a requested behavior.

At `f77484a8` the two upstream checks still passed after omitting either
the identity change or the choice of event for unavailable investigations.
A check varying the type of a premise at fixed revisions caught the first
omission. A separate read of the ledger feed caught the second. Leaving
out the transition failed one upstream check and five additional ones.
Omitting the stored status stopped the editor before release. The
[replay](../evaluation/repository_coding/transfer/method_checks.py)
keeps the two upstream checks separate from the nine added checks.

## Results on the inspected change

Both plans reproduced the committed production file byte for byte.
[The saved measurements](../evaluation/reports/ocelot_transfer_20261227/history/methods.json)
include the applied patch digest, the results after restart and the
native evidence for the chosen arguments. The second attempt on each
updated 468-file inventory returned `already_satisfied` with no patch.

| Check | Passing on parent | Passing after edit |
| --- | ---: | ---: |
| Two older SDK tests with extraction alone | 2 | 2 |
| Two updated SDK tests with either complete plan | 1 | 2 |
| Nine additional checks with either complete plan | 3 | 9 |
| Four separate shopping basket tests | 1 | 4 |

The two complete plans used the same 11 tests. Count them once. The
[shorter plan](../evaluation/repository_coding/transfer/sdk-history-compact.json)
saves 573 instruction bytes by drawing on existing code. Both still
specify where to split the method, what to do on each branch and how
to write the new state. These counts use the serialized commands supplied
by the instructor. Both include a separate 87-byte ticket. The editor
adds `In matching file` and a newline to the short plan, bringing the
scheduled instructions to 592 bytes. The longer plan already contains a
scope, so its scheduled size is unchanged. The instructor knew the target implementation.
Neither run estimates the probability of solving a fresh issue.

## Try the compact plan

Start at the Ocelot root with the editor built, the Python environment
from the [coding guide](ocelot-coding-ability.md#try-a-change) and the
trusted sibling Git history. The first process reads the parent and
does not see the new tests. The second reopens the proposal and runs
the newly committed test module against both versions in the test guest.
Review the diff before the second command when using your own example.

```bash
(
  set -eu
  out=$(mktemp -d)
  repo=../ozma-sdk
  rev=5f1e49658363a380d74917c738f4306fccc8ccf2
  python -m scripts.ocelot_code --root "$repo" \
    --revision "$(git -C "$repo" rev-parse "$rev^")" \
    --ticket "$(git -C "$repo" log -1 --format=%s "$rev")" \
    --plan evaluation/repository_coding/transfer/sdk-history-compact.json \
    --save-session "$out/original" --explain --json > "$out/proposal.json"
  request=$(python -c 'import json,sys
p = json.load(open(sys.argv[1]))
print(p["patch"], file=sys.stderr)
print(p["request_id"])' "$out/proposal.json")
  python -m scripts.ocelot_code --root "$repo" \
    --load-session "$out/original" --record-checks "$request" \
    --proposal-json "$out/proposal.json" --python-root python \
    --tests-at "$rev" --verify-pytest conformance/suites/python/test_reasoning.py \
    --save-session "$out/checked" > "$out/checks.json"
  python -c 'import json,sys
r = json.load(open(sys.argv[1]))
print(r["status"], r["fixed"], r["preserved"], r["regressed"])' "$out/checks.json"
  printf 'Review files in %s\n' "$out"
)
```

Expect `improved`, one fixed check, one preserved pass and no regression.
The [full replay](../evaluation/repository_coding/transfer/README.md#recheck-an-extraction-and-a-new-method)
also verifies the extra histories and incomplete variants.

## How to adapt the instructions

* `Index prices like names using cost in assemble.` Reuse the key
  projection and iteration of one direct, unfiltered dictionary
  comprehension. The requested projector must be a plain unary
  function in the module. The new comprehension walks the collection
  again. Check that it is repeatable and that the projector is safe
  to call on every element.
* `Pair block with prices via names in assemble.` Look for one
  dictionary comprehension selecting entries of `names` inside
  `block`. Pass the record and the selected values of `prices` as a
  two-element list to its existing unary consumer. The second list
  follows the key traversal, including repeats. Check that the consumer
  accepts this shape. [The basket fixture](../runners/coding/tests/fixtures/basket.py)
  and [its executable checks](../tests/test_repository_methods.py)
  use different functions for projection and consumption.
* `Extract tail at total as _price in Packing.ship.` Start at one
  direct assignment in an ordinary instance method. The suffix must
  end in a return, possibly inside a context manager. Require a plain
  top-level class and a fresh helper. The editor passes the required
  locals, usually in first-use order. If one dictionary projects
  several inputs under their own names, those inputs follow the other
  arguments in dictionary order. Use `taking items,rate` after the helper
  name to specify the complete order. Subsequent `Apply`, `Expose` and
  `Choose` steps in the same matching scope can target that helper.
* Add `repeating stamp` to copy a live `stamp = old and old['serial']`
  into the helper. The editor rejects explicit changes and aliases
  between the two reads. The caller must know that the mapping has
  ordinary, stable reads. Add `with state live` to make the original
  route pass `'live'` for a new parameter `state`. Both clauses come
  before `in Class.method`. Global declarations, generators, frame
  inspection and ambiguous bindings can stop extraction.
* ``Choose receipt by confirmed else `save('quote', {'keys': keys})` in assemble.``
  Keep the original call for a truthy guard. The other branch uses the
  same function with the same number of positional arguments. Supply
  only bound locals, simple literals and containers.
* Use `Expose state as state after size in _store.` to persist the new
  field. A `transition` step then names the class, new method and
  original route. The source supplies the state reader, optional
  version check, shared writer and returned fields. Give each
  remaining writer input exactly one disposition. `keep` reads the
  previous field, `clear` supplies `None` and `empty` constructs a
  dictionary with one named empty list. The new method requires a
  version by keyword. It checks for missing history, a stale version
  and empty state before treating a repeated state as a no-op.

These operations inspect syntax and binding sites. They cannot establish
the behavior of dynamic dispatch, iterators or code in other modules.
Transactions and concurrent writes remain the responsibility of the
existing writer. Review those assumptions and run independent tests.
