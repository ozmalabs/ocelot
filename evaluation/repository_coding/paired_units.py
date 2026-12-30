"""Compare explicit and inferred units on five inspected, guided lessons.

Feed each lesson to a fresh graph, save, and use it on a different file.
Record the unconfirmed proposals before confirming the historical sites.
The SDK and OzmaOS inputs depend on earlier steps. Verify those inputs
against their recorded outputs. No code from the target projects is run.
"""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from substrate.world_adapter import WorldAdapter
from . import binding_transfer as study
from . import guided_ozmaos as os_writer
from . import sdk_sketch as sdk
from . import studio_updates as studio
from . import surrounding_edits as observer
from .repair.fixtures import write
from .run import require

REPORTS = Path(__file__).resolve().parents[1] / "reports" / "ocelot_native_20261229"


def attempt(folder, pairs, unit, within, path, source, sites):
    session = folder / "state"
    with closing(WorldAdapter(seeds=())) as world:
        try:
            taught = world.preview_working_files(
                {name: after for name, (_, after) in pairs.items()},
                parents={name: before for name, (before, _) in pairs.items()}, unit=unit, within=within,
            )
        except ValueError as exc:
            if unit is not None or "look inside a unit" not in str(exc):
                raise
            return dict(error=str(exc)), source, ""
        record = dict(pattern=taught["pattern"], status=taught["status"], unit=taught.get("unit"),
                      selection=taught.get("selection"), examples=taught.get("given_sites", []))
        require(not taught["patch"], "unexpected patch while teaching")
        if not taught["lesson_ids"]:
            return record, source, ""
        lesson, = taught["lesson_ids"]
        world.save(session)

    def recall(confirmed=()):
        with closing(WorldAdapter.load(session)) as world:
            return world.preview_working_edits(path, source, lesson_id=lesson, within=True, target_sites=confirmed)

    first = recall()
    require(not first["patch"], "selected an unconfirmed site")
    record["offered"] = first.get("windows", [])
    record["unconfirmed"] = first["status"]
    if not record["offered"]:
        return record, source, ""
    try:
        answer = recall(sites)
    except ValueError as exc:
        # The new view may have different or fewer occurrences.
        record["confirmation_error"] = str(exc)
        return record, source, ""
    actual = study.apply(dict(path=path, working=source), answer)
    record.update(confirmed=answer["status"], changed=answer["changed"], after=answer["after"])
    return record, actual, answer["patch"]


def compare(results, name, pairs, unit, path, source, sites, *, framed=False):
    report = results[name] = dict(source=study.sha(source.encode()), supplied=unit, sites=sites,
                                  bytes=sum(len(x.encode()) for pair in pairs.values() for x in pair))
    variants = [("explicit", unit, True), ("automatic", None, True)]
    if not framed:
        variants.insert(0, ("whole", unit, False))
    outputs = []
    for label, selector, within in variants:
        with TemporaryDirectory() as tmp:
            record, text, patch = attempt(Path(tmp), pairs, selector, within, path, source, sites)
        report[label] = record
        if outputs:
            record["same_file"] = text == outputs[0][0]
            record["same_patch"] = patch == outputs[0][1]
            record["same_offers"] = record.get("offered") == report[variants[0][0]]["offered"]
        outputs.append((text, patch))
    require(outputs[0][1], "explicit historical exercise failed")
    return outputs[0]


def run(root):
    results = {}
    parent = study.version(root / "ozmastudio", studio.REVISION, studio.BROWSER)
    pairs = {f"lesson{i}.mjs": pair for i, pair in enumerate(studio.writes(False))}
    text, _ = compare(results, "studio", pairs, "expression_statement/*", studio.BROWSER, studio.grade(parent, ()),
                      [f"{n}:5" for n in studio.UPDATES], framed=True)
    require(text == studio.grade(parent, studio.UPDATES), "unexpected Studio file")

    versions = observer.fixtures(root / "ozagia")
    text, _ = compare(results, "ozagia", {"show.py": observer.lesson()}, observer.UNIT,
                      observer.PATH, versions["gap"], [observer.CONFIRM])
    require(text == versions["reviewed"], "unexpected observer file")

    checkout = root / "ozmaos"
    before = study.version(checkout, os_writer.PARENT, os_writer.SCRIPT)
    unit, pair = os_writer.instructions(before)["writer"]
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        ids, session, _ = os_writer.learn(folder, before)
        current, _ = os_writer.apply(folder / "work", ids, session, before, skip="writer")
    baseline = json.loads((REPORTS / "ozmaos.json").read_bytes())
    require(study.sha(current.encode()) == baseline["steps"]["map"]["after"], "unexpected writer input")
    text, _ = compare(results, "ozmaos", {"writer.py": pair}, unit, os_writer.SCRIPT, current, ["35:5"])
    require(text == study.version(checkout, os_writer.TIP, os_writer.SCRIPT), "unexpected writer file")

    current = study.version(root / "ozma-sdk", sdk.PARENT, sdk.MODULE)
    recording = json.loads((REPORTS / "sdk-sketch.json").read_bytes())
    for name, unit, before, after in sdk.examples(True):
        if unit == sdk.BODY:
            current, patch = compare(results, "sdk_" + name, {name + ".py": (before, after)},
                                     unit, sdk.MODULE, current, ["289:9"])
            require(patch == recording["results"]["with_locals"]["steps"][name]["patch"], "unexpected SDK step")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--root", type=Path, default=Path(".."))
    args = parser.parse_args()
    print(write(args.report, run(args.root)))
