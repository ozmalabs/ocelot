#!/usr/bin/env bash
# Read a pinned SDK snapshot. No source file in either checkout is changed.
set -euo pipefail
work="$(mktemp -d)"
python - "$work" "${1:-../ozma-sdk}" <<'PY'
from pathlib import Path
import sys
from evaluation.repository_coding.transfer.keyword_constructor import substitute
from evaluation.repository_coding.transfer.validated_option import (
    BASE, MODULE, SDK, SUITE, sdk_sources, teach, version,
)

work, repo = map(Path, sys.argv[1:])
files = sdk_sources(repo)
(work / "reference").write_text(files[MODULE])
parent = version(repo, BASE, "python/" + MODULE)
files[MODULE] = substitute(files[MODULE], parent, "_large_inventory", "_dependencies")
for name, source in files.items():
    destination = work / "project" / name
    destination.parent.mkdir(exist_ok=True, parents=True)
    destination.write_text(source)
(work / SUITE).write_text(version(repo, SDK, "conformance/suites/python/" + SUITE))
teach(work / "lessons")
PY

python -m scripts.ocelot_code --root "$work/project" --load-session "$work/lessons" \
    --file ozma_sdk/ozmapack_dependencies.py --compare-lessons --follow-keyword \
    --test-support ozma_sdk --test-edits "$work/test_ozmapack_owner_scale.py" \
    --trial-budget 16 --explain --json > "$work/answer.json"

python - "$work" <<'PY'
import json
from pathlib import Path
import sys
from evaluation.repository_coding.binding_transfer import apply
from evaluation.repository_coding.transfer.validated_option import MODULE, PAIR

root = Path(sys.argv[1])
answer = json.loads((root / "answer.json").read_bytes())
report = answer["lesson_comparison"]
assert report["status"] == "selected" and report["runs"] == 16
assert len(report["first"]["rejected_keyword"]["unpacked"]) == 2
location = answer["completion"]["location"]
assert location["failed"] == 7
assert tuple(member["word"] for member in location["members"]) == PAIR
unchanged = (root / "project" / MODULE).read_text()
candidate = apply(dict(path=MODULE, working=unchanged), answer)
assert candidate != unchanged and candidate == (root / "reference").read_text()
print(answer["patch"])
PY
printf 'Session, snapshot and result in %s\n' "$work"
