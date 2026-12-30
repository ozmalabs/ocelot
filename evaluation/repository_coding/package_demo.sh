#!/usr/bin/env bash
# Demonstrate three changes, then let tests identify the file and change.
set -euo pipefail
work="$(mktemp -d)"
repo="$work/example"
printf 'Read the teaching files and saved sessions in %s\n' "$work"
git init -q "$repo"
mkdir "$repo/app"
cat >"$repo/birds.py" <<'PY'
def nest(tree, wing):
    start()
    record(tree, wing)
    end()
PY
cat >"$repo/tools.py" <<'PY'
def pack(bag, box):
    start()
    store(bag, box)
    end()
PY
cat >"$repo/app/order.py" <<'PY'
from app.queue import clear, add, latest


def route(task, worker):
    clear()
    add(task, worker)
    return latest()
PY
cat >"$repo/app/queue.py" <<'PY'
pending = []


def clear():
    pending.clear()


def add(owner, job):
    pending.append((owner, job))


def latest():
    return pending[-1]
PY
cp "$repo/app/order.py" "$repo/app/other.py"
git -C "$repo" add --all
git -C "$repo" -c user.name=Guide -c user.email=demo@example.org \
  -c commit.gpgSign=false -c core.hooksPath=/dev/null commit -qm original
cli=(python -m scripts.ocelot_code --root "$repo")
parent=()
for operation in reverse group duplicate; do
    case "$operation" in
        reverse) birds='wing, tree'; tools='box, bag' ;;
        group) birds='tree, (wing,)'; tools='bag, (box,)' ;;
        duplicate) birds='tree, tree'; tools='bag, bag' ;;
    esac
    git -C "$repo" show HEAD:birds.py | sed "s/record(tree, wing)/record($birds)/" > "$repo/birds.py"
    git -C "$repo" show HEAD:tools.py | sed "s/store(bag, box)/store($tools)/" > "$repo/tools.py"
    first="$work/first-$operation"
    taught="$work/both-$operation"
    "${cli[@]}" --file birds.py --learn-edits --within --unit 'function_definition.body/*' \
      --describe-edit "$operation record tree wing" "${parent[@]}" --save-session "$first" \
      --json >"$work/lesson" || test "$?" -eq 2
    lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' <"$work/lesson")
    "${cli[@]}" --file tools.py --learn-edits --within --lesson "$lesson" \
      --describe-edit "$operation store bag box" --load-session "$first" --save-session "$taught" \
      --json >"$work/examples-$operation" || test "$?" -eq 2
    parent=(--load-session "$taught")
done

cat >"$work/test_order.py" <<'PY'
import unittest
from app.order import route


class Assignment(unittest.TestCase):
    def test_named(self):
        self.assertEqual(route("write", "mika"), ("mika", "write"))

    def test_same(self):
        self.assertEqual(route("review", "review"), ("review", "review"))
PY
"${cli[@]}" --tracked 'app/*.py' --compare-lessons "${parent[@]}" \
  --test-edits "$work/test_order.py" --trial-budget 10 --explain --json >"$work/result"
git -C "$repo" diff --exit-code -- app
python - "$work/result" <<'PY'
import json
from pathlib import Path
import sys

reply = json.loads(Path(sys.argv[1]).read_text())
report = reply["lesson_comparison"]
if (reply.get("instruction") != "reverse add task worker" or report["eligible"] != 2
        or report["total"] != 3 or [skip["reason"] for skip in report["excluded"]] != ["different_scope"]
        or report["runs"] != 10 or report["paths"] != ["app/order.py", "app/queue.py"]
        or [f["path"] for f in reply["files"] if f["before"] != f["after"]] != ["app/order.py"]
        or "+    add(worker, task)" not in reply["patch"]):
    raise SystemExit("Expected one supported argument swap after checking both lessons")
print(reply["patch"], end="")
PY
