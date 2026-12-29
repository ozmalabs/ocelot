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

## First controller result

The [first proposal](../evaluation/reports/ocelot_behaviour_20261228/presets-first.json)
passed the 58 earlier checks, all 23 checks in the replacement module
twice and [17 additional checks](../evaluation/repository_coding/behaviour/preset_checks.py).
Reapplying the request returned `already_satisfied` with no changes.
The diff SHA-256 was
`010912de841e1568eb39cc830474bc2fdeab561978fe982a897b75001e4a86ad`.
We opened the production changes after recording this result.

The first assumption about row count and length was wrong for the
two clients. The published JavaScript and Rust both accept at most six
rows with distinct labels and values. Each permits labels of up to
twelve Unicode characters. The published controller also exposes a
direct read method, checks a grant there, validates the callback at
construction and handles only a few provider exceptions.

## Read the two clients

The second instruction takes 245 bytes including the line break. It
identifies both consumers and the action's permission method. The
[editor](../runners/coding/src/operations/projection/clients.rs) follows
the bound array, the row validator, the duplicate checks and the
rejection paths. It records two sets of limits and requires agreement.
The browser and native files now supply evidence from the **published
child**. The three editable modules and both other inputs still come
from the parent.

To preview the second controller from the Ocelot root with Bash,
build the [editor](ocelot-coding-ability.md#try-a-change) and run

```bash
ozma=../ozma
parent=ba143ad4ecb0599da6b5df680cce0e338a0b4a6e
revision=1541fc90a300ec7580b7fbb58146055aa8d39ce6
folder=$(mktemp -d)
git -C "$ozma" archive "$parent" controller/{mesh_activity,mesh_activity_owner,mesh_hci,mesh_intent,mesh_manipulation}.py | tar -xC "$folder"
git -C "$ozma" archive "$revision" web/display/tv-home/manipulation.js ozma-appliance-native/src/adjustment.rs | tar -xC "$folder"
python scripts/ocelot_code.py --root "$folder" --explain \
  --file controller/mesh_activity.py --file controller/mesh_hci.py \
  --file controller/mesh_activity_owner.py --file controller/mesh_intent.py \
  --file controller/mesh_manipulation.py --file web/display/tv-home/manipulation.js \
  --file ozma-appliance-native/src/adjustment.rs \
  --instruction 'Offer presets of label and value from ManipulationAction.adjustment via MeshActivities.surface to build_surface for solo audience under ActivityOwner.current matching term and seat.endpoint' \
  --instruction 'Use limits from ownerPresets and shortcuts with allowed'
```

The text after `with` selects an inherited predicate. This mode adds
a direct provider method which checks that predicate. A noncallable
provider raises `ValueError` at construction. A lookup, I/O or value
error from the callback yields an empty list. Other callback errors
propagate. These are choices built into the reader-based operation.
Only the numeric limits and uniqueness constraints come from the two
readers. Both variants require plain Python types and a printable label,
which is stricter than some of the published checks.

## Comparison after development

The [comparison](../evaluation/reports/ocelot_behaviour_20261228/presets-compare.json)
uses the same guest for all three implementations. The new module
replaces its parent version, so the first two rows overlap.

| Check | First | With both readers | Published |
| --- | ---: | ---: | ---: |
| Seven earlier modules | 58/58 | 58/58 | 58/58 |
| New controller module, twice | 23/23 | 23/23 | 23/23 |
| Original additional checks | 17/17 | 16/17 | 12/17 |
| [Later policy checks](../evaluation/repository_coding/behaviour/preset_policy.py) | 8/14 | 14/14 | 11/14 |
| Inputs with nonempty output | 266/338 | 80/338 | 80/338 |
| Outputs unchanged by both clients | 152/338 | 338/338 | 338/338 |

Each of the 338 inputs went through an Ozma brightness control and
`compile_example`. We passed the resulting rows to the extracted
JavaScript `ownerPresets` in Node and Rust `shortcuts` with its `number`
helper. The revised and published controllers agreed on all those
inputs, including empty results. The first proposal emitted 186 lists
that both clients discarded. The wider bound in the original
`test_limits` accounts for the one missed check in the revised version.

The published version also called the provider for a hidden or
uncontrollable item and retained results after some changes during the
callback. The extra tests prefer to skip the read or withhold the rows.
These are deliberately stronger requirements. They do not establish
whether those changes can occur in the deployed system.

Removing one check or changing one expression at a time in the revised
proposal produced 18 faults. Each caused a new failure on the 30
previously passing extra checks. Replaying the instruction on each
edited tree led to clarification. A [different package](../tests/test_repository_projection.py)
exercises different names, bounds and consumers, with negative cases
for inverted permissions, ambiguous sources and partial edits.

Expanding the five Python inputs to all 418 controller production
modules gave the same two respective diffs. In both inventories the
subject alone still produced no edit. The second diff SHA-256 was
`db199d8b5a38162a138ee04def4102972f6af32241f22204f68731b34677e66b`.
This exercise covers a narrow family of synchronous providers. It
does not cover writing either UI, rendering a device, arbitrary
validator syntax, or proving that the application's existing grant
mechanism enforces the intended policy.

## Reproduce

Use the [evaluation environment](../evaluation/repository_coding/behaviour/README.md#environment-and-source-histories)
with a complete sibling Ozma Git history, the parent controller's
Python dependencies, Node and the editor's offline Rust dependencies.
The commands create disposable inputs. Only the last command needs
the published production changes.

```bash
export OZMA_NO_LLM=1
out=$(mktemp -d)
package=evaluation.repository_coding.behaviour
python -m "$package.presets" --siblings .. --output "$out/parent.json"
python -m "$package.preset_trial" --siblings .. --folder "$out/answer" --output "$out/initial.json"
python -m "$package.preset_compare" --siblings .. --output "$out/compare.json"
```

To repeat the initial capability check, build the editor from `311ea0a4`
before running the first command. Use `88b21240` for the first proposal
and `6cd63b0c` for the client comparison. The initial program reports
the guided status of the binary currently installed. The reader-based
comparison checks that the earlier diff is still byte-identical.
