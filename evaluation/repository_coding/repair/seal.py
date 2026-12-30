"""Take one answer per input and preserve it before measuring any hidden check."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import json
import re
import subprocess
import time

from domains.repository_checks import corpus_id
from domains.repository_snapshot import read_commit

from .fixtures import apply, apps, checkout, public, sources, write
from .observe import DjangoChecks, GuestError
from .select_cases import EXCLUDE, cohort, rows, sha

BUDGET = 256
TIMEOUT = 600
SDK_START = "0c60e23cb443023bc1089fe54baf5c3fd27cd7da"
SDK_TIP = "b30eb2807bd5484d65eda2cd92de95c7fc5ed5dd"
BASELINE = "77eb426bfcbcd2c755909c063e0bfcf4a2155b03"
SKIP = re.compile(r"enigma|pentest|reconnaissance|cryptanaly|brute.force|malware|phish|weapon", re.I)


def git(repo, *args):
    return subprocess.check_output(["git", "--no-replace-objects", "-C", repo, *args], timeout=30).decode().strip()


def sdk(repo):
    commits = git(repo, "rev-list", "--reverse", "--first-parent", f"{SDK_START}..{SDK_TIP}").splitlines()
    if len(commits) != 13:
        raise ValueError("expected the pinned SDK range")
    base = SDK_START
    for commit in commits:
        if git(repo, "rev-parse", commit + "^") != base:
            raise ValueError("inconsistent first-parent history")
        subject = git(repo, "show", "-s", "--format=%s", commit)
        omit = bool(SKIP.search(subject) or EXCLUDE.search(subject))
        yield dict(id=commit, base=base, issue_sha256=sha(subject.encode()), excluded=omit), subject
        base = commit


def pinned(parquet, cases):
    data = rows(parquet)
    subset, _ = cohort(data)
    if cases and cases[0]["id"] != subset[0]["instance_id"]:
        subset, _ = cohort(data, 10)
    if len(cases) != len(subset):
        raise ValueError("incorrect selection size")
    for case, row in zip(subset, cases, strict=True):
        if row["id"] != case["instance_id"] or row["base"] != case["base_commit"] or (
                sha(case["problem_statement"].encode()) != row["issue_sha256"]):
            raise ValueError("unexpected membership or order")
    return {r["instance_id"]: r for r in subset}


def original(engine, issue, files):
    from domains import repository_coding as coding

    request = {"ticket": issue, "instructions": None, "sources": coding._snapshots(files)}
    p = subprocess.run([engine, "--discover"], input=json.dumps(request, ensure_ascii=False).encode(),
                       capture_output=True, timeout=TIMEOUT)
    if p.returncode:
        if b"up to 64 lines and 16 KiB" in p.stderr:
            raise OverflowError("legacy input limit")
        raise ValueError("legacy editor error")
    return json.loads(p.stdout)


def attempt(engine, issue, files, *, legacy=False, checks=None):
    from domains import repository_coding as coding

    start = time.monotonic()
    if checks is not None:
        checks.deadline = start + TIMEOUT
    try:
        answer = original(engine, issue, files) if legacy else coding._repair(
            engine, issue, files, checks=checks, budget=BUDGET, timeout=TIMEOUT)
        if (answer["engine"] != "ocelot:code/1" or answer["corpus_sha256"] != corpus_id(files)
                or answer.get("trials", 0) > BUDGET):
            raise ValueError("snapshot or budget mismatch")
    except OverflowError:
        answer = {"status": "input_limit"}
    except (TimeoutError, subprocess.TimeoutExpired):
        answer = {"status": "timeout"}
    except GuestError as exc:
        answer = {"status": "unavailable_check", "error": str(exc)}
    except (ValueError, OSError) as exc:
        answer = {"status": "editor_error", "error": str(exc)}
    elapsed = round((time.monotonic() - start) * 1000)
    if answer["status"] == "proposed" and elapsed > TIMEOUT * 1000:
        answer = {"status": "timeout"}
    return {"milliseconds": elapsed, "answer": answer}


def summarize(attempt):
    answer = attempt["answer"]
    data = {"milliseconds": attempt["milliseconds"], "status": answer["status"]}
    if "native_graph" in answer:
        nodes = answer["native_graph"]["nodes"]
        data["patch_sha256"] = sha(answer["patch"].encode())
        data["trials"] = answer.get("trials", 0)
        data["public_checks"] = answer.get("public_checks", "unmeasured")
        data["candidates"] = sum(n["type"] == "CodeRepairCandidate" for n in nodes)
        data["outcomes"] = dict(Counter(n["attrs"]["status"] for n in nodes
                                        if n["type"] == "CodeRepairObservation"))
        data["operations"] = [n["attrs"]["instruction"] for n in nodes if n["type"] == "CodeObligation"
                              and n["attrs"].get("instruction", "").isidentifier()]
    return data


def hashed(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=False).encode())


def sealed(folder, mode, cases):
    index = json.loads((folder / "seal.json").read_bytes())
    if index["config"]["mode"] != mode or [r["input"] for r in index["cases"]] != cases:
        raise ValueError("wrong input or condition")
    records = {}
    for row in index["cases"]:
        identity = row["input"]["id"]
        data = (folder / (identity + ".json")).read_bytes()
        if sha(data) != row["record_sha256"]:
            raise ValueError("first answer changed")
        record = json.loads(data)
        if (record["input"] != row["input"] or record["config_sha256"] != hashed(index["config"])
                or {k: summarize(v) for k, v in record["runs"].items()} != row["results"]):
            raise ValueError("inconsistent answer seal")
        records[identity] = record
    return index, records


@contextmanager
def reproduction(args, files, row, case):
    """Do not hand the editor a path, test file, label list or reference diff."""
    with checkout(args.repo, row["base"], args.output) as tree:
        apply(tree, case["test_patch"], "tests")
        first = case["FAIL_TO_PASS"][0]
        tests = DjangoChecks(files, tree, args.python, args.deps, [first],
                             apps(case["test_patch"]), sha(case["test_patch"].encode()))
        yield tests
        tests.check_source()


def run(args):
    mode = args.action
    inputs = list(sdk(args.repo) if mode == "sdk" else public(args.public))
    cases = [row for row, _ in inputs]
    config = dict(mode=mode, editor_revision=args.revision, editor_sha256=sha(args.editor.read_bytes()),
                  inputs_sha256=hashed(cases), seconds=TIMEOUT, trial_budget=BUDGET)
    private = {}
    if mode == "assisted":
        previous, _ = sealed(args.first, "ticket", cases)
        if any(previous["config"][k] != config[k] for k in ("editor_sha256", "editor_revision", "inputs_sha256")):
            raise ValueError("first condition must use the same editor and inputs")
        config["first_seal_sha256"] = sha((args.first / "seal.json").read_bytes())
        private = pinned(args.parquet, cases)
    else:
        config.update(original_revision=BASELINE, original_sha256=sha(args.original.read_bytes()))
        if mode == "ticket" and args.previous:
            config["previous_sha256"] = sha(args.previous.read_bytes())
    args.output.mkdir(parents=True, exist_ok=True)
    if (args.output / "seal.json").exists():
        raise FileExistsError("already sealed")
    config_path = args.output / "config.json"
    if not config_path.exists():
        write(config_path, config)
    if json.loads(config_path.read_bytes()) != config:
        raise ValueError("wrong editor or inputs on resume")

    def submit(pair):
        row, ticket = pair
        identity = row["id"]
        path = args.output / (identity + ".json")
        if not path.exists():
            record = dict(input=row, config_sha256=hashed(config), runs={})
            if not row.get("excluded"):
                files = (read_commit(args.repo, row["base"], include_html=False)[1] if mode == "sdk"
                         else sources(args.repo, row["base"]))
                record.update(corpus_sha256=corpus_id(files), sources=len(files))
                if mode == "assisted":
                    with reproduction(args, files, row, private[identity]) as tests:
                        record["runs"][mode] = attempt(args.editor, ticket, files, checks=tests)
                        record["suite_sha256"] = tests.suite_sha256
                else:
                    record["runs"]["original"] = attempt(args.original, ticket, files, legacy=True)
                    if mode == "ticket" and args.previous:
                        record["runs"]["previous"] = attempt(args.previous, ticket, files)
                    record["runs"]["ticket"] = attempt(args.editor, ticket, files)
            write(path, record)
        record = json.loads(path.read_bytes())
        if record["input"] != row or record["config_sha256"] != hashed(config):
            raise ValueError("unexpected saved attempt")
        print("Recorded", identity, flush=True)
        return {**{k: v for k, v in record.items() if k not in {"config_sha256", "runs"}},
                "record_sha256": sha(path.read_bytes()), "results": {k: summarize(v) for k, v in record["runs"].items()}}

    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        summary = list(pool.map(submit, inputs))
    write(args.output / "seal.json", {"config": config, "cases": summary})
    sealed(args.output, mode, cases)
