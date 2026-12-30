#!/usr/bin/env bash
# Resolve two readings of one example and review a different context once.
set -euo pipefail
umask 077
work=$(mktemp -d)
printf 'Temporary files in %s\n' "$work"
root="$work/examples"
git init -q --template= "$root"

record_example() {
    printf 'class Box:\n    def add(self, x):\n        return %s(x)\n\n' "$1" > "$root/example.py"
    printf 'class Photo:\n    def paint(self, y):\n        return %s(y)\n' "$2" >> "$root/example.py"
    git -C "$root" add example.py
    git -C "$root" -c user.name=Teacher -c user.email=teacher@example.org \
        -c commit.gpgsign=false -c core.hooksPath=/dev/null commit -qm 'Example'
}
record_example Box pencil
record_example bundle brush

teach=(python -m scripts.ocelot_code --root "$root" --file example.py --learn-edits --unit auto --json)
"${teach[@]}" --from-commit HEAD Box.add --describe-edit 'in Box.add change Box into bundle' \
    --save-session "$work/one" > "$work/first.json" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")
"${teach[@]}" --from-commit HEAD Photo.paint --describe-edit 'in Photo.paint change pencil into brush' \
    --lesson "$lesson" --load-session "$work/one" --save-session "$work/two" > "$work/second.json"

cat > "$root/card.py" <<'PY'
class Card:
    def render(self, x):
        fetch(x)

class Other:
    def render(self, x):
        fetch(x)
PY

query=(python -m scripts.ocelot_code --root "$root" --file card.py --json --explain)
phrase='in Card.render change fetch into load'
"${query[@]}" --load-session "$work/two" --ask-edit "$phrase" --save-session "$work/question" \
    > "$work/request.json" || test "$?" -eq 2
request=$(python - "$work/request.json" <<'PY'
import json
import sys
with open(sys.argv[1]) as stream:
    reply = json.load(stream)
assert reply["status"] == "needs_clarification" and not reply["patch"]
assert reply["scope_options"]["context"] and reply["questions"][0]["missing_roles"] == ["return_statement"]
print(reply["request_id"])
PY
)
# A scripted instructor always accepts this one proposed change.
"${query[@]}" --load-session "$work/question" --answer-edit "$request" use \
    --save-session "$work/answered" > "$work/preview.json"
"${query[@]}" --load-session "$work/answered" --ask-edit "$phrase" \
    > "$work/again.json" || test "$?" -eq 2
python - "$work" <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

work = Path(sys.argv[1])
original, result, again = [json.loads((work / (n + ".json")).read_bytes()) for n in ("request", "preview", "again")]
root = work / "examples"
path = root / "card.py"
before = path.read_bytes()
assert result["before"] == sha256(before).hexdigest() and result["changed"] == [3]
assert again["scope_options"] == original["scope_options"] and not again["patch"]
print(result["patch"], end="")
subprocess.run(["git", "apply", "--no-index"], cwd=root, input=result["patch"].encode(), check=True)
assert path.read_bytes() == before.replace(b"fetch(x)", b"load(x)", 1)
print("One change. The next request still needs an answer.")
PY
