# Can a traceback narrow a learned change?

31 December 2026. At `ae754d76`, the [all-object comparison](ocelot-comparing-bindings.md)
recovered two OzmaOS and two SDK substitutions. At least five other
detected failures had an object with more than five candidate words.
The CLI already collects exception frames in its unittest observer.
The graph reads visits and discards this extra distinction.

## First look at the observations

There are two different times to collect a pytest failure. A probe
in `pytest_runtest_call` saw no relevant frames in the 10 detected
cases. Some tests are unittest methods. A second probe waited for
the report and preserved repeated subtest frames in one record per
method. In all three Studio examples, one of the three failures
contained the altered line. A different failure contained a later
line handling an exception. In the two OzmaOS examples, exceptions
pointed to the line after the altered read. A traceback can show a
consequence of a fault. Treat restricting a search to those frames
as a separate question.

## Plan

```mermaid
flowchart TD
 A[Two observations of the failing tests] --> B{Do labels, visits and frames agree?}
 B -->|No| C[Withhold]
 B -->|Yes| D[Keep inputs reached by every failure]
 D --> E[Require a matching frame from at least one failure]
 E --> F[Check the full cost before trying alternatives]
 F --> G[Verify the changed sites against both kinds of evidence]
 G --> H[Return a unique tested preview or explain the gap]
```

1. Add an explicit restriction for the existing trusted suite.
   Retain behavior on the original commands. Without approval,
   a trace alone cannot choose a change. Keep this in graph rules.
2. Require each failure to reach the candidate and at least one to
   have a frame on a changed site. A different file at the same line,
   a passing test or a frame at another occurrence cannot stand in.
   Exercise unavailable, malformed, changed and contradictory readings,
   unknown locations, ambiguous cases and repeated uses. Verify the
   budget and altered interpretations of the same examples.
3. Measure all 18 exposed field mistakes and the 13 clean controls,
   keeping earlier results. Change only the evidence restriction and
   collection of traceback lines. Count losses, new recoveries,
   unchanged originals, incorrect patches and suite runs. Separately
   count the cost of trying a narrower scope only after a refusal.
4. Test an operation other than field substitution on a small package.
   Withhold the operation, operands and location. Compare coverage
   alone and coverage with a traceback after restarting. Keep the
   competing lesson and repeated test checks in force.
