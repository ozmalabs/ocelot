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

## Results

[Before](../evaluation/reports/ocelot_native_20261229/observed-first.json)
and [after](../evaluation/reports/ocelot_native_20261229/observed-transfers.json),
the instruction alone produced no patch in all 70 synthetic cases.
A teacher supplied a final observation in each run and answered
only the graph's questions. Earlier results for the explicit
grammar views and later results for both views matched exactly.

| Choice of view | JavaScript | Python | Additional readings |
| --- | ---: | ---: | ---: |
| First automatic choice | 0/35 | 0/35 | 0 |
| Explicit view | 35/35 | 35/35 | 174 |
| Revised automatic choice | 35/35 | 35/35 | 174 |

For the successful runs the complete generated source matched
and all 336 controls preserved their original results. Reversing
each patch reproduced the original loss. Applying every possible
edit fixed the end result but broke all 336 controls. In Python
the driver passes the extra argument only when the callback
declares it. JavaScript allows extra arguments on every call.

On the status example the selected wrapper restored the notice
for 429. It left 404 and the other caller alone. Reversing the
site labels caused an incorrect proposal. The expected notice
was still missing and the other caller displayed it twice.
An honest report from the wrong site can be enough to mislead the
learner. A separate test of the patched behaviour matters.
The [next experiment](ocelot-check-feedback.md#result) gives
the graph those results and repeats the request after a restart.

Run `python -m evaluation.repository_coding.observed_transfers /tmp/NEW.json`
with an unused output path and Node installed. Use `84f77422`
for the first measurement and `0abae193` for the second. The
[evaluator](../evaluation/repository_coding/observed_transfers.py)
executes only its local fixtures. It checks proposed bytes before
execution. These cases are controlled exercises, with no new
repository failures or independent ticket successes.

## Ask for an observation

Run from the Ocelot checkout with the
[practice dependencies](ocelot-coding-ability.md#learn-from-a-working-edit).
Teach a parameter and its use together. In the new file the
callbacks run in the order `join`, `east`, `west`. No target
position is selected. The [executable check](../tests/test_transfer_observations_migrated.py)
runs a local JavaScript fixture to obtain these readings.

```bash
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1
work="$(mktemp -d)"
repo="$work/demo"
git init -q "$repo"
printf 'init(s => fetch(s));\n' > "$repo/first.js"
printf 'const fn = input => post(input);\n' > "$repo/second.js"
git -C "$repo" add first.js second.js
git -C "$repo" -c user.name=Demo -c user.email=demo@example.org commit -qm start
printf 'init((s, limit) => fetch(s, limit));\n' > "$repo/first.js"
printf 'const fn = (input, tag) => post(input, tag);\n' > "$repo/second.js"
ocelot_trace() { python -m scripts.ocelot_code --root "$repo" "$@"; }
ocelot_trace --file first.js --learn-edits --unit auto --describe-edit 'carry limit into fetch' \
    --save-session "$work/one" --json > "$work/shown.json" || test "$?" -eq 2
id=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/shown.json")
ocelot_trace --file second.js --learn-edits --lesson "$id" --describe-edit 'carry tag into post' \
    --load-session "$work/one" --save-session "$work/two"
cat > "$repo/app.js" <<'EOF'
const east = count => notify(count);
const west = body => notify(body);
const join = ticket => notify(ticket);
EOF
pin=$(sha256sum "$repo/app.js" | cut -d' ' -f1)
ask_transfer() {
    printf '{"sources":{"app.js":"%s"},"runs":[{"name":"queue","steps":[%s]}]}\n' \
        "$pin" "$1" > "$work/observed.json"
    ocelot_trace --file app.js --ask-edit 'carry alert into notify' --load-session "$work/two" \
        --observations "$work/observed.json" --save-session "$work/$2"
}
bad='{"site":"2","expected":true,"actual":false}'
ask_transfer '{"site":"3"},{"site":"1"},'"$bad" first || test "$?" -eq 2
```

The graph asks for the reading at step two, on line 1. After
learning that the value was already wrong there, it asks about
step one, on line 3. Supply that reading and check the preview.

```bash
middle='{"site":"1","expected":true,"actual":false}'
ask_transfer '{"site":"3"},'"$middle,$bad" second || test "$?" -eq 2
start='{"site":"3","expected":true,"actual":true}'
ask_transfer "$start,$middle,$bad" third
```

The only change should be `(count, alert) => notify(count, alert)`.
Repeating the instruction without observations still needs a location.
Use 1 to 32 named runs, each with up to 64 steps. Each step names a
record in execution order. A site is a one-based line, optionally
with a one-based byte column, prefixed by the path for multiple files.
Both values must be supplied together when known. Use short text,
integers, booleans or null. The last step must have both readings.
Keep observations and sessions private. Never put secrets in the
examples. Source hashes bind the report to the files. They cannot
establish who supplied a reading or whether it is true.
