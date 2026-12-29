"""Reopen a constructor question to compare both policies on the same test examples."""
import argparse
from contextlib import closing
from pathlib import Path
import tempfile

from domains import repository_coding as coding
from domains.repository_checks import sha
from substrate.world_adapter import WorldAdapter

from ..repair.fixtures import write
from ..run import require
from . import cases, challenge, grade, submit


CASE = "ec52a653e112347a21881d02f0012d08d204f468"


def run(libraries, selection, output):
    engine = sha(coding._ENGINE.read_bytes())
    data, digest = submit.selection(selection, False)
    require(digest == submit.COLLECTIONS, "expected the fixed collection tasks")
    row, = (r for r in data["cases"] if r["id"] == CASE)
    task = submit.load(libraries, row)
    public = task.public(row["public"])
    example = challenge.COLLECTION_EXTRA[CASE]
    report = dict(schema="ocelot.behaviour.entry-order.v1", id=CASE, selection_sha256=digest,
                  editor_sha256=engine, additional_sha256=sha(example.encode()), **task.identity(row["public"]))
    variants = dict(parent=task.files)
    answers = {}
    with tempfile.TemporaryDirectory() as folder:
        saved = Path(folder) / "question"
        with closing(WorldAdapter(seeds=())) as world:
            with task.observer(public, assertions=True) as observer:
                first = world.repair_code_change(task.ticket, task.files, checks=observer, budget=submit.BUDGET)
                report["suite_sha256"] = observer.suite_sha256
            require(first["status"] == "needs_clarification" and not first["patch"] and first["trials"] == 0,
                    "the public examples do not determine the order")
            question, = (n["attrs"] for n in first["native_graph"]["nodes"] if n["type"] == "CodeConstructorQuestion")
            require(question["assertions_sha256"] == row["public_sha256"], "different examples")
            world.save(saved)
        for name in ("first", "last"):
            detail = question[name]
            with closing(WorldAdapter.load(saved)) as world, task.observer(public, assertions=True) as observer:
                answer = world.clarify_code_repair(first["request_id"], task.files, checks=observer,
                                                   detail=detail, budget=submit.BUDGET)
                require(observer.suite_sha256 == report["suite_sha256"] and answer["public_checks"] == "improved_twice"
                        and answer["clarifies"] == first["request_id"], "missing recheck")
                edit = grade.patch(task.files, answer)
                require(edit and edit["path"] == row["module"], "missing or incorrect patch")
                variants[name] = {**task.files, edit["path"]: edit["updated"]}
                answers[name] = dict(detail=detail, instruction_bytes=len(detail.encode()), trials=answer["trials"],
                                     patch_sha256=sha(answer["patch"].encode()))
    variants["published"] = cases.reference(libraries, row, task)
    checks = {k: task.check(v) for k, v in variants.items()}
    grade.validate_ids(row, checks["parent"], checks["published"])
    probes = {k: challenge.check(task, v, example) for k, v in variants.items()}
    require(checks["first"] == checks["last"] == checks["published"], "different complete test outcomes")
    require(probes["first"] != probes["last"] == probes["published"] and all(probes["last"].values()),
            "expected one distinguishing policy input")
    require(engine == sha(coding._ENGINE.read_bytes()), "editor changed during comparison")
    return write(output, dict(**report, initial_status=first["status"], answers=answers, count=len(checks["parent"]),
                              passed={k: sum(v.values()) for k, v in checks.items()}, probes=probes))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("libraries", "selection", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    print(run(args.libraries, args.selection, args.output))
