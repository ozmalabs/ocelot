# Independent repair experiment

Read the [selection and acceptance rules](../../../docs/ocelot-independent-repair.md)
before using this directory. The experiment uses a narrow, local subset of
SWE-bench Verified. It is separate from official scores and from the
[ten taught tasks](../pilot/README.md). The raw inputs, original patches,
issue text, test names and native graphs stay in a private scratch directory.

## Reproduce the two conditions

Use Linux, bubblewrap with unprivileged user namespaces, Python 3.14 with
`pyarrow==23.0.1` for data import and a local SDK clone for the separate
transfer screen. Run from the root of a checkout of the frozen Ocelot
commit listed in the first seal. Build the original editor from `77eb426b`
in a separate checkout. Use the debug profile for both binaries. Binary
digests can differ across machines and compilers. The editor uses no
model service, Python interpreter or repository commands to read a ticket.

```bash
set -eu
work=$(mktemp -d)
export PYTHONPATH="$PWD:$PWD/runners/dsl/python"
git worktree add --detach "$work/before" 77eb426b
cargo build --locked --manifest-path "$work/before/runners/coding/Cargo.toml"
cargo build --locked --manifest-path runners/coding/Cargo.toml
cp "$work/before/runners/coding/target/debug/ocelot-code" "$work/original"
cp runners/coding/target/debug/ocelot-code "$work/editor"
rev=$(git rev-parse HEAD)
base=https://huggingface.co/datasets/SWE-bench/SWE-bench_Verified/resolve
curl -fLsS "$base/78f471bf655a3137b2e8a75af1501690ec009ec3/data/test-00000-of-00001.parquet" -o "$work/data"
uv python install 3.10.20 --no-bin -i "$work/python"
py="$work/python/cpython-3.10.20-linux-x86_64-gnu"
uv pip install --python "$py/bin/python3.10" --target "$work/deps" -r evaluation/repository_coding/repair/requirements.txt
study() { python -m evaluation.repository_coding.repair "$@"; }
study select --parquet "$work/data" --public "$work/public"
study fetch --public "$work/public" --repo "$work/django.git"
common=(--repo "$work/django.git" --public "$work/public" --jobs 2)
binary=(--editor "$work/editor" --revision "$rev")
study ticket "${common[@]}" "${binary[@]}" --original "$work/original" --output "$work/first"
study sdk --repo ../ozma-sdk "${binary[@]}" --original "$work/original" --output "$work/sdk"
checks=(--parquet "$work/data" --first "$work/first" --python "$py" --deps "$work/deps")
study assisted "${common[@]}" "${binary[@]}" "${checks[@]}" --output "$work/second"
study grade "${common[@]}" "${checks[@]}" --assisted "$work/second" --output "$work/grade.json"
study sdk-grade --repo ../ozma-sdk --first "$work/sdk" --output "$work/sdk-grade.json"
git worktree remove "$work/before"
```

## What counts

* The selector verifies the raw dataset digest. It uses hunk counts, scope
  and the existence of controls to sample. Only the issue, ID, base and
  selection metadata leave that stage. Do not look at any solution or new
  test until every first ticket answer is sealed.
* The input for both Django conditions is the literal issue and all eligible
  `django/**/*.py` files at the pinned Git parent, including top-level
  modules. Existing test infrastructure under `test/` is ineligible for edits.
  For the SDK the editor gets the commit subject and the normal eligible
  files on its first parent. Excluded subjects remain in the denominator.
  The comparison baseline receives the same bytes and its original input
  limits. Report a size refusal separately.
* An answer includes a source digest, a patch or a refusal, wall time and
  the native record. Write each answer once and verify its digest before
  grading. Only the digest and summary are public. Timings exclude Git and
  environment preparation. At most 600 seconds per answer and 256 candidate
  runs are allowed. The parent is extra. Confirmation and testing competing
  edits spend the same budget. If setup is interrupted, resume using the
  same directory and inputs. Do not rerun a submitted answer.
* The assisted observer applies the test patch only to the guest's test
  directory. It enumerates a Django suite to identify the requested test
  unambiguously by ID, historical unittest spelling or short description.
  Only the first failing check executes. The editor sees coverage and a
  short failure diagnostic on the parent and named results thereafter.
  It never receives test bodies, grading labels, reference code or a path
  on the host. Every trial overlays one source and uses a fresh Python
  process with read-only inputs and no network. This is for trusted local
  checks. It does not establish that arbitrary code is safe to run.
* Grade the original parent, every submission and the upstream repair on
  the same failure and preservation lists. Required checks that are missing,
  skipped, ambiguous or unavailable prevent credit. Keep the score on all
  selected tickets. Verify a proposed patch applies to the returned bytes.
  Track source equality, syntax equality, differing behavior and manual
  review separately. A matching AST or passing public result alone is
  insufficient. The SDK screen concerns edit scope and exact file recovery.
  It does not establish passing tests on SDK changes.
* Time savings require a separate prospective human comparison. The
  machine durations in these records cannot answer that question.
