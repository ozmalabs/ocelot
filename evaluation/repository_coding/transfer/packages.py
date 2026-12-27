"""Repeat a known rounding repair with the projects' normal Python import paths."""
import argparse
from contextlib import closing
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, unittest_checks, verify_proposal
from domains.repository_examples import example_checks
from domains.repository_snapshot import read_commit
from substrate.world_adapter import WorldAdapter
from ..repair.fixtures import write
from ..run import require
from . import alignment as study
from .grade import patch
from .inputs import digest


def api(pin):
    root, path = pin[2].split("/", 1)
    return root, path.removesuffix(".py").replace("/", ".")


def contract(pin):
    return {"function": api(pin)[1] + "._aligned", "examples": [
        {"args": [4097, 4096], "expected": 8192},
        {"args": [8192, 4096], "expected": 8192},
        {"args": [0, 4096], "expected": 0},
    ]}


def snapshot(root, pin):
    name, commit, path = pin
    prefix, module = api(pin)
    revision, files, _ = read_commit(root / name, commit, include_html=True)
    broken, original = study.example(root, pin)
    require(revision == commit and files[path] == original, "wrong committed source")
    labels = contract(pin)
    with example_checks(files, labels, python_root=prefix) as checks:
        correct = coding.repair(study.REQUEST, files, checks=checks)
    require(correct["status"] == "needs_clarification" and correct["trials"] == 0
            and "no failing public check" in correct["reason"] and not patch(files, correct),
            "a correct committed helper should produce no change")
    damaged = {**files, **broken}
    return damaged, original, dict(
        revision=revision, path=path, import_root=prefix, module=module,
        files=len(files), python=sum(k.startswith(prefix + "/") and k.endswith(".py") for k in files),
        committed_sha256=corpus_id(files), modified_sha256=corpus_id(damaged), labels_sha256=digest(labels),
        original=correct["reason"])


def assess(agent, result, files, original, pin, methods=(), **checks):
    change = patch(files, result)
    require(change and change["path"] == pin[2] and change["updated"] == original,
            "wrong file or different restoration")
    report = verify_proposal(agent, result["request_id"], result, files, methods,
                             python_root=api(pin)[0], **checks)
    require(report["status"] == "improved", "the reviewed patch did not improve its separate checks")
    return dict(patch_sha256=sha(result["patch"].encode()), identical=True, status=report["status"],
                fixed=report["fixed"], preserved=report["preserved"],
                suite_sha256=report["observations"]["parent"]["suite_sha256"])


def replay(root):
    sdk, target = study.SDK, study.OZAGIA
    source, before, example = snapshot(root, sdk)
    files, original, project = snapshot(root, target)
    prefix, module = api(target)
    with tempfile.TemporaryDirectory() as private:
        folder = Path(private)
        snapshot_file = folder / "verified"
        with closing(WorldAdapter(seeds=())) as agent:
            result = agent.repair_code_change(study.LESSON, source)
            request = result["request_id"]
            example["verification"] = assess(agent, result, source, before, sdk, examples=contract(sdk))
            agent.save(snapshot_file)
        public, limits = folder / "rounding_cases.py", folder / "limits.py"
        public.write_text(study.PUBLIC.replace("from ozmapack_disk import", f"from {module} import"))
        limits.write_text(study.INDEPENDENT.replace("from ozmapack_disk import", f"from {module} import"))
        methods = [name.replace("examples.", "rounding_cases.") for name in study.METHODS]
        cases = {}
        for kind in ("examples", "unittest"):
            cases[kind] = {}
            for mode, key in (("ordinary", None), ("selected", request)):
                checks = (example_checks(files, contract(target), python_root=prefix) if kind == "examples"
                          else unittest_checks(files, methods, test_files=[public], python_root=prefix))
                with closing(WorldAdapter.load(snapshot_file)) as agent, checks as observer:
                    result = agent.repair_code_change(study.REQUEST, files, checks=observer, repair_from=key)
                    require(result["corpus_sha256"] == project["modified_sha256"]
                            and result["files"] == project["files"], "changed Git inventory")
                    nodes = result["native_graph"]["nodes"]
                    goal, = [n["attrs"] for n in nodes if n["type"] == "CodeRepairGoal"]
                    require(goal["python_root"] == prefix, "lost import root")
                    row = {k: result[k] for k in ("status", "public_checks", "trials")}
                    row.update(suite_sha256=observer.suite_sha256,
                               prior=sum(n["type"] == "CodePriorRepair" for n in nodes))
                    if result["status"] == "proposed":
                        row["verification"] = assess(agent, result, files, original, target,
                                                     study.HELD, test_files=[limits])
                    else:
                        require(not patch(files, result), "unexpected changes")
                    cases[kind][mode] = row
        return dict(schema="ocelot.transfer.package.v1", engine_sha256=sha(coding._ENGINE.read_bytes()),
                    source=example, target=project, cases=cases, tests_sha256=sha(public.read_bytes()),
                    independent_sha256=sha(limits.read_bytes()), lesson_sha256=sha(study.LESSON.encode()),
                    request_sha256=sha(study.REQUEST.encode()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(write(args.output, replay(args.siblings)))


if __name__ == "__main__":
    main()
