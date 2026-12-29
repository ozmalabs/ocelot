# A preview that depends on another learned edit

30 December 2026. Start at `c1a989b0`. With [two lessons](ocelot-missing-inputs.md)
a person can supply a missing name, check the first preview in a
temporary copy and issue the original instruction again. Can the
graph check both together before returning a single patch?

[Learning action models from partial traces](https://www.sciencedirect.com/science/article/abs/pii/S0004370224001929)
studies what observations tell us about preconditions and effects.
[RVReplan](https://www.sciencedirect.com/science/article/pii/S0957417426034135)
looks at discrepancies between expected and observed execution.
A parameter can parse correctly while changing the wrong interface.
We want the original observer to confirm the change at the actual
use of the name. The developer still has to choose how to supply it.

## Plan

```mermaid
flowchart LR
 A[Request an edit] --> B[Identify one unmet need]
 C[Explicit second instruction] --> D[Check against current suggestions]
 B --> D
 D --> E[Preview a supplier against the original file]
 E --> F[Read back the intermediate file in memory]
 F --> G[Reissue the original request]
 G --> H[Check site, scope, expected effect and both lessons]
 H --> I[One reviewable patch]
 H --> J[Withhold both edits on a mismatch]
 D --> J
 E --> J
```

1. Reuse the ordinary evidence, permission and readback checks
   at every stage. The graph asks the adapter for observations.
   The adapter never writes or executes project files.
2. Require one supported supplier with the right words and the
   same owner. Require a single use at the original site. Check
   the compiler observed the promised new local in that scope
   and the old matching record survived the first edit.
3. Reload after teaching and between observations. Remove a
   rule or example, change the offer, try a different file,
   choose the wrong enclosing record, omit a needed effect and
   introduce an extra effect. Try non-code records too.
4. Compare with the [two manual previews](ocelot-instructed-insertions.md#ozagia)
   and the closed history. Count a pair of edits separately from
   a complete file. Execute generated examples in isolation and
   preserve the original sources.

## Try one combined preview

In a fresh Bash session, use the [normal environment](ocelot-native-learning.md#environment-for-the-history-exercises).
The following creates an isolated repository. Two short examples
teach a call change and two more teach the meaning of an optional
parameter. The first command on `service.py` asks where the missing
name should come from. Here the developer explicitly chooses the
keyword option with a default of `False`.

```bash
set -eu
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/app"
git init -q "$repo"
printf 'def act(limit):\n    result = data.get(item)\n    return result\n' > "$repo/a.py"
printf 'def act(tag):\n    result = disk.read(x, y, mark=x)\n    return result\n' > "$repo/b.py"
printf 'def shop(item): pass\n' > "$repo/c.py"
printf 'def visit(x, y, z): pass\n' > "$repo/d.py"
printf 'def send(a, b):\n    result = client.push(a)\n    return result\n' > "$repo/service.py"
git -C "$repo" add --all
git -C "$repo" -c user.name=Guide -c user.email=demo@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm original

printf 'def act(limit):\n    result = data.get(item, limit=limit)\n    return result\n' > "$repo/a.py"
printf 'def act(tag):\n    result = disk.read(x, y, mark=x, tag=tag)\n    return result\n' > "$repo/b.py"
printf 'def shop(item, *, cost=None): pass\n' > "$repo/c.py"
printf 'def visit(x, y, z, *, fast=True): pass\n' > "$repo/d.py"

teach_ocelot_pair() {
  local first="$1" second="$2" start="$3" saved="$4" cue1="$5" cue2="$6" id
  shift 6
  python -m scripts.ocelot_code --root "$repo" --file "$first" --learn-edits \
    --unit auto --describe-edit "$cue1" --save-session "$start" "$@" \
    --json > "$work/first.json" || test $? -eq 2
  id=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")
  python -m scripts.ocelot_code --root "$repo" --file "$second" --learn-edits \
    --lesson "$id" --describe-edit "$cue2" --load-session "$start" --save-session "$saved"
}
teach_ocelot_pair a.py b.py "$work/a" "$work/b" 'pass limit to data.get' 'pass tag to disk.read'
teach_ocelot_pair c.py d.py "$work/c" "$work/d" 'give shop keyword cost default None' \
  'give visit keyword fast default True' --load-session "$work/b"

python -m scripts.ocelot_code --root "$repo" --file service.py --load-session "$work/d" \
  --ask-edit 'pass rows to client.push' || test $? -eq 2
python -m scripts.ocelot_code --root "$repo" --file service.py --load-session "$work/d" \
  --ask-edit 'pass rows to client.push' --supply-edit 'give send keyword rows default False'
git -C "$repo" diff --exit-code -- service.py
```

The first request prints `give send keyword rows default <word 6>`
and exits with status 2. The second shows this patch in one review.

```diff
-def send(a, b):
-    result = client.push(a)
+def send(a, b, *, rows=False):
+    result = client.push(a, rows=rows)
     return result
```

Use `--supply-edit` with `--ask-edit` and one file. Both instructions
must already be learned. The first request must identify one missing
value. If there is more than one call, use `--target-site` for the
intended use. The alternative has to match one current suggestion.
The JSON `changed_sites` are relative to the original source. Each
entry of `steps` lists its own input, result and changed lines. The
second request sees the first result in memory. Neither operation
writes to disk. A missing or ambiguous step withholds both edits.

The [graph](../scripts/gen_binding_transfer_seed.py) checks the
evidence again after every observed step. At the use it compares the
field values, groups, context, ordinal, number of occurrences, owner
and position of the enclosing declaration. Only the required name
can have been added to the set of locals. At `f7905653` this also
works with a non-code example. The graph asks for a stall to be
stocked with a missing item before packing it. Restarting between
the steps preserves the decision. A change to the inventory, stall,
version, source or lessons can invalidate it.

## What changed

* In the [Ozagia replay](../evaluation/reports/ocelot_native_20261229/combined-forward.json)
  of `16c7f952` both syntax units were inferred. The combined request
  on the original file produced the same two changes as the separate
  previews. The call at line 508 moved to line 509 in the intermediate
  version. The docstring is still missing. We did not execute this file.
* In the same run, the agent produced 48 out of 48 exact previews on
  generated programs and left 192 controls unchanged. The harness
  applied the patches in temporary directories. It executed the exact
  results, checking the default, explicit keyword and rejection of an
  extra positional argument.
* In the [closed history](../evaluation/reports/ocelot_native_20261229/combined-history.json)
  eight of ten suggestions produced the same combined patch as the
  separate previews. Repetition changed none. Two suggestions in one
  file needed a site. Either site could be selected explicitly. Seven
  of the original eight matched the recorded call. Both exact pairs
  come from [the same underlying change](ocelot-missing-inputs.md#comparing-two-changes-with-the-recorded-edits).
  No complete file matched.

The first comparison above counted one distinct pair at `24b2a2a1`
and `5265a42e`. After [exposing nested calls](ocelot-call-history.md#nested-calls-and-addresses)
at `9fa68580` the [same exercise](../evaluation/reports/ocelot_native_20261229/combined-nested.json)
gave 12 suggestions. Four needed sites. All eight combined patches
repeated unchanged and matched the recorded call. Three also
matched the parameter list. After counting a shared SDK and Ozagia
change once, **two of 17 distinct examples matched both parts**.
The new match forwards `max_file_bytes` to `Volume` in SDK `5e89dc8c`.
No complete file matched. The reports at `84f77422` and `0abae193`
were byte for byte identical to this replay.

The instructor chose the source of the name and filled any open
words. An edit satisfying this local dependency can still break an
interface, an external caller or evaluation of a default expression.
Review the patch and run the project's own tests before using it.

After [preparing the historical inputs](ocelot-instructed-insertions.md#historical-results)
repeat the checks with the following commands.

```bash
python -m evaluation.repository_coding.forward_option --combined ../ozagia "$out/combined.json"
python -m evaluation.repository_coding.prerequisite_checks --combined "$out" "$out/combined-history.json"
```

## What syntax can establish about a supplied word

Two demonstrations can disagree on a precise node name and still
agree on a broader property. For instance, Python `None` and
`False` are different grammar symbols. When they are the only
examples, the earlier intersection lost the entire constraint
on a default value. Even an unbound variable or a new call could
pass the readback.

For a named child the parser now also exposes its immediate
grammar categories and whether it is a leaf. The same intersection
in the graph can preserve these facts across unlike node names.
In Python and JavaScript the new tests accept a third Boolean
spelling and a number. They reject names, member access, arithmetic,
calls and lists when taught from those two simple defaults. Adding
another demonstration can change that conclusion.

This is a syntax check. It can reject a negative number or quoted
string because the grammar exposes several parts. It can admit
JavaScript `this` in the same grammar class. Review the meaning and
lifetime of the default and any references in it.
