"""Reproduce a known SDK production change, then withdraw one requirement at a time."""
import argparse
import ast
from contextlib import closing
from difflib import SequenceMatcher
import io
import json
from pathlib import Path
import tempfile
import tokenize

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, unittest_checks, verify_proposal
from domains.repository_snapshot import read_commit
from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from ..run import require
from .grade import patch
from .inputs import git, methods, version


PARENT = "bc761cd58f3a148397a4377ff047c8265b043dd6"
REFERENCE = "683c76ad8e2a083708671492ce10eade510f9f76"
TARGET = "python/ozma_sdk/inference_mesh.py"
TESTS = "conformance/suites/python/test_inference_mesh.py"
ADDED = "test_inference_mesh.Routing.test_worker_overhead_is_separate_and_enforced"
EXCLUDED = {"test_inference_mesh.Routing.test_" + name for name in ("peer_transport", "signed_discovery")}
EXTRA = """from test_inference_mesh import Routing, im, spec

class Limits(Routing):
    def test_omitted(self):
        data = spec()
        self.assertEqual(im.materialize(**data)["revision"], self.rev)
        self.assertNotIn("overhead_ms", data["offers"]["one"])
        resource = self.resource(local_only=True)
        base = resource.read(self.d, policy=self.full)["estimate"]
        self.assertEqual((base["latency"], base["cost"], base["speed"]), (1100, 20, 100))

    def test_estimates_and_deadlines(self):
        resource = self.resource(local_only=True)
        rev = self.rev
        for delay in (0, 1, 49, 899, 900, 901, 3599999, 3600000):
            data = spec()
            data["offers"]["one"]["overhead_ms"] = delay
            data["pools"]["gpu"].update(queue_ms=23, shadow_per_s=11)
            rev = self.owner.publish(im.materialize(**data), expected=rev)
            service = 1100 + delay
            deadline = self.now + service + 23
            order = dict(self.d, revision=rev, deadline_ms=deadline)
            measured = resource.read(order, policy=self.full)["estimate"]
            self.assertEqual(measured["latency"], service + 23)
            self.assertEqual(measured["opportunity"], -(-11 * service // 1000))
            self.assertEqual((measured["cost"], measured["speed"]), (20, 100))
            with self.assertRaises(LookupError):
                resource.read(dict(order, deadline_ms=deadline - 1), policy=self.full)
            self.assertFalse(self.calls)

    def test_reject_invalid(self):
        for bad in (None, False, True, "0", -1, 0.5, 3600001):
            data = spec()
            data["offers"]["one"]["overhead_ms"] = bad
            with self.assertRaises(ValueError):
                im.materialize(**data)
"""
LIMITS = methods("boundaries.py", EXTRA)


def plan(blocks=False):
    filename = "sdk-overhead-blocks.json" if blocks else "sdk-overhead.json"
    return coding.plan_text(json.loads(Path(__file__).with_name(filename).read_bytes()))


def variant(text, *, recalculate):
    """Rename two local bindings. Optionally change how decode time is rounded up."""
    if recalculate:
        old = '(1000 * demand["output"] + offer["tokens_s"] - 1) // offer["tokens_s"]'
        require(text.count(old) == 1, "unexpected service calculation")
        text = text.replace(old, '-(-1000 * demand["output"] // offer["tokens_s"])')
    names = {"_rank": ("offer", "candidate"), "materialize": ("o", "entry")}
    changes = {}
    for fn in ast.parse(text).body:
        if isinstance(fn, ast.FunctionDef) and fn.name in names:
            old, replacement = names[fn.name]
            for node in ast.walk(fn):
                if isinstance(node, ast.Name) and node.id == old:
                    changes[node.lineno, node.col_offset] = replacement
    require(set(changes.values()) == {"candidate", "entry"}, "missing operand")
    tokens = tokenize.generate_tokens(io.StringIO(text).readline)
    return tokenize.untokenize(t._replace(string=changes[t.start]) if t.start in changes else t for t in tokens)


def check(agent, answer, sources, expected, names, extra):
    revision = patch(sources, answer)
    require(revision and revision["path"] == TARGET and revision["updated"] == expected,
            answer.get("reason") or "production file differs")
    report = verify_proposal(agent, answer["request_id"], answer, sources, names,
                             python_root="python", test_files=extra)
    require(report["status"] == "improved" and ADDED in report["fixed"]
            and not report["observations"]["candidate"]["failed"], f"incomplete behavioral change {report}")
    repeated = agent.replay_code_change(answer["request_id"], {TARGET: expected})
    require(repeated["status"] == "already_satisfied" and not repeated["patch"], "second run changed source")
    return dict(patch_sha256=sha(answer["patch"].encode()), identical=True, second=repeated["status"],
                fixed=report["fixed"], preserved=report["preserved"],
                suite_sha256=report["observations"]["parent"]["suite_sha256"])


def omissions(files, expected, names, extra):
    original = files[TARGET].splitlines(keepends=True)
    proposed = expected.splitlines(keepends=True)
    require(len(proposed) == len(original) + 2, "unexpected changes")
    # Find the three deltas from the tested revision. Keep every other
    # line of the production change in each alternative.
    edits = [row for row in SequenceMatcher(None, original, proposed, autojunk=False).get_opcodes()
             if row[0] != "equal"]
    require([e[0] for e in edits] == ["replace", "insert", "insert"], "wrong edit sites")
    rows = {}
    with unittest_checks(files, names, python_root="python", test_files=extra) as tests:
        for action, (_, a, b, x, y) in zip(("item", "call", "term"), edits, strict=True):
            change = "".join(proposed[:x] + original[a:b] + proposed[y:])
            result = tests.measure({"path": TARGET, "updated": change})
            require(ADDED in result["failed"] and len(result["passed"]) + len(result["failed"]) == len(names),
                    f"omitted {action} escaped upstream checks")
            rows[action] = dict(source_sha256=sha(change.encode()), failed=sorted(result["failed"]),
                                passed=len(result["passed"]))
    return rows


def repeat(saved, request, ticket, instructions, sources, expected, checks):
    # Bind the plan again after a restart. Replay takes only the edited
    # source. A fresh discovery on the full inventory can also run the suite.
    with closing(WorldAdapter.load(saved)) as agent:
        replayed = agent.replay_code_change(request, {TARGET: sources[TARGET]})
        answer = agent.discover_code_change(ticket, sources, instructions=instructions)
        require(replayed["status"] == answer["status"]
                and patch({TARGET: sources[TARGET]}, replayed) == patch(sources, answer),
                "replayed plan differs from fresh search")
        if answer["status"] != "proposed":
            return dict(status=answer["status"], reason=answer["reason"])
        return check(agent, answer, sources, expected, *checks)


def replay(repo):
    require(git(repo, "rev-parse", REFERENCE + "^").strip() == PARENT, "expected the SDK first parent")
    ticket = git(repo, "log", "-1", "--format=%b", REFERENCE).strip()
    _, files, _ = read_commit(repo, PARENT, include_html=True)
    alone = coding.discover(ticket, files)
    require(alone["status"] == "needs_clarification" and not patch(files, alone), "ticket outcome changed")
    names = methods(Path(TESTS).name, files[TESTS])
    selected = sorted(set(names) - EXCLUDED | {ADDED}) + LIMITS
    expected = version(repo, REFERENCE, TARGET)
    upstream = version(repo, REFERENCE, TESTS)
    require(set(names) | {ADDED} == set(methods(Path(TESTS).name, upstream)) and ADDED not in names,
            "changed upstream test selection")
    with tempfile.TemporaryDirectory() as private:
        test, limits = (Path(private) / name for name in (Path(TESTS).name, "boundaries.py"))
        test.write_text(upstream)
        limits.write_text(EXTRA)
        checks = (selected, [test, limits])
        rows = {}
        variants = {key: ({**files, TARGET: variant(files[TARGET], recalculate=change)},
                          variant(expected, recalculate=change))
                    for key, change in (("renamed", False), ("recalculated", True))}
        for kind in ("blocks", "insertions"):
            instructions = plan(kind == "blocks")
            saved = Path(private) / kind
            with closing(WorldAdapter(seeds=())) as agent:
                answer = agent.discover_code_change(ticket, files, instructions=instructions)
                outcome = check(agent, answer, files, expected, *checks)
                agent.save(saved)
            controls = {key: repeat(saved, answer["request_id"], ticket, instructions, changed, correct, checks)
                        for key, (changed, correct) in variants.items()}
            rows[kind] = dict(bytes=len(instructions.encode()), instructions_sha256=sha(instructions.encode()),
                              original=outcome, **controls)
        omitted = omissions(files, expected, *checks)
    return dict(schema="ocelot.transfer.insertions.v1", engine_sha256=sha(coding._ENGINE.read_bytes()),
                parent=PARENT, reference=REFERENCE, path=TARGET, ticket=ticket, ticket_status=alone["status"],
                files=len(files), corpus_sha256=corpus_id(files),
                variant_sha256={key: corpus_id(v[0]) for key, v in variants.items()},
                expected_sha256=sha(expected.encode()), tests_sha256=sha(upstream.encode()),
                extra_sha256=sha(EXTRA.encode()), methods=selected, excluded=sorted(EXCLUDED),
                plans=rows, omitted=omitted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, replay(args.sdk)))


if __name__ == "__main__":
    main()
