# Move a literal into a parameter

31 December 2026. The [single failing call](ocelot-following-a-failure.md)
experiment exposed a distinction. The SDK at `02be9ca1` forwards
an option and also replaces a constant inside its receiver. Two
other functions in that revision replace a count bound with a
parameter. The replacement in `_validated_requests` is the only
change to that module. In `_validate_trial` a second 128 remains
part of an unrelated shift expression.

## Question and controls

[Introduce Parameter](https://www.jetbrains.com/help/pycharm/introduce-parameter.html)
lets an instructor choose the expression and which occurrences
should change. [Refazer](https://arxiv.org/abs/1608.09000)
studies transformations learned from examples of edits. Here
the examples should establish both how the old literal survives
and which use the parameter replaces. The reading of a failing
call should still identify the new name and the declaration.

At `781c271e` I showed two unrelated statements of the form
`return 1 <= len(items) <= 128` in short Python functions. The
demonstrations introduced a keyword-only default of 128 and used
the new parameter once at the end of the comparison. With an
extra argument in one function the lesson failed with
`inconsistent_layout`. With equal widths the graph learned the
short template but could not use it in either SDK function.
Each attempt stopped after two readings in both conditions.

## Plan

```mermaid
flowchart TD
 A[Show two small functions with different new names] --> B[Align the parameter and replaced token]
 B --> C[Require full replay of both demonstrations]
 C --> D[Locate one matching syntax context in a different function]
 D --> E[Preserve the literal in the signature and replace the selected use]
 E --> F[Run a failing caller and check a different value after restart]
 E --> G[Compare both SDK functions and the complete modules]
 G --> H[Check real callers with other dependencies supplied]
 E --> I[Change form, position, scope and number of matching values]
```

1. Keep the graph responsible for learning and selecting the edit.
   If the old value varies between examples it must be copied
   from the new input. Otherwise require the observed constant.
   Vary the new name, function name and pre-existing arguments.
   Give no line, column or syntax selection at inference.
2. Require one unambiguous literal in the observed role, and a
   fresh parameter. Preserve whitespace, the calling convention
   shown and the rest of the target. Keep calls, expressions and
   nested changes outside this first test. Repeat in reverse order.
3. Separately teach an ordinary optional argument in a different
   use. Try the inspected `with_prev` change in Funcy `441d6ce`.
   Measure the actual dictionary of tests passed and failed and
   full module equality. A different template can miss a case.
4. Test the two direct replacements in the SDK. Keep the third,
   `_dependencies`, as a control because it also needs a validation
   call. Give the other files from the revision where necessary.
   Check each new function with its actual callers. A replay of an
   inspected function measures instruction following only.
