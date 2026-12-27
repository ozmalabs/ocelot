# Using supplied unittest files for repair

The [SDK exercise](ocelot-fresh-siblings.md) exposed two costs. A person
had to pick three methods and type their full names. Even one more
method exceeded the tracing budget. Can the same editor use the entire
supplied set without raising that budget?

## Plan before the full run

Start with `95a2776b`. Keep the SDK subject, 32-trial limit, parent at
`63a2cc34`, package under `python/` and the same three unmodified test
files from `e504a658`. This is development on an inspected change.
The 19 methods previously reserved for review will now be visible.
Count them once. Repeating them cannot give an independent score.

```mermaid
flowchart LR
  A[Run 22 names with and without tracing] --> B[Measure single location monitoring]
  B --> C[Bind explicit modules to repair and review]
  C --> D[Check fixtures, coverage, exclusions and incomplete runs]
  D --> E[Repeat the original request with three file paths]
  E --> F[Check a fresh session and compare exact production bytes]
```

[PEP 669](https://peps.python.org/pep-0669/) describes a way to reduce
the cost of measuring coverage. The Python
[monitoring API](https://docs.python.org/3.14/library/sys.monitoring.html#disabling-events)
allows a callback to disable one location after seeing it. Reset those
locations between methods in a disposable interpreter. Retain the
existing trace approach on older Python versions. Compare repeated
line hits, exception frames and observations for multiple methods.

Use [unittest's method enumeration](https://docs.python.org/3.14/library/unittest.html#unittest.TestLoader.getTestCaseNames)
inside the guest. Require explicit trusted modules. Do not walk the
repository looking for tests. Include inherited methods on local test
classes and preserve class and module fixtures. Reject empty files,
ambiguous selections, unsupported hooks and incomplete results. Leave
the existing named-check and example protocols intact. Keep proposal
selection and comparison in Rust.

Measure CPU and elapsed time separately. Keep the four-second soft CPU
limit and eight-second wall limit per guest. A useful result needs all
22 outcomes per full run, a failing parent, exact production bytes,
all earlier passes preserved and fresh verification of the saved
proposal. Publish the baseline even if the new approach falls short.
