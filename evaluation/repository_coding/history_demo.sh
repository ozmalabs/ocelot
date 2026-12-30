#!/usr/bin/env bash
# Read two historical examples and keep sessions and checks in a temporary workspace.
set -euo pipefail
work="$(mktemp -d)"
repo="$work/example"
mkdir "$repo"
python - "$work" <<'PY'
import sys
from pathlib import Path
from evaluation.repository_coding.transfer.keyword_functions import CODE, SUITE

out = Path(sys.argv[1])
(out / "example/printing.py").write_text(CODE)
(out / "test_printing.py").write_text(SUITE)
PY
cli=(python -m scripts.ocelot_code)
teach=("${cli[@]}" --root "${1:-../ozagia}" --learn-edits --json --explain)
"${teach[@]}" --from-commit c9107397 dispatch_once --file src/ozagia/core/outcomes/worker.py \
    --describe-edit 'pass baseline_ref' --save-session "$work/first" > "$work/one.json" || test "$?" -eq 2
lesson="$(python -c 'import json,sys; print(json.load(sys.stdin)["lesson_ids"][0])' < "$work/one.json")"
"${teach[@]}" --from-commit f69c6db6 investigate --file src/ozagia/integrations/ozma/ocelot.py \
    --describe-edit 'pass sources' --load-session "$work/first" --lesson "$lesson" \
    --save-session "$work/learned" > "$work/two.json"
try_edit=("${cli[@]}" --root "$repo" --load-session "$work/learned" --file printing.py --json)
"${try_edit[@]}" --ask-edit 'pass indent' --within --target-site 1 > "$work/named.json"
"${try_edit[@]}" --compare-lessons --rejected-keyword --test-edits "$work/test_printing.py" \
    --trial-budget 6 --explain > "$work/inferred.json"
python - "$work" <<'PY'
import json
from pathlib import Path
import sys
from domains.repository_checks import suite_checks
from evaluation.repository_coding.binding_transfer import apply
from evaluation.repository_coding.transfer.keyword_functions import CODE, EXTRA, MODULE, SUITE

root = Path(sys.argv[1])
first, second, named, result = (json.loads((root / f"{n}.json").read_bytes())
                                for n in ("one", "two", "named", "inferred"))
assert first["pattern"] == "need_distinct_instructions" and second["pattern"] == "supported"
assert result["instruction"] == "pass indent" and result["patch"] == named["patch"]
assert (root / "example" / MODULE).read_text() == CODE
print(result["patch"])
source = apply(dict(path=MODULE, working=CODE), result)
held = root / "test_extra.py"
held.write_text(SUITE + EXTRA)
with suite_checks({MODULE: source}, [held]) as tests:
    checks = tests.run(None)
assert len(checks["passed"]) == 3 and not checks["failed"]
print("Three checks passed, including a new call with zero indentation.")
print("Reuse the saved lesson with --load-session", root / "learned")
PY
