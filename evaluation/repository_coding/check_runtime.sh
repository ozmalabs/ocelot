#!/usr/bin/env bash
# Exercise only the checkout's graph runtime, the CLI and the adapters used below.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
userbase="$(python -m site --user-base)"
visible=(
    runners/dsl/python substrate
    domains/{__init__,binding_transfer,code_practice,repository_snapshot,row_practice,ts_ingest}.py
    scripts/{__init__,ocelot_code}.py
    seeds/{binding_transfer,function_practice}.json
)
mounts=()
for file in "${visible[@]}"; do
    mounts+=(--ro-bind "$root/$file" "$root/$file")
done

# Mount only the files above over the checkout. No alternate checkout
# on PYTHONPATH, no evaluation helpers, editor or offline rule authors.
run_isolated_graph() {
    env -i PATH="$PATH" LANG=C.UTF-8 LC_ALL=C.UTF-8 \
        PYTHONUSERBASE="$userbase" PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$root:$root/runners/dsl/python" \
        HOME=/tmp/home XDG_CACHE_HOME=/tmp/home/cache XDG_STATE_HOME=/tmp/home/state \
        OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1 OZAGIA_EVAL_LIVE=0 OCELOT_TEST_LIVE_STATE=0 \
        OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=2 \
        bwrap --new-session --die-with-parent --unshare-net --unshare-pid --unshare-ipc \
            --ro-bind / / --dev /dev --proc /proc --tmpfs /run --tmpfs /tmp --dir /tmp/home \
            --tmpfs "$root" "${mounts[@]}" --remount-ro "$root" --chdir "$root" bash -s
}

run_isolated_graph <<'BASH'
set -euo pipefail
test ! -e runners/coding
test ! -e domains/repository_coding.py
test ! -e scripts/gen_binding_transfer_seed.py
test ! -e evaluation
repo=/tmp/code
git init -q "$repo"
printf 'def start(p):\n    setup()\n    run(p)\ndef process(q):\n    setup()\n    run(q)\n' > "$repo/show.py"
printf '[x, 0, y]\n[item.ref, 0, cost[i]]\n' > "$repo/rows.py"
printf 'a = post(user, e)\nb = post(note, f)\nc = post(m, n)\nother(user, e)\npost(item, flag)\n' > "$repo/calls.py"
printf 'if ready(a): log(a)\nif ready(b): log(b)\n' > "$repo/conditions.py"
printf 'left(a, b)\nleft(\n  c,\n  d,\n)\n' > "$repo/sides.py"
printf 'left(not ready, msg)\n' > "$repo/extra.py"
git -C "$repo" add show.py rows.py calls.py conditions.py sides.py extra.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm before
printf 'def start(p):\n    send(p)\n    setup()\n    run(p)\ndef process(q):\n    send(q)\n    setup()\n    run(q)\n' > "$repo/show.py"
cli=(python -m scripts.ocelot_code --root "$repo" --within --json)
"${cli[@]}" --file show.py --learn-edits --save-session /tmp/state > /tmp/lesson
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < /tmp/lesson)

printf 'class Work:\n    def do(self, item):\n        prepare()\n        setup()\n        run(item)\n' > "$repo/use.py"
cp "$repo/use.py" /tmp/original
recall=("${cli[@]}" --load-session /tmp/state --file use.py --recall-edits "$lesson")
"${recall[@]}" > /tmp/question || test "$?" -eq 2
"${recall[@]}" --target-site 3:9 --save-session /tmp/answered > /tmp/answer
cmp /tmp/original "$repo/use.py"
python - <<'PY'
import json
from pathlib import Path

lesson, question, answer = (json.loads(Path("/tmp", name).read_bytes()) for name in ("lesson", "question", "answer"))
if lesson["selection"]["examples"] != 2 or lesson["pattern"] != "supported" or lesson["patch"]:
    raise SystemExit("Expected a learned rule from two changes")
if question["patch"] or question["windows"] != [dict(line=3, column=9, first=4, last=5)]:
    raise SystemExit("Expected one unconfirmed site")
if answer["changed"] != [3] or not answer["patch"]:
    raise SystemExit("Expected one confirmed change")
Path("/tmp/proposal").write_bytes(answer["patch"].encode())
PY
# In a separate session report a broken control and try the same edit again.
request=$(python - <<'PY'
import json
from hashlib import sha256
from pathlib import Path

answer = json.loads(Path("/tmp/answer").read_bytes())
suite = sha256(b"simulated regression").hexdigest()
def report(side, passed, failed):
    return dict(sources={"use.py": answer[side]}, suite_sha256=suite, passed=passed, failed=failed)
Path("/tmp/checks").write_text(json.dumps(dict(parent=report("before", ["quiet"], ["send"]),
                                            candidate=report("after", ["send"], ["quiet"]))))
print(answer["request_id"])
PY
)
python -m scripts.ocelot_code --root "$repo" --load-session /tmp/answered --record-checks "$request" \
    --observations /tmp/checks --save-session /tmp/tested >/tmp/review || test "$?" -eq 2
test -s /tmp/tested
test -s /tmp/review
python -m scripts.ocelot_code --root "$repo" --load-session /tmp/answered --record-checks 4294967295 \
    --observations /tmp/checks --save-session /tmp/invalid 2>/tmp/refusal || test "$?" -eq 2
grep -q 'unknown coding request' /tmp/refusal
test ! -e /tmp/invalid
"${cli[@]}" --load-session /tmp/tested --file use.py --recall-edits "$lesson" --target-site 3:9 \
    >/tmp/withheld || test "$?" -eq 2
python - <<'PY'
import json
from pathlib import Path

review, withheld = (json.loads(Path("/tmp", name).read_bytes()) for name in ("review", "withheld"))
if review["regressed"] != ["quiet"] or review["fixed"] != ["send"]:
    raise SystemExit("Expected one reported regression")
if (withheld["pattern"] != "refuted" or withheld["patch"]
        or withheld["refutations"][0]["comparison_id"] != review["comparison_id"]):
    raise SystemExit("Expected the saved observation to rule out the same patch")
print("The graph remembered a regression without the repository editor or its bridge.")
PY
cmp /tmp/original "$repo/use.py"
git -C "$repo" apply /tmp/proposal
printf 'class Work:\n    def do(self, item):\n        prepare()\n        send(item)\n        setup()\n        run(item)\n' | cmp - "$repo/use.py"
"${recall[@]}" --target-site 3:9 > /tmp/repeat || test "$?" -eq 2
python -c 'import json,sys; sys.exit(bool(json.load(sys.stdin)["patch"]))' < /tmp/repeat
echo "The saved graph produced the expected method after confirmation."

# With the first lesson still in memory, infer a different structure.
printf '[y, 1, x, y]\n[cost[i], 1, item.ref, cost[i]]\n' > "$repo/rows.py"
rows=(python -m scripts.ocelot_code --root "$repo")
"${rows[@]}" --load-session /tmp/state --file rows.py --learn-edits --unit auto \
    --save-session /tmp/second --json > /tmp/rows
second=$(python - <<'PY'
import json
with open("/tmp/rows") as src:
    reply = json.load(src)
if not reply["selection"].get("structures") or reply["selection"]["examples"] != 2 or reply["patch"]:
    raise SystemExit("Expected a second, independent lesson")
print(reply["lesson_ids"][0])
PY
)
test "$second" != "$lesson"
printf '[a + b, 0, orders[j].amount]\n[c, 2, d]\n[e, 0]\n' > "$repo/more.py"
cp "$repo/more.py" /tmp/untouched
reuse=("${rows[@]}" --load-session /tmp/second --file more.py --recall-edits "$second")
"${reuse[@]}" > /tmp/next
cmp /tmp/untouched "$repo/more.py"
git -C "$repo" apply /tmp/next
printf '[orders[j].amount, 1, a + b, orders[j].amount]\n[c, 2, d]\n[e, 0]\n' | cmp - "$repo/more.py"
"${reuse[@]}" --json > /tmp/again || test "$?" -eq 2
python -c 'import json,sys; sys.exit(bool(json.load(sys.stdin)["patch"]))' < /tmp/again
echo "The same graph learned to move and repeat an element without a named unit."

# The two assignments leave the status of the standalone call open.
printf 'a = send(e, user)\nb = send(f, note)\nc = post(m, n)\nother(user, e)\npost(item, flag)\n' > "$repo/calls.py"
cp "$repo/calls.py" /tmp/shown
compare=("${rows[@]}" --file calls.py --learn-edits --unit auto)
"${compare[@]}" --load-session /tmp/second --save-session /tmp/pending >/tmp/first 2>/tmp/prompt || test "$?" -eq 2
grep -qx 'No additional changes proposed\.' /tmp/first
grep -F 'Should the same change apply at 5:1?' /tmp/prompt
request=$(sed -n -E 's/.*--scope-answer ([0-9]+) .*/\1/p' /tmp/prompt)
test -n "$request"
for choice in yes no; do
    "${compare[@]}" --load-session /tmp/pending --scope-answer "$request" "$choice" > /tmp/answer
    cmp /tmp/shown "$repo/calls.py"
    mkdir "/tmp/$choice"
    cp /tmp/shown "/tmp/$choice/calls.py"
    (cd "/tmp/$choice" && git apply --no-index /tmp/answer)
done
sed -e 's/post(m, n)/send(n, m)/' /tmp/shown | cmp - /tmp/no/calls.py
sed -e 's/post(item, flag)/send(flag, item)/' /tmp/no/calls.py | cmp - /tmp/yes/calls.py
echo "Answering about one occurrence distinguished both scopes."

# No distinguishing call. Keep both interpretations across the restart.
printf 'if above(a, 2): log(a)\nif above(b, 2): log(b)\n' > "$repo/conditions.py"
"${rows[@]}" --load-session /tmp/second --file conditions.py --learn-edits --unit auto \
    --save-session /tmp/shared --json > /tmp/both
joint=$(python - <<'PY'
import json
with open("/tmp/both") as src:
    reply = json.load(src)
if reply.get("shared_units") != ["call/argument_list", "if_statement.condition/argument_list"] or reply["patch"]:
    raise SystemExit("Expected both scopes on a single lesson")
print(reply["lesson_ids"][0])
PY
)
printf 'if ready(row[k]): show(k)\nx = ready(m)\nif bool(ready(q)): show(q)\n' > "$repo/view.py"
cp "$repo/view.py" /tmp/plain
both=("${rows[@]}" --load-session /tmp/shared --file view.py --recall-edits "$joint")
"${both[@]}" > /tmp/edits 2> /tmp/explain
grep -F "shared by call/argument_list and if_statement.condition/argument_list" /tmp/explain
cmp /tmp/plain "$repo/view.py"
git -C "$repo" apply /tmp/edits
printf 'if above(row[k], 2): show(k)\nx = ready(m)\nif bool(ready(q)): show(q)\n' | cmp - "$repo/view.py"
"${both[@]}" --json > /tmp/check-again || test "$?" -eq 2
python -c 'import json,sys; sys.exit(bool(json.load(sys.stdin)["patch"]))' < /tmp/check-again
echo "The saved lesson used only the common sites."

# Two different arrangements of the same values. Retain the third arrangement.
printf 'right(b, a)\nright(\n  d,\n  c,\n)\n' > "$repo/sides.py"
"${rows[@]}" --load-session /tmp/shared --file sides.py --learn-edits --unit auto \
    --save-session /tmp/layout --json > /tmp/spaced
sides=$(python - <<'PY'
import json
with open("/tmp/spaced") as src:
    reply = json.load(src)
if not reply["selection"].get("separators") or reply["patch"]:
    raise SystemExit("Expected to retain the separators in each record")
print(reply["lesson_ids"][0])
PY
)
printf 'left(rows[i],  key,)\nleft(x,y)\nleft(a, # note\n b)\nleft(*parts, v)\nleft(i, j=cell)\n' > "$repo/margins.py"
cp "$repo/margins.py" /tmp/before-layout
layout=("${rows[@]}" --load-session /tmp/layout --file margins.py --recall-edits "$sides")
"${layout[@]}" > /tmp/changed
cmp /tmp/before-layout "$repo/margins.py"
git -C "$repo" apply /tmp/changed
printf 'right(key,  rows[i],)\nright(y,x)\nleft(a, # note\n b)\nleft(*parts, v)\nleft(i, j=cell)\n' | cmp - "$repo/margins.py"
"${layout[@]}" --json > /tmp/last || test "$?" -eq 2
python -c 'import json,sys; sys.exit(bool(json.load(sys.stdin)["patch"]))' < /tmp/last
echo "The graph kept each target's layout after a restart."

# An additional demonstration in another file licenses one more form.
printf 'right(msg, not ready)\n' > "$repo/extra.py"
printf "left(not queue.empty,  'done',)\nleft(*items, id)\n" > "$repo/later.py"
later=(--file later.py --recall-edits "$sides")
"${rows[@]}" --load-session /tmp/layout "${later[@]}" --json >/tmp/limited || test "$?" -eq 2
python -c 'import json,sys; sys.exit(bool(json.load(sys.stdin)["patch"]))' < /tmp/limited
"${rows[@]}" --load-session /tmp/layout --file extra.py --learn-edits --lesson "$sides" \
    --save-session /tmp/wider --json >/tmp/more
python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < /tmp/more | grep -qx "$sides"
"${rows[@]}" --load-session /tmp/wider "${later[@]}" >/tmp/extra-patch
git -C "$repo" apply /tmp/extra-patch
printf "right('done',  not queue.empty,)\nleft(*items, id)\n" | cmp - "$repo/later.py"
echo "The third demonstration extended the restored lesson."

# Learn across two files, restore a pending question and check a fresh pair
# of methods. The approved argument belongs to only one of the operations.
test ! -e scripts/practice_extensions.py
for name in one two; do
    printf 'def emit(self):\n    return "%s"\n' "$name" >"$repo/$name.py"
done
git -C "$repo" add one.py two.py
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm methods
for name in one two; do
    printf 'def emit(self, *, detail=False):\n    return "%s"\n' "$name" >"$repo/$name.py"
done
"${rows[@]}" --load-session /tmp/wider --file one.py --file two.py --learn-edits --unit auto \
    --save-session /tmp/extension-methods --json >/tmp/extension-method
method=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' </tmp/extension-method)
printf 'def emit(item):\n    return 3\n' >"$repo/three.py"
"${rows[@]}" --load-session /tmp/extension-methods --file three.py --recall-edits "$method" \
    --save-session /tmp/extension-pending --json >/tmp/extension-offer || test "$?" -eq 2
request=$(python -c 'import json,sys; print(json.load(sys.stdin)["request_id"])' </tmp/extension-offer)
"${rows[@]}" --load-session /tmp/extension-pending --file three.py --answer-edit "$request" carry \
    --save-session /tmp/extension-taught >/tmp/extension-approved
printf 'def emit(entry):\n    return 4\ndef close(entry):\n    return 5\n' >"$repo/four.py"
"${rows[@]}" --load-session /tmp/extension-taught --file four.py --recall-edits "$method" >/tmp/extension-new-method
git -C "$repo" apply /tmp/extension-approved /tmp/extension-new-method
printf 'def emit(item, *, detail=False):\n    return 3\n' | cmp - "$repo/three.py"
printf 'def emit(entry, *, detail=False):\n    return 4\ndef close(entry):\n    return 5\n' | cmp - "$repo/four.py"
echo "The restored answer kept the new input and left another operation alone."

# The graph gets only the first insertion and the earlier pairs.
test ! -e scripts/practice_rows.py
palette=(python -m scripts.ocelot_code --root "$repo" --file palette.js)
list='const palette = [\n  "red",\n  "blue",\n];\n'
table='link(red, "red");\nlink(blue, "blue");\n'
printf '%b%b' "$list" "$table" > "$repo/palette.js"
git -C "$repo" add palette.js
git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org commit -qm palette -- palette.js
added='const palette = [\n  "red",\n  "green",\n  "blue",\n];\n'
printf '%b%b' "$added" "$table" > "$repo/palette.js"
"${palette[@]}" --learn-edits --follow-rows --save-session /tmp/palette --json > /tmp/prompt || test "$?" -eq 2
key=$(python -c 'import json,sys; r=json.load(sys.stdin); assert not r["patch"] and r["correspondence"]["pairs"]==2; print(r["request_id"])' < /tmp/prompt)
"${palette[@]}" --load-session /tmp/palette --answer-edit "$key" use > /tmp/palette.patch
printf '%b%b' "$added" "$table" | cmp - "$repo/palette.js"
git -C "$repo" apply /tmp/palette.patch
printf '%blink(red, "red");\nlink(green, "green");\nlink(blue, "blue");\n' "$added" | cmp - "$repo/palette.js"
echo "A second insertion used the earlier pairs in a JavaScript file."

# Change the teaching only. Neither proposal is part of the installed rules.
test ! -e scripts/practice_neighbours.py
python - <<'PY'
from contextlib import closing
import hashlib
from substrate.world_adapter import WorldAdapter

before = 'plot --axis x -w 3 --range short\nplot "$APP" --axis y -w 5 --range long\n'
source = 'keep -w 6\nplot --axis "top view" -w $(width) --range near\n'
for i, extra in enumerate((' --grid "$LINES"', ' --ticks 7')):
    state = f"/tmp/command-{i}"
    with closing(WorldAdapter.load("/tmp/wider")) as teacher:
        target = before.replace(" -w", extra + " -w")
        lesson = teacher.preview_working_edits("show.sh", target, parent=before, unit="command/*", within=True)
        key, = lesson["lesson_ids"]
        review = teacher.preview_working_edits("plot.sh", source, lesson_id=key, within=True)
        if review["patch"] or review["scope_options"]["fixed"] != ["--axis ", " -w ", " --range"]:
            raise SystemExit("Expected a group question between two varying words")
        teacher.save(state)
    with closing(WorldAdapter.load(state)) as student:
        answer = student.answer_working_edit("plot.sh", source, review["request_id"], "group-1")
        expected = source.replace(" -w $(", extra + " -w $(")
        if answer["changed"] != [2] or answer["after"] != hashlib.sha256(expected.encode()).hexdigest():
            raise SystemExit("Preview did not follow the demonstrated addition")
PY
echo "Changing just the teaching changed the insertion after restart."
BASH

# Add the source readers, sequence and check adapters and isolated unittest driver.
for file in domains/{ast_to_term,function_practice,function_site,practice_checks,repository_checks}.py \
            domains/{practice_callers,practice_completion,practice_joint,practice_keywords,practice_routines,practice_sequence}.py \
            scripts/{ocelot_suite,ocelot_unittest,ocelot_positions,ocelot_keyword_calls}.py; do
    mounts+=(--ro-bind "$root/$file" "$root/$file")
done
run_isolated_graph <<'BASH'
set -euo pipefail
test ! -e domains/code_writing.py
test ! -e domains/repository_coding.py
test ! -e runners/coding
test ! -e scripts/gen_function_practice_seed.py
test ! -e domains/node_checks.py

repo=/tmp/project
git init -q "$repo"
printf 'def a(n): return n * 7\ndef b(m): return m * 7\n' > "$repo/demo.py"
git -C "$repo" add demo.py
git -C "$repo" -c user.name=Example -c user.email=demo@example.invalid commit -qm example
printf 'def a(n): return n * 9\ndef b(m): return m * 9\n' > "$repo/demo.py"
cli=(python -m scripts.ocelot_code --root "$repo" --json)
"${cli[@]}" --file demo.py --learn-edits --unit integer --save-session /tmp/state >/tmp/demo
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' </tmp/demo)
printf 'def cost(n): return n * 7\n' > "$repo/price.py"
printf 'def tax(n): return n * 7\ndef fee(n): return n * 7\n' > "$repo/bill.py"
cat >/tmp/test_cost.py <<'PY'
import unittest, price, bill

class Example(unittest.TestCase):
    def test_cost(self): self.assertEqual(price.cost(2), 18)
    def test_tax(self): self.assertEqual(bill.tax(2), 18)
    def test_zero(self): self.assertEqual(bill.fee(0), 0)
PY
"${cli[@]}" --load-session /tmp/state --recall-edits "$lesson" --file price.py --file bill.py \
    --test-edits /tmp/test_cost.py >/tmp/answer
python - <<'PY'
import json
from pathlib import Path

answer = json.loads(Path("/tmp/answer").read_text())
warning, = answer["checks"]["unchanged_outcomes"]
if (answer["changed"] != ["price.py:1", "bill.py:1"] or len(answer["checks"]["tested"]) != 6
        or warning["probe"] != dict(function="fee", inputs=dict(n=-1), outputs=[-9, -7])):
    raise SystemExit("Expected a two-file patch and a question about fee")
print("The saved graph selected a pair across files and found an input the tests missed.")
PY

# A second teacher shows how to change two different values jointly.
# Reload through the ordinary instruction path, with no lesson or routine ID.
python - <<'PY'
from contextlib import closing
from hashlib import sha256
from substrate.world_adapter import WorldAdapter

def digest(text):
    return sha256(text.encode()).hexdigest()

with closing(WorldAdapter(seeds=())) as agent:
    first = agent.preview_working_edits("a.py", "x = 5\n", parent="x = 1\n", unit="integer",
                                        instruction="move 1 to 5")
    agent.preview_working_edits("b.py", "y = 8\n", parent="y = 2\n",
                                lesson_id=first["lesson_ids"][0], instruction="move 2 to 8")
    routine = None
    for a, b, x, y in [(10, 13, 17, 21), (30, 32, 35, 38)]:
        def check(path, text):
            values = [int(line.split()[-1]) for line in text.splitlines()]
            passed = sum(values) == x + y
            return dict(suite_sha256=digest(f"sum == {x + y}"), sources={path: digest(text)},
                        passed=["sum"] if passed else [], failed=[] if passed else ["sum"])

        steps = [f"move {a} to {x}", f"move {b} to {y}"]
        result = agent.preview_edit_sequence("pair.py", f"a = {a}\nb = {b}\n", steps, checker=check, together=True)
        cue = agent.teach_edit_sequence(result["request_id"], f"replace {a} {b} with {x} {y}", routine_id=routine)
        routine = cue["routine_id"]
    agent.save("/tmp/steps")
PY
printf 'a = 46\nb = 52\n' >"$repo/pair.py"
cat >/tmp/test_sum.py <<'PY'
import unittest, pair

class Example(unittest.TestCase):
    def test_sum(self): self.assertEqual(pair.a + pair.b, 151)
PY
"${cli[@]}" --load-session /tmp/steps --file pair.py --ask-edit "replace 46 52 with 72 79" \
    --test-edits /tmp/test_sum.py >/tmp/pair
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
reply = json.loads(Path("/tmp/pair").read_text())
if (not reply.get("utterance_id") or reply.get("routine", {}).get("instructions") != ["move 46 to 72", "move 52 to 79"]
        or reply["after"] != sha256(b"a = 72\nb = 79\n").hexdigest()
        or Path("/tmp/project/pair.py").read_bytes() != b"a = 46\nb = 52\n"):
    raise SystemExit("One instruction did not recover the two checked changes")
print("An ordinary instruction recovered two steps and checked their combined effect.")
PY

# A new input needs the first lesson at two sites. The fourth
# assignment matches the lesson too, but changing it breaks a check.
printf 'a = 46\nb = 52\nc = 46\nd = 46\n' >"$repo/pair.py"
cat >>/tmp/test_sum.py <<'PY'
    def test_another(self): self.assertEqual(pair.b + pair.c, 151)
    def test_untouched(self): self.assertEqual(pair.d, 46)
PY
"${cli[@]}" --load-session /tmp/steps --file pair.py --ask-edit "replace 46 52 with 72 79" \
    --test-edits /tmp/test_sum.py >/tmp/repeated
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
reply = json.loads(Path("/tmp/repeated").read_text())
joint = reply["joint"]
if (joint.get("repeat", {}).get("step") != 0 or len(joint["selected"]) != 3
        or reply["changed"] != [1, 2, 3]
        or reply["after"] != sha256(b"a = 72\nb = 79\nc = 72\nd = 46\n").hexdigest()
        or Path("/tmp/project/pair.py").read_bytes() != b"a = 46\nb = 52\nc = 46\nd = 46\n"):
    raise SystemExit("One instruction did not transfer to a three-site repair")
print("The saved phrase recovered three changes and left the fourth site alone.")
PY

# Keep the same learned instruction and checks, but move the shared
# value into another file. Both files are needed for every observation.
printf 'a = 46\nc = 46\nd = 46\n' >"$repo/pair.py"
printf 'b = 52\n' >"$repo/rate.py"
cat >/tmp/test_modules.py <<'PY'
import unittest, pair, rate

class Joined(unittest.TestCase):
    def test_sum(self): self.assertEqual(pair.a + rate.b, 151)
    def test_another(self): self.assertEqual(rate.b + pair.c, 151)
    def test_untouched(self): self.assertEqual(pair.d, 46)
PY
"${cli[@]}" --load-session /tmp/steps --file pair.py --file rate.py \
    --ask-edit "replace 46 52 with 72 79" --test-edits /tmp/test_modules.py >/tmp/modules
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import subprocess

reply = json.loads(Path("/tmp/modules").read_text())
original = {"pair.py": b"a = 46\nc = 46\nd = 46\n", "rate.py": b"b = 52\n"}
updated = {"pair.py": b"a = 72\nc = 72\nd = 46\n", "rate.py": b"b = 79\n"}
observed = {f["path"]: f["after"] for f in reply["files"]}
if (not reply.get("utterance_id") or reply["joint"]["repeat"]["step"] != 0
        or observed != {p: sha256(data).hexdigest() for p, data in updated.items()}):
    raise SystemExit("The taught phrase did not transfer to the new file set")
copy = Path("/tmp/preview")
copy.mkdir()
for name, data in original.items():
    if (Path("/tmp/project") / name).read_bytes() != data:
        raise SystemExit("The preview changed a source file")
    (copy / name).write_bytes(data)
subprocess.run(["git", "apply", "--no-index", "-"], cwd=copy, input=reply["patch"].encode(), check=True)
if {p.name: p.read_bytes() for p in copy.iterdir()} != updated:
    raise SystemExit("The combined patch did not reproduce both files")
print("A single-file lesson transferred to two modules with one request after reload.")
PY

# Split the second value as well. Neither pair repairs both sums.
printf 'b = 52\ne = 52\n' >"$repo/rate.py"
sed 's/rate\.b + pair\.c/rate.e + pair.c/' /tmp/test_modules.py >/tmp/test_sums.py
"${cli[@]}" --load-session /tmp/steps --file pair.py --file rate.py --explain \
    --ask-edit "replace 46 52 with 72 79" --test-edits /tmp/test_sums.py >/tmp/sums 2>/tmp/causes
grep -F 'Lines pair.py:1, rate.py:1 repaired ' /tmp/causes |grep -F test_sum
grep -F 'Lines pair.py:2, rate.py:2 repaired ' /tmp/causes |grep -F test_another
python - <<'PY'
import json
from pathlib import Path
import shutil
import subprocess

reply = json.loads(Path("/tmp/sums").read_text())
copy = Path("/tmp/sums-copy")
copy.mkdir()
for name in ("pair.py", "rate.py"):
    shutil.copy(Path("/tmp/project") / name, copy / name)
subprocess.run(["git", "apply", "--no-index", "-"], cwd=copy, input=reply["patch"].encode(), check=True)
if (len(reply["joint"]["reasons"]) != 2 or len(reply["joint"]["tested"]) != 13
        or (copy / "pair.py").read_bytes() != b"a = 72\nc = 72\nd = 46\n"
        or (copy / "rate.py").read_bytes() != b"b = 79\ne = 79\n"):
    raise SystemExit("The explained patch did not reproduce both sums")
print("The same phrase repaired two separate sums and preserved the fifth value.")
PY

# With the same files and words, omit the test of the other sum.
# One prompt leaves two choices. A trusted check answers both.
sed '/def test_another/d' /tmp/test_sums.py >/tmp/test_east.py
sed '/def test_sum/d; /def test_untouched/d' /tmp/test_sums.py >/tmp/test_west.py
pair=("${cli[@]}" --load-session /tmp/steps --file pair.py --file rate.py \
      --ask-edit "replace 46 52 with 72 79" --test-edits /tmp/test_east.py --explain)
"${pair[@]}" >/tmp/missing 2>/tmp/open
grep -F 'Should step 1 also change line pair.py:2?' /tmp/open
grep -F 'Should step 2 also change line rate.py:2?' /tmp/open
"${pair[@]}" --test-edits /tmp/test_west.py >/tmp/closed 2>/tmp/checked
python - <<'PY'
import json
from pathlib import Path
first, second, expected = [json.loads(Path("/tmp/" + item).read_text()) for item in ("missing", "closed", "sums")]
if (first["changed"] != ["pair.py:1", "rate.py:1"]
        or len(first["joint"]["unchanged_outcomes"]) != 2
        or second["joint"].get("unchanged_outcomes") or second["patch"] != expected["patch"]):
    raise SystemExit("The added check did not settle both questions")
print("An extra test answered two questions and restored the complete patch.")
PY

# The instruction still works if both syntax units share a source line.
printf 'a, b = (46, 52)\n' >"$repo/pair.py"
sed '/def test_another/d; /def test_untouched/d' /tmp/test_sum.py >/tmp/test_inline.py
"${cli[@]}" --load-session /tmp/steps --file pair.py --ask-edit "replace 46 52 with 72 79" \
    --test-edits /tmp/test_inline.py --explain >/tmp/inline 2>/tmp/inline-explain
grep -F 'byte columns on shared lines' /tmp/inline-explain
python - <<'PY'
import json
from pathlib import Path
import subprocess

reply = json.loads(Path("/tmp/inline").read_text())
copy = Path("/tmp/repeat-inline")
copy.mkdir()
if (Path("/tmp/project/pair.py").read_bytes() != b"a, b = (46, 52)\n"
        or [s["column"] for s in reply["joint"]["selected"]] != [9, 13]):
    raise SystemExit("Expected two byte positions in the unchanged input")
(copy / "pair.py").write_bytes(b"a, b = (46, 52)\n")
subprocess.run(["git", "apply", "--no-index", "-"], cwd=copy, input=reply["patch"].encode(), check=True)
if (copy / "pair.py").read_bytes() != b"a, b = (72, 79)\n":
    raise SystemExit("The two replacements on one line did not survive application")
print("Two separate syntax ranges on the same line were learned on different lines.")
PY

# Two versions pass. A location can distinguish them after a fresh
# load. A whole-line hint cannot separate positions on that same line.
printf 'a, b, c = (46, 52, 52)\n' >"$repo/pair.py"
sed 's/pair.a + pair.b/pair.a + max(pair.b, pair.c)/' /tmp/test_inline.py >/tmp/test_choice.py
choice=("${cli[@]}" --load-session /tmp/steps --file pair.py --explain --test-edits /tmp/test_choice.py)
if "${choice[@]}" --ask-edit "replace 46 52 with 72 79" >/tmp/tie 2>/tmp/positions; then exit 1; fi
grep -F -- '--target-site 1:16 · in 1 of 2' /tmp/positions
grep -F -- '--target-site 1:20 · in 1 of 2' /tmp/positions
if "${choice[@]}" --ask-sequence "replace 46 52 with 72 79" --target-site 1 >/tmp/line 2>/tmp/still; then exit 1; fi
"${choice[@]}" --ask-edit "replace 46 52 with 72 79" --target-site 1:20 >/tmp/guided 2>/tmp/guided-explain
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path

tied, line, guided = (json.loads(Path("/tmp", name).read_text()) for name in ("tie", "line", "guided"))
if (tied["patch"] or line["patch"] or tied["joint"]["question"] != line["joint"]["question"]
        or tied["joint"]["tested"] != guided["joint"]["tested"]
        or guided["after"] != sha256(b"a, b, c = (72, 52, 79)\n").hexdigest()
        or Path("/tmp/project/pair.py").read_bytes() != b"a, b, c = (46, 52, 52)\n"):
    raise SystemExit("The location did not distinguish the two successful versions")
print("One byte position distinguished two passing versions after reload.")
PY

# Neither replacement changes the outcome of the sum on its own.
printf 'a = 46\nb = 52\nc = 46\n' >"$repo/pair.py"
cat >/tmp/test_repeated.py <<'PY'
import unittest, pair

class SameStep(unittest.TestCase):
    def test_sum(self): self.assertEqual(pair.a + pair.c, 144)
    def test_other(self): self.assertEqual(pair.b, 79)
PY
"${cli[@]}" --load-session /tmp/steps --file pair.py --ask-edit "replace 46 52 with 72 79" \
    --test-edits /tmp/test_repeated.py --explain >/tmp/together 2>/tmp/together-explain
grep -F 'every single and cross-step pair missed' /tmp/together-explain |grep -F test_sum
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path

edit = json.loads(Path("/tmp/together").read_text())
if (edit["after"] != sha256(b"a = 72\nb = 79\nc = 72\n").hexdigest()
        or len(edit["joint"]["tested"]) != 4
        or Path("/tmp/project/pair.py").read_bytes() != b"a = 46\nb = 52\nc = 46\n"):
    raise SystemExit("One requirement needed both occurrences")
print("Two occurrences of one lesson repaired a single requirement together.")
PY

# A matching output elsewhere does not approve the only remaining input.
printf 'a = 46\nb = 52\nc = 72\nd = 79\n' >"$repo/pair.py"
existing=("${cli[@]}" --load-session /tmp/steps --file pair.py --explain --test-edits /tmp/test_inline.py \
    --ask-edit "replace 46 52 with 72 79")
if "${existing[@]}" >/tmp/hold 2>/tmp/also; then exit 1; fi
grep -F 'already be present at 3:5' /tmp/also
grep -F -- '--target-site 1:5' /tmp/also
if "${existing[@]}" --target-site 1:5 >/tmp/hold-next 2>/tmp/also-next; then exit 1; fi
grep -F 'already be present at 4:5' /tmp/also-next
grep -F -- '--target-site 2:5' /tmp/also-next
"${existing[@]}" --target-site 1:5 --target-site 2:5 >/tmp/confirmed-both 2>/tmp/also-both
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path

a, b, edit = (json.loads(Path("/tmp", name).read_text()) for name in ("hold", "hold-next", "confirmed-both"))
if (a["patch"] or b["patch"] or a["pattern"] != "review_scope" or b["pattern"] != "review_scope"
        or edit["after"] != sha256(b"a = 72\nb = 79\nc = 72\nd = 79\n").hexdigest()
        or Path("/tmp/project/pair.py").read_bytes() != b"a = 46\nb = 52\nc = 72\nd = 79\n"):
    raise SystemExit("Each question needs a separate address on the current input")
print("Two reviewed occurrences could be tested together without editing existing results.")
PY

# With both names withheld the graph needs the line observations.
test ! -e scripts/practice_completion.py
work="$(mktemp -d)"
repo="$work/app"
git init -q "$repo"
printf 'first = read(item)\n' > "$repo/one.py"
printf 'def main(x):\n    return store(x)\n' > "$repo/two.py"
cat > "$repo/scores.py" <<'PY'
def score(xs):
    return min(xs)


def profile(xs):
    return max(xs), sum(xs)
PY
git -C "$repo" add --all
git -C "$repo" -c user.name=Guide -c user.email=demo@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm original
printf 'first = filter(item)\n' > "$repo/one.py"
python -m scripts.ocelot_code --root "$repo" --file one.py \
  --learn-edits --unit auto --describe-edit 'route read to filter' \
  --save-session "$work/first" --json > "$work/record" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/record")
printf 'def main(x):\n    return report(x)\n' > "$repo/two.py"
python -m scripts.ocelot_code --root "$repo" --file two.py \
  --learn-edits --lesson "$lesson" --describe-edit 'route store to report' \
  --load-session "$work/first" --save-session "$work/taught"
cat > "$work/test_scores.py" <<'PY'
import unittest
from scores import profile, score


class Scores(unittest.TestCase):
    def test_winner(self):
        self.assertEqual(score([8, 3]), 8)

    def test_other(self):
        self.assertEqual(profile([6, 7]), (7, 13))
PY
python -m scripts.ocelot_code --root "$repo" --file scores.py \
  --ask-edit 'route ? to ?' --infer-word --test-edits "$work/test_scores.py" \
  --load-session "$work/taught" --json > "$work/result"
git -C "$repo" diff --exit-code -- scores.py
python - "$work/result" <<'PY'
import json
from pathlib import Path
import sys

answer = json.loads(Path(sys.argv[1]).read_text())
if (answer["instruction"] != "route min to max" or answer["changed"] != [2]
        or answer["completion"]["location"] != dict(word="min", failed=1, lines=[2])
        or answer["completion"]["runs"] != 10 or not answer["comparison"]["fixed"]):
    raise SystemExit("Expected both missing words from the lesson, source and checks")
print("A failing check located the input and a repeated comparison identified the replacement.")
PY
BASH

# Pipe the demonstration through the same restricted runtime. No offline
# graph generators or evaluation modules are importable inside it.
run_isolated_graph < "$root/evaluation/repository_coding/package_demo.sh"

if python -c 'import dis, sys; sys.exit("CALL_KW" not in dis.opmap)'; then
run_isolated_graph <<'BASH'
set -euo pipefail
test ! -e runners/coding
test ! -e evaluation
test ! -e scripts/practice_forwarding.py
test ! -e scripts/gen_binding_transfer_seed.py
repo=/tmp/sample
git init -q "$repo"
cat > "$repo/labels.py" <<'PY'
def print_job(label, *, width=1):
    return emit(label, width=width)


def batch(name, *, width=1):
    text = name.strip()
    return print_job(text, width=width)


def emit(label, *, width, count=1):
    return label.rjust(width) * count
PY
cat > /tmp/test_job.py <<'PY'
import unittest
from labels import batch, print_job


class Job(unittest.TestCase):
    def test_old(self):
        self.assertEqual(batch(" hi ", width=3), " hi")

    def test_single(self):
        self.assertEqual(print_job("x", count=3), "xxx")

    def test_outer(self):
        self.assertEqual(batch(" a ", width=2, count=2), " a a")
PY
cat > "$repo/teaching.py" <<'PY'
def a(item, *, x=None):
    return b(item, x=x)


def c(item, *, u: str | None = None):
    ready()
    return d(item, u=u)
PY
record_example() {
    git -C "$repo" add teaching.py
    git -C "$repo" -c user.name=Teacher -c user.email=teacher@example.org \
        -c core.hooksPath=/dev/null -c commit.gpgSign=false commit -qm sample
}
record_example
cat > "$repo/teaching.py" <<'PY'
def c(item, *, u: str | None = None, v: str | None = None):
    ready()
    return d(item, u=u, v=v)


def ignore():
    pass


def a(item, *, x=None, y=None):
    return b(item, x=x, y=y)
PY
record_example
printf 'working text is deliberately different\n' > "$repo/teaching.py"
teach=(python -m scripts.ocelot_code --root "$repo" --file teaching.py --learn-edits --json)
"${teach[@]}" --from-commit HEAD a --describe-edit 'extend y' --save-session /tmp/start \
    > /tmp/start.json || test "$?" -eq 2
lesson="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < /tmp/start.json)"
"${teach[@]}" --from-commit HEAD c --describe-edit 'extend v' --load-session /tmp/start \
    --lesson "$lesson" --save-session /tmp/transfer > /tmp/teach.json
test "$(cat "$repo/teaching.py")" = 'working text is deliberately different'
python -m scripts.ocelot_code --root "$repo" --file labels.py \
    --test-edits /tmp/test_job.py --load-session /tmp/transfer \
    --compare-lessons --joint-keyword --trial-budget 10 --json > /tmp/transfer.json
python - <<'PY'
import json
from pathlib import Path

result = json.loads(Path("/tmp/transfer.json").read_bytes())
assert result["instruction"] == "extend count" and result["lesson_comparison"]["runs"] == 10
assert result["changed"] == [1, 5] and result["patch"].count("count=count") == 2
assert "count=count" not in Path("/tmp/sample/labels.py").read_text()
print("Unequal examples taught a two-function change. The graph checked both calls after restart.")
PY

# In another commit, two functions expose a parameter replacing
# one element. The parameter word comes first this time.
test ! -e scripts/practice_parameters.py
test ! -e scripts/practice_dependencies.py
cat > "$repo/teaching.py" <<'PY'
def report(item, flag=None):
    return [None]


def order(buyer, goods, store=None):
    return [None]
PY
record_example
cat > "$repo/teaching.py" <<'PY'
def report(item, flag=None, *, limit=None):
    return [limit]


def order(buyer, goods, store=None, *, size=None):
    return [size]
PY
record_example
"${teach[@]}" --from-commit HEAD report --describe-edit 'limit as option' --load-session /tmp/transfer \
    --save-session /tmp/first-use > /tmp/use.json || test "$?" -eq 2
lesson="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < /tmp/use.json)"
"${teach[@]}" --from-commit HEAD order --describe-edit 'size as option' --lesson "$lesson" \
    --load-session /tmp/first-use --save-session /tmp/both > /tmp/both.json
mkdir "$repo/printers"
cat > "$repo/printers/__init__.py" <<'PY'
def emit(label, width, options):
    return label.rjust(width or 1) * (options[0] or 1)
PY
cat > "$repo/printers/jobs.py" <<'PY'
from . import emit


def print_job(label, width=None):
    return emit(label, width, [None])


def batch(name, *, width=None):
    return print_job(name.strip(), width=width)
PY
cat > /tmp/test_labels.py <<'PY'
import unittest
from printers.jobs import batch, print_job


class Delivery(unittest.TestCase):
    def test_original(self):
        self.assertEqual(print_job("ab", width=3), " ab")

    def test_named(self):
        self.assertEqual(batch(" a ", width=2, count=2), " a a")

    def test_indirect(self):
        self.assertEqual(batch("b", **{"count": 3}), "bbb")
PY
python -m scripts.ocelot_code --root "$repo" --file printers/jobs.py --test-support printers \
    --load-session /tmp/both --test-edits /tmp/test_labels.py --compare-lessons --follow-keyword \
    --trial-budget 16 --json > /tmp/follow.json
python - <<'PY'
from hashlib import sha256
import json
from pathlib import Path

result = json.loads(Path("/tmp/follow.json").read_bytes())
survey = result["lesson_comparison"]
assert survey["runs"] == 16 and survey["status"] == "selected"
assert survey["first"]["rejected_keyword"]["unpacked"] == ["test_labels.Delivery.test_indirect"]
parts = result["completion"]["location"]["members"]
assert [part["word"] for part in parts] == ["count as option", "extend count"]
before = Path("/tmp/sample/printers/jobs.py").read_text()
after = before.replace("label, width=None)", "label, width=None, *, count=None)").replace("[None]", "[count]")
after = after.replace("name, *, width=None)", "name, *, width=None, count=None)").replace("width=width)", "width=width, count=count)")
assert "count" not in before and result["after"] == sha256(after.encode()).hexdigest()
print("Two lessons from Git handled a new caller and receiver. The package was available only to the checks.")
PY
BASH
fi
