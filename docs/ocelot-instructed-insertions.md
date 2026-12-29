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
