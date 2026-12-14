#!/usr/bin/env bash
set -euo pipefail

repo_root=$(pwd -P)
export PYTHONPATH="$repo_root/runners/dsl/python:$repo_root${PYTHONPATH:+:$PYTHONPATH}"
/usr/bin/python3 -c 'import substrate_rs._native as native; assert hasattr(native.Substrate, "remove_term_subgraph"), "stale substrate_rs extension: rebuild runners/dsl before starting Qwen teaching"'

state=$(realpath -- "$1")
mkdir -p -- "$state/runs"
exec 9>"$state/continuous.lock"
flock -n 9
# STOP requests the current worker to exit; it is not a persistent disable.
# systemd restarts signal the old process (which creates STOP), so clear that
# stale runtime flag when a new supervised run acquires the exclusive lock.
rm -f -- "$state/STOP"
stop_requested=0
batch_pid=
request_stop() {
    touch "$state/STOP"
    stop_requested=1
}
trap request_stop TERM INT

if [[ -L "$state/current" ]]; then
    prior_run=$(realpath -- "$state/current")
    if [[ -f "$prior_run/run.json" ]] && grep -q '"slot_offset"' "$prior_run/run.json"; then
        /usr/bin/python3 -m scripts.qwen_checkpoint_store "$state" "$prior_run"
    fi
fi

while [[ ! -e "$state/STOP" ]]; do
    if ! /usr/bin/python3 -m scripts.qwen_curriculum_wait "$state"; then
        if [[ -e "$state/STOP" ]]; then
            exit 0
        fi
        echo "Graph-owned curriculum need check failed" >&2
        exit 1
    fi
    [[ -e "$state/STOP" ]] && exit 0
    run=$(mktemp -d -- "$state/runs/batch-XXXXXXXX")
    slot_offset=$(cat "$state/next-slot" 2>/dev/null || printf '0')
    [[ "$slot_offset" =~ ^[0-9]+$ ]] || { echo "Invalid next-slot counter" >&2; exit 1; }
    next_slot=$((slot_offset + 21))
    printf '%s\n' "$next_slot" > "$state/.next-slot-new"
    sync -f "$state/.next-slot-new"
    mv -f -- "$state/.next-slot-new" "$state/next-slot"
    sync -f "$state"
    ln -s -- "$state/STOP" "$run/STOP"
    ln -s -- "$state/status.log" "$run/status.log"
    ln -sfn -- "$run" "$state/.current-new"
    mv -Tf -- "$state/.current-new" "$state/current"
    args=("$run" --episodes 4 --seconds 1800 --slot-offset "$slot_offset" --state-directory "$state")
    if [[ -f "$state/learner.graph" ]]; then
        args+=(--previous "$state/learner.graph")
    fi
    set +e
    /usr/bin/python3 -m scripts.qwen_curriculum_batch "${args[@]}" &
    batch_pid=$!
    wait "$batch_pid"
    batch_status=$?
    if (( stop_requested )); then
        while kill -0 "$batch_pid" 2>/dev/null; do
            wait "$batch_pid"
            batch_status=$?
        done
    fi
    batch_pid=
    /usr/bin/python3 -m scripts.qwen_checkpoint_store "$state" "$run"
    if ! /usr/bin/python3 -m scripts.qwen_artifact_retention "$state" --keep-batches 1; then
        echo "Qwen artifact retention failed; see filesystem and lineage state" >&2
    fi
    if (( batch_status != 0 )); then
        exit "$batch_status"
    fi
    if (( stop_requested )); then
        exit 0
    fi
done
