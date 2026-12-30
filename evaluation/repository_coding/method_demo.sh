#!/usr/bin/env bash
# Two explicitly instructed changes in a disposable copy of a trusted Ozma test module.
set -euo pipefail
umask 077
ozma=${1:-../ozma}
revision=621a27681adcaea550cf7205e69987624773e34c
file=tests/test_audio_outputs.py
work=$(mktemp -d)
printf 'Using temporary directory %s\n' "$work"

# Give two examples in an unrelated, local Git history. Only the graph
# observes the relationship between the words, addresses and fields.
git init -q --template= "$work/examples"
example_revision() {
    printf 'class Print:\n    def draw(self, data):\n        return %s(data)\n\n' "$1" > "$work/examples/sample.py"
    printf 'class Display:\n    def preview(self, page):\n        return %s(page)\n' "$2" >> "$work/examples/sample.py"
    git -C "$work/examples" add sample.py
    git -C "$work/examples" -c commit.gpgsign=false -c core.hooksPath=/dev/null \
        -c user.name=Teacher -c user.email=teacher@example.org commit -qm 'Teaching example'
}
example_revision 'panel.load().show' 'pipe.open().post'
example_revision panel.render pipe.emit
teach=(python -m scripts.ocelot_code --root "$work/examples" --file sample.py --learn-edits --unit auto --json)
"${teach[@]}" --from-commit HEAD Print.draw --describe-edit 'in Print.draw change panel.load().show into panel.render' \
    --save-session "$work/start" > "$work/first.json" || test "$?" -eq 2
lesson=$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")
"${teach[@]}" --from-commit HEAD Display.preview --describe-edit 'in Display.preview change pipe.open().post into pipe.emit' \
    --lesson "$lesson" --load-session "$work/start" --save-session "$work/both" > "$work/second.json"

# The test is a separate measurement, never given to the graph.
mkdir -p "$work/parent/tests" "$work/parent/controller"
for path in "$file" controller/audio_outputs.py; do
    git -C "$ozma" show "$revision^:$path" > "$work/parent/$path"
done
check_module() {
    (cd "$work/$1" && python -I - "$2" <<'PY'
from pathlib import Path
import runpy
import sys
import types
import unittest

module = types.ModuleType("historical")
module.__dict__.update(runpy.run_path("tests/test_audio_outputs.py", run_name="historical"))
result = unittest.TestResult()
unittest.defaultTestLoader.loadTestsFromModule(module).run(result)
counts = (result.testsRun, len(result.errors), len(result.failures), len(result.skipped))
print("Tests, errors, failures and skips", counts)
assert counts == (26, int(sys.argv[1]), 0, 0)
assert all("no current event loop" in message for _, message in result.errors)
PY
    )
}
check_module parent 13

change_method() {
    local project="$work/$1" name="$2._run"
    local phrase="in $name change asyncio.get_event_loop().run_until_complete into asyncio.run"
    local output="$project/$name.json" patch="$project/$name.patch"
    python -m scripts.ocelot_code --root "$project" --file "$file" --json \
        --load-session "$work/both" --ask-edit "$phrase" > "$output"
    python - "$project/$file" "$output" "$patch" <<'PY'
from hashlib import sha256
import json
from pathlib import Path
import sys

source, output, patch = map(Path, sys.argv[1:])
reply = json.loads(output.read_bytes())
assert sha256(source.read_bytes()).hexdigest() == reply["before"]
assert len(reply["changed"]) == 1 and reply["patch"]
assert reply["removed_occurrence"]["unit"] == "call"
print("Changed one line and omitted one nested call", reply["removed_occurrence"])
patch.write_text(reply["patch"])
PY
    git -C "$project" apply --no-index "$patch"
}
cp -r "$work/parent" "$work/first"
cp -r "$work/parent" "$work/reverse"
change_method first TestAudioOutputManager
check_module first 1
change_method reverse TestAudioOutputManagerLifecycle
check_module reverse 12
change_method first TestAudioOutputManagerLifecycle
change_method reverse TestAudioOutputManager
cmp "$work/first/$file" "$work/reverse/$file"
git -C "$ozma" show "$revision:$file" | cmp - "$work/first/$file"
git -C "$ozma" show "$revision^:$file" | cmp - "$work/parent/$file"
check_module first 0
check_module reverse 0
echo 'Both orders reproduced the complete historical file.'
