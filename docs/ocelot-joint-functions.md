# Learning two return expressions together

30 December 2026. Start at `aa2371b5`. In the [Ozagia
comparison](ocelot-checking-functions.md#what-the-project-tests-established),
the evaluator supplied a correct companion function on each
trial. Now change both uses of `id` to `phase` in the same copy of
the module. Keep the ambiguous examples and the original 36 tests.

## Baseline

| Version | Failed project tests |
| --- | ---: |
| Both helpers wrong | 6 |
| Repair only the list | 3 |
| Repair only the lookup | 6 |
| Reference file | 0 |

I ran the single-function command on each helper with the other
one still wrong. Both proposals were withheld. The correct lookup
does not change a single result when the list is wrong. Choosing
only candidates that reduce the number of failures would discard
it. [Parsel](https://proceedings.neurips.cc/paper_files/paper/2023/file/6445dd88ebb9a6a3afa0b126ad87fe41-Paper-Conference.pdf)
studies searching implementations of dependent functions as a
group. Here the instructor names the group and supplies the
observations. We can compare all choices under a small budget.

## Plan

```mermaid
flowchart LR
 A[Observe functions in one snapshot] --> B[Learn the compatible expressions for each]
 B --> C{At most eight combinations}
 C -->|No| D[Withhold the whole change]
 C -->|Yes| E[Run all combinations in both orders]
 E --> F{One stable passing version}
 F -->|No| D
 F -->|Yes| G[Read back each winning expression]
 G --> H{All verified against their labels}
 H -->|No| D
 H -->|Yes| I[Preview one patch and keep all drafts]
 I --> J[Confirm individual lessons on fresh inputs]
```

1. Support two to four supplied collection functions and one trusted
   suite. Build the product of the possibilities in the graph.
   Preserve the original controls for single functions.
2. Withhold on a tie, lost observations, changed tests, changed source,
   an unresolved input or an invalid member. Test a changed reader,
   a changed comparison, three functions, reversed order and fresh
   confirmation after restart.
3. Repeat the baseline with the two functions together. Compare all
   four alternatives against the weak and full suites. Apply the
   proposed patch independently. Check the whole file and two extra
   repeated-ID tests kept out of the decision.
