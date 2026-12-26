"""Graph-linked, bounded replay for provisional Qwen code candidates.

The evaluator registry lives outside the repository/project mount available to
Qwen tools. It runs the exact candidate in the isolated Python sandbox, then
checks that Jabberwock's own code reader, Term evaluator, and writer can express
and reproduce the same task cases. It records evidence only; graph rules decide
whether the lesson may proceed to codebook adoption.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any

DEFAULT_EVALUATOR_ID = "top_names_ties.v1"
RETRY_DELAY_SECONDS = 60.0
MAX_FAILURE_ATTEMPTS = 3
MAX_SOURCE_BYTES = 3_500

_ALLOWED_AST = {
    ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return, ast.IfExp,
    ast.BinOp, ast.Mult, ast.Expr, ast.Assign, ast.If, ast.UnaryOp, ast.Not,
    ast.Name, ast.Load, ast.Store, ast.Compare, ast.Eq, ast.Call, ast.ListComp,
    ast.comprehension, ast.Tuple, ast.GeneratorExp, ast.List, ast.Constant,
}
_SUPPORTED_PROGRAM_SHAPES = {"top_names_ties.v1": "tie_aware_max_filter.v1"}
IDENTITY_EVALUATOR_ID = "identity_passthrough.v1"
_SUPPORTED_PROGRAM_SHAPES[IDENTITY_EVALUATOR_ID] = "identity_return_argument.v1"
SCALAR_MULTIPLICATION_EVALUATOR_ID = "scalar_multiplication.v1"
_SUPPORTED_PROGRAM_SHAPES[SCALAR_MULTIPLICATION_EVALUATOR_ID] = \
    "scalar_multiplication.v1"


def _evaluator_directory() -> Path:
    configured = os.environ.get("OCELOT_QWEN_EVALUATOR_DIR")
    if configured:
        return Path(configured)
    return Path.home() / ".local/state/jabberwock-local-qwen/evaluators"


def _load_evaluator(evaluator_id: str = DEFAULT_EVALUATOR_ID) -> dict[str, Any]:
    if not isinstance(evaluator_id, str) or evaluator_id not in _SUPPORTED_PROGRAM_SHAPES:
        raise ValueError("invalid registered evaluator id")
    directory = _evaluator_directory()
    paths = sorted(directory.glob("*.json"))
    if len(paths) > 128:
        raise ValueError("registered evaluator directory exceeds entry limit")
    value = None
    for path in paths:
        try:
            if path.stat().st_size > 32_000:
                continue
            candidate = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(candidate, dict) and candidate.get("evaluator_id") == evaluator_id:
            if value is not None:
                raise ValueError("ambiguous registered evaluator id")
            value = candidate
    if (not isinstance(value, dict) or value.get("evaluator_id") != evaluator_id
            or value.get("program_shape") != _SUPPORTED_PROGRAM_SHAPES.get(evaluator_id)
            or not isinstance(value.get("function_name"), str)
            or not value["function_name"].isidentifier()
            or type(value.get("evaluator_version")) is not int
            or value["evaluator_version"] < 1):
        raise ValueError("registered evaluator identity mismatch")
    cases = value.get("cases")
    if not isinstance(cases, list) or not 3 <= len(cases) <= 8:
        raise ValueError("registered evaluator has an invalid case count")
    for case in cases:
        if (not isinstance(case, dict) or set(case) != {"id", "inputs", "expected"}
                or not isinstance(case.get("id"), str)
                or not isinstance(case.get("inputs"), dict)
                or len(case["inputs"]) != 1):
            raise ValueError("registered evaluator contains a malformed case")
        if evaluator_id == DEFAULT_EVALUATOR_ID:
            if set(case["inputs"]) != {"items"} or not isinstance(case.get("expected"), list):
                raise ValueError("tie-aware evaluator case is malformed")
            rows = case["inputs"]["items"]
            if not isinstance(rows, list) or len(rows) > 64 or any(not isinstance(row, list) or len(row) != 2
                                     or not isinstance(row[0], str)
                                     or type(row[1]) not in (int, float) for row in rows):
                raise ValueError("registered evaluator input is outside its contract")
        elif evaluator_id == IDENTITY_EVALUATOR_ID:
            if set(case["inputs"]) != {"value"}:
                raise ValueError("identity evaluator case must have one value input")
            input_value = case["inputs"]["value"]
            if (type(input_value) not in (int, float, str, list, dict)
                    and input_value is not None):
                raise ValueError("identity evaluator input is outside its contract")
            if (type(input_value) is not type(case["expected"])
                    or input_value != case["expected"]):
                raise ValueError("identity evaluator expected output must equal its input")
        elif evaluator_id == SCALAR_MULTIPLICATION_EVALUATOR_ID:
            if set(case["inputs"]) != {"value"}:
                raise ValueError("scalar multiplier case must have one value input")
            input_value = case["inputs"]["value"]
            expected = input_value * 2 if type(input_value) in (int, float) else None
            if (type(input_value) not in (int, float)
                    or type(case["expected"]) is not type(expected)
                    or case["expected"] != expected):
                raise ValueError("scalar multiplier case must independently check 2 * value")
    if len({case["id"] for case in cases}) != len(cases):
        raise ValueError("duplicate registered evaluator case id")
    if evaluator_id == SCALAR_MULTIPLICATION_EVALUATOR_ID:
        if (value.get("function_name") != "double_value"
                or value.get("multiplier") != 2):
            raise ValueError("scalar multiplier evaluator identity mismatch")
    return value


def _safe_candidate(source: str, function_name: str,
                    program_shape: str = "tie_aware_max_filter.v1") -> bool:
    if not isinstance(source, str) or not 0 < len(source.encode("utf-8")) <= MAX_SOURCE_BYTES:
        return False
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return False
    if len(list(ast.walk(tree))) > 120 or any(type(node) not in _ALLOWED_AST
                                               for node in ast.walk(tree)):
        return False
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return False
    fn = tree.body[0]
    if (fn.name != function_name or fn.decorator_list or fn.returns is not None
            or fn.args.posonlyargs or fn.args.kwonlyargs or fn.args.vararg
            or fn.args.kwarg or fn.args.defaults or fn.args.kw_defaults
            or len(fn.args.args) != 1):
        return False
    items_name = fn.args.args[0].arg
    body = list(fn.body)
    if (body and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)):
        body = body[1:]
    # Also accept the compact expression construction already represented by
    # Jabberwock's Term path. It is the same tie-aware maximum filter with an
    # explicit empty-input conditional.
    if len(body) == 1 and isinstance(body[0], ast.Return):
        if (program_shape == "identity_return_argument.v1"
                and isinstance(body[0].value, ast.Name)
                and body[0].value.id == items_name):
            return True
        if program_shape == "scalar_multiplication.v1":
            return _safe_scalar_multiplication(body[0].value, items_name)
        return _safe_expression_result(body[0].value, items_name)
    if (len(body) != 3 or not isinstance(body[0], ast.If)
            or not isinstance(body[1], ast.Assign)
            or not isinstance(body[2], ast.Return)):
        return False
    guard, assignment, final_return = body
    if (not isinstance(guard.test, ast.UnaryOp) or not isinstance(guard.test.op, ast.Not)
            or not isinstance(guard.test.operand, ast.Name) or guard.test.operand.id != items_name
            or len(guard.body) != 1 or not isinstance(guard.body[0], ast.Return)
            or guard.body[0].value is None or not isinstance(guard.body[0].value, ast.List)
            or guard.body[0].value.elts or guard.orelse
            or len(assignment.targets) != 1 or not isinstance(assignment.targets[0], ast.Name)):
        return False
    max_name = assignment.targets[0].id
    max_call = assignment.value
    if (not isinstance(max_call, ast.Call) or not isinstance(max_call.func, ast.Name)
            or max_call.func.id != "max" or max_call.keywords or len(max_call.args) != 1
            or not isinstance(max_call.args[0], ast.GeneratorExp)):
        return False
    gen = max_call.args[0]
    if (len(gen.generators) != 1 or gen.generators[0].ifs
            or not isinstance(gen.generators[0].iter, ast.Name)
            or gen.generators[0].iter.id != items_name
            or not isinstance(gen.generators[0].target, ast.Tuple)
            or len(gen.generators[0].target.elts) != 2
            or any(not isinstance(n, ast.Name) for n in gen.generators[0].target.elts)
            or not isinstance(gen.elt, ast.Name)
            or gen.elt.id != gen.generators[0].target.elts[1].id):
        return False
    result = final_return.value
    if not isinstance(result, ast.ListComp) or len(result.generators) != 1:
        return False
    comp_gen = result.generators[0]
    if (len(comp_gen.ifs) != 1
            or not isinstance(comp_gen.iter, ast.Name) or comp_gen.iter.id != items_name
            or not isinstance(comp_gen.target, ast.Tuple) or len(comp_gen.target.elts) != 2
            or any(not isinstance(n, ast.Name) for n in comp_gen.target.elts)
            or not isinstance(result.elt, ast.Name)
            or result.elt.id != comp_gen.target.elts[0].id):
        return False
    predicate = comp_gen.ifs[0]
    if (not isinstance(predicate, ast.Compare) or len(predicate.ops) != 1
            or not isinstance(predicate.ops[0], ast.Eq) or len(predicate.comparators) != 1
            or not isinstance(predicate.left, ast.Name)
            or predicate.left.id != comp_gen.target.elts[1].id
            or not isinstance(predicate.comparators[0], ast.Name)
            or predicate.comparators[0].id != max_name):
        return False
    return True


def _safe_scalar_multiplication(result: ast.expr | None,
                                argument_name: str) -> bool:
    """Accept only one argument multiplied by one literal scalar.

    The independent evaluator decides whether the factor satisfies the
    selected task. This structural gate keeps Qwen's program to the exact
    operation the learner's Term writer already knows how to represent.
    """
    if not isinstance(result, ast.BinOp) or not isinstance(result.op, ast.Mult):
        return False
    for variable, scalar in ((result.left, result.right),
                             (result.right, result.left)):
        if (isinstance(variable, ast.Name)
                and variable.id == argument_name
                and isinstance(scalar, ast.Constant)
                and type(scalar.value) in (int, float)):
            return True
    return False


def _safe_expression_result(result: ast.expr | None, items_name: str) -> bool:
    if (not isinstance(result, ast.IfExp)
            or not isinstance(result.test, ast.Name) or result.test.id != items_name
            or not isinstance(result.orelse, ast.List) or result.orelse.elts
            or not isinstance(result.body, ast.ListComp)):
        return False
    comp = result.body
    if (len(comp.generators) != 1 or len(comp.generators[0].ifs) != 1
            or not isinstance(comp.generators[0].iter, ast.Name)
            or comp.generators[0].iter.id != items_name
            or not isinstance(comp.generators[0].target, ast.Tuple)
            or len(comp.generators[0].target.elts) != 2
            or any(not isinstance(n, ast.Name) for n in comp.generators[0].target.elts)
            or not isinstance(comp.elt, ast.Name)
            or comp.elt.id != comp.generators[0].target.elts[0].id):
        return False
    predicate = comp.generators[0].ifs[0]
    if (not isinstance(predicate, ast.Compare) or len(predicate.ops) != 1
            or not isinstance(predicate.ops[0], ast.Eq)
            or len(predicate.comparators) != 1
            or not isinstance(predicate.left, ast.Name)
            or predicate.left.id != comp.generators[0].target.elts[1].id):
        return False
    call = predicate.comparators[0]
    if (not isinstance(call, ast.Call) or not isinstance(call.func, ast.Name)
            or call.func.id != "max" or call.keywords or len(call.args) != 1
            or not isinstance(call.args[0], ast.GeneratorExp)):
        return False
    gen = call.args[0]
    return (len(gen.generators) == 1
            and not gen.generators[0].ifs
            and isinstance(gen.generators[0].iter, ast.Name)
            and gen.generators[0].iter.id == items_name
            and isinstance(gen.generators[0].target, ast.Tuple)
            and len(gen.generators[0].target.elts) == 2
            and all(isinstance(n, ast.Name) for n in gen.generators[0].target.elts)
            and isinstance(gen.elt, ast.Name)
            and gen.elt.id == gen.generators[0].target.elts[1].id)


def _requested_function_name(request_text: str) -> str | None:
    match = re.search(r"\b(?:function|def)\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(",
                      request_text[:4_000])
    if match:
        return match.group(1)
    # Learner requests often say "Python identity(value) function" instead
    # of "function identity(value)". Reuse the code reader's signature parser
    # so evaluator alignment handles both forms without guessing from prose.
    try:
        from domains.code_writing import _requested_function_signature
        signature = _requested_function_signature(request_text)
    except Exception:
        signature = None
    return signature[0] if signature else None


def _candidate_arguments(source: str) -> tuple[str, list[str]] | None:
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return None
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return None
    fn = tree.body[0]
    return fn.name, [arg.arg for arg in fn.args.args]


def _cases_for_arguments(evaluator: dict[str, Any], argument_names: list[str]) -> list[dict]:
    if len(argument_names) != 1:
        raise ValueError("registered tie-aware evaluator requires one function argument")
    input_key = next(iter(evaluator["cases"][0]["inputs"]))
    return [{"id": case["id"],
             "inputs": {argument_names[0]: case["inputs"][input_key]},
             "expected": case["expected"]}
            for case in evaluator["cases"]]


def _replay_contract(request, evidence, proposal, lesson, program, request_attrs,
                     source_sha256, evaluator, cases):
    """Bind the replay to its original graph endpoints and actual writer inputs."""
    payload = {
        "lineage": [int(node.value) for node in (request, evidence, proposal, lesson, program)],
        "request_revision": request_attrs.get("request_revision", 1),
        "request_text": request_attrs.get("program_task_content") or request_attrs.get("question_content"),
        "source_sha256": source_sha256,
        "evaluator": evaluator,
        "cases": cases,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _request_evaluator_id(adapter: Any, request: Any,
                         attrs: dict[str, Any]) -> str | None:
    evaluator_id = attrs.get("evaluator_id")
    if (not evaluator_id
            and attrs.get("question_kind") == "generalize_code_write_capability"):
        # Backfill the single legacy code-write evaluator binding. The value is
        # a locally registered constant, never path material from the request.
        evaluator_id = DEFAULT_EVALUATOR_ID
        adapter.inner.set_attr(request, "evaluator_id", evaluator_id)
    return evaluator_id if isinstance(evaluator_id, str) else None


def _run_candidate(source: str, evaluator: dict[str, Any],
                   cases: list[dict], *,
                   include_failure_detail: bool = False) -> tuple[list[dict], str]:
    from domains.qwen_toolkit import execute_tool

    encoded_cases = json.dumps(cases, ensure_ascii=False)
    code = (
        "import json\n"
        f"source = {source!r}\n"
        f"cases = json.loads({encoded_cases!r})\n"
        "scope = {}\n"
        "exec(source, scope, scope)\n"
        f"fn = scope[{evaluator['function_name']!r}]\n"
        "out = []\n"
        "for case in cases:\n"
        "    actual = fn(**case['inputs'])\n"
        "    expected = case['expected']\n"
        "    out.append({'id': case['id'], 'passed': type(actual) is type(expected) and actual == expected})\n"
        "print(json.dumps(out, separators=(',', ':')))\n"
    )
    output, receipt = execute_tool("run_python_sandbox", {"code": code})
    if receipt.get("status") != "completed":
        raise RuntimeError("bounded program sandbox did not complete")
    try:
        results = json.loads(output)
    except (TypeError, ValueError) as exc:
        if output.startswith("Python execution failed:"):
            if include_failure_detail:
                failure_lines = [line.strip() for line in
                                 output.splitlines()[1:] if line.strip()]
                detail = (failure_lines[-1] if failure_lines else
                          "sandbox execution failed without an error line")[:180]
                return [], "candidate_execution_failed:" + detail
            return [], "candidate_execution_failed"
        raise RuntimeError("bounded program sandbox returned malformed output") from exc
    if (not isinstance(results, list)
            or len(results) != len(cases)
            or any(not isinstance(row, dict) or set(row) != {"id", "passed"}
                   or row["id"] != case["id"] or type(row["passed"]) is not bool
                   for row, case in zip(results, cases))):
        raise RuntimeError("bounded program sandbox returned an invalid result set")
    return results, str(receipt.get("output_sha256") or "")


def _failure(adapter: Any, program: Any, lesson: Any, evaluator_id: str,
             failure_kind: str, *, candidate_failed: bool = False,
             detail: str = "", evaluator_version: int | None = None) -> None:
    prior = [node for node in adapter.inner.neighbours(program, "has_program_replay_failure")
             if adapter.s.has_node(node)
             and adapter.s.node(node)["attrs"].get("evaluator_id") == evaluator_id]
    failure = prior[-1] if prior else None
    old = adapter.s.node(failure)["attrs"] if failure is not None else {}
    attempts = int(old.get("attempt_count") or 0) + 1
    status = ("candidate_failed" if candidate_failed or attempts >= MAX_FAILURE_ATTEMPTS
              else "retry_wait")
    attrs = {"evaluator_id": evaluator_id, "status": status,
             "failure_kind": failure_kind[:100], "attempt_count": attempts,
             "failure_detail": detail[:240],
             "last_attempt": time.time(),
             "retry_after": time.time() + RETRY_DELAY_SECONDS}
    if evaluator_version is not None:
        attrs["evaluator_version"] = evaluator_version
    if failure is None:
        failure = adapter.s.add_node("IndependentProgramReplayFailure", attrs)
        adapter.inner.add_edge_unchecked(program, "has_program_replay_failure", failure)
        adapter.inner.add_edge_unchecked(lesson, "has_program_replay_failure", failure)
    else:
        for key, value in attrs.items():
            adapter.inner.set_attr(failure, key, value)


def _reopen_stale_shape_rejections(adapter: Any) -> int:
    """Retry prior shape rejections only when a newer evaluator now supports them."""
    reopened = 0
    for lesson in list(adapter.s.nodes("LessonCandidate")):
        if not adapter.s.has_node(lesson):
            continue
        lesson_attrs = adapter.s.node(lesson)["attrs"]
        if lesson_attrs.get("status") != "blocked" or lesson_attrs.get("alignment_status") != "aligned":
            continue
        evidences = list(adapter.inner.neighbours(lesson, "grounded_in_evidence"))
        proposals = list(adapter.inner.neighbours(lesson, "tests_construction_proposal"))
        if len(evidences) != 1 or len(proposals) != 1:
            continue
        evidence = evidences[0]
        requests = [n for n in adapter.inner.in_neighbours(evidence, "has_evidence")
                    if adapter.s.has_node(n) and adapter.s.node(n)["type"] == "TeacherRequest"]
        programs = list(adapter.inner.neighbours(proposals[0], "realizes_as_program"))
        if len(requests) != 1 or len(programs) != 1:
            continue
        request_attrs = adapter.s.node(requests[0])["attrs"]
        evaluator_id = (_request_evaluator_id(adapter, requests[0], request_attrs)
                        or DEFAULT_EVALUATOR_ID)
        try:
            evaluator = _load_evaluator(evaluator_id)
        except Exception:
            continue
        program = programs[0]
        attrs = adapter.s.node(program)["attrs"]
        source = attrs.get("source")
        name = _requested_function_name(str(
            request_attrs.get("program_task_content")
            or request_attrs.get("question_content") or ""))
        signature = _candidate_arguments(source) if isinstance(source, str) else None
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest() if isinstance(source, str) else ""
        if (attrs.get("status") != "replay_failed"
                or attrs.get("teacher_source") != "arcangel:qwen4-35b-a3b"
                or digest != attrs.get("source_sha256")
                or name is None or signature is None or signature[0] != name
                or not _safe_candidate(source, name,
                                       evaluator.get("program_shape"))):
            continue
        failures = [n for n in adapter.inner.neighbours(program, "has_program_replay_failure")
                    if adapter.s.has_node(n)
                    and adapter.s.node(n)["attrs"].get("evaluator_id") == evaluator_id
                    and adapter.s.node(n)["attrs"].get("failure_kind") == "unsupported_candidate_shape"]
        if not failures:
            continue
        failure = failures[-1]
        failure_attrs = adapter.s.node(failure)["attrs"]
        if int(failure_attrs.get("evaluator_version") or 0) >= evaluator["evaluator_version"]:
            continue
        adapter.inner.set_attr(failure, "status", "retry_wait")
        adapter.inner.set_attr(failure, "retry_after", 0.0)
        adapter.inner.set_attr(failure, "reopened_at", time.time())
        adapter.inner.set_attr(program, "status", "proposed")
        adapter.inner.set_attr(lesson, "status", "staged")
        adapter.inner.set_attr(lesson, "unresolved_reason", "reopened_after_evaluator_update")
        reopened += 1
    return reopened


def _resolve_program_construction_blockers(adapter: Any, proposal: Any,
                                           evaluator_id: str,
                                           witness: Any = None) -> None:
    """Replace the broad-matcher blocker with the specific program gate."""
    for blocker in adapter.inner.neighbours(proposal, "has_replay_blocker"):
        if not adapter.s.has_node(blocker):
            continue
        attrs = adapter.s.node(blocker)["attrs"]
        if attrs.get("reason") != "no_registered_independent_evaluator":
            continue
        if attrs.get("status") == "blocked":
            adapter.inner.set_attr(blocker, "status", "resolved")
            adapter.inner.set_attr(
                blocker, "resolution", "registered_independent_program_evaluator")
            adapter.inner.set_attr(blocker, "evaluator_id", evaluator_id)
            adapter.inner.set_attr(blocker, "resolved_at", time.time())
        if witness is not None:
            adapter.inner.set_attr(
                blocker, "resolved_by_program_witness_id", int(witness.value))


def _materialize_program_candidates_from_code_constructions(adapter: Any) -> int:
    """Bind executable code-shaped construction proposals to program replay.

    Some curriculum replies arrive as a ``TeacherConstructionCandidate`` whose
    pattern is the actual requested function, rather than under the special
    candidate name ``code-write construction`` that teacher dispatch used to
    materialize as a ``TeacherProgramCandidate``.  Preserve that evidence and
    create the program artifact only when the request names a registered
    evaluator and the source already passes its bounded shape gate.  The
    independent program replay remains the authority on execution and native
    learner compatibility.
    """
    created = 0
    for lesson in list(adapter.s.nodes("LessonCandidate")):
        if not adapter.s.has_node(lesson):
            continue
        la = adapter.s.node(lesson)["attrs"]
        if la.get("status") != "staged" or la.get("alignment_status") != "aligned":
            continue
        evidences = list(adapter.inner.neighbours(lesson, "grounded_in_evidence"))
        proposals = list(adapter.inner.neighbours(lesson, "tests_construction_proposal"))
        if len(evidences) != 1 or len(proposals) != 1:
            continue
        evidence = evidences[0]
        ea = adapter.s.node(evidence)["attrs"]
        if ea.get("verification_policy") != "independent_witness":
            continue
        requests = [node for node in adapter.inner.in_neighbours(evidence, "has_evidence")
                    if adapter.s.has_node(node)
                    and adapter.s.node(node)["type"] == "TeacherRequest"]
        if len(requests) != 1:
            continue
        request = requests[0]
        ra = adapter.s.node(request)["attrs"]
        evaluator_id = ra.get("evaluator_id")
        if (ra.get("question_kind") != "generalize_code_write_capability"
                or not isinstance(evaluator_id, str)
                or ea.get("teacher_source") != "arcangel:qwen4-35b-a3b"):
            continue
        proposal = proposals[0]
        if proposal not in adapter.inner.neighbours(evidence, "proposes_construction"):
            continue
        pa = adapter.s.node(proposal)["attrs"]
        if pa.get("status") != "proposed":
            continue
        if adapter.inner.neighbours(proposal, "realizes_as_program"):
            continue
        source = pa.get("pattern")
        if not isinstance(source, str):
            continue
        source = source.strip()
        try:
            evaluator = _load_evaluator(evaluator_id)
        except (OSError, TypeError, ValueError):
            continue
        function_name = _requested_function_name(str(
            ra.get("program_task_content") or ra.get("question_content") or ""))
        signature = _candidate_arguments(source)
        if (function_name is None or evaluator.get("function_name") != function_name
                or signature is None or signature[0] != function_name
                or not _safe_candidate(source, function_name,
                                       str(evaluator.get("program_shape") or ""))):
            continue
        encoded = source.encode("utf-8")
        try:
            revision = max(1, min(int(ra.get("request_revision") or 1), 1_000_000))
        except (TypeError, ValueError):
            revision = 1
        program = adapter.s.add_node("TeacherProgramCandidate", {
            "status": "proposed",
            "language": "python",
            "source": source,
            "source_sha256": hashlib.sha256(encoded).hexdigest(),
            "source_bytes": len(encoded),
            "request_revision": revision,
            "teacher_source": ea.get("teacher_source"),
            "evaluator_id": evaluator_id,
            "materialized_from_construction_candidate_id": int(proposal.value),
        })
        adapter.inner.add_edge_unchecked(evidence, "proposes_program", program)
        adapter.inner.add_edge_unchecked(proposal, "realizes_as_program", program)
        _resolve_program_construction_blockers(adapter, proposal, evaluator_id)
        created += 1
    return created


def evaluate_pending(adapter: Any) -> int:
    """Record independent execution and native read/write evidence for lessons."""
    _reopen_stale_shape_rejections(adapter)
    _materialize_program_candidates_from_code_constructions(adapter)
    created = 0
    for lesson in list(adapter.s.nodes("LessonCandidate")):
        if not adapter.s.has_node(lesson):
            continue
        lesson_attrs = adapter.s.node(lesson)["attrs"]
        if lesson_attrs.get("status") != "staged" or lesson_attrs.get("alignment_status") != "aligned":
            continue
        if any(adapter.s.has_node(n) for n in adapter.inner.neighbours(lesson, "has_program_witness")):
            continue
        evidences = list(adapter.inner.neighbours(lesson, "grounded_in_evidence"))
        proposals = list(adapter.inner.neighbours(lesson, "tests_construction_proposal"))
        if len(evidences) != 1:
            continue
        evidence = evidences[0]
        evidence_attrs = adapter.s.node(evidence)["attrs"]
        if evidence_attrs.get("verification_policy") != "independent_witness":
            continue
        requests = [n for n in adapter.inner.in_neighbours(evidence, "has_evidence")
                    if adapter.s.has_node(n) and adapter.s.node(n)["type"] == "TeacherRequest"]
        if len(requests) != 1:
            continue
        request_attrs = adapter.s.node(requests[0])["attrs"]
        evaluator_id = (_request_evaluator_id(adapter, requests[0], request_attrs)
                        or DEFAULT_EVALUATOR_ID)
        try:
            evaluator = _load_evaluator(evaluator_id)
            evaluator_error = ""
        except Exception as exc:
            # Missing or malformed registry entries are operational failures,
            # recorded against this request's candidate and retried locally.
            evaluator = None
            evaluator_error = str(exc)
        if len(proposals) != 1:
            continue
        proposal = proposals[0]
        programs = list(adapter.inner.neighbours(proposal, "realizes_as_program"))
        if len(programs) != 1:
            continue
        program = programs[0]
        attrs = adapter.s.node(program)["attrs"]
        if attrs.get("status") != "proposed" or attrs.get("teacher_source") != "arcangel:qwen4-35b-a3b":
            continue
        if evaluator is None:
            _failure(adapter, program, lesson, str(evaluator_id),
                     "evaluator_unavailable", detail=evaluator_error,
                     evaluator_version=(evaluator.get("evaluator_version")
                                        if evaluator is not None else None))
            continue
        failures = [node for node in adapter.inner.neighbours(program, "has_program_replay_failure")
                    if adapter.s.has_node(node)
                    and adapter.s.node(node)["attrs"].get("evaluator_id") == evaluator_id]
        failure = failures[-1] if failures else None
        if failure is not None:
            fa = adapter.s.node(failure)["attrs"]
            if fa.get("status") == "candidate_failed":
                previous_version = int(fa.get("evaluator_version") or 0)
                current_version = int(evaluator.get("evaluator_version") or 0)
                if previous_version >= current_version:
                    continue
                # A corrected evaluator/parser version can recover a prior
                # terminal classification failure without reminting the
                # TeacherRequest or replacing its candidate lineage.
                adapter.inner.set_attr(failure, "status", "retry_wait")
                adapter.inner.set_attr(failure, "retry_after", 0.0)
                fa = adapter.s.node(failure)["attrs"]
            if fa.get("status") == "retry_wait" and time.time() < float(fa.get("retry_after") or 0):
                continue
        source = attrs.get("source")
        request_text = str(request_attrs.get("program_task_content")
                           or request_attrs.get("question_content") or "")
        function_name = _requested_function_name(request_text)
        candidate_args = _candidate_arguments(source) if isinstance(source, str) else None
        digest = hashlib.sha256(source.encode("utf-8")).hexdigest() if isinstance(source, str) else ""
        if (digest != attrs.get("source_sha256")
                or attrs.get("source_bytes") != len(source.encode("utf-8") if isinstance(source, str) else b"")):
            _failure(adapter, program, lesson, evaluator_id, "artifact_digest_mismatch", candidate_failed=True,
                     evaluator_version=evaluator["evaluator_version"])
            continue
        if (function_name is None or candidate_args is None
                or candidate_args[0] != function_name
                or not _safe_candidate(source, function_name,
                                       evaluator.get("program_shape"))):
            _failure(adapter, program, lesson, evaluator_id, "unsupported_candidate_shape", candidate_failed=True,
                     evaluator_version=evaluator["evaluator_version"])
            continue
        try:
            cases = _cases_for_arguments(evaluator, candidate_args[1])
            contract = _replay_contract(requests[0], evidence, proposal, lesson, program,
                                        request_attrs, digest, evaluator, cases)
            run_evaluator = {**evaluator, "cases": cases,
                             "function_name": function_name}
            results, output_digest = _run_candidate(source, run_evaluator, cases)
            if not results:
                _failure(adapter, program, lesson, evaluator_id, "candidate_execution_failed", candidate_failed=True,
                         evaluator_version=evaluator["evaluator_version"])
                continue
            passed = sum(bool(row["passed"]) for row in results)
            if passed != len(cases):
                witness_outcome = "failed"
            else:
                contracts = [{"inputs": case["inputs"], "expected": case["expected"]}
                             for case in cases]
                from domains.code_write_growth import teach_write_shape_from_example
                prepared = teach_write_shape_from_example(
                    adapter, source, request_text=request_text,
                    func_name=function_name,
                    contract_examples=contracts, prepare_only=True,
                    seeds_dir=Path(os.environ.get(
                        "OCELOT_QWEN_LEARNED_SEEDS_DIR",
                        Path.home() / ".local/state/jabberwock-local-qwen/learner-seeds")))
                learner_reason = str(prepared.get("reason") or "")[:240]
                if not prepared.get("ok"):
                    witness_outcome = "unsupported_by_learner"
                else:
                    learner_reason = ""
                    witness_outcome = "passed"
            if passed != len(cases):
                learner_reason = "candidate did not pass all independent cases"
            witness = adapter.s.add_node("IndependentProgramReplayWitness", {
                "evaluator_id": evaluator_id,
                "evaluator_version": evaluator["evaluator_version"],
                "source_sha256": digest,
                "replay_contract_sha256": contract,
                "sandbox_output_sha256": output_digest,
                "outcome": witness_outcome,
                "passed_cases": passed,
                "total_cases": len(cases),
                "learner_reason": learner_reason,
                "validation_kind": "bounded_execution_and_native_code_write_roundtrip",
                "teacher_source": "independent_local_evaluator",
            })
            adapter.inner.add_edge_unchecked(program, "has_independent_program_witness", witness)
            adapter.inner.add_edge_unchecked(lesson, "has_program_witness", witness)
            for proposal in adapter.inner.in_neighbours(program, "realizes_as_program"):
                if not adapter.s.has_node(proposal):
                    continue
                _resolve_program_construction_blockers(
                    adapter, proposal, evaluator_id, witness)
            if failure is not None:
                adapter.inner.set_attr(failure, "status", "recovered")
                adapter.inner.set_attr(failure, "recovered_at", time.time())
            created += 1
        except Exception as exc:  # operational evaluator errors are retryable
            _failure(adapter, program, lesson, evaluator_id, type(exc).__name__,
                     detail=str(exc), evaluator_version=evaluator["evaluator_version"])
    return created


class _ReplayMismatch(ValueError):
    pass


def _verified_replay(adapter: Any, program: Any, proposal: Any = None, *,
                     installing: bool = False) -> tuple[str, str, str, list[dict]]:
    """Read one shared witness and return the exact inputs checked for installation."""
    graph, edges = adapter.s, adapter.inner

    def only(nodes, kind, error):
        nodes = list(nodes)
        if (len(nodes) != 1 or not graph.has_node(nodes[0])
                or graph.node(nodes[0])["type"] != kind):
            raise _ReplayMismatch(error)
        return nodes[0]

    only([program], "TeacherProgramCandidate", "missing_program_candidate")
    witness = only(edges.neighbours(program, "has_independent_program_witness"),
                   "IndependentProgramReplayWitness", "missing_passed_independent_program_replay")
    wa = graph.node(witness)["attrs"]
    if wa.get("outcome") != "passed":
        raise _ReplayMismatch("missing_passed_independent_program_replay")
    parent = only(edges.in_neighbours(program, "realizes_as_program"),
                  "TeacherConstructionCandidate", "invalid_program_proposal")
    if proposal is not None and proposal != parent:
        raise _ReplayMismatch("invalid_program_proposal")
    lesson = only(edges.in_neighbours(parent, "tests_construction_proposal"),
                  "LessonCandidate", "invalid_lesson_candidate")
    if (list(edges.neighbours(lesson, "has_program_witness")) != [witness]
            or list(edges.in_neighbours(witness, "has_program_witness")) != [lesson]
            or list(edges.in_neighbours(witness, "has_independent_program_witness")) != [program]):
        raise _ReplayMismatch("missing_passed_lesson_replay")
    evidence = only(edges.in_neighbours(parent, "proposes_construction"),
                    "TeacherEvidence", "invalid_program_evidence")
    request = only(edges.in_neighbours(evidence, "has_evidence"),
                   "TeacherRequest", "invalid_program_request")
    la = graph.node(lesson)["attrs"]
    ea = graph.node(evidence)["attrs"]
    attrs = graph.node(program)["attrs"]
    ra = graph.node(request)["attrs"]
    if (list(edges.neighbours(parent, "realizes_as_program")) != [program]
            or list(edges.neighbours(lesson, "tests_construction_proposal")) != [parent]
            or list(edges.neighbours(lesson, "grounded_in_evidence")) != [evidence]
            or list(edges.in_neighbours(program, "proposes_program")) != [evidence]
            or ea.get("verification_policy") != "independent_witness"
            or ea.get("teacher_source") != "arcangel:qwen4-35b-a3b"
            or attrs.get("teacher_source") != ea["teacher_source"]
            or la.get("alignment_status") != "aligned"
            or (installing and la.get("status") != "adopted")):
        raise _ReplayMismatch("invalid_program_lineage")

    source = attrs.get("source")
    pattern = graph.node(parent)["attrs"].get("pattern")
    if (not isinstance(source, str) or not isinstance(pattern, str)
            or pattern.strip() != source.strip() or attrs.get("language") != "python"
            or attrs.get("source_bytes") != len(source.encode("utf-8"))
            or hashlib.sha256(source.encode("utf-8")).hexdigest() != attrs.get("source_sha256")):
        raise _ReplayMismatch("artifact_digest_mismatch")
    digest = attrs["source_sha256"]
    if wa.get("source_sha256") != digest:
        raise _ReplayMismatch("independent_program_replay_digest_mismatch")
    evaluator_id = ra.get("evaluator_id")
    if (not isinstance(evaluator_id, str) or evaluator_id not in _SUPPORTED_PROGRAM_SHAPES
            or attrs.get("evaluator_id", evaluator_id) != evaluator_id
            or wa.get("evaluator_id") != evaluator_id):
        raise _ReplayMismatch("program_evaluator_mismatch")
    try:
        evaluator = _load_evaluator(evaluator_id)
    except (OSError, TypeError, ValueError) as exc:
        raise _ReplayMismatch("evaluator_unavailable") from exc
    request_text = str(ra.get("program_task_content") or ra.get("question_content") or "")
    function_name = _requested_function_name(request_text)
    signature = _candidate_arguments(source)
    if (function_name is None or signature is None or signature[0] != function_name
            or not _safe_candidate(source, function_name, evaluator["program_shape"])):
        raise _ReplayMismatch("program_signature_mismatch")
    cases = _cases_for_arguments(evaluator, signature[1])
    try:
        contract = _replay_contract(request, evidence, parent, lesson, program, ra,
                                    digest, evaluator, cases)
    except (TypeError, ValueError) as exc:
        raise _ReplayMismatch("program_replay_contract_mismatch") from exc
    if (wa.get("teacher_source") != "independent_local_evaluator"
            or wa.get("validation_kind") != "bounded_execution_and_native_code_write_roundtrip"
            or type(wa.get("evaluator_version")) is not int
            or wa["evaluator_version"] != evaluator["evaluator_version"]
            or wa.get("replay_contract_sha256") != contract
            or any(type(wa.get(key)) is not int or wa[key] != len(cases)
                   for key in ("passed_cases", "total_cases"))):
        raise _ReplayMismatch("program_replay_contract_mismatch")

    # The graph may also have projected this witness into lesson/adoption
    # records. They cannot substitute for the shared witness or contradict it.
    for edge, kind in (("validated_by", "LessonReplay"),
                       ("has_adoption_decision", "ProgramLessonAdoptionDecision")):
        records = list(edges.neighbours(lesson, edge))
        if not records:
            continue
        record = only(records, kind, "invalid_lesson_replay_record")
        data = graph.node(record)["attrs"]
        if (list(edges.in_neighbours(record, edge)) != [lesson]
                or any(data.get(key) != wa[key] for key in (
                    "source_sha256", "evaluator_id", "passed_cases", "total_cases"))
                or any(key in data and data[key] != wa[key] for key in (
                    "evaluator_version", "replay_contract_sha256"))):
            raise _ReplayMismatch("invalid_lesson_replay_record")
        if kind == "LessonReplay":
            if (data.get("outcome") != "passed"
                    or data.get("validation_kind") != "independent_program_execution"):
                raise _ReplayMismatch("invalid_lesson_replay_record")
        elif (data.get("status") != "adopted"
              or list(edges.neighbours(record, "adopts_program")) != [program]
              or list(edges.neighbours(record, "supported_by_program_witness")) != [witness]):
            raise _ReplayMismatch("invalid_program_adoption_record")
    return source, request_text, function_name, cases


def program_replay_closure_error(adapter: Any, program: Any,
                                 proposal: Any = None) -> str | None:
    """Check replay integrity without installing or changing graph state."""
    try:
        _verified_replay(adapter, program, proposal)
    except _ReplayMismatch as exc:
        return str(exc)
    return None


def apply_adoptions_pending(adapter: Any) -> int:
    """Execute only graph-approved installations through Jabberwock's writer."""
    seed_dir = os.environ.get("OCELOT_QWEN_LEARNED_SEEDS_DIR")
    if not seed_dir:
        return 0
    installed = 0
    for program in list(adapter.s.nodes("TeacherProgramCandidate")):
        if not adapter.s.has_node(program):
            continue
        attrs = adapter.s.node(program)["attrs"]
        if attrs.get("status") != "adoption_requested":
            continue
        try:
            source, request_text, function_name, cases = _verified_replay(
                adapter, program, installing=True)
            from domains.code_write_growth import teach_write_shape_from_example
            result = teach_write_shape_from_example(
                adapter, source, request_text=request_text,
                func_name=function_name,
                contract_examples=[{"inputs": case["inputs"],
                                    "expected": case["expected"]}
                                   for case in cases],
                seeds_dir=Path(seed_dir))
            if not result.get("ok"):
                adapter.inner.set_attr(program, "status", "installation_failed")
                adapter.inner.set_attr(program, "installation_failure", str(result.get("reason") or "unknown")[:160])
                continue
            shape = result.get("teach", {}).get("node")
            if shape is not None:
                adapter.inner.add_edge_unchecked(program, "installed_as_code_shape", shape)
            adapter.inner.set_attr(program, "status", "installation_succeeded")
            adapter.inner.set_attr(program, "installation_shape", result.get("shape"))
            stamp_retained_code_provenance(adapter)
            installed += 1
        except Exception as exc:  # installation is a recoverable host action
            adapter.inner.set_attr(program, "status", "installation_failed")
            adapter.inner.set_attr(program, "installation_failure",
                                   str(exc) if isinstance(exc, _ReplayMismatch) else type(exc).__name__)
    return installed


def stamp_retained_code_provenance(adapter: Any) -> int:
    """Copy graph-owned replay provenance onto installed shapes and their manifest."""
    directory = os.environ.get("OCELOT_QWEN_LEARNED_SEEDS_DIR")
    if not directory:
        return 0
    manifest_path = Path(directory) / "code_write_constructions.json"
    try:
        if manifest_path.stat().st_size > 1_000_000:
            return 0
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    rows = manifest.get("nodes") if isinstance(manifest, dict) else None
    if not isinstance(rows, list) or len(rows) > 128:
        return 0
    metadata_keys = (
        "teacher_source", "candidate_sha256", "evaluator_id", "evaluator_version",
        "replay_outcome", "passed_cases", "total_cases",
        "teacher_program_candidate_id", "lesson_candidate_id", "replay_witness_id",
    )
    changed = 0
    for program in list(adapter.s.nodes("TeacherProgramCandidate")):
        if not adapter.s.has_node(program):
            continue
        program_attrs = adapter.s.node(program)["attrs"]
        if program_attrs.get("status") not in ("installation_succeeded", "adopted"):
            continue
        shapes = [n for n in adapter.inner.neighbours(program, "installed_as_code_shape")
                  if adapter.s.has_node(n)]
        witnesses = [n for n in adapter.inner.neighbours(program, "has_independent_program_witness")
                     if adapter.s.has_node(n)]
        if len(shapes) != 1 or len(witnesses) != 1:
            continue
        shape, witness = shapes[0], witnesses[0]
        witness_attrs = adapter.s.node(witness)["attrs"]
        if (witness_attrs.get("outcome") != "passed"
                or witness_attrs.get("source_sha256") != program_attrs.get("source_sha256")):
            continue
        proposals = [n for n in adapter.inner.in_neighbours(program, "realizes_as_program")
                     if adapter.s.has_node(n)]
        lessons = ([n for n in adapter.inner.in_neighbours(proposals[0], "tests_construction_proposal")
                    if adapter.s.has_node(n)] if len(proposals) == 1 else [])
        if len(lessons) != 1:
            continue
        shape_attrs = adapter.s.node(shape)["attrs"]
        metadata = {
            "teacher_source": program_attrs.get("teacher_source"),
            "candidate_sha256": program_attrs.get("source_sha256"),
            "evaluator_id": witness_attrs.get("evaluator_id"),
            "evaluator_version": witness_attrs.get("evaluator_version"),
            "replay_outcome": witness_attrs.get("outcome"),
            "passed_cases": witness_attrs.get("passed_cases"),
            "total_cases": witness_attrs.get("total_cases"),
            "teacher_program_candidate_id": int(program.value),
            "lesson_candidate_id": int(lessons[0].value),
            "replay_witness_id": int(witness.value),
        }
        for key, value in metadata.items():
            if value is not None and shape_attrs.get(key) != value:
                adapter.inner.set_attr(shape, key, value)
                shape_attrs[key] = value
        if any(row.get("type") == "ShapeSignature"
               and row.get("attrs", {}).get("name") == shape_attrs.get("name")
               and row.get("attrs", {}).get("signature") == shape_attrs.get("signature")
               for row in rows if isinstance(row, dict)):
            for row in rows:
                if (isinstance(row, dict) and row.get("type") == "ShapeSignature"
                        and row.get("attrs", {}).get("name") == shape_attrs.get("name")
                        and row.get("attrs", {}).get("signature") == shape_attrs.get("signature")):
                    row_attrs = row["attrs"]
                    if any(row_attrs.get(key) != value for key, value in metadata.items()
                           if value is not None):
                        row_attrs.update({key: value for key, value in metadata.items()
                                          if value is not None})
                        changed += 1
                    break
    if changed:
        import stat
        import tempfile
        mode = stat.S_IMODE(manifest_path.stat().st_mode)
        fd, temp_name = tempfile.mkstemp(prefix=".code_write_constructions.",
                                         suffix=".tmp", dir=manifest_path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(manifest, stream, ensure_ascii=False, separators=(",", ":"))
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.chmod(temp_name, mode)
            os.replace(temp_name, manifest_path)
        finally:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
    return changed


def load_saved_code_write_shapes(adapter: Any) -> int:
    """Restore locally adopted write constructions after checkpoint loading."""
    directory = os.environ.get("OCELOT_QWEN_LEARNED_SEEDS_DIR")
    if not directory:
        return 0
    path = Path(directory) / "code_write_constructions.json"
    try:
        if path.stat().st_size > 1_000_000:
            return 0
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    rows = manifest.get("nodes") if isinstance(manifest, dict) else None
    if not isinstance(rows, list) or len(rows) > 128:
        return 0
    held = {}
    for node in adapter.s.nodes("ShapeSignature"):
        attrs = adapter.s.node(node)["attrs"]
        held[(attrs.get("name"), attrs.get("signature"))] = (node, attrs)
    added = 0
    for row in rows:
        if not isinstance(row, dict) or row.get("type") != "ShapeSignature":
            continue
        attrs = row.get("attrs")
        if (not isinstance(attrs, dict)
                or attrs.get("kind") != "code_write_construction"
                or not attrs.get("name") or not attrs.get("signature")
                or not attrs.get("ground_template")):
            continue
        identity = (attrs.get("name"), attrs.get("signature"))
        prior = held.get(identity)
        if prior is not None:
            node, old_attrs = prior
            # Refresh only externally grounded provenance fields. The local
            # construction's term, cue signature and explanatory template
            # remain graph-owned and untouched.
            for key in ("teacher_source", "candidate_sha256", "evaluator_id",
                        "evaluator_version", "replay_outcome", "passed_cases", "total_cases",
                        "teacher_program_candidate_id", "lesson_candidate_id",
                        "replay_witness_id"):
                if key in attrs and old_attrs.get(key) != attrs[key]:
                    adapter.inner.set_attr(node, key, attrs[key])
            continue
        node = adapter.s.add_node("ShapeSignature", attrs)
        held[identity] = (node, attrs)
        added += 1
    stamp_retained_code_provenance(adapter)
    return added
