"""Check combined previews against the graded one-file runs without reading targets."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import subprocess
import tempfile

from . import binding_transfer as study, other_paths
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest


def confirmed(log, pins):
    """The chosen snapshot can occur anywhere in the earlier batch."""
    require(len(log) >= 2 and log[-1]["sources"] == pins and not log[-1]["failed"],
            "missing final success for the applied file set")
    previous = [r for r in log[:-1] if r["sources"] == pins]
    require(previous == [log[-1]], "expected one earlier identical success")


def apply(sources, proposal):
    """Check the whole patch, including paths that should stay untouched."""
    files = proposal.get("files", [proposal])
    require([item["path"] for item in files] == list(sources), "wrong file order")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        for item in files:
            path = root / item["path"]
            raw = sources[item["path"]].encode()
            require(path.resolve().is_relative_to(root) and study.sha(raw) == item["before"], "invalid input")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        if proposal["patch"]:
            subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=root,
                           input=proposal["patch"].encode(), check=True, timeout=30)
        results = {str(p.relative_to(root)): study.sha(p.read_bytes()) for p in root.rglob("*") if p.is_file()}
        require(results == {f["path"]: f["after"] for f in files}, "applied bytes differ from the preview")
        return results


def replay(siblings, inputs, original, answers):
    from substrate.world_adapter import WorldAdapter

    selection = (study.REPORT / "selection.json").read_bytes()
    baseline = (original / "seal.json").read_bytes()
    submitted = (answers / "answers.json").read_bytes()
    labels = json.loads(submitted)
    require(labels["original"] == study.sha(baseline), "changed before run")
    counts, totals, pins, initial, actions, seen = Counter(), Counter(), [], [], {}, set()
    with tempfile.TemporaryDirectory() as temp:
        state, saved = Path(temp) / "initial", Path(temp) / "review"
        for entry in json.loads(selection)["files"]:
            key = entry["id"]
            repo = siblings / entry["project"]
            lesson = other_paths.teach(study.case(inputs, entry), state)
            receipt = labels["corrections"].get(key, {})
            pairs = []
            for item, control in other_paths.roster(repo, entry, counts):
                name = digest([key, item, control])
                raw = (original / (name + ".json")).read_bytes()
                pins.append(name)
                initial.append(study.sha(raw))
                pairs.append((name, item, json.loads(raw)))
            for start in range(0, len(pairs), 16):
                group = pairs[start:start + 16]
                sources = {v["path"]: v["working"] for _, v, _ in group}
                require(len(sources) == len(group), "duplicate path")
                if lesson is None:
                    require(all(old["status"] == "refusal" for _, _, old in group), "new refusal")
                    totals["refused_inputs"] += len(group)
                    continue
                totals["requests"] += 1
                totals["joint_requests"] += int(len(group) > 1)
                with closing(WorldAdapter.load(state)) as agent:
                    first = agent.preview_working_files(sources, lesson_ids=lesson["lesson_ids"])
                    if "choice" in receipt and key not in actions:
                        agent.save(saved)
                results = apply(sources, first)
                totals["individual_questions"] += sum(len(r["questions"]) for _, _, r in group)
                totals["questions"] += len(first["questions"])
                for _, item, old in group:
                    require(results[item["path"]] == old["after"], "combined preview changed the result")
                    totals["identical"] += 1
                if "choice" not in receipt:
                    continue

                # Only the evaluator has the labels. Confirm one displayed question in
                # a new process state. Reload the revised lesson for later groups.
                if key not in actions:
                    target = next((i["path"] for n, i, _ in group if n == receipt["asked"]), None)
                    if target is None:
                        continue
                    question, = [q for q in first["questions"] if "options" in q]
                    require(question.get("path", next(iter(sources))) == target
                            and question["line"] == receipt["line"]
                            and digest(question["options"]) == receipt["evidence"], "question changed")
                    with closing(WorldAdapter.load(saved)) as agent:
                        reply = agent.answer_working_files(sources, first["request_id"], receipt["choice"])
                        agent.save(saved)
                    actions[key] = dict(choice=receipt["choice"], covers=len(question["covers"]))
                else:
                    with closing(WorldAdapter.load(saved)) as agent:
                        reply = agent.preview_working_files(sources, lesson_ids=lesson["lesson_ids"])
                totals["review_requests"] += 1
                results = apply(sources, reply)
                for pin, item, old in group:
                    if pin == receipt["asked"]:
                        continue
                    raw = (answers / (pin + ".json")).read_bytes()
                    require(study.sha(raw) == labels["replies"][pin], "changed reviewed response")
                    actual = results[item["path"]]
                    require(actual == json.loads(raw)["after"], "reviewed preview differs")
                    seen.add(pin)
                    totals["different_after_review"] += int(old["after"] != actual)
    require(seen == set(labels["replies"]), "incomplete comparison")
    require({k for k, r in labels["corrections"].items() if "choice" in r} == set(actions), "missed answer")
    require(dict(selection=study.sha(selection), roster=digest(pins), answers=digest(initial),
                 counts=counts) == json.loads(baseline), "changed selection")
    return dict(original=study.sha(baseline), submitted=study.sha(submitted),
                totals=totals, actions=actions, matched_after_review=len(seen))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("original", type=Path)
    parser.add_argument("answers", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--siblings", type=Path, default=Path(".."))
    args = parser.parse_args()
    print(write(args.report, replay(args.siblings, args.inputs, args.original, args.answers)))
