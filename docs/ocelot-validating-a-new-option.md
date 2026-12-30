# Teach a checked value and a caller that forwards it

31 December 2026. The [SDK comparison](ocelot-introduce-parameter.md#sdk)
could infer the name that `_dependencies` rejected. It could not
restore its use. Here the change replaces a limit with a call
around a new parameter. The function also has an earlier optional
argument, nested functions and comprehensions. Passing a caller's
value straight through would skip the check on the input range.

## Before

At `73793217` I demonstrated that replacement in two small functions.
I provided the name of the validator, the value 128, an existing
optional argument and a nested function. I varied the widths, names
and use of the earlier parameters. The graph could not reconcile the
examples. Removing only the validated parameter from the revised
module left all seven upstream tests failing. Two readings identified
the parameter. Neither produced an edit.

I then restored the earlier version of both functions. Five tests
showed the rejected argument at `_large_inventory`. Two had no
verified rejection so even the first step was out of reach for
`--follow-keyword`. The instruction pair `limit owner_limit` and
`bound owner_limit` was unrecognized and made no measurements.
Keep the tests intact. Keep the missing helper as a separate case.

## Plan

```mermaid
flowchart TD
 A[Show the signature insertion and body replacement together] --> B[Identify which declaration introduced the new name]
 B --> C[Learn the use of that name from both replacements]
 C --> D[Check the entire source and syntax of each example]
 D --> E[Disallow changes inside nested scopes and capture of names]
 E --> F[Try the revised caller with its receiver missing]
 E --> G[Give the two instructions together for both missing functions]
 G --> H[Measure each alone and both together in both orders]
 H --> I[Remove the validation helper and inspect the outcome]
 F --> J[Run the original seven tests and separate boundary tests]
 H --> J
```

No validator name, literal, project or file-specific condition belongs
in the graph rules. Require matching examples with the same use of the
new name. Demonstrations without a call continue to teach no call.
Reject conflicting helper names and collisions. Check the proposed
syntax after both changes. Preserve every nested unit byte for byte.
Use examples outside the SDK, then the inspected revision with the
validator and other dependencies supplied. Measure exactly which files,
function names, default, argument, operation and checks were given.

## Results

At `f714bb8c` the [new rules](../scripts/practice_parameters.py)
can align a literal and a new name even with a call wrapped around
the name. Compare the smallest enclosing expression, the adjacent
token kinds, the old value and the form of the last parameter.
A unique matching occurrence has to lie outside nested definitions
and comprehensions. Count them as scopes even when they use the
same literal. Check that neither input introduces a collision. Require
exact reproduction of both demonstrations including their syntax.
Twenty-four of the 34 focused tests passed before this extension.
All 34 passed afterwards.

In the [replay](../evaluation/reports/ocelot_native_20261229/introduce-parameter/validated.json)
the instructor supplied the dependency module, two short teaching
pairs per operation and the tests to run. Each pair varied its
function and parameter names. The second example had one additional
argument. The examples supplied `128`, the keyword-only convention,
a preceding default of `None`, and for the checked use the exact
callee `_owner_limit`. Neither practice named either target function.
We restarted before each request. Teaching in reverse gave a
byte-identical report.

| Missing from the revised SDK | Request | Suite runs | Result |
|---|---|---:|---|
| Receiver | Infer from a rejected keyword | 6 | Selected `bound owner_limit`, exact module, 7 passed twice |
| Caller | Infer from a rejected keyword | 2 | Withheld |
| Both | Follow one rejected keyword | 2 | Withheld |
| Both | Compare `limit owner_limit` and `bound owner_limit` together | 6 | Each alone failed all 7 tests, together passed all 7 twice |
| Both | Same instructions reversed | 6 | Same module and outcomes |

The two missing call observations came through `**limits`. The
observer reads the tuple of names compiled for an ordinary named
call. Unpacking has no such tuple. There was no reliable inference
from all seven tests.

### From the parent module

The complete parent cannot be imported by the revised suite. Other
revised modules import `_owner_limit`. Instead, on the parent SDK
we used four direct boundary checks, including a check on the
old 128 default. That check passed initially and the other three
failed. Requesting both operations without supplying the helper
failed to produce a passing version. The graph withheld the patch.

In a separate lesson the teacher inserted the **entire helper**
between two small functions bearing the **actual neighbour names**
on both occasions. We used `module/*` and varied their parameters.
This teaches where and what to insert. No part of the validation
algorithm or its error message had to be invented.

| Order supplied | Boundary failures in order | Final bytes |
|---|---|---|
| Insert, check, forward | 3, 2, 2, 1, 1, 0, 0 | Exact |
| Forward, check, insert with retries allowed | 3, 4, 3, 4, 3, 2, 2, 3, 2, 1, 1, 0, 0 | Exact |

In both three-step trials all four checks passed again. We placed
the resulting module in the revised SDK and ran all seven upstream
tests separately. They passed. This accounts for **one of the eight
files** in `02be9ca1`. The rest of that commit was supplied for
the upstream tests. No SDK file was written to a checkout.

The [equal-width control](../evaluation/reports/ocelot_native_20261229/introduce-parameter/validated-equal.json)
retained the inferred receiver edit. Without a longer example
the forwarding instruction failed to transfer. Neither the pair
nor either three-step request produced a preview.

### Repeat

Use the [isolated environment](ocelot-native-learning.md#environment-for-the-history-exercises)
with the trusted SDK history. The [driver](../evaluation/repository_coding/transfer/validated_option.py)
opens Git objects and runs disposable suites.

```bash
study=evaluation.repository_coding.transfer
out=$(mktemp -d)
for mode in original reverse equal; do
    args=()
    if [ "$mode" != original ]; then args+=("--$mode"); fi
    python -m "$study.validated_option" ../ozma-sdk "$out/$mode.json" "${args[@]}"
done
cmp "$out/original.json" "$out/reverse.json"
```
