"""Can a question about a real Ozagia dependency cycle resolve an ambiguous repair?"""
import argparse
from contextlib import closing
from pathlib import Path
import tempfile
from unittest.mock import patch as select_engine

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, unittest_checks, verify_proposal
from domains.repository_examples import example_checks
from domains.repository_snapshot import read_commit
from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from ..run import require
from .grade import patch
from .inputs import digest, git, methods, version


PARENT = "9a9508e79618e45865e429ffbf4c0ca3bfa2ab12"
REVISION = "65b8a9063293435b70aa41d08381cbad10e4e11e"
TARGET = "src/ozagia/core/portfolio.py"
TESTS = "tests/test_portfolio.py"
FUNCTION = "ozagia.core.portfolio._cycles"
BUDGET = 32
UPSTREAM = (
    "test_graph_preserves_ids_unknown_dependencies_and_repeatability",
    "test_graph_ignores_non_task_tables_with_identifier_like_first_column",
    "test_dependency_from_unpinned_source_remains_blocking",
    "test_tasks_from_partial_member_are_not_readiness_eligible",
    "test_graph_detects_cycles_and_does_not_infer_missing_members",
    "test_impact_relation_cycle_does_not_make_dependency_cycle",
)
HARNESS = """

from itertools import product
from tempfile import TemporaryDirectory
from unittest import TestCase


class Review(TestCase):
    def test_rings(self):
        tasks = [{"id": name} for name in "XYZ"]
        for legs in product(("none", "depends_on", "impacts", "unresolved"), repeat=3):
            edges = []
            for kind, source, target in zip(legs, "XYZ", "YZX"):
                if kind == "none":
                    continue
                edge = {"from": source, "to": target, "kind": "depends_on"}
                if kind in ("impacts", "unresolved"):
                    edge.update(kind="impacts", state="declared" if kind == "impacts" else "unresolved")
                edges.append(edge)
            expected = [["X", "Y", "Z"]] if legs == ("depends_on",) * 3 else []
            self.assertEqual(portfolio._cycles(tasks, edges), expected, legs)

    def test_separate_components(self):
        tasks = [{"id": name} for name in "XYZ"]
        edges = [{"from": a, "to": b, "kind": "depends_on"} for a, b in ("XY", "YX", "ZZ")]
        self.assertEqual(portfolio._cycles(tasks, edges), [["X", "Y"], ["Z"]])
""" + "".join(f"""
    def {name}(self):
        with TemporaryDirectory() as root:
            {name}(Path(root))
""" for name in UPSTREAM)
NAMES = methods("portfolio_checks.py", HARNESS)


def args(*kinds):
    tasks = [{"id": k} for k in "AB"]
    edges = []
    for k, start, end in zip(kinds, "AB", "BA"):
        rel = {"kind": "impacts", "state": "declared"} if k == "impact" else {"kind": "depends_on"}
        edges.append({"from": start, "to": end, **rel})
    return [tasks, edges]


def contract(answered=False, *, mode="supplied"):
    """The third label follows an existing positive cycle test in the parent."""
    cycle = args("dependency", "dependency")
    labels = [{"args": args("impact", "impact"), "expected": []},
              {"args": args("dependency"), "expected": []}]
    if answered:
        labels.append({"args": cycle, "expected": [["A", "B"]]})
    inputs = dict(function=FUNCTION, examples=labels)
    if mode == "supplied":
        inputs["questions"] = [args("impact", "dependency"), cycle]
    elif mode in ("nearby", "complete_pairs"):
        inputs[mode] = True
    elif mode != "none":
        raise ValueError("unknown comparison mode")
    return inputs


def check_review(files, extra):
    with unittest_checks(files, NAMES, test_files=[extra], python_root="src") as observer:
        result = observer.measure()
        require("invalid" not in result and len(result["passed"]) + len(result["failed"]) == len(NAMES),
                "missing upstream test or independent control")
        return sorted(result["failed"])


def attempt(files, agent, ticket, *, answered=False, previous=None, mode=None):
    inputs = contract(answered, mode=mode or "supplied")
    with example_checks(files, inputs, python_root="src") as checks:
        if previous is None:
            result = agent.repair_code_change(ticket, files, checks=checks, budget=BUDGET)
        else:
            result = agent.clarify_code_repair(previous, files, checks=checks, budget=BUDGET)
            require(result["clarifies"] == previous, "lost the saved request")
        require(result["corpus_sha256"] == corpus_id(files), "different source inventory")
        nodes = result["native_graph"]["nodes"]
        row = {key: result[key] for key in ("status", "trials", "public_checks", "reason", "question")
               if key in result}
        row.update(suite_sha256=checks.suite_sha256, contract_sha256=digest(inputs),
                   predictions=sum(n["type"] == "CodeBehaviorPrediction" for n in nodes),
                   reproduced=sum(n["type"] == "CodeRepairReproduction" for n in nodes),
                   candidates=sum(n["type"] == "CodeRepairCandidate" for n in nodes))
        witnesses = [n["attrs"] for n in nodes if n["type"] == "CodeLoopGuard"]
        if witnesses:
            row["conditions"] = witnesses
        if mode is not None:
            row["input_counts"] = [int(n["attrs"]["inputs"]) for n in nodes
                                   if n["type"] == "CodeBehaviorPrediction"]
            row["patterns"] = [n["attrs"] for n in nodes if n["type"] == "CodeQuestionPattern"]
        if row["status"] != "proposed":
            require(not patch(files, result), "unexpected changes")
        return result, row


def replay(repo, *, mode=None):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "wrong parent")
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    _, files, _ = read_commit(repo, PARENT, include_html=True)
    plain = coding.repair(ticket, files)
    require(not patch(files, plain), "unexpected ticket-only proposal")
    with tempfile.TemporaryDirectory() as tmp:
        saved, extra = Path(tmp) / "unresolved", Path(tmp) / "portfolio_checks.py"
        with closing(WorldAdapter(seeds=())) as agent:
            first, start = attempt(files, agent, ticket, mode=mode)
            require(first["status"] == "needs_clarification", "unresolved public cases need review")
            agent.save(saved)
        with closing(WorldAdapter.load(saved)) as agent:
            question = first.get("question")
            require(not question or question == {"function": FUNCTION, "args": contract(True)["examples"][-1]["args"]},
                    "no trusted label for this input")
            result, end = attempt(files, agent, ticket, answered=True, previous=first["request_id"], mode=mode)
            # Consult the maintainer patch and new tests only after both searches.
            reference = version(repo, REVISION, TARGET)
            test_source = version(repo, REVISION, TESTS)
            extra.write_text(test_source + HARNESS)
            failed = check_review(files, extra)
            require(failed and not check_review({**files, TARGET: reference}, extra), "invalid review controls")
            if result["status"] == "proposed":
                change = patch(files, result)
                report = verify_proposal(agent, result["request_id"], result, files, NAMES,
                                         python_root="src", test_files=[extra])
                end["verification"] = dict(path=change["path"], identical=change["updated"] == reference,
                                           patch_sha256=sha(result["patch"].encode()), status=report["status"],
                                           fixed=report["fixed"], preserved=report["preserved"],
                                           regressed=report["regressed"])
    return dict(schema="ocelot.transfer.portfolio.v1", parent=PARENT, reference=REVISION, path=TARGET,
                files=len(files), corpus_sha256=corpus_id(files), engine_sha256=sha(coding._ENGINE.read_bytes()),
                ticket=ticket, plain=plain["status"], first=start, answered=end, methods=NAMES,
                tests_sha256=sha(test_source.encode()), harness_sha256=sha(HARNESS.encode()),
                expected_sha256=sha(reference.encode()), original_failures=failed)


def compare_inputs(repo):
    """Start a new session per permission set. Supply the third label even without a question."""
    common, cases = None, {}
    for mode in ("none", "nearby", "supplied", "complete_pairs"):
        data = replay(repo, mode=mode)
        cases[mode] = {key: data.pop(key) for key in ("first", "answered")}
        if common is None:
            common = data
        require(data == common, "changed snapshot, review or ticket")
    return dict(common, schema="ocelot.transfer.portfolio_inputs.v1", budget=BUDGET, cases=cases)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ozagia", type=Path, required=True)
    parser.add_argument("--editor", type=Path, default=coding._ENGINE)
    parser.add_argument("--compare-inputs", action="store_true",
                        help="compare four permissions for generating questions with the same labels")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    editor = args.editor.resolve(strict=True)
    binary = sha(editor.read_bytes())
    with select_engine.object(coding, "_ENGINE", editor):
        record = compare_inputs(args.ozagia) if args.compare_inputs else replay(args.ozagia)
    require(record["engine_sha256"] == binary == sha(editor.read_bytes()), "changed editor")
    print(write(args.output, record))


if __name__ == "__main__":
    main()
