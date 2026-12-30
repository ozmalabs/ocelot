#!/usr/bin/env bash
# Recheck the five histories without access to the separate editor.
# Run only on trusted local histories. The exercises execute project tests.
set -euo pipefail

if [[ $# -ne 1 ]]; then
    echo "Usage: bash evaluation/repository_coding/replay_native.sh NEW_OUTPUT_DIRECTORY" >&2
    exit 2
fi

umask 077
mkdir -- "$1"
out="$(cd "$1" && pwd -P)"
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
cd "$root"
bash evaluation/repository_coding/check_runtime.sh
userbase="$(python -m site --user-base)"
browsers="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"

# Run inside a private network namespace. Keep project code read-only.
# Each exercise gets a fresh temporary home and a directory for
# reports. Hide the editor and fail on any import of its Python bridge.
# The existing substrate_rs module in runners/dsl/python remains available.
exercises=0
replay_example() {
    exercises=$((exercises + 1))
    local name="$1" driver="$2"
    local -a checks=(--check)
    shift 2
    case "$driver" in
        learned_sequences) checks=(--browser) ;;
        joint_changes) checks=() ;;
    esac
    echo "Replaying $driver"
    env -i PATH="$PATH" NODE_PATH="${NODE_PATH:-}" LANG=C.UTF-8 LC_ALL=C.UTF-8 \
        PLAYWRIGHT_BROWSERS_PATH="$browsers" OZMA_CHROMIUM="${OZMA_CHROMIUM:-}" \
        PYTHONPATH="$root:$root/runners/dsl/python:$root/../ozagia/src${PYTHONPATH:+:$PYTHONPATH}" \
        HOME=/tmp/home XDG_CACHE_HOME=/tmp/home/cache XDG_STATE_HOME=/tmp/home/state \
        PYTHONUSERBASE="$userbase" PYTHONDONTWRITEBYTECODE=1 OZMA_NO_LLM=1 \
        OZMA_SEED_PERSIST_DISABLED=1 OZAGIA_EVAL_LIVE=0 OCELOT_TEST_LIVE_STATE=0 \
        OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 RAYON_NUM_THREADS=2 \
        bwrap --die-with-parent --new-session --unshare-net --unshare-pid --unshare-ipc \
            --ro-bind / / --dev /dev --proc /proc --tmpfs /run --tmpfs /tmp --dir /tmp/home \
            --bind "$out" /run/reports --tmpfs "$root/runners/coding" --remount-ro "$root/runners/coding" \
            --ro-bind-data 3 "$root/domains/repository_coding.py" \
            --chdir "$root" python -m "evaluation.repository_coding.$driver" "$@" \
            "/run/reports/$name.json" "${checks[@]}" 3<<<'raise AssertionError("editor bridge was imported")'
    local received="$out/$name.json"
    local recorded="evaluation/reports/ocelot_native_20261229/$name.json"
    if [[ "$driver" != learned_sequences ]]; then
        cmp "$received" "$recorded"
        return
    fi
    # Studio's optional graphics tests depend on the local EGL device.
    # Require all tests accounted for, at least as many passes and an
    # exact match for every other field, including browser outcomes.
    python - "$received" "$recorded" <<'PY'
import json
from pathlib import Path
import sys


def evidence(path):
    report = json.loads(Path(path).read_bytes())
    tests = report["studio"]["independent"]["generated"]
    passed, skipped = tests.pop("unit_pass"), tests.pop("unit_skipped")
    return report, passed, skipped


new, passed, skipped = evidence(sys.argv[1])
recorded, previous, optional = evidence(sys.argv[2])
if (new != recorded or passed < previous or skipped < 0 or passed + skipped != previous + optional):
    raise SystemExit("Review the changed Studio report")
print(f"Studio unit tests passed {passed}, skipped {skipped}")
PY
}
replay_example ozma-keyed guided_ozma
replay_example seat-cleanup seat_cleanup ../ozma
replay_example reached-statement reached_statement ../ozma
replay_example compare-lessons compare_lessons ../ozma
replay_example package-comparison package_comparison ../ozma
replay_example ozmaos guided_ozmaos
replay_example report-versions report_versions ../ozmaos
replay_example vm-changes vm_changes ../ozmaos
replay_example command-arguments command_arguments ../ozmaos
replay_example literal-report literal_report ../ozmaos
replay_example surrounding-edits surrounding_edits ../ozagia
replay_example chain-now repeated_groups ../ozagia
replay_example source-only-after repeated_groups ../ozagia --original-only
replay_example checked-groups checked_groups ../ozagia
replay_example freshness checked_freshness ../ozagia
replay_example freshness-phrase freshness_instruction ../ozagia
replay_example record-functions record_functions ../ozagia
replay_example reused-ids reused_ids ../ozagia
replay_example sdk-sketch sdk_sketch ../ozma-sdk
replay_example limit-message checked_limit ../ozma-sdk
replay_example joint-followup joint_changes ../ozmastudio
replay_example learned-followup learned_sequences ../ozmastudio
replay_example studio-polling studio_polling ../ozmastudio
replay_example studio-receiver studio_receiver ../ozmastudio
echo "All $exercises exercises across five projects passed."
