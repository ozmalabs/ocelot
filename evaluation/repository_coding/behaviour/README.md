# Reproduce a repository repair comparison

The [coding guide](../../../docs/ocelot-coding-ability.md) is the
starting point for a single supervised job. This directory measures
first proposals, development replays and guided edits under different
levels of instruction. Run the experiments on Linux in disposable
directories. Use the editor to print proposals. Never apply the proposed
diffs to the repositories under test.

## What the editor sees

1. `cases.py` enumerates first-parent changes in a fixed digest order.
   It keeps changes with a small Python implementation diff and an
   accompanying test file. The code under repair comes from the parent.
   The reference comes from the child. Screening checks both full test
   inventories before selecting a task.
2. `select.py` or `large.py` records exclusions. The latter keeps test
   functions intact in batches of at most eight functions. A batch can
   contain several parametrizations of the same check.
3. `submit.py` gives the editor the commit message and implementation
   sources. Public checks include one failing and two passing functions
   with all their parameters. Hidden functions and their decorators are
   removed from the public file. The ordinary editor sees outcomes and
   execution traces. The condition experiment can additionally observe
   branch decisions. Neither experiment supplies test source as examples.
4. `grade.py` verifies the selection, observer, executed suites and sealed
   answers. It checks the reported revisions against the applied patch,
   re-runs the complete test module and compares executable syntax.
   A different passing implementation is reported separately. Failure to
   set up a task during screening differs from an error after selection.
5. `challenge.py` runs extra distinguishing cases designed after opening
   the answers. These cannot improve the original score. `order.py`
   compares a repeated pytest run that starts with earlier failures to
   an ordinary run using the same editor.

Each editor receives 128 trials and 300 seconds per condition. A
confirmation costs a trial. So do condition probes and a second parent
run. The initial observation is free. A ticket alone runs no tests.
Wall time includes setup. Worker counts and machine load affect it.

## Environment and source histories

The recorded comparisons used Python 3.14.10 including
`/usr/bin/python3`, bubblewrap 0.13.1, Git, Rust 1.100.1 and the
editor's locked Cargo dependencies. Installed distribution versions
were pytest 9.0.2, pluggy 1.6.0, iniconfig 2.3.0, packaging 26.3,
Pygments 2.21.0 and typing_extensions 4.16.0. The pytest guest stages
selected Python files from those packages. It has no network, project
plugins or host site directories. `large.py` pins the exact bytes of
`typing_extensions.py`.

Start from an Ocelot checkout. Use bare Git repositories named
`<project>.git` under the library directory. Each must contain the
specified tip, its first-parent history, file blobs and parent commits.
The [library trial](../../../docs/ocelot-library-transfer.md) lists
the eleven source repositories, local names and tips. The following commands
prepare that comparison.

```bash
set -eu
export OZMA_NO_LLM=1
out=$(mktemp -d)
libs="$out/libraries"
mkdir "$libs"
git clone --bare https://github.com/msiemens/tinydb.git "$libs/tinydb.git"
git clone --bare https://github.com/grantjenks/python-sortedcontainers.git "$libs/sortedcontainers.git"
git clone --bare https://github.com/jmespath/jmespath.py.git "$libs/jmespath.git"
git clone --bare https://github.com/lark-parser/lark.git "$libs/lark.git"
git clone --bare https://github.com/Python-Markdown/markdown.git "$libs/markdown.git"
git clone --bare https://github.com/pyparsing/pyparsing.git "$libs/pyparsing.git"
git clone --bare https://github.com/theskumar/python-dotenv.git "$libs/dotenv.git"
git clone --bare https://github.com/davidhalter/parso.git "$libs/parso.git"
git clone --bare https://github.com/pygments/pygments.git "$libs/pygments.git"
git clone --bare https://github.com/tqdm/tqdm.git "$libs/tqdm.git"
git clone --bare https://github.com/jg-rp/python-jsonpath.git "$libs/jsonpath.git"
git worktree add --detach "$out/evaluator" 237f1213
for editor in a58ee2b8 3b0ee08a b57c0e0f; do
    git worktree add --detach "$out/$editor" "$editor"
    cargo build --locked --manifest-path "$out/$editor/runners/coding/Cargo.toml"
done
```

Use a clean interpreter environment without a PYTHONPATH pointing at
another Ocelot version. Build a distinct binary for each revision.
File locations and build environments can affect binary digests. Preserve
the digest with each submission. The evaluator and its Python guest stay
fixed for both sides of any comparison.

## Freeze and grade

```bash
(
    cd "$out/evaluator"
    package=evaluation.repository_coding.behaviour
    python -m "$package.large" --general --libraries "$libs" --jobs 2 --output "$out/selection.json"
    for editor in a58ee2b8 3b0ee08a b57c0e0f; do
        role=revised
        if [ "$editor" = a58ee2b8 ]; then role=baseline; fi
        python -m "$package.submit" --role "$role" --revision "$(git rev-parse "$editor")" \
            --editor "$out/$editor/runners/coding/target/debug/ocelot-code" \
            --libraries "$libs" --selection "$out/selection.json" --jobs 2 --output "$out/$editor.json"
    done
    for editor in 3b0ee08a b57c0e0f; do
        python -m "$package.grade" --selection "$out/selection.json" --libraries "$libs" \
            --baseline "$out/a58ee2b8.json" --revised "$out/$editor.json" --output "$out/$editor-grade.json"
    done
)
```

Use a new output path for each invocation. Keep the `.private`
directories next to their manifests. They include answers, source
and traces and do not belong in Git. The only pre-grading information
needed is the aggregate screening count, the pinned selection hash
and whether each submission completed. Seal all planned variants before
looking at individual tasks, tests, patches or scores. The grader refuses
a changed manifest, runtime, parent, inventory or reference result.
The committed reports are summaries of completed runs. Replaying
published tasks measures development behavior.

## Compare test order

Run this part from a checkout containing the current evaluator at
`a84d4d4d` and the new pytest runner. Build the comparison editor at
`90971e11`. Use the same selection and source histories as above.

```bash
git worktree add --detach "$out/order-editor" 90971e11
cargo build --locked --manifest-path "$out/order-editor/runners/coding/Cargo.toml"
package=evaluation.repository_coding.behaviour
python -m "$package.submit" --role order --revision "$(git rev-parse 90971e11)" \
    --editor "$out/order-editor/runners/coding/target/debug/ocelot-code" \
    --libraries "$libs" --selection "$out/selection.json" --jobs 2 --output "$out/order.json"
python -m "$package.order" --selection "$out/selection.json" --libraries "$libs" \
    --submissions "$out/order.json" --output "$out/order-grade.json"
```

The new runner reports collection order separately from execution order.
It repeats the **entire** parent inventory. A changed outcome or diagnosis
ends the attempt. If the inventory and diagnoses agree, the editor uses
the second trace on its own. It measures each proposed edit in the usual
order and confirms the chosen edit with the original failures first.
The comparison reports additional source locations reached by failing
checks, counting distinct file and line pairs once per task.

## Other selections and observers

| Selection | Command after `python -m evaluation.repository_coding.behaviour.` | Source histories |
| --- | --- | --- |
| Click | `select --calibration` | [Calibration](../../../docs/ocelot-behavioural-repair.md#comparison-rules-fixed-before-opening-the-new-examples) |
| First library trial | `select` | [Four utility packages](../../../docs/ocelot-behavioural-repair.md#comparison-rules-fixed-before-opening-the-new-examples) |
| PyDash | `large` | Same PyDash tip, additional pinned support |
| Cross-package trial | `large --cross` | [Three packages](../../../docs/ocelot-cross-package-repair.md#sampling-fixed-before-setup) |
| Later library trial | `large --general` | [Eleven packages](../../../docs/ocelot-library-transfer.md#decisions-before-screening) |
| Collections | `large --collections` | [Twelve packages](../../../docs/ocelot-collection-repair.md#independent-selection-fixed-before-screening) |

Pass `--libraries` and `--output` to each selector. For Click, repeat
`--calibration` during submission and grading. A dated PyDash parameter
ID can change on replay. Use `grade --pydash-date-ids` only for the
batched PyDash selection. The grader verifies both original outcome
digests with that one label restored.

The initial cross-package comparison used `5f7e2e7a` for selection,
submission and grading. The separate return-event comparison used
`e0379f55`. The development runs on all four earlier groups used
`bcf28b53` with the revised observer. For the later cross-package
probes run `challenge --development` at `a2b47add` with
`--libraries`, `--selection`, `--revised` and `--output`.
This evaluator runs extra parent and reference checks even when the
editor withheld a patch. The report omits the candidate for a refusal.

Use `237f1213` for the later library selection, ordinary submissions
and grading. Its four additional challenges were run with the probes
from `c3317c9c`. Repeat `challenge --development` with the extended
probes from `841ba847` for the fifteen-task replay. Preserve the
original guest. When replaying probes from a later commit, place only
`challenge.py`, `cross_probes.py` and `library_probes.py` in the
disposable evaluator if they are present in the specified version.
The cross-package test-order follow-up used editor `c46ac99c`. It
distinguishes relocated object addresses in pytest diagnostics.

## Compare which test information the editor can use

Use the [collection package names and tips](../../../docs/ocelot-collection-repair.md)
for bare clones in `$libs`. Check out `a146e9ed` as the evaluator for
`large --collections` and for ordinary grading. Use the same commands as
the [earlier comparison](#freeze-and-grade), replacing `--general` with
`--collections` and the three revisions with `a58ee2b8`, `90971e11`
and `ba0eacf7`. Use `39ab2ada` as an additional revised editor for the
development replay. Use fresh names for every manifest.

Run the following from a separate checkout of `39ab2ada`, building
the editor in that checkout. Set `selection` to the full path of
the collection selection JSON from the previous step. The role
`assertions` repeats ordinary checks and then gives the editor the
same reduced file as evidence. Separate digests cover test source
and the guest execution environment. When a proposal uses the
assertions, the evaluator checks its link to method entry and each
observed example in that revision. The confirmation runs without tracing.

```bash
set -eu
package=evaluation.repository_coding.behaviour
cargo build --locked --manifest-path runners/coding/Cargo.toml
python -m "$package.submit" --role assertions --revision "$(git rev-parse HEAD)" \
    --editor "$PWD/runners/coding/target/debug/ocelot-code" --libraries "$libs" \
    --selection "$selection" --jobs 2 --output "$out/assertions.json"
python -m "$package.study" --role assertions --libraries "$libs" --selection "$selection" \
    --submissions "$out/assertions.json" --output "$out/assertions-grade.json"
python -m "$package.challenge" --development --examples assertions --libraries "$libs" \
    --selection "$selection" --revised "$out/assertions.json" --output "$out/assertions-extra.json"
python -m "$package.precedence" --libraries "$libs" --selection "$selection" \
    --output "$out/constructor-policy.json"
```

For the ordinary replay use `challenge --development` without
`--examples`, pointing `--revised` at the ordinary revised manifest.
For the earlier record comparison run `submit` and `study` with
`--role records` at `1d5da8ec` using editor `6cd63b0c`. Keep those
results separate. Record mode restricts the operations being tried.

For the sibling workloads see [guided transfer](../../../docs/ocelot-guided-transfer.md),
[repository methods](../../../docs/ocelot-repository-methods.md)
and [the repair study](../repair/README.md). These depend on the named
local histories and separate trusted test inputs.
