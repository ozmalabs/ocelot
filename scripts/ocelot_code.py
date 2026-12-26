"""Preview a native Ocelot code change. Single-file writes use Ozagia's reviewed dispatcher."""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import sys
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from domains.repository_coding import discover, plan_text, propose
from domains.repository_snapshot import MAX_BYTES, SUFFIXES, read_commit


def source_path(root: Path, name: str) -> Path:
    """Only ordinary files named relative to the requested workspace."""
    if (not name or Path(name).is_absolute() or name != Path(name).as_posix()
            or any(part.lower() in ("..", ".", ".git", ".ozagia") for part in name.split("/"))
            or (Path(name).suffix not in SUFFIXES and Path(name).name != "requirements.txt")):
        raise ValueError(f"expected a relative source path, got {name!r}")
    path = root / name
    if (path.resolve(strict=True) != path or not path.is_file()
            or path.stat().st_size > MAX_BYTES):
        raise ValueError(f"expected a regular, unlinked source of at most 4 MiB at {name!r}")
    return path


def preview(root: Path, files: list[str], instructions: str) -> dict:
    """Read only the named files. Preserve byte-order marks and line endings."""
    if not 1 <= len(files) <= 16 or len(set(files)) != len(files):
        raise ValueError("provide between 1 and 16 distinct files")
    sources = {}
    remaining = MAX_BYTES
    for name in files:
        with source_path(root.resolve(), name).open("rb") as stream:
            raw = stream.read(remaining + 1)
        remaining -= len(raw)
        if remaining < 0:
            raise ValueError("source snapshots exceed 4 MiB")
        sources[name] = raw.decode("utf-8")
    return propose(instructions, sources)


def edit(root, script, *, write=False):
    """Ozagia adapter callback. Only the dispatcher may authorize a write."""
    from ozagia.edit import txn
    from ozagia.edit.code_edit import CodeEditError
    from ozagia.edit.native_graph import owned

    root = Path(root).resolve()
    file = script["file"]
    allowed = {"file", "engine", "ops", "base_sha256", "review", "apply", "approvals"}
    ops = script.get("ops")
    if (set(script) - allowed or script.get("engine", "ocelot_code") != "ocelot_code"
            or not isinstance(ops, list) or len(ops) != 1 or not isinstance(ops[0], dict)
            or set(ops[0]) != {"op", "instructions"} or ops[0]["op"] != "instruct_change"
            or not isinstance(ops[0]["instructions"], str)):
        raise CodeEditError("expected one instruct_change operation with instructions")
    source_path(root, file)
    if owned(root, file):
        raise CodeEditError("graph-owned files require Ozagia's native graph editor")
    suffixes = (*SUFFIXES, ".txt") if Path(file).name == "requirements.txt" else SUFFIXES
    src = txn.read_source(root, file, suffixes=suffixes, max_bytes=MAX_BYTES, error_cls=CodeEditError)
    txn.check_base(src, script.get("base_sha256"), CodeEditError)
    proposal = propose(ops[0]["instructions"], {file: src.raw.decode("utf-8")})
    if proposal["status"] == "needs_clarification":
        raise CodeEditError(proposal["reason"])
    revision, = proposal["revisions"]
    text = revision.get("updated", src.raw.decode("utf-8"))
    body = text.removeprefix("\ufeff") if src.bom else text
    after = txn.sha256_bytes(txn.encode_text(src, body))
    if (revision["path"], revision["before"], revision["after"]) != (file, src.sha256, after):
        raise CodeEditError("coding proposal does not match source bytes")
    if src.path.suffix == ".py":
        try:
            compile(body, file, "exec", dont_inherit=True)
        except (ValueError, SyntaxError) as exc:
            raise CodeEditError(f"invalid Python proposal: {exc}") from exc
    backup = None
    if write:
        if txn.reviewed.get() != (file, src.sha256, after, None):
            raise CodeEditError("apply with a reviewed Ozagia transaction")
        if after == src.sha256:
            raise CodeEditError("already satisfied, nothing to write")
        backup = txn.write_source(root, src, body, error_cls=CodeEditError)
    return {
        "ok": True, "status": proposal["status"], "engine": "ocelot_code", "file": file,
        "base_sha256": src.sha256, "new_sha256": after, "ops": ops,
        "before": {"lines": len(src.text.splitlines()), "sha256": src.sha256},
        "after": {"lines": len(body.splitlines()), "sha256": after},
        "applied": write, "backup": backup, "graph_stale": write,
        "diff_view": proposal["patch"], "native_graph": proposal["native_graph"],
    }


def reviewed_edit(root, file, instructions, *, base_sha256=None, review=None, apply=False):
    """Recompute the proposal inside Ozagia, which checks review pins and host policy."""
    from ozagia.edit.governed import dispatch
    script = {
        "engine": "ocelot_code", "file": file,
        "ops": [{"op": "instruct_change", "instructions": instructions}],
        "base_sha256": base_sha256, "review": review,
    }
    return dispatch(root, script, apply, edit)


def _unique_object(pairs):
    values = dict(pairs)
    if len(values) != len(pairs):
        raise ValueError("duplicate key in JSON plan")
    return values


def explain(graph):
    """Display the native schedule as recorded, including a possible retry."""
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    edges = defaultdict(list)
    for edge in graph.get("edges", []):
        edges[edge["src"], edge["type"]].append(edge["tgt"])
    current = next((key for key, n in nodes.items() if n["type"] == "CodeChangeRequest"), None)
    positions = {}
    while edges[current, "next_obligation"]:
        current, = edges[current, "next_obligation"]
        positions[current] = len(positions) + 1
        file, = edges[current, "targets"]
        needs = sorted(positions[target] for target in edges[current, "depends_on_step"])
        detail = f"  [requires {', '.join(map(str, needs))}]" if needs else ""
        print(f"  {positions[current]}. {nodes[file]['attrs']['path']}  "
              f"{nodes[current]['attrs']['instruction']}{detail}", file=sys.stderr)
        for revision in edges[current, "reads"]:
            for observation in edges[revision, "observed"]:
                if nodes[observation]["type"] == "GuardRule":
                    rule = nodes[observation]["attrs"]
                    print(f"     Inferred {rule['name']} in the example  {rule['expression']}  "
                          f"[checks passed {rule['checks']}]", file=sys.stderr)
    for node in nodes.values():
        if node["type"] == "CodeReschedule":
            attrs = node["attrs"]
            print(f"  Retried step {attrs['from']} at position {attrs['to']} "
                  f"({attrs['reason']}).", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--file", dest="files", action="append")
    parser.add_argument("--ticket", help="search eligible committed sources and preview a change")
    parser.add_argument("--revision", help="HEAD or a commit ID for --ticket (default HEAD)")
    instruction = parser.add_mutually_exclusive_group()
    instruction.add_argument("--instruction", action="append")
    instruction.add_argument("--instructions-file", type=Path)
    instruction.add_argument("--plan", type=Path, help="JSON file of block lessons and steps or goals")
    parser.add_argument("--explain", action="store_true",
                        help="show the native schedule, dependencies and inferred conditions on stderr")
    parser.add_argument("--json", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="get Ozagia review pins")
    mode.add_argument("--apply", action="store_true", help="apply one reviewed file")
    parser.add_argument("--base-sha256")
    parser.add_argument("--review")
    args = parser.parse_args(argv)
    if args.ticket is not None:
        if args.prepare or args.apply:
            parser.error("--ticket only previews committed sources")
    elif not args.files or not (args.instruction or args.instructions_file or args.plan) or args.revision:
        parser.error("supply --file and instructions, or use --ticket with an optional --revision")
    if (args.prepare or args.apply) and len(args.files) != 1:
        parser.error("prepare or apply exactly one file per reviewed transaction")
    if args.apply and not (args.base_sha256 and args.review):
        parser.error("--apply needs --base-sha256 and --review from --prepare")
    if not args.apply and (args.base_sha256 or args.review):
        parser.error("review pins only apply to --apply")
    try:
        instructions = "\n".join(args.instruction) if args.instruction else None
        if args.instructions_file:
            instructions = args.instructions_file.read_text(encoding="utf-8")
        if args.plan:
            with args.plan.open("rb") as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError("JSON plan exceeds 64 KiB")
            instructions = plan_text(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_object))
        if args.ticket is not None:
            commit, sources, omitted = read_commit(args.root, args.revision or "HEAD", args.files)
            result = discover(args.ticket, sources, instructions=instructions)
            result.update(commit=commit, omitted=omitted)
        elif args.prepare or args.apply:
            result = reviewed_edit(args.root.resolve(), args.files[0], instructions,
                                   base_sha256=args.base_sha256, review=args.review,
                                   apply=args.apply)
        else:
            result = preview(args.root, args.files, instructions)
    except ImportError as exc:
        parser.error(f"install Ozagia for --prepare and --apply ({exc})")
    except (OSError, ValueError, TimeoutError) as exc:
        parser.error(str(exc))
    if args.ticket is not None and not args.json:
        print(f"Commit {commit} · {result['files']} sources · {sum(omitted.values())} omitted",
              file=sys.stderr)
        for lead in result["leads"][:5]:
            line = f":{lead['line']}" if lead["line"] else ""
            print(f"  {lead['path']}{line}  {', '.join(lead['terms'])}", file=sys.stderr)
    if args.explain:
        explain(result.get("native_graph", {}))
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    elif result["status"] == "needs_clarification":
        print(result["reason"], file=sys.stderr)
        for node in result.get("native_graph", {}).get("nodes", []):
            if node["type"] == "BlockChoice":
                choice = node["attrs"]
                print(f"  Line {choice['line']}  {choice['instruction']}", file=sys.stderr)
    else:
        print(result.get("patch") or result.get("diff_view") or "Already satisfied.", end="\n")
        if args.prepare:
            print(f"--base-sha256 {result['base_sha256']} --review {result['review']}")
        if args.apply:
            print(f"Backup saved at {result['backup']}")
    return 2 if result["status"] == "needs_clarification" else 0


if __name__ == "__main__":
    raise SystemExit(main())
