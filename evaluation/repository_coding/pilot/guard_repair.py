"""Development only. Compare the first and amended proposals to pinned behavior on disposable copies."""
from __future__ import annotations

import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from domains import repository_coding as coding
from domains.repository_snapshot import read_commit
from evaluation.repository_coding.discovery import input_hashes
from evaluation.repository_coding.pilot import arrival_probes as probes, joint
from evaluation.repository_coding.pilot.arrival_checks import CASES, HERE, check, task
from evaluation.repository_coding.pilot.development import generate
from evaluation.repository_coding.pilot.verify import compare_control
from evaluation.repository_coding.run import ROOT, digest, environment, git, require, unpack

CHECKS = probes.PLANS.with_name("ocelot_coding_arrivals_checks_20261226.json")
PROBES = probes.PLANS.with_name("ocelot_coding_arrivals_probes_20261226.json")
REPAIR = HERE / "repair/playback-lifecycle.json"
JOINT = "dc83f3e0fc77aa69c20db9fdcdcb061fa0ccf498c9f42a9e226a18a38ce13240"


def expand(name, row):
    """Embed the demonstrated arguments in a passing transcript, holding other conditions satisfied."""
    paused = held = 650
    back = 900
    saved = seek = playing = 1000
    resumed = 1700
    if name == "storable":
        saved, = row
        seek = playing = 3740
        resumed = 3895
    elif name == "advanced":
        back, held = row
        paused = held
        saved = seek = playing = 1300
    elif name == "fresh":
        resumed, seek, playing = row
    elif name == "close_enough":
        saved, seek, playing = row
    else:
        raise ValueError(name)
    return (
        "INSTRUMENTATION_RESULT: lifecycle=passed\n"
        f"INSTRUMENTATION_RESULT: evidence=before=600,6,249,2,4;pause={paused},{held},706;"
        f"return={back},9,248,2,4;restore={saved},{saved},{seek},{playing};"
        f"resumed={resumed},2,247,0,3;green=6300,50,0,255,8;blue=8400,71,1,3,244;"
        "stop=ok;release=ok\nINSTRUMENTATION_CODE: -1\n"
    ).encode()


def playback(code, samples):
    with TemporaryDirectory(prefix="ocelot-timeline-") as temp:
        root = Path(temp)
        script = root / "check.py"
        script.write_bytes(code.encode())
        # Preserve the sealed runner and its input generator byte for byte.
        with patch.object(probes, "transcripts", lambda: samples.items()):
            observed = probes.playback(root, script.name, environment(root))
        require(script.read_bytes() == code.encode() and samples.keys() == observed.keys(), "changed inputs")
        return observed


def ablations(plan, name, source, reference):
    def refuse(changed, kind):
        result = coding.propose(coding.plan_text(changed), {name: source})
        require(result["status"] == "needs_clarification" and not result["revisions"]
                and not result["patch"], "unsafe partial proposal")
        node, = [n for n in result["native_graph"]["nodes"] if n["type"] == kind]
        return {"reason": result["reason"], **node["attrs"]}

    shortened = deepcopy(plan)
    rows = shortened["lessons"]["validate"]["guards"]["advanced"]
    withheld = rows["examples"].pop()
    question = refuse(shortened, "GuardQuestion")
    arguments = json.loads(question["arguments"])
    response = playback(reference, {"asked": expand(question["name"], arguments)})
    answered = [*arguments, int(response["asked"])]
    require(withheld == answered, "the answer does not reconstruct the working plan")
    rows["examples"].append(answered)
    require(shortened == plan, "changed other labels")
    rows["checks"][0][-1] ^= 1
    veto = refuse(shortened, "GuardCounterexample")
    return {"question": question, "reference_answer": answered, "flipped_check": veto}


def inference(result):
    def records(kind):
        records = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == kind]
        # The ordinary postcondition pass must repeat the same fits.
        first = records[:4]
        require(len({r["name"] for r in first}) == 4 and first == records[4:], "guard replay mismatch")
        return {r["name"]: r for r in first}

    choices = records("GuardRule")
    return [{**row, **choices[name]} for name, row in records("GuardSearch").items()]


def compare_transcripts(programs, plan, prior):
    samples = dict(probes.transcripts())
    combined = dict(joint.transcripts())
    require(digest(b"".join(combined.values())) == JOINT, "changed joint variations")
    labels = {}
    groups = {"single": list(samples)[1:], "joint": list(combined)}
    require(next(iter(samples)) == "control", "missing control")
    samples.update(combined)
    for group in ("examples", "checks"):
        groups[group] = []
        for name, spec in plan["lessons"]["validate"]["guards"].items():
            for i, row in enumerate(spec[group]):
                key = f"{group}.{name}.{i}"
                groups[group].append(key)
                labels[key] = bool(row[-1])
                samples[key] = expand(name, row[:-1])
    require(len(samples) == 1 + sum(map(len, groups.values())), "overlapping keys")
    outcomes = {}
    for label, code in programs.items():
        outcomes[label] = playback(code, samples)
        require(outcomes[label]["control"], "failed control")
        print(label, "transcripts complete", flush=True)
    ref = outcomes["historical"]
    require(all(ref[k] == outcome for k, outcome in labels.items()), "incorrect demonstration labels")
    results = {}
    for group, keys in groups.items():
        observed = {"count": len(keys), "accepted_by_reference": sum(ref[k] for k in keys),
                    "inputs_sha256": digest(b"".join(samples[k] for k in keys)),
                    "verdicts_sha256": {name: digest(bytes(row[k] for k in keys))
                                        for name, row in outcomes.items()}}
        for label in ("first", "repaired"):
            actual = outcomes[label]
            observed[label] = {"accepted_only_here": [k for k in keys if actual[k] and not ref[k]],
                               "accepted_only_by_reference": [k for k in keys if not actual[k] and ref[k]]}
        results[group] = observed
    old = {k: "candidate" if outcomes["first"][k] else "historical"
           for k in groups["single"] if outcomes["first"][k] != ref[k]}
    require(old == prior["only_accept"], "original discrepancies not reproduced")
    return results


def apply(source, name, diff, expected):
    with TemporaryDirectory() as temp:
        path = Path(temp) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(source.encode())
        subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=temp,
                       input=diff.encode(), check=True)
        result = path.read_bytes()
        require(digest(result) == expected, "incorrect patch output")
        return result.decode()


def cache(repo, case, first, revised, prior):
    lines = first.splitlines(keepends=True)
    cleaned = ["\n" if line == "    \n" else line for line in lines]
    require(sum(a != b for a, b in zip(lines, cleaned)) == 1 and "".join(cleaned) == revised,
            "unexpected cache source change")
    with TemporaryDirectory() as temp:
        root = Path(temp)
        env = environment(root)
        unpack(repo, root, case["parent"], case["support"])
        (root / case["path"]).write_bytes(revised.encode())
        env["PYTHONPATH"] = str(root / "python")
        result = json.loads(subprocess.check_output(
            [sys.executable, probes.__file__, "--traffic"], env=env, cwd=root, timeout=60))
        require(result == prior["candidate"] == prior["historical"], "cache counters changed")
        return {"changed_blank_lines": 1, **result}


def trial(case, siblings, work):
    repo = siblings / case["repo"]
    name, path = case["id"], case["path"]
    revision, files, _ = read_commit(repo, case["parent"], include_html=False)
    require(revision == case["parent"], "wrong parent")
    source = files[path]
    saved, = [r for r in json.loads(probes.PLANS.read_bytes())["cases"] if r["contract"] == case]
    old, = saved["attempts"]
    first = apply(source, path, old["patch"], old["after"])
    reference = git(repo, "show", f"{case['commit']}:{path}").decode()
    previous = json.loads(PROBES.read_bytes())[name]
    require(previous["sources"] == {"candidate": old["after"], "historical": digest(reference.encode())},
            "different initial or historical program")
    original = json.loads((HERE / "arrivals" / old["plan"]).read_bytes())
    initial, changes, _ = generate(case, files, original)
    require(initial["status"] == "proposed" and list(changes) == [path], "original plan failed")
    if name == "playback-lifecycle":
        require(changes[path] == first, "first plan changed behavior")
        filename = REPAIR
    else:
        filename = HERE / "arrivals" / old["plan"]
    plan = json.loads(filename.read_bytes())
    row = {"id": name, "parent": revision, "reference": case["commit"], "source": path,
           "first_sha256": old["after"], "plan": str(filename.relative_to(HERE)),
           "plan_sha256": digest(filename.read_bytes()), "instruction_bytes": len(coding.plan_text(plan).encode())}
    if name == "playback-lifecycle":
        row["ablations"] = ablations(plan, path, source, reference)
    proposal, changes, diff = generate(case, files, plan)
    proposal.pop("elapsed_ms")
    require(proposal["corpus_sha256"] == case["corpus_sha256"] and list(changes) == [path], proposal)
    revised = changes[path]
    after = digest(revised.encode())
    require(apply(source, path, diff, after) == revised, "wrong generated patch")
    result = coding.propose(coding.plan_text(plan), {path: source})
    require(result["patch"] == diff, "single-source mismatch")
    repeat, updated, again = generate(case, {**files, path: revised}, plan)
    require(repeat["status"] == "already_satisfied" and not updated and not again, "not stable")
    row.update(proposal=proposal, patch=diff, after=after, repeated=repeat["status"])
    saved, = [r for r in json.loads(CHECKS.read_bytes())["cases"] if r["contract"] == case]
    parent = check(repo, case, source, work / f"{name}.parent.log")
    require(saved["parent"] == parent, "different baseline")
    observed = check(repo, case, revised, work / f"{name}.repaired.log")
    row.update(checks=observed, comparison=compare_control(parent, observed, diff))
    if name == "playback-lifecycle":
        row["rules"] = inference(result)
        row["variations"] = compare_transcripts({"first": first, "historical": reference,
                                                 "repaired": revised}, plan, previous)
    else:
        row["traffic"] = cache(repo, case, first, revised, previous)
    print(name, "complete", flush=True)
    return row


def run(siblings, work):
    work.mkdir(parents=True, exist_ok=True)
    inputs = [probes.PLANS, PROBES, CHECKS, Path(__file__), Path(joint.__file__), Path(probes.__file__),
              HERE / "arrival_checks.py", HERE / "development.py", HERE / "checks.py"]
    return {"schema": "ocelot.guard_repair.v1",
            "scope": "Development after reading both references. The instructor supplies the surrounding "
                     "code, field groups and labels. The native editor chooses relations and thresholds.",
            "engine_sha256": digest(coding._ENGINE.read_bytes()),
            "editor_inputs_sha256": digest(json.dumps(input_hashes(), sort_keys=True).encode()),
            "inputs": {str(p.relative_to(ROOT)): digest(p.read_bytes()) for p in inputs},
            "cases": [trial(task(spec), siblings, work) for spec in CASES]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, default=ROOT.parent)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    args.report.write_text(json.dumps(run(args.siblings.resolve(), args.work.resolve()), indent=2) + "\n")
