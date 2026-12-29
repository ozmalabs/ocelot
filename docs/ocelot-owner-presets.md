# Can an optional provider reach a UI through three Python modules?

29 December 2026

A refresh of Ozma brought in fifteen commits between `bf4e5a22` and
`2a2e877e`. The other four sibling tips were unchanged. The Ozma
checkout has a local commit and a modified lockfile. Fetch its remote
history and read immutable objects without moving that checkout.

## Decision before development

Use the controller part of Ozma `1541fc90a300ec7580b7fbb58146055aa8d39ce6`
on parent `ba143ad4ecb0599da6b5df680cce0e338a0b4a6e`. The subject is
“Project seat-specific owner presets into browser and native Intent UI
adjustments”. This is a guided feature trial. We have seen the subject,
file names and sizes, and changes to the test file. Keep the production
change closed until an independent controller proposal is saved and
tested. The browser and native implementations are outside the score.

| Role | Controller file | SHA-256 |
| --- | --- | --- |
| Parent | `mesh_activity.py` | `e94392b934d759f84f656071963bc5fdcab9346c67fa493b183fc1f589b87392` |
| Parent | `mesh_hci.py` | `ab14a8637c6631c486875ee8e4a0c2c78d06021dd754d4ed1a1701cb8e98a97f` |
| Parent | `mesh_manipulation.py` | `d6b51ffb0938cc798662bd9b54b2350c45d2a3ac3bc607bb75d3fd9a59676baa` |
| Earlier checks | `tests/test_mesh_manipulation.py` | `43385ca9e390bb0dd22808b59c5060e1e265bc0d8af9af67ad22a262e5188ae3` |
| New checks | `tests/test_mesh_manipulation.py` | `5ce81720c8889fc59ac41044543240d2d148bfe90c5125a96af4902e0594fa82` |

## Plan

```mermaid
flowchart TD
  A[Pin the parent and both test inputs] --> B[Measure the subject and reproduce failures]
  A --> C[Read the old producer, adapter and consumer]
  B --> D[Separate test requirements from unspecified policy]
  C --> D
  D --> E[Bind an optional provider and its permitted reads]
  D --> F[Write independent checks on projection and omission]
  E --> G[Rebuild every affected file from the parent]
  G --> H[Save the first complete proposal and check after restart]
  F --> H
  H --> I[Compare both solutions to the same checks]
  I --> J[Report missing behavior and the cost of extra guidance]
```

The new test expects the provider to observe one seat and one slot.
A denied or shared view must neither invoke it nor show the field.
Eligible invalid rows must produce an empty list. Changing provider rows
later must leave an earlier view intact. Verify absence with no provider,
additional boundaries and repeat calls. Include counterexamples where
an incomplete relationship would expose data. Treat an unverified
prerequisite or a change to the existing permission check as a refusal.

As in the [history experiment](ocelot-focus-transfer.md), count all
supplied files, guidance and policy decisions. Use a distinct fixture
with different names. Report the tests, any failures and any changes
after opening the published implementation separately.

## Inputs and assumptions frozen before coding

The [baseline](../evaluation/reports/ocelot_behaviour_20261228/presets-parent.json)
used the editor built at `311ea0a4`. The three production files plus
the new tests led to clarification. A separate 211-byte request and
five production files also led to clarification. Add
`mesh_intent.py` and `mesh_activity_owner.py` as read-only evidence for
the inherited constructor and the current binding. The guided request
uses no test source. It is informed by our reading of that source.

```text
Offer 8 presets of label up to 32 characters and value from ManipulationAction.adjustment via MeshActivities.surface to build_surface for solo audience under ActivityOwner.current matching term and seat.endpoint
```

In a guest with the parent controller and web support, all 58 checks
across seven earlier modules passed. The 23 checks in the revised module
all stopped at the same rejected keyword. No permission to read a
provider follows from a successfully constructed object.

For the first proposal, read only when rendering a visible adjustment.
Use the existing owner's current binding. Match its term and destination
and the live claim before and after calling a synchronous provider.
Omit absent or ineligible data. Exclude adjustments without declared
static bounds. Treat malformed data and ordinary provider exceptions
as an empty result. Accept up to eight plain dictionaries in a list,
with a printable, unpadded label of one to 32 characters and a unique
integer in the existing inclusive range. Rebuild each row. These are
working assumptions to test against new examples and the published
behavior. The new tests alone do not specify all of them.
