#!/usr/bin/env python3
"""Read-only inventory of the tracked tree and its component entry points.

This does not import an inspected module or start any service. Imports
inside optional branches are possible paths. Computed module names,
external clients and files opened as data require separate evidence.
"""
from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tomllib
import warnings

ROOT = Path(__file__).resolve().parents[1]
LIBRARIES = ("domains/", "domains_rs/", "worlds/", "substrate/",
             "runners/dsl/python/substrate_rs/")
ENTRIES = ("substrate/world_adapter.py", "scripts/ocelot_api.py",
           "scripts/jabberwock_daemon.py", "scripts/ocelot_independent_worker.py")
CODING_CLI = "scripts/ocelot_code.py"
# Both research protocols have published amendments. Keep the original
# sources visible, separately from the analyzers intended to run today.
SUPERSEDED = {
    "scripts/analyze_photon_retinal_join_order_v1.py":
        "scripts/analyze_photon_retinal_join_order_v1_1.py",
    "scripts/analyze_substrate_live_describe_scene_operation_work_v2_7_locked_source.py":
        "scripts/analyze_substrate_live_describe_scene_operation_work_v2_7.py",
}


def tracked(root: Path) -> list[str]:
    result = subprocess.check_output(["git", "ls-files", "-z"], cwd=root)
    return sorted(set(result.decode().rstrip("\0").split("\0")) - {""})


def role(path: str) -> str:
    """Each tracked path has one structural role, independent of use."""
    top, _, rest = path.partition("/")
    if path in SUPERSEDED:
        return "superseded_analyzer"
    if top in {"tests", "benchmarks"} or "/tests/" in path:
        return "verification"
    if path.startswith(LIBRARIES):
        return "runtime_library"
    if top == "build":
        return "build_output"
    if top == "runners":
        return "runner"
    if top == "scripts":
        if rest.startswith(("gen_", "generate_")) and "seed" in rest:
            return "seed_generator"
        return "script_or_script_data"
    if top == "evaluation":
        if rest.startswith("reports/") or "/source_tree/" in path:
            return "report_or_snapshot"
        return "evaluation"
    if top in {"seeds", "domain_data", "data"}:
        return "manifests_and_data"
    if top in {"deploy", "services", "web", "simulators", "tools", "viz", "demos"}:
        return top
    if top in {"docs", "protocols", "schemas", "semantic-review"} or path.endswith(".md"):
        return "documentation_and_contracts"
    if top in {"drafts", "scratch_rr", "scratchpad3", "results"}:
        return "draft_or_experiment"
    return "repository_root" if not rest else "other"


def module(path: str) -> str:
    return (path.removeprefix("runners/dsl/python/").removesuffix(".py")
            .removesuffix("/__init__").replace("/", "."))


def import_names(tree, path):
    here = module(path).split(".")
    if not path.endswith("/__init__.py"):
        here.pop()
    # Boot profiles preload groups of modules in a simple loop. Only
    # follow literal group members when the loop actually imports them.
    groups = {
        node.targets[0].id: node.value.elts
        for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and isinstance(node.value, (ast.Tuple, ast.List))
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name
        elif isinstance(node, ast.ImportFrom):
            prefix = here[:len(here) - node.level + 1] if node.level else []
            base = ".".join([*prefix, *([node.module] if node.module else [])])
            if base:
                yield base
            for alias in node.names:
                yield ".".join(filter(None, (base, alias.name)))
        elif (isinstance(node, ast.For) and isinstance(node.target, ast.Name)
              and isinstance(node.iter, ast.Name) and node.iter.id in groups):
            for call in ast.walk(node):
                if (isinstance(call, ast.Call) and call.args
                        and isinstance(call.args[0], ast.Name)
                        and call.args[0].id == node.target.id
                        and (getattr(call.func, "id", None) or getattr(call.func, "attr", None))
                        in {"import_module", "__import__"}):
                    for item in groups[node.iter.id]:
                        if isinstance(item, ast.Constant) and isinstance(item.value, str):
                            yield item.value
                    break
        elif isinstance(node, ast.Call) and node.args:
            method = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            name = node.args[0]
            if (method in {"import_module", "__import__", "importorskip"}
                    and isinstance(name, ast.Constant) and isinstance(name.value, str)):
                if name.value.startswith(".") and method == "import_module":
                    if len(node.args) < 2:
                        continue
                    package = node.args[1]
                    if isinstance(package, ast.Name) and package.id == "__package__":
                        parent = here
                    elif isinstance(package, ast.Constant) and isinstance(package.value, str):
                        parent = package.value.split(".")
                    else:
                        continue
                    suffix = name.value.lstrip(".")
                    level = len(name.value) - len(suffix)
                    if level <= len(parent):
                        yield ".".join(parent[:len(parent) - level + 1] + [suffix])
                else:
                    yield name.value


def has_main(tree):
    for node in tree.body:
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
            pair = (test.left, test.comparators[0])
            if (any(isinstance(n, ast.Name) and n.id == "__name__" for n in pair)
                    and any(isinstance(n, ast.Constant) and n.value == "__main__" for n in pair)):
                return True
    return False


def reach(edges, roots):
    todo = list(roots)
    seen = set()
    while todo:
        path = todo.pop()
        if path not in seen:
            seen.add(path)
            todo.extend(edges.get(path, set()) - seen)
    return seen


def python_inventory(root, files, entries, details, *, execution=None):
    python = [p for p in files if p.endswith(".py")]
    skipped = [p for p in python if role(p) in {
        "draft_or_experiment", "report_or_snapshot", "documentation_and_contracts"}
        or "/fixtures/" in p]
    paths = sorted(set(python) - set(skipped))
    modules = {module(p): p for p in paths}
    edges = {}
    errors = []
    superseded = {}
    runnable = set()
    legacy = set()
    for p in paths:
        replacement = SUPERSEDED.get(p)
        if replacement:
            superseded[p] = {"replacement": replacement}
            if replacement not in paths:
                errors.append([replacement, "MissingReplacement", None])
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", SyntaxWarning)
                tree = ast.parse((root / p).read_bytes(), p)
        except (SyntaxError, ValueError, OSError, RecursionError) as exc:
            if replacement and isinstance(exc, SyntaxError):
                superseded[p]["parse_error"] = [type(exc).__name__, exc.lineno]
            else:
                errors.append([p, type(exc).__name__, getattr(exc, "lineno", None)])
            continue
        if has_main(tree):
            runnable.add(p)
        if any(isinstance(node, ast.Constant) and isinstance(node.value, str)
               and node.value.startswith("/")
               and "internal/research/experiments/gamma-substrate" in node.value
               for node in ast.walk(tree)):
            legacy.add(p)
        deps = set()
        # A dotted import also executes the parent packages' __init__.py.
        for name in [module(p), *import_names(tree, p)]:
            target = modules.get(name)
            if not target and p.startswith(("scripts/", "tests/")):
                target = modules.get(p.split("/", 1)[0] + "." + name)
            if target and target != p:
                deps.add(target)
            parent = (module(target) if target else name).rpartition(".")[0]
            while parent:
                init = modules.get(parent)
                if init and init != p and init.endswith("/__init__.py"):
                    deps.add(init)
                parent = parent.rpartition(".")[0]
        edges[p] = deps

    libs = {p for p in paths if p.startswith(LIBRARIES)}
    groups = {
        "agent_and_api": set(ENTRIES) & set(paths),
        "coding_cli": {CODING_CLI} & set(paths),
        "service_entry": entries & set(paths),
        "tool_or_scenario": {p for p in paths if role(p) in {
            "script_or_script_data", "tools", "demos", "viz", "services", "simulators"}},
        "seed_generator": {p for p in paths if role(p) == "seed_generator"},
        "evaluation": {p for p in paths if role(p) == "evaluation"},
        "standalone": runnable & libs,
        "verification": {p for p in paths if role(p) == "verification"},
    }
    by_group = {k: reach(edges, roots) for k, roots in groups.items()}
    if execution is not None:
        # Suite-level traces show that a module was exercised somewhere in
        # the run. They cannot attribute that call to a particular entry.
        unseen = set(execution["without_observed_python_call"])
        execution["overlap_with_possible_paths"] = {
            group: {"reachable": len(found & libs),
                    "entered_during_tests": len((found & libs) - unseen)}
            for group, found in by_group.items()
        }
    usage = {p: [k for k, found in by_group.items() if p in found] for p in sorted(libs)}
    if details is not None:
        for path, imports in edges.items():
            details[path]["imports"] = sorted(imports)
            details[path]["possible_from"] = [k for k, found in by_group.items() if path in found]
            if path in legacy:
                details[path]["legacy_checkout_literal"] = True
    return {
        "python_files": len(python), "parsed": len(edges),
        "archive_fixture_or_draft": len(skipped), "parse_errors": errors,
        "superseded_analyzers": superseded,
        "local_import_links": sum(map(len, edges.values())),
        "runtime_modules": len(libs),
        "possible_paths_overlap": {k: len(v & libs) for k, v in by_group.items()},
        "legacy_checkout_literals": {
            "files": len(legacy),
            "possible_paths_overlap": {k: len(v & legacy) for k, v in by_group.items()},
            "agent_or_service": sorted(legacy & (by_group["agent_and_api"] | by_group["service_entry"])),
        },
        "first_matching_group": dict(Counter(v[0] if v else "no_path" for v in usage.values())),
        "test_only": [p for p, uses in usage.items() if uses == ["verification"]],
        "no_static_path": [p for p, uses in usage.items() if not uses],
        "entry_paths": sorted(groups["agent_and_api"] | groups["service_entry"] | groups["coding_cli"]),
        "missing_agent_entries": sorted(set(ENTRIES) - set(paths)),
    }


def command_target(command):
    """Recognise the script and -m conventions used by the shipped units."""
    args = shlex.split(command)
    for i, token in enumerate(args):
        if token == "-m" and i + 1 < len(args):
            return args[i + 1].replace(".", "/") + ".py"
        if token.endswith((".py", ".sh")):
            return token.split("/ocelot/")[-1].removeprefix("./")
    return None


def deployment_inventory(root, paths):
    service = {}
    timers = {}
    unresolved = []
    for path in sorted(paths):
        if not path.startswith("deploy/") or not path.endswith((".service", ".timer", ".conf")):
            continue
        lines = (root / path).read_text().replace(chr(92) + "\n", " ").splitlines()
        values = {}
        for line in lines:
            key, _, value = line.strip().partition("=")
            if key in ("ExecStart", "Unit"):
                values[key] = value
        if path.endswith(".timer"):
            target = values.get("Unit") or Path(path).with_suffix(".service").name
            target = str(Path(path).with_name(target))
            timers[path] = target
        elif path.endswith(".service") or "ExecStart" in values:
            target = command_target(values.get("ExecStart", ""))
            service[path] = target
        else:
            continue
        if target not in paths:
            unresolved.append(path)
    return {"commands": service, "timers": timers, "unresolved": unresolved}


def rust_inventory(root, paths, details):
    crates = {}
    for path in sorted(p for p in paths if p.startswith("runners/") and p.endswith("/Cargo.toml")):
        cfg = tomllib.loads((root / path).read_text())
        prefix = path.removesuffix("Cargo.toml")
        sources = sorted(p for p in paths if p.startswith(prefix) and p.endswith(".rs"))
        # A declaration path is independent of feature flags, target and cfg(test).
        # Count even private submodules and nested mod.rs files.
        roots = {p for p in sources if p.removeprefix(prefix) in {"src/main.rs", "src/lib.rs", "build.rs"}
                 or p.startswith(tuple(prefix + d for d in ("src/bin/", "tests/", "benches/", "examples/")))}
        edges = defaultdict(set)
        for src in sources:
            source = (root / src).read_text()
            base = Path(src).parent
            if src not in roots and Path(src).name != "mod.rs":
                base = Path(src).with_suffix("")
            for name in re.findall(r"(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;", source):
                for candidate in (base / (name + ".rs"), base / name / "mod.rs"):
                    if str(candidate) in paths:
                        edges[src].add(str(candidate))
            for name in re.findall(r'(?m)^\s*include!\(\s*"([^"]+\.rs)"\s*\)', source):
                candidate = str(Path(src).parent / name)
                if candidate in paths:
                    edges[src].add(candidate)
            if details is not None:
                details[src]["declared_modules"] = sorted(edges[src])
        possible = reach(edges, roots)
        crates[prefix.rstrip("/")] = {
            "package": cfg["package"]["name"], "sources": len(sources),
            "entry_files": len(roots), "declared_path": len(possible),
            "no_declaration_path": sorted(set(sources) - possible),
        }
    return crates


def scheduling_inventory(root, files, details):
    """Compare top-level seed rules with literal, linked System 2 task sets.

    This is the part of the request graph visible in the manifests. The
    unrestricted fixpoint runner, host-created tasks, dynamically authored
    rules and deployment-specific subsets need separate runtime checks.
    """
    classes = Counter()
    consumers = Counter()
    tasks = defaultdict(list)
    unlinked, dynamic, missing_area, inactive = [], [], [], []
    for path in files:
        if not re.fullmatch(r"seeds/[^/]+\.json", path):
            continue
        manifest = json.loads((root / path).read_bytes())
        if not isinstance(manifest, dict):
            continue
        summary = Counter()
        for rule in manifest.get("rules", []):
            if not rule.get("active", True):
                continue
            origin = f"{path}#{rule.get('name', '')}"
            # As in the native loader, a rule's own fields take precedence.
            area = rule.get("area", manifest.get("area"))
            latency = rule.get("latency_class", manifest.get("latency_class"))
            label = latency or ("area_only" if area else "unlabelled")
            classes[label] += 1
            summary[label] += 1
            if latency != "hard_realtime" and area:
                consumers[area] += 1
            elif latency and latency != "hard_realtime":
                missing_area.append(origin)
            effects = rule.get("effects", [])
            linked = {e[3] for e in effects if isinstance(e, list) and len(e) >= 4
                      and e[0] == "add_edge" and e[2] == "recruits_task_set"
                      and isinstance(e[3], str)}
            for effect in effects:
                if not (isinstance(effect, list) and len(effect) >= 4
                        and effect[0] == "add_node" and effect[2] == "SystemTwoTaskSet"):
                    continue
                attrs = effect[3]
                if effect[1] not in linked:
                    unlinked.append(origin)
                elif (not isinstance(attrs, dict) or not isinstance(attrs.get("area"), str)
                      or not attrs.get("area")):
                    dynamic.append(origin)
                elif isinstance(attrs.get("enabled"), (int, float)) and attrs["enabled"]:
                    tasks[attrs["area"]].append(origin)
                else:
                    inactive.append(origin)
        if details is not None and summary:
            details[path]["rule_latency_classes"] = dict(summary)
    return {
        "rule_latency_classes": dict(classes),
        "non_hard_rules_by_area": dict(consumers),
        "linked_task_origins": dict(tasks),
        "linked_areas_without_matching_rules": sorted(tasks.keys() - consumers.keys()),
        "areas_without_literal_seed_task": sorted(consumers.keys() - tasks.keys()),
        "non_hard_rules_without_area": missing_area,
        "tasks_without_local_recruitment": unlinked,
        "tasks_without_literal_area": dynamic,
        "tasks_without_literal_enablement": inactive,
    }


def execution_inventory(reports, files, details):
    libraries = {p for p in files if p.startswith(LIBRARIES) and p.endswith(".py")}
    calls = defaultdict(set)
    runs = {}
    for report in reports:
        data = json.loads(report.read_bytes())
        if data.get("schema") != "ocelot.utilisation.calls.v1" or data.get("exit") != 0:
            raise ValueError(f"expected a completed successful Ocelot call report from {report}")
        found = set(data["called"])
        if found - libraries:
            raise ValueError(f"untracked runtime files in {report}")
        if report.stem in runs or not data["suites"]:
            raise ValueError(f"duplicate or empty test run in {report}")
        runs[report.stem] = {
            "commit": data["commit"], "suites": data["suites"], "entered": len(found),
        }
        if "start_commit" in data:
            runs[report.stem]["start_commit"] = data["start_commit"]
        for path in found:
            calls[path].add(report.stem)
    if details is not None:
        for path, labels in calls.items():
            details[path]["called_in"] = sorted(labels)
    return {
        "successful_runs": runs, "entered": len(calls),
        "called_in": {path: sorted(labels) for path, labels in calls.items()},
        "without_observed_python_call": sorted(libraries - calls.keys()),
    }


def inventory(root=ROOT, *, details=None, calls=()):
    files = tracked(root)
    if details is not None:
        details.update({p: {"role": role(p)} for p in files})
    deploy = deployment_inventory(root, set(files))
    execution = execution_inventory(calls, files, details) if calls else None
    result = {
        "schema": "ocelot.utilisation.inventory.v1",
        "tracked_files": len(files),
        "path_list_sha256": sha256("\n".join(files).encode()).hexdigest(),
        "top_level": dict(Counter(p.split("/")[0] if "/" in p else "." for p in files)),
        "roles": dict(Counter(map(role, files))),
        "deployment": deploy,
        "seed_scheduling": scheduling_inventory(root, files, details),
        "python": python_inventory(root, files, set(deploy["commands"].values()), details,
                                   execution=execution),
        "rust": rust_inventory(root, set(files), details),
    }
    if execution is not None:
        result["execution"] = execution
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--details", type=Path, help="Also write the per-file roles and links")
    parser.add_argument("--calls", nargs="+", type=Path,
                        help="Include successful runs from scripts.trace_ocelot_tests")
    args = parser.parse_args()
    details = {} if args.details else None
    result = inventory(details=details, calls=args.calls)
    if details is not None:
        args.details.write_text(json.dumps(details, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(bool(result["deployment"]["unresolved"] or result["python"]["parse_errors"]
                    or result["python"]["missing_agent_entries"]
                    or result["python"]["legacy_checkout_literals"]["agent_or_service"]))


if __name__ == "__main__":
    sys.exit(main())
