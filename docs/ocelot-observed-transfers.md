# Locating an edit from observations

30 December 2026, Melbourne. Start at `3c6478de`.

A teacher showed Ocelot how to pass a named value to a call.
The two examples used different JavaScript functions and
argument names. On `pass offline to load` the graph recognised
both `load(value)` calls, one in each wrapper. It offered the
two locations, and a group containing both. **Neither the
instruction nor the code identifies which wrapper loses the
value.** Selecting one with `--target-site` already works.

The [original review](ocelot-coding-research.md) proposed finding
where a requested effect breaks and observing what the change
does. [Cleve and Zeller](https://www.st.cs.uni-saarland.de/publications/files/cleve-icse-2005.pdf)
investigated where the causes of failures change during execution.
[SpecTune](https://arxiv.org/abs/2604.11770) uses intermediate
behavioural checks to guide program repair. Here a teacher
supplies ordered steps of a transfer along with some observed
and required values. A first mismatch is a clue. The cause
still needs independent investigation.

## Plan

```mermaid
flowchart TD
 A[Teach an instruction] --> B[Preview all its possible effects]
 C[Supply runs on the current files] --> D[Compare known values in execution order]
 D --> E[Find the interval after the last match through the first mismatch]
 E --> F[Intersect possible sites across failing runs]
 F --> G{Exactly one site}
 G -->|Several| H[Ask for one missing reading that separates the possibilities]
 H --> C
 G -->|None| I[Report why the observations do not determine an edit]
 G -->|One| J[Protect passing runs]
 J --> K[Require a supported proposal at that site]
 B --> K
 K --> L[Read the change back and show a preview]
 L --> M[Run separate checks on original changed and restored code]
```

1. Assume one persistent loss, recorded at most once per site
   in each run. Every run has an observed final result. Require
   the current file identities and unambiguous positions. Cover
   loops, recovered values, no failing runs, incompatible
   failures and a site that also participates in a passing run.
   A passing run must never be a reason to blame another site.
2. Compute the intervals, their intersection and the question
   in the ordinary graph. Count **all** stages in a gap, including
   ones the lesson cannot edit. Keep raw records independent of
   any programming language. Check that disabling a required rule,
   withdrawing a lesson or changing a document prevents use.
3. Use the existing instruction path and keep its shadowing,
   protection, overlapping range and rendering checks. Restrict
   observations to the current query. Save and reload. Never
   execute code or choose a patch in the file adapter.
4. Test unseen variations in value, location, call order and
   carrier names independently. Measure wrong selections,
   questions and effects lost when an edit is removed. Include
   a deliberately misleading trace. Check the original wrapper
   problem separately from synthetic cases and repository work.
   Do not infer that an arbitrary defect is at the first
   observed mismatch.

## Callbacks

`1ac9902a` signalled the right one of three JavaScript wrappers
after two questions. A Node run changed from true, false, false
to three true results and back again when the patch was reversed.
It took a supplied view, `arrow_function/*`. With `auto` the first
example exposed `limit` in the call while treating `(s, limit)` as
an indivisible parameter list. The second example produced
`unbound_output`. Python lambdas showed the same problem.
Try comparing how many times the instruction's new words
are visible in the output of otherwise equally rated views.

Freeze two teaching examples per language. Vary the enclosing
context as well as the names. Test every loss position in chains
of two through eight wrappers, once per language. Vary the order
of execution independently from the source locations. First try
the instruction without readings. Then supply the final reading
and answer only the questions asked. Compare `auto` with the
explicit terminal view. Check the resulting complete source and
execute original, preview and restored versions. For each other
position include a control that would change if we rewrote all
of them. Count questions, withheld and wrong patches separately.

Use a reconstruction of the review's status example as a
separate exercise. Supply the working notice and the flag up
to the callback, ask about the wrapper, then try the same source
with a misleading observation. The exercise tests one missing
transfer. It does not require the agent to invent or write the
error handling or the notice.
