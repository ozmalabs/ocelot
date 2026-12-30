#!/usr/bin/env bash
# Read two changes in the SDK and use the saved lesson on another count check.
set -euo pipefail
work="$(mktemp -d)"
repo="$work/example"
mkdir "$repo"
cat > "$repo/invoice.py" <<'PY'
def batch(store, customer, lines):
    if 1 <= len(lines) <= 128:
        return store[customer] * len(lines)
    return 0


def archive(lines):
    return len(lines) <= 128
PY
cat > "$work/test_invoice.py" <<'PY'
import unittest
from invoice import archive, batch


class Invoice(unittest.TestCase):
    def test_standard(self):
        self.assertEqual(batch({"c": 5}, "c", [1] * 128), 640)
        self.assertEqual(batch({"c": 5}, "c", [1] * 129), 0)
        self.assertFalse(archive([1] * 129))

    def test_small(self):
        self.assertEqual(batch({"c": 5}, "c", [1, 2], ceiling=1), 0)
        self.assertEqual(batch({"c": 5}, "c", [1, 2], ceiling=2), 10)
PY
cli=(python -m scripts.ocelot_code)
teach=("${cli[@]}" --root "${1:-../ozma-sdk}" --learn-edits --json --explain)
"${teach[@]}" --from-commit 02be9ca1 _validated_requests --file python/ozma_sdk/ozmapack_requirements.py \
    --describe-edit 'allow owner_limit' --save-session "$work/one" > "$work/first.json" || test "$?" -eq 2
lesson="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/first.json")"
"${teach[@]}" --from-commit 02be9ca1 _validate_trial --file python/ozma_sdk/ozmapack_schedule_live.py \
    --describe-edit 'allow demand_limit' --load-session "$work/one" --lesson "$lesson" \
    --save-session "$work/two" > "$work/second.json"
"${cli[@]}" --root "$repo" --file invoice.py --load-session "$work/two" --compare-lessons \
    --rejected-keyword --test-edits "$work/test_invoice.py" --trial-budget 6 --explain --json > "$work/result.json"
python - "$work" <<'PY'
import json
import sys
from pathlib import Path
from evaluation.repository_coding.binding_transfer import apply

root = Path(sys.argv[1])
result = json.loads((root / "result.json").read_bytes())
assert result["lesson_comparison"]["runs"] == 6
assert result["word_roles"][0]["parameter"]
assert result["instruction"] == "allow ceiling" and result["status"] == "preview"
text = (root / "example/invoice.py").read_text()
patched = apply(dict(path="invoice.py", working=text), result)
assert "ceiling" not in text
assert patched == text.replace("customer, lines):", "customer, lines, *, ceiling=128):").replace(
    "len(lines) <= 128:", "len(lines) <= ceiling:")
print(result["patch"])
PY
printf 'Session and observations in %s\n' "$work"
