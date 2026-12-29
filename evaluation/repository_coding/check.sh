#!/usr/bin/env bash
# Run the bounded editor and Python coding checks. Extra arguments filter
# pytest, e.g. check.sh -k 'render_rust_lua or repository_coding'.
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$root"
python="${PYTHON:-python3}"

# Keep access to installed tools when the test process gets a fresh home.
export CARGO_HOME="${CARGO_HOME:-$HOME/.cargo}"
export RUSTUP_HOME="${RUSTUP_HOME:-$HOME/.rustup}"
export NLTK_DATA="${NLTK_DATA:-$HOME/nltk_data}"
userbase="$("$python" -m site --user-base)"
export PYTHONUSERBASE="$userbase"
export PYTHONPATH="$root:$root/runners/dsl/python:$root/../ozagia/src"
export OZMA_NO_LLM=1 OZMA_SEED_PERSIST_DISABLED=1 OCELOT_TEST_LIVE_STATE=0 OZAGIA_EVAL_LIVE=0
export RAYON_NUM_THREADS=2 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

work="$(mktemp -d "${TMPDIR:-/tmp}/ocelot-coding.XXXXXXXX")"
trap 'rm -rf -- "$work"' EXIT
export HOME="$work/home" TMPDIR="$work/tmp"
export XDG_STATE_HOME="$HOME/.local/state" XDG_CACHE_HOME="$HOME/.cache"
mkdir -p "$HOME" "$TMPDIR"

cargo build --locked --manifest-path runners/coding/Cargo.toml
cargo test --locked --manifest-path runners/coding/Cargo.toml
suite=(
    tests/test_code_synthesis_baseline_migrated.py
    tests/test_prog_synthesis_selfimprove_migrated.py
    tests/test_prog_constructions_migrated.py
    tests/test_prog_read_python_migrated.py
    tests/test_program_synthesis_migrated.py
    tests/test_program_synthesis_grounding_migrated.py
    tests/test_program_self_modification_migrated.py
    tests/test_faculty_autogenesis_migrated.py
    tests/test_self_change_reasoning_migrated.py
    tests/test_prog_read_gap_migrated.py
    tests/test_prog_read_selfimprove_migrated.py
    tests/test_code_writing_migrated.py
    tests/test_code_reading_migrated.py
    tests/test_code_semantics_migrated.py
    tests/test_code_writing_cortex_migrated.py
    tests/test_qwen_program_replay_migrated.py
    tests/test_verified_coding_lesson.py
    tests/test_code_growth_migrated.py::test_code_lesson_is_bound_to_prior_request_and_released_once
    tests/test_code_growth_migrated.py::test_floor_division_cannot_be_taught_as_true_division
    tests/test_prog_read_rust_lua_migrated.py
    tests/test_render_python_migrated.py
    tests/test_render_rust_lua_migrated.py
    tests/test_prog_ir_migrated.py
    tests/test_synth_enumerate_migrated.py
    tests/test_engine_provenance_migrated.py
    tests/test_repository_coding_reports.py
    tests/test_repository_coding.py
    tests/test_repository_repair.py
    tests/test_repository_examples.py
    tests/test_repository_transfer.py
    tests/test_repository_updates.py
    tests/test_repository_repair_transfer.py
    tests/test_repository_repair_study.py
    tests/test_repository_repair_records.py
    tests/test_repository_verification.py
    tests/test_repository_suite.py
    tests/test_repository_pytest.py
    tests/test_repository_records.py
    tests/test_repository_methods.py
    tests/test_repository_history.py
    tests/test_repository_behaviour.py
    tests/test_repository_diagnosis.py
    tests/test_repository_api.py
    tests/test_repository_keywords.py
    tests/test_repository_flow.py
    tests/test_repository_iteration.py
    tests/test_repository_relations.py
    tests/test_repository_regions.py
    tests/test_repository_guard_controls.py
    tests/test_repository_file_limit.py
    tests/test_repository_routes.py
    tests/test_repository_route_repair.py
    tests/test_repository_conditions.py
    tests/test_repository_boundaries.py
    tests/test_repository_bounded.py
    tests/test_repository_worked.py
    tests/test_repository_summary.py
    tests/test_repository_extremum.py
    tests/test_repository_decision.py
    tests/test_repository_batch.py
    tests/test_repository_schedule.py
    tests/test_repository_rollback.py
    tests/test_ozagia_adapter_migrated.py
    tests/test_ir_edit_migrated.py
)
"$python" -m pytest --require-current-engine -q -rs --tb=short --durations=10 "${suite[@]}" "$@"
