"""Run a fixed set of first attempts. Keep raw answers local and seal before grading."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
import json
from pathlib import Path
import re
import subprocess
import tempfile
import time

from domains.repository_checks import RUNNER, UnittestChecks, corpus_id, sha
from domains.repository_examples import example_checks
from domains.repository_snapshot import read_commit
from ..repair.fixtures import write
from ..repair.seal import SKIP
from ..repair.select_cases import EXCLUDE
from . import prepare
from .inputs import EXERCISES, digest, exercise, git, library, version


SELECTION = "49050d1cd3f5db96cf6f759de0ec635584fc20a287252c9292cd41ddfc2b324e"
BASE = "705a0960fce3248dbfa38d2c306a77762e051c74"
BUDGET, SECONDS = 128, 300
SIBLINGS = {
    "ozma-sdk": ("b30eb2807bd5484d65eda2cd92de95c7fc5ed5dd", "83fbca9419e943aa5746b320dc470bf4544e106b", 7),
    "ozmastudio": ("834a5dec65bb94c05a197bf9c1f703c9d37eac40", "805e3949e3739e7e486c21e04e598c496faf96ae", 1),
}


def selected(path):
    if sha(path.read_bytes()) != SELECTION:
        raise ValueError("selection changed. Preserve the original preflight")
    return prepare.read(path)


def conditions(group):
    result = ["ticket"] if group == "library" else []
    if group != "siblings":
        result.extend(["public", "extended", "staged"])
    else:
        result.append("ticket")
    if group == "exercises":
        result.append("dialogue")
    return [(mode, engine) for mode in result for engine in
            (("current",) if mode in ("staged", "dialogue") else ("baseline", "current"))]


def sibling_rows(root, ranges=SIBLINGS):
    for name, (start, tip, count) in ranges.items():
        repo = root / name
        chain = git(repo, "rev-list", "--first-parent", "--reverse", start + ".." + tip).splitlines()
        if len(chain) != count or chain[-1] != tip:
            raise ValueError("sibling history changed")
        parent = start
        for rev in chain:
            if git(repo, "rev-parse", rev + "^").strip() != parent:
                raise ValueError("unexpected parent")
            yield {"project": name, "id": rev, "parent": parent}
            parent = rev


def sibling(root, row):
    repo = root / row["project"]
    ticket = git(repo, "log", "-1", "--format=%s", row["id"]).strip()
    if SKIP.search(ticket) or EXCLUDE.search(ticket):
        raise ValueError("out-of-scope subject")
    # Both editors get the file types available at the initial freeze.
    commit, files, _ = read_commit(repo, row["parent"], include_html=False)
    if commit != row["parent"]:
        raise ValueError("wrong sibling revision")
    return ticket, files


def load_case(args, group, row, *, reference=False):
    case = (library(args.repo, row, args.six, reference=reference) if group == "library"
            else exercise(args.exercises, row["id"], reference=reference))
    if any(row[k] != v for k, v in case.identity().items()):
        raise ValueError("case inputs changed")
    return case


class PublicChecks(UnittestChecks):
    """The observer holds the tests. The editor sees only production files."""
    def __init__(self, case, names, controls, folder):
        super().__init__({**case.source, **case.fixtures}, names, folder, controls=controls)
        self.corpus = corpus_id(case.source)
        self._sources = dict(case.source)
        self.extra = frozenset(case.fixtures)
        self.protected = ()
        self.suite_sha256 = digest([self.suite_sha256, corpus_id(case.fixtures)])


def calls(repo, row):
    name = row["id"]
    lines = version(repo, EXERCISES, f"json_testcases/{name}.json").splitlines()
    labels = []
    for method in row["public"]:
        position = int(method.rsplit("_", 1)[1])
        args, expected = json.loads(lines[position])
        labels.append({"args": args if isinstance(args, list) else [args], "expected": expected})
    return {"function": f"python_programs.{name}.{name}", "examples": labels, "nearby": True}


@contextmanager
def observer(args, case, row, mode):
    if mode == "dialogue":
        with example_checks(case.source, calls(args.exercises, row)) as checks:
            yield checks
        return
    names = row["extended"] if mode == "extended" else row["public"]
    controls = [n for n in row["extended"] if n not in names] if mode == "staged" else []
    with tempfile.TemporaryDirectory() as tmp:
        yield PublicChecks(case, names, controls, Path(tmp))


def attempt(args, row, mode, engine, ticket, files, case):
    from domains import repository_coding as coding

    if mode != "ticket" and not row.get("public"):
        return {"answer": {"status": "unavailable_check"}, "milliseconds": 0}
    start = time.monotonic()
    suite = None
    try:
        manager = nullcontext() if mode == "ticket" else observer(args, case, row, mode)
        with manager as checks:
            if checks:
                suite = checks.suite_sha256
            response = coding._repair(engine, ticket, files, checks=checks, budget=BUDGET, timeout=SECONDS)
    except (TimeoutError, subprocess.TimeoutExpired):
        response = {"status": "timeout"}
    except (OSError, ValueError) as exc:
        response = {"status": "setup_or_editor_error", "error": str(exc)[:512]}
    ms = round(1000 * (time.monotonic() - start))
    if ms > 1000 * SECONDS:
        response = {"status": "timeout"}
    if "engine" in response and (response["engine"] != "ocelot:code/1"
                                 or response["corpus_sha256"] != corpus_id(files)
                                 or response["trials"] > BUDGET):
        raise ValueError("nonmatching editor response")
    return dict(answer=response, milliseconds=ms, suite_sha256=suite)


def summary(record):
    answer = record["answer"]
    result = dict(status=answer["status"], milliseconds=record["milliseconds"])
    if record.get("suite_sha256"):
        result["suite_sha256"] = record["suite_sha256"]
    if "native_graph" not in answer:
        return result
    graph = answer["native_graph"]
    outcomes = Counter()
    checked = 0
    predicted = 0
    trials = 0
    for node in graph["nodes"]:
        attrs = node["attrs"]
        if node["type"] in ("CodeRepairObservation", "CodeScreenObservation", "CodeRepairReproduction"):
            checked += int(attrs["passed"]) + int(attrs.get("failed", 0))
            if attrs.get("phase") != "parent":
                trials += 1
                outcomes[attrs.get("phase", "reproduction")] += 1
        elif node["type"] == "CodeBehaviorPrediction":
            trials += 1
            predicted += int(attrs["inputs"])
            outcomes[attrs["phase"]] += 1
    if trials > answer["trials"]:
        raise ValueError("unaccounted executions")
    result.update(trials=answer["trials"], labelled_calls=checked, question_calls=predicted,
                  executions=dict(outcomes), public_checks=answer["public_checks"])
    if answer.get("question"):
        result["question_sha256"] = digest(answer["question"])
    if answer["patch"]:
        result["patch_sha256"] = sha(answer["patch"].encode())
    return result


def read_private(folder, entry, key):
    file = folder / (entry["id"] + "." + key + ".json")
    raw = file.read_bytes()
    if sha(raw) != entry["runs"][key]["sealed_sha256"]:
        raise ValueError("submitted answer changed")
    record = json.loads(raw)
    if summary(record) != entry["runs"][key]["result"]:
        raise ValueError("submitted summary changed")
    return record


def editors(args, baseline=BASE):
    if not re.fullmatch("[0-9a-f]{40}", args.revision):
        raise ValueError("use a full Git revision")
    return {label: dict(revision=revision, binary_sha256=sha(path.read_bytes())) for label, revision, path in
            [("baseline", baseline, args.baseline), ("current", args.revision, args.editor)]}


def seal(args):
    selection = selected(args.selection)
    groups = dict(siblings=list(sibling_rows(args.siblings)), library=selection["library"],
                  exercises=selection["exercises"])
    return collect(args, groups, SELECTION, BASE, conditions)


def collect(args, groups, selection_sha256, baseline, conditions_for):
    private = args.output.with_suffix(".private")
    private.mkdir(mode=0o700)
    manifest = dict(schema="ocelot.transfer.submissions.v1", selection_sha256=selection_sha256,
                    editors=editors(args, baseline), budget=BUDGET, seconds=SECONDS,
                    runner_sha256=sha(RUNNER.read_bytes()), groups={})
    engines = {"baseline": args.baseline, "current": args.editor}

    def submit(group, row, mode, label):
        case = None
        if group == "siblings":
            ticket, files = sibling(args.siblings, row)
        elif not row.get("unavailable"):
            case = load_case(args, group, row)
            ticket, files = case.ticket, case.source
        elif group == "exercises":
            ticket, files = "", {}
        else:
            raise ValueError("missing library inputs")
        record = attempt(args, row, mode, engines[label], ticket, files, case)
        key = mode + "_" + label
        record.update(id=row["id"], mode=mode, engine=label, ticket_sha256=sha(ticket.encode()),
                      corpus_sha256=corpus_id(files))
        seal_sha = write(private / (row["id"] + "." + key + ".json"), record)
        return dict(sealed_sha256=seal_sha, result=summary(record))

    # Do not begin a wider condition until both earlier conditions are sealed.
    for group, inputs in groups.items():
        entries = [dict(id=row["id"], runs={}) for row in inputs]
        for mode, label in conditions_for(group):
            with ThreadPoolExecutor(max_workers=args.jobs) as pool:
                results = pool.map(lambda r: submit(group, r, mode, label), inputs)
                for entry, result in zip(entries, results, strict=True):
                    entry["runs"][mode + "_" + label] = result
            print(f"Sealed {group} {mode} {label}", flush=True)
        manifest["groups"][group] = entries
    if editors(args, baseline) != manifest["editors"]:
        raise ValueError("editor changed between conditions")
    return write(args.output, manifest)
