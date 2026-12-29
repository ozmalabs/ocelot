# Learning to extend a list under instruction

30 December 2026. Start at `50ab15b7`.

The first [instructed edits](ocelot-learning-instructions.md)
assumed that fields line up across demonstrations. That fails
as soon as a function has a different number of parameters.
In Ozagia `16c7f952` one part of the change extends a function's
interface and passes a new local to a method. Both the declaration
and the call have more arguments than we want to type as examples.

[Anti-unification for Unranked Terms and Hedges](https://link.springer.com/article/10.1007/s10817-013-9285-6)
describes variables that can stand for sequences, with choices
about which parts stay aligned. [Getafix](https://software-lab.org/publications/oopsla2019_Getafix.pdf)
uses unchanged surrounding structure to constrain an edit. Here
the question is whether Ocelot can retain a changing span *intact*,
learn which words are meant to be added and keep the evidence
that limits where that is justified.

## Plan

```mermaid
flowchart LR
 A[Two examples of different lengths] --> B[Locate the unchanged parts and added fields]
 B --> C[Find the named prefix and an aligned end]
 C --> D[Learn bindings between words and fields]
 D --> E[Replay each complete example]
 E --> F[Check target context and local meanings]
 F --> G[Keep all existing fields and insert the addition]
 G --> H[Parse the proposed file and check named ranges]
 H --> I[Ask again on the revised file and check separate controls]
```

* Keep the decisions in the same graph and exercise them on records
  unrelated to source code. Preserve the old fixed-width results.
  Reject mixed replacements, uncertain boundaries and additions
  that would repeat an existing option. Show the part of the
  result addressed by a word.
* Check whether new names are local in the demonstrations. An
  instruction that forwards an existing local needs a matching
  local at the target. Removing an existing local remains unsafe.
  Check unrelated files, changed evidence, protected locations
  and the same name already being passed a different value.
* On the inspected Ozagia file try the second instruction first.
  Teach through the ordinary CLI, restart, ask for the declaration,
  apply the preview in a scratch copy, then ask for the forwarding
  edit. Supply the names and type. Leave targets unspecified. Check
  against only the two selected parts, the complete file and a
  replay. Exclude this case from independent scoring. Keep all
  results, including failed first attempts.
* Check independent program behaviour on additional constructed
  tasks. Vary arity, syntax, argument values and name availability.
  Compare the number and correctness of previews before and after
  learning from different lengths.

## Results on the first two checks

The [baseline](../evaluation/reports/ocelot_native_20261229/forward-before.json)
at `50ab15b7` produced no proposal in any of the 48 generated
programs. `06be98ec` learned to compare the words for newly
referenced locals across demonstrations. With the same two
equal-length examples it produced one correct result. The second
lesson, taught on different lengths, was still unsupported.

In [the next comparison](../evaluation/reports/ocelot_native_20261229/forward-first.json)
at `57cf33ac` the graph looked for a pure insertion. The examples
must agree on an opening after accounting for the words, a typed
end with shared text and the field order of the added part.
A nonempty sequence in between can vary in length. The learner
keeps any shared text immediately before the insertion too. A
varying value has to supply a fresh key in a field whose values
were unique throughout the demonstrations. This is a heuristic.
It can exclude a legitimate repetition or misidentify a key.

Every field of the original survives. In the CLI result
`output_basis` is `addition` when `word_roles.outputs` counts from
the beginning of the new part. Each `insertions` entry gives its
location and half-open field range starting at zero. The graph
also shifts the required syntax ranges there for the readback.

The [exercise](../evaluation/repository_coding/forward_option.py)
used 48 small programs, with one to six positional arguments,
zero to three keywords and two layouts. Each lesson used two
demonstrations. A separate run reloaded the session, inserted
the proposed text in a temporary file and executed each exact
answer against an independent argument check. We also checked
192 controls per run, varying the callee, removing the local,
repeating the request or supplying the same keyword with another
value. None received a change.

| Demonstrations | Inline | Split over lines | Total executed correctly |
| --- | ---: | ---: | ---: |
| Same arity and layout | 0/24 | 1/24 | 1/48 |
| Different arities, both split | 0/24 | 24/24 | 24/48 |
| [Replay with one inline demonstration](../evaluation/reports/ocelot_native_20261229/forward-replay.json) | 24/24 | 24/24 | 48/48 |

Changing the layout in one example was a response to observing the
24 misses. The inference rules stayed fixed. Each generated result
can still fail on a service that rejects the keyword. This exercise
used a receiver that records its arguments.

### Ozagia

The guided change uses two lessons with two supplied examples each.
The revised files in the demonstrations total 245 and 232 bytes.
The instructor also supplies the two grammar paths, descriptions,
the requests below and their order. Locations are withheld.

1. On the parent of `16c7f952`, `forward precondition to store.record_decision`
   gives a reservation question. The named local is absent.
2. `allow decide_gate option precondition as Any` adds the optional
   parameter. Apply this preview in scratch space and reopen the session.
3. The same forwarding request now adds the keyword at the intended
   call in the body. Both edits match the corresponding portions
   of the inspected file exactly. Repeating either request changes
   nothing. The updated docstring and the rest of the commit are
   outside the result. No Ozagia code is executed.

From the [evaluation environment](ocelot-native-learning.md#environment-for-the-history-exercises)
the following replays these controls and the generated programs.

```bash
out="$(mktemp -d)"
python -m evaluation.repository_coding.forward_option ../ozagia "$out/forward.json"
```

## Next check on historical calls

Use the [same inventory](../evaluation/repository_coding/syntax_units.py)
of up to 2,000 first-parent commits at the five pinned tips and
the usual size, topic and path exclusions. Take genuine Python
calls that gained one final keyword whose value is a name. Require
a unique match for the rest of the call in the parent and one
changed occurrence. Select at most one per revision, excluding
the guided case. Separate revisions mentioned in the earlier
records from those with no such reference.

Supply the original file, the name of the callee, the name of
the value and, if different, the new keyword. Withhold position,
expected text and all other changes. Teach the two descriptions
on synthetic examples. Compare the initial demonstrations with
a pair that varies the first call's spacing, context and callee
form. Both variants are chosen before grading. Check the reversed
control on the file with just the expected change. Grade by
independent Python syntax trees and count whole files separately.
No project code will run.

### Historical results

The [selection](../evaluation/reports/ocelot_native_20261229/forward-history/selection.json)
contains 18 cases. Eight are from revisions unlisted in the
records at `c9e55fc5`. The other ten are from previously mentioned
revisions. An unlisted commit can still contain previously seen
code. We reached nine changes in Ozagia, six in the SDK and
three in Ozma. No qualifying Python change survived these
filters in OzmaOS or Studio.

The [proposals](../evaluation/reports/ocelot_native_20261229/forward-history/responses.json)
at `deb6e598` were recorded before
[grading](../evaluation/reports/ocelot_native_20261229/forward-history/grade.json).
Both lessons in the initial condition used assignments of calls
to methods with the first argument on a new line. They proposed
nothing. Changing one demonstration per lesson to an inline,
bare call in a return statement gave one exact file on the
previously listed cases and **zero of eight unlisted**. Neither
condition changed any of the 18 controls. The isolated reference
is the parent with only the selected call replaced. The full-file
comparison includes every other change in that file.

On inspection after grading, the one success already had the
local it needed. Twelve of the 18 reference changes introduced
a parameter in the enclosing function. Four assigned a local.
One referred to a function outside this scope. The more varied
demonstrations produced a reservation question in 15 cases.
The [follow-up](ocelot-missing-inputs.md) tests which instructions
can supply the missing value. These 18 cases are now development
examples. Two files were later found to have identical Python
syntax trees, including the initial and isolated versions. One
is a generated copy of the other. Both were withheld in this
first comparison.

To repeat, keep the same Ocelot history and the five pinned Git
objects available. The output includes private source. Run
from the [same environment](ocelot-native-learning.md#environment-for-the-history-exercises)
and keep the directory private.

```bash
out="$(mktemp -d)/cases"
python -m evaluation.repository_coding.forward_history prepare "$out" --siblings ..
python -m evaluation.repository_coding.forward_history submit "$out"
python -m evaluation.repository_coding.forward_history grade "$out"
```
