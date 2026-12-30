# Passing an option through a nested function

31 December 2026. Start at `4902eb2a`. The
[first library study](ocelot-learning-argument-placement.md#results-at-08f6feb9)
yielded zero exact changes in 78 functions. Of the six cases whose
bodies needed only argument additions, two in Boltons and one in
Cachetools pass a value from a factory to a call inside the function
it returns. These are exposed development cases.

The earlier rule deliberately required a single parameter list and
refused all nested definitions. Two equal-length examples of a
factory can teach an ordinary layout. That says little about a
nested function with another parameter, a docstring, a different
receiver or more statements. A new use of the same spelling might
refer to a different local variable entirely.

## Plan

```mermaid
flowchart TD
 A[Record first attempts on the 78 functions] --> B[Teach distinct factory examples]
 B --> C[Read parent parameters and child free variables from the compiler]
 C --> D[Require one unchanged binding and the same nesting in every example]
 D --> E[Account for both edits and reparse the inner and outer definitions]
 E --> F[Reject a local, reassignment, second child or changed evidence]
 E --> G[Repeat on the same library cases, then on separate code]
 G --> H[Check real caller behavior and distinguish an incomplete file]
 F --> I[Repeat the earlier direct lessons, worker and SDK]
 H --> I
```

Preserve direct-only lessons. A lesson with an extra lexical scope
must demonstrate that scope. Keep the original names, label positions,
defaults and other evidence constraints. Teach different lengths and
different names. Test a changed receiver and both possible calling
conventions. A comparison based on a rejected keyword can try a
candidate only in the observed declaration and must measure the effect
twice. A permanently failing check must never authorize a patch.

Score the same frozen files with the original budget. A proposed
function, an accepted isolated edit and a working file are three
different outcomes. Do not award a decorator credit for an unmade
change to the constructor it calls. Keep missing inputs, failed tests
and omitted changes in the account.
