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

## Results

The [measurements](../evaluation/reports/ocelot_transfer_20261227/modules.json)
use the observer at `472b6243` and CPython 3.14.10. Each row gives the
median of three separate launches on one machine. A timing parent inside
the disposable environment measures CPU used by its child. Wall time
also includes startup. Only the first, unmodified snapshot was timed.

| Selection | Trace | Median CPU | Median wall time | Completed |
| --- | --- | ---: | ---: | ---: |
| 22 names | No | 1.083 s | 1.119 s | 3/3 |
| 22 names | Yes | 4.009 s | 4.069 s | 0/3 |
| 3 modules | No | 1.084 s | 1.102 s | 3/3 |
| 3 modules | Yes | 1.447 s | 1.467 s | 3/3 |

The kernel ended all three old traces with `SIGXCPU`. The cutoff only
gives a lower bound for the time a complete trace would have taken.
The new observer recorded repository lines for every method. All
complete measurements gave the same 21 passes and one failure.
The module mode groups fixtures like a normal unittest run. Named
execution loads one method at a time. The two modes can differ for
stateful tests. On a separate small case their traces, exception
locations and test outcomes matched.

The [regular CLI](ocelot-coding-ability.md#run-the-tests-in-supplied-files)
then ran without instrumentation on all 1,015 eligible parent files.
The editor saw one 65-byte subject and outcomes for 22 methods. The
first candidate passed every method. A competing edit left the failure
in place. Confirmation of the first edit passed every method. This
cost three candidate runs, down from four on the three-method exercise.
The applied patch matched the previous proposal and the upstream
production file byte for byte.

A separate CLI process reloaded the saved request. It ran the supplied
modules again on the original and edited snapshots and recorded one
fixed failure and 21 preserved passes. This confirms repeatability.
There were **zero unseen checks** in this review. A developer still
chooses trusted files, reads the diff and supplies independent evidence
when deciding whether to use the change. The editor wrote neither
tests nor specification text on this task.

[Reproduce the measurements](../evaluation/repository_coding/transfer/README.md#whole-unittest-modules)
with the SDK history and a local editor build.
