#!/usr/bin/env bash
# Teach two ways to use a new option. Names and the desired effect come from the caller.
set -euo pipefail
work="$(mktemp -d)"
repo="$work/example"
printf 'Read teaching files and saved sessions in %s\n' "$work"
git init -q "$repo"
cd "$repo"
cat >draw.py <<'PY'
def draw(width):
    return build(width)


def etch(width):
    return build(width)


def build(value):
    return value
PY
printf 'def start(page):\n    return build(page)\n' >first.py
printf 'def finish(task):\n    return build(task)\n' >second.py
git add draw.py first.py second.py
git -c user.name=Example -c user.email=example@example.org -c commit.gpgSign=false \
    -c core.hooksPath=/dev/null commit -qm original
cd - >/dev/null
cat >"$work/test_use.py" <<'PY'
import unittest
from draw import draw as render


class Drawing(unittest.TestCase):
    def test_original(self):
        self.assertEqual(render(5), 5)

    def test_new_use(self):
        self.assertEqual(render(4, factor=3), 12)
PY
cli=(python -m scripts.ocelot_code --root "$repo")
run=(--file draw.py --test-edits "$work/test_use.py" --compare-lessons --rejected-keyword --explain)
"${cli[@]}" "${run[@]}" --json >"$work/diagnosis" || test "$?" -eq 2
parent=()
for operation in increase multiply; do
    case "$operation" in
        increase) default=0; symbol=+ ;;
        multiply) default=1; symbol='*' ;;
    esac
    printf 'def start(page, weight=%s):\n    return build(page %s weight)\n' \
        "$default" "$symbol" >"$repo/first.py"
    printf 'def finish(task, scale=%s):\n    return build(task %s scale)\n' \
        "$default" "$symbol" >"$repo/second.py"
    first="$work/start-$operation"
    both="$work/finish-$operation"
    "${cli[@]}" --file first.py --learn-edits --within --unit 'function_definition/*' \
        --describe-edit "$operation with weight" "${parent[@]}" --save-session "$first" \
        --json >"$work/first" || test "$?" -eq 2
    id="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' <"$work/first")"
    "${cli[@]}" --file second.py --learn-edits --within --lesson "$id" \
        --describe-edit "$operation with scale" --load-session "$first" --save-session "$both" \
        --json >"$work/second" || test "$?" -eq 2
    parent=(--load-session "$both")
done
"${cli[@]}" "${run[@]}" "${parent[@]}" --trial-budget 10 --json >"$work/result"
git -C "$repo" diff --exit-code -- draw.py
python - "$work" <<'PY'
import json
from pathlib import Path
import sys
from domains.repository_checks import suite_checks
from evaluation.repository_coding.binding_transfer import apply

root = Path(sys.argv[1])
initial, result = (json.loads((root / name).read_bytes()) for name in ("diagnosis", "result"))
assert not initial["patch"] and initial["lesson_comparison"]["rejected_keyword"]["keyword"] == "factor"
assert result["instruction"] == "multiply with factor" and result["lesson_comparison"]["runs"] == 10
print(result["patch"])
before = (root / "example/draw.py").read_text()
proposed = apply(dict(path="draw.py", working=before), result)
extra = root / "test_extra.py"
extra.write_text("""import unittest
from draw import draw, etch


class OtherCalls(unittest.TestCase):
    def test_negative(self):
        self.assertEqual(draw(7, factor=-2), -14)

    def test_zero(self):
        self.assertEqual(draw(9, factor=0), 0)

    def test_other_function(self):
        self.assertEqual(etch(2), 2)
        with self.assertRaises(TypeError):
            etch(2, factor=4)
""")
with suite_checks({"draw.py": proposed}, [root / "test_use.py", extra]) as tests:
    checks = tests.run(None)
    assert not checks["failed"] and len(checks["passed"]) == 5
print("Verified both original checks and three independent checks on a temporary copy.")
PY
