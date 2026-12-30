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
