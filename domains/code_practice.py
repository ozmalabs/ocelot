"""Translate complete source lines to typed fields and render graph previews.

A line and its original indentation are supplied by the editor. The only
observed pairs are the literal line replacements in the requested file.
No file is executed or written. No graph inference happens here.
"""
from __future__ import annotations

from dataclasses import dataclass
import difflib
import hashlib
from pathlib import Path
import re

from domains import binding_transfer, ts_ingest

LANGUAGE = {".py": "python", ".js": "javascript", ".mjs": "javascript",
            ".cjs": "javascript", ".rs": "rust"}


@dataclass(frozen=True)
class Line:
    prefix: str
    fields: list[tuple[str, str]]
    ending: str
    context: tuple[str, ...]

    def render(self, fields):
        return self.prefix + "".join(text for _, text in fields) + self.ending


def _tree(source, language, stage):
    from tree_sitter import Parser

    raw = source.encode("utf-8")
    if b"\0" in raw or len(raw) > 256 * 1024:
        raise ValueError("supply at most 256 KiB of UTF-8 source")
    tree = Parser(ts_ingest._language(language)).parse(raw)
    if tree.root_node.has_error:
        raise ValueError(f"cannot parse the {language} {stage}")
    return raw, tree.root_node


def _spans(root):
    todo = [root]
    while todo:
        node = todo.pop()
        if node.child_count:
            todo.extend(reversed(node.children))
        elif node.end_byte > node.start_byte:
            yield node.start_byte, node.end_byte, node.type


def lines(source, language, stage="source"):
    """Expose leaves, byte gaps, ancestry and both adjacent rows to the graph."""
    raw, root = _tree(source, language, stage)
    spans = iter(_spans(root))
    finish = (len(raw), len(raw), "")
    start, end, kind = next(spans, finish)
    result, offset = [], 0
    physical = raw.splitlines(keepends=True)
    bodies = [line.rstrip(b"\r\n").lstrip(b" \t").decode() for line in physical]
    for i, line in enumerate(physical):
        size = len(line) - len(line.lstrip(b" \t"))
        limit = offset + len(line.rstrip(b"\r\n"))
        pos = offset + size
        context = ["above " + bodies[i - 1] if i else "start of file",
                   "below " + bodies[i + 1] if i + 1 < len(physical) else "end of file"]
        if pos < limit:
            node = root.named_descendant_for_byte_range(pos, limit)
            while node:
                if node.is_named:
                    context.append(node.type)
                node = node.parent
        cells = []
        while pos < limit:
            while end <= pos:
                start, end, kind = next(spans, finish)
            token, stop = ("gap", start) if pos < start else (kind, end)
            stop = min(stop, limit)
            cells.append((f"{language}/{token}", raw[pos:stop].decode("utf-8")))
            pos = stop
        result.append(Line(line[:size].decode(), cells, raw[limit:offset + len(line)].decode(),
                           tuple(context)))
        offset += len(line)
    return result


def _patch(path, working, updated):
    diff = difflib.unified_diff(working.splitlines(keepends=True), updated.splitlines(keepends=True),
                                fromfile=f"a/{path}", tofile=f"b/{path}")
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in diff)


def _lesson(world, lesson_id):
    from substrate_rs import NodeID

    if type(lesson_id) is not int or not 0 <= lesson_id < 2**32:
        raise ValueError("expected a world-local practice ID")
    lesson = NodeID(lesson_id)
    if not world.inner.has_edge(world.agent, "practises_binding", lesson):
        raise ValueError("unknown binding practice in this agent")
    return lesson


def preview(world, path, working, *, parent=None, lesson_id=None, keep_lines=()):
    """Ingest a named working file and optional original. Return a preview only."""
    language = LANGUAGE.get(Path(path).suffix)
    if not language or not re.fullmatch(r"[a-zA-Z0-9_./+-]+", path):
        raise ValueError("expected a supported source path")
    current = lines(working, language, "working input")
    original = lines(parent, language, "original input") if parent is not None else current
    if len(original) != len(current):
        raise ValueError("supply line replacements without adding or removing lines")
    edits, inputs = [], []
    for index, (old, new) in enumerate(zip(original, current, strict=True)):
        if (old.prefix, old.ending) != (new.prefix, new.ending):
            raise ValueError("keep indentation and line endings unchanged in demonstrations")
        if old.render(old.fields) != new.render(new.fields):
            if not old.fields or not new.fields:
                raise ValueError("supply nonempty replacements")
            edits.append(index)
        elif new.fields:
            inputs.append(index)
    if len(edits) > 64 or (parent is not None and not edits):
        raise ValueError("supply between 1 and 64 working replacements")
    if parent is None and lesson_id is None:
        raise ValueError("supply working edits or a saved practice")
    keep = list(keep_lines)
    if len(keep) > 64 or any(type(i) is not int or i - 1 not in inputs for i in keep):
        raise ValueError("supply at most 64 nonempty unchanged lines to preserve")
    lesson = (_lesson(world, lesson_id) if lesson_id is not None
              else binding_transfer.practice(world, path))
    for i in edits:
        binding_transfer.observe(world, lesson, original[i].fields, current[i].fields,
                                 site=f"{path}:{i + 1}", context=original[i].context)
    for number in dict.fromkeys(keep):
        row = current[number - 1]
        binding_transfer.keep(world, lesson, row.fields, site=f"{path}:{number}", context=row.context)
    document = {"path": path, "sha256": hashlib.sha256(working.encode()).hexdigest(),
                "given": [i + 1 for i in edits], "kept": keep, "lines": [i + 1 for i in inputs]}
    request = binding_transfer.request(world, lesson, (current[i].fields for i in inputs),
                                       contexts=(current[i].context for i in inputs), document=document)
    reply = world.s.node(request)["attrs"]
    emitted = [row.render(row.fields) for row in current]
    changed, questions = [], []
    for item in reply.get("predictions", ()):
        i = inputs[item["index"]]
        emitted[i] = current[i].render(item["output"])
        changed.append(i + 1)
    for item in reply.get("contrasts", ()):
        i = inputs[item["index"]]
        questions.append({"line": i + 1,
                          "alternatives": [[current[i].fields[j][1] for j in group]
                                           for group in item["positions"]]})
    for item in reply.get("uncertain", ()):
        i = inputs[item["index"]]
        evidence = ({"missing_roles": item["roles"], "context": current[i].context}
                    if "roles" in item else
                    {"scope": [current[i].fields[j][1] for j in item["positions"]]})
        questions.append({"line": i + 1, "covers": [inputs[j] + 1 for j in item["covers"]],
                          **evidence})
    for item in reply.get("ambiguous", ()):
        i = inputs[item["index"]]
        questions.append({"line": i + 1, "sites": [j + 1 for j in item["positions"]]})
    for item in reply.get("exceptions", ()):
        questions.append({"line": inputs[item["index"]] + 1, "exception": item["reasons"]})
    if set(keep).intersection(changed):
        raise ValueError("the preview contradicts a protected line")
    updated = "".join(emitted)
    _tree(updated, language, "proposal")
    return {"status": reply.get("outcome", "pending"), "pattern": reply["status"],
            "method": reply.get("method"),
            "request_id": request.value, "lesson_ids": [lesson.value],
            "path": path, "given": document["given"], "kept": keep, "changed": changed,
            "questions": questions, "patch": _patch(path, working, updated),
            "before": document["sha256"],
            "after": hashlib.sha256(updated.encode()).hexdigest()}
