"""Supplemental cache accounting and transcript comparisons on two pinned, local programs."""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
PLANS = ROOT / "evaluation/reports/ocelot_coding_arrivals_plans_20261226.json"


def traffic():
    """Check every snapshot against provider observations on verified single-leaf reads."""
    from ozma_sdk import Package
    from hashlib import sha256

    path = Path.cwd()
    raw = [bytes([65 + k]) * n for k, n in enumerate((1, 3, 9, 35, 513))]
    store = {}
    with Package.create(path / "src") as src:
        with src.workspace(expected=src.head) as writer:
            for i, data in enumerate(raw):
                writer.put(f"item-{i}", data)
        src.thin(path / "thin", publish=store.__setitem__)
    events = []
    for quota in (0, 4, 13, 47, 1024):
        provider = hits = 0

        def fetch(key):
            nonlocal provider
            provider += len(store[key])
            return store[key]

        with Package.open(path / "thin", blocks=fetch) as pack:
            pack.enable_block_cache(max_bytes=quota, authorize=store.__contains__,
                                    admit=lambda key, size: size != 9)
            for i in range(100):
                index = (i // 3 + i // 11) % len(raw)
                data = raw[index]
                item = pack.resolve(f"item-{index}")
                if i % 23 == 0:
                    pack.clear_block_cache()
                if i % 17 == 0:
                    pack.evict_block(item.root)
                earlier = provider
                start = i % len(data)
                if item.read(start, 1) != data[start:start + 1]:
                    raise RuntimeError("wrong data")
                if provider == earlier:
                    hits += len(data)
                snapshot = pack.block_cache_traffic()
                events.append([quota, i, provider, hits, snapshot])
    return {"snapshots": len(events), "trace_sha256": sha256(json.dumps(events, sort_keys=True).encode()).hexdigest(),
            "mismatches": sum(view != {"provider_bytes": p, "cached_leaf_bytes": c}
                              for _, _, p, c, view in events)}


def transcripts():
    rows = {"before": [600, 6, 249, 2, 4], "pause": [650, 650, 706], "return": [900, 9, 248, 2, 4],
            "restore": [940, 940, 900, 920], "resumed": [1120, 2, 247, 0, 3],
            "green": [6300, 50, 0, 255, 8], "blue": [8400, 71, 1, 3, 244]}

    def render():
        fields = ";".join(key + "=" + ",".join(map(str, data)) for key, data in rows.items())
        return ("INSTRUMENTATION_RESULT: lifecycle=passed\nINSTRUMENTATION_RESULT: evidence="
                + fields + ";stop=ok;release=ok\nINSTRUMENTATION_CODE: -1\n").encode()

    yield "control", render()
    for key, data in rows.items():
        for i, original in enumerate(data):
            options = {0, 1, 2, 3, 4, 59, 60, 90, 255, 256, 500, 600, 750, 1000}
            for delta in (1, 10, 50, 100, 119, 120, 121, 149, 150, 151, 200, 400, 500):
                options.update((original - delta, original + delta))
            for n in sorted(options - {original}):
                if n >= 0:
                    data[i] = n
                    yield f"{key}[{i}]={n}", render()
            data[i] = original


def playback(root, filename, env):
    def invoke(entry):
        label, text = entry
        proc = subprocess.run([sys.executable, "-I", "-B", filename, "--lifecycle", "--exit-code", "0"],
                              cwd=root, env=env, input=text, capture_output=True, timeout=10)
        if proc.returncode not in (0, 1) or b"Traceback" in proc.stderr:
            raise RuntimeError(f"invalid transcript run {label}")
        return label, proc.returncode == 0

    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(pool.map(invoke, transcripts()))


def run(siblings):
    from evaluation.repository_coding.run import digest, environment, git, require, unpack

    batch = json.loads(PLANS.read_bytes())
    result = {"schema": "ocelot.arrival_probes.v1", "plans_sha256": digest(PLANS.read_bytes()),
              "driver_sha256": digest(Path(__file__).read_bytes()),
              "scope": "After both candidate suites. Observed payload lengths provide an oracle for traffic. "
                       "Transcript agreement with the historical version is descriptive, without new labels."}
    for row in batch["cases"]:
        case = row["contract"]
        proposal, = row["attempts"]
        repo = siblings / case["repo"]
        name = case["id"]
        observations = {}
        sources = {}
        for tag in ("candidate", "historical"):
            with TemporaryDirectory() as folder:
                work = Path(folder)
                env = environment(work)
                root = work / "repo"
                root.mkdir()
                unpack(repo, root, case["parent"], case["support"] or [case["path"]])
                path = root / case["path"]
                if tag == "candidate":
                    subprocess.run(["git", "apply", "--no-index", "--whitespace=nowarn", "-"], cwd=root,
                                   input=proposal["patch"].encode(), check=True)
                    require(digest(path.read_bytes()) == proposal["after"], "incorrect candidate")
                else:
                    path.write_bytes(git(repo, "show", f"{case['commit']}:{case['path']}"))
                sources[tag] = digest(path.read_bytes())
                if name == "cache-traffic":
                    env["PYTHONPATH"] = str(root / "python")
                    observations[tag] = json.loads(subprocess.check_output(
                        [sys.executable, __file__, "--traffic"], env=env, cwd=root, timeout=60))
                else:
                    observations[tag] = playback(root, case["path"], env)
                print(name, tag, "complete", flush=True)
        if name == "cache-traffic":
            result[name] = {"sources": sources, **observations}
        else:
            a, b = observations.values()
            require(a.keys() == b.keys() and a["control"] and b["control"], "invalid playback control")
            differences = {k: "candidate" if a[k] else "historical" for k in a if a[k] != b[k]}
            result[name] = {"sources": sources, "mutations": len(a) - 1,
                            "both_accept": sum(a[k] and b[k] for k in a) - 1,
                            "both_reject": sum(not a[k] and not b[k] for k in a),
                            "only_accept": differences,
                            "disagreements_by_field": dict(Counter(k.split("[")[0] for k in differences))}
    return result


if __name__ == "__main__":
    if sys.argv[1:] == ["--traffic"]:
        print(json.dumps(traffic()))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--siblings", type=Path, default=ROOT.parent)
        parser.add_argument("--report", type=Path, required=True)
        args = parser.parse_args()
        args.report.write_text(json.dumps(run(args.siblings.resolve()), indent=2) + "\n")
