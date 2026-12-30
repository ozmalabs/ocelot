"""Translate source lines or selected syntax nodes to typed fields.

Only the literal replacements in the requested working file are examples.
Keep surrounding bytes outside each observation. No file is executed or
written. The graph decides which fields to keep, move or replace.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import Counter
from dataclasses import dataclass, replace
import difflib
import hashlib
from pathlib import Path
import re

from domains import binding_transfer, ts_ingest
from domains.repository_snapshot import MAX_BYTES, MAX_COMPARISON_FILES, MAX_PRACTICE_FILES

LANGUAGE = {".sh": "bash", ".bash": "bash", ".py": "python", ".js": "javascript", ".mjs": "javascript",
            ".cjs": "javascript", ".rs": "rust", ".ts": "typescript", ".mts": "typescript",
            ".cts": "typescript", ".tsx": "tsx"}


@dataclass(frozen=True)
class Line:
    prefix: str
    fields: list[tuple[str, str]]
    ending: str
    context: tuple[str | tuple[str, str], ...]
    line: int
    column: int
    indent: str = ""
    groups: tuple[tuple[int, int, str | tuple[str, str]], ...] = ()
    reserved: frozenset[str] = frozenset()
    subject: tuple[str, str] | None = None
    origin: tuple[int, int] | None = None
    extent: tuple[int, int] | None = None
    padding: tuple[str, ...] = ()
    separators: tuple = ()
    value_kinds: tuple = ()
    enclosed: frozenset[str] = frozenset()
    members: dict | None = None
    field_names: tuple = ()
    enclosed_spans: tuple = ()
    local_scope: tuple = ()
    child_scope: dict | None = None
    child_shapes: tuple = ()
    declarations: tuple = ()
    body_route: tuple = ()

    def body(self, fields):
        if self.padding:
            if len(fields) + 1 != len(self.padding):
                raise ValueError("the replacement changed the number of named children")
            return self.padding[0] + "".join(value + following for (_, value), following in
                                             zip(fields, self.padding[1:], strict=True))
        def value(kind, text):
            if kind.endswith("/relative_gap"):
                return text.replace("\n", "\n" + self.indent)
            if kind.endswith("/relative_tail"):
                prefix, line, last = text.rpartition("\n")
                return prefix + line + self.indent + last
            return text

        return "".join(value(kind, text) for kind, text in fields)

    def render(self, fields):
        return self.prefix + self.body(fields) + self.ending


def _tree(source, language, stage):
    from tree_sitter import Parser

    raw = source.encode("utf-8")
    if b"\0" in raw or len(raw) > 256 * 1024:
        raise ValueError("supply at most 256 KiB of UTF-8 source")
    tree = Parser(ts_ingest._language(language)).parse(raw)
    if tree.root_node.has_error:
        raise ValueError(f"cannot parse the {language} {stage}")
    return raw, tree.root_node


def _body_spec(sources, heredoc):
    if (not isinstance(heredoc, (tuple, list)) or len(heredoc) != 2
            or not isinstance(heredoc[0], str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,63}", heredoc[0])
            or heredoc[1] not in LANGUAGE.values() or any(LANGUAGE.get(Path(p).suffix) != "bash" for p in sources)):
        raise ValueError("supply a simple delimiter and source language for a Bash here document")
    return tuple(heredoc)


def _literal_body(source, marker, stage):
    """Read one literal Bash here document without expansion or indentation removal."""
    raw, root = _tree(source, "bash", stage)
    token = marker.encode()
    endings = [n for n in _selected(root, "heredoc_end", nested=True) if n.text == token]
    if len(endings) != 1:
        raise ValueError("expected exactly one here document with the specified delimiter")
    end, = endings
    parts = end.parent.children
    if ([part.type for part in parts] != ["<<", "heredoc_start", "heredoc_body", "heredoc_end"]
            or parts[1].text not in (b"'" + token + b"'", b'"' + token + b'"')
            or parts[2].child_count or not parts[2].text.strip()
            or not re.fullmatch(rb"[ \t]*\n", raw[parts[1].end_byte:parts[2].start_byte])
            or parts[2].end_byte != end.start_byte or end.start_point.column != 0
            or raw[end.end_byte:end.end_byte + 1] not in (b"\n", b"")):
        raise ValueError("use one plain << with a quoted delimiter and a nonempty literal body")
    body = parts[2]
    return raw[:body.start_byte], body.text.decode(), raw[body.end_byte:], body.start_point.row


def _place_body(rows, prefix, suffix, offset, nested):
    """Translate the inner parser's byte ranges and positions back into the script."""
    result = []
    for row in rows:
        extent = tuple(n + len(prefix) for n in row.extent) if row.extent else None
        origin = (row.origin[0] + offset, row.origin[1]) if row.origin else None
        result.append(replace(row, line=row.line + offset, origin=origin, extent=extent))
    if not nested:
        result[0] = replace(result[0], prefix=prefix.decode() + result[0].prefix)
        result[-1] = replace(result[-1], ending=result[-1].ending + suffix.decode())
    return result


def _child_symbols(table):
    """Project lexical scope facts for the named definitions in this symbol table."""
    def names(scope, predicate):
        return sorted(s.get_name() for s in scope.get_symbols() if predicate(s))

    children = [dict(kind=str(child.get_type()), name=child.get_name(),
                     free=names(child, lambda s: s.is_free()), nonlocals=names(child, lambda s: s.is_nonlocal()))
                for child in table.get_children() if child.get_type() in ("function", "class")]
    if children:
        return dict(parameters=names(table, lambda s: s.is_parameter()), assigned=names(table, lambda s: s.is_assigned()),
                    imported=names(table, lambda s: s.is_imported()), children=children)


def _local_symbols(source, language, *, parameters=None, scopes=None):
    """Read compiler binding facts for named Python functions and classes."""
    if language != "python":
        return {}
    import symtable

    try:
        module = symtable.symtable(source, "<working>", "exec")
        tables = list(module.get_children())
    except (SyntaxError, ValueError, RecursionError) as error:
        raise ValueError("cannot read Python symbol tables") from error

    def names(table):
        # A compiler may include an inlined iteration target in the
        # enclosing symbol table without binding it outside the expression.
        return frozenset(s.get_name() for s in table.get_symbols() if s.is_local()
                         and not (hasattr(s, "is_comp_iter") and s.is_comp_iter()))

    symbols = {None: names(module)}
    while tables:
        table = tables.pop()
        tables.extend(table.get_children())
        if table.get_type() in ("function", "class"):
            key = table.get_lineno(), table.get_name()
            symbols[key] = names(table)
            if scopes is not None and (facts := _child_symbols(table)):
                scopes[key] = facts
            if parameters is not None:
                parameters[key] = tuple(sorted(s.get_name() for s in table.get_symbols() if s.is_parameter()))
    return symbols


def _expression_roles(source, language, *, fields=False):
    """Read local bindings and field contexts in Python's UTF-8 byte columns."""
    spans, access = {}, {}
    if language != "python" or (not fields and "lambda" not in source and "for" not in source):
        return spans, access
    import ast

    def add(node, names):
        # One row can contain two disjoint anonymous scopes.
        for line in range(node.lineno, node.end_lineno + 1):
            start = node.col_offset if line == node.lineno else 0
            end = node.end_col_offset if line == node.end_lineno else None
            spans.setdefault(line - 1, []).append((start, end, names))

    def assigned_in(body):
        if ":=" not in source:
            return
        pending = [body]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.NamedExpr):
                yield node.target.id
            if isinstance(node, ast.Lambda):
                pending.append(node.args)  # Defaults belong to the enclosing scope.
            else:
                pending.extend(ast.iter_child_nodes(node))

    try:
        root = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError) as error:
        raise ValueError("cannot read Python expression scopes") from error
    functions = {n.func for n in ast.walk(root) if isinstance(n, ast.Call)} if fields else set()
    for node in ast.walk(root):
        if fields and isinstance(node, (ast.Attribute, ast.Subscript)):
            start = node.lineno - 1, node.col_offset
            end = node.end_lineno - 1, node.end_col_offset
            access[start, end] = (("expr_context", type(node.ctx).__name__), ("Call.func", str(node in functions)))
        elif isinstance(node, ast.Lambda):
            args = node.args
            params = [p for p in (*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg) if p]
            for p in params:
                add(p, (p.arg,))
            # Default expressions are evaluated in the surrounding scope.
            add(node.body, tuple(p.arg for p in params) + tuple(assigned_in(node.body)))
        elif isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            names = tuple(t.id for g in node.generators for t in ast.walk(g.target)
                          if isinstance(t, ast.Name) and isinstance(t.ctx, ast.Store))
            for item in (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,):
                add(item, names)
            for i, clause in enumerate(node.generators):
                add(clause.target, names)
                if i:
                    add(clause.iter, names)
                for condition in clause.ifs:
                    add(condition, names)
    return spans, access


def _intersecting(spans, start, end):
    if not spans:
        return frozenset()
    return frozenset(name for row in range(start[0], end[0] + 1) for a, b, names in spans.get(row, ())
                     if (row < end[0] or a < end[1]) and (row > start[0] or b is None or b > start[1])
                     for name in names)


def _expression_fields(row, node, offsets, spans):
    """Convert Python's byte columns to half-open ranges of terminal fields."""
    ends, pos = [], node.start_byte
    for field in row.fields:
        pos += len(row.body([field]).encode())
        ends.append(pos)
    if pos != node.end_byte:
        raise ValueError("the terminal fields do not cover the source expression")
    for line in range(node.start_point.row, node.end_point.row + 1):
        for a, b, names in spans.get(line, ()):
            start = max(node.start_byte, offsets[line] + a)
            end = min(node.end_byte, offsets[line + 1] if b is None else offsets[line] + b)
            if start < end and names:
                yield bisect_right(ends, start), bisect_left(ends, end) + 1, names


def _environment(node, symbols):
    names = frozenset()
    subject = origin = None
    if node.type == "module" and node.parent is None:
        return symbols.get(None, names), subject, origin
    while node and symbols:
        if node.type in ("function_definition", "class_definition"):
            name = node.child_by_field_name("name")
            if name:
                text = name.text.decode()
                local = symbols.get((node.start_point.row + 1, text))
                if local is not None:
                    names |= local
                    if subject is None:
                        subject = (node.type, text)
                        origin = (node.start_point.row + 1, node.start_point.column + 1)
        node = node.parent
    return names, subject, origin


def _spans(root):
    todo = [root]
    while todo:
        node = todo.pop()
        if node.child_count:
            todo.extend(reversed(node.children))
        elif node.end_byte > node.start_byte:
            yield node.start_byte, node.end_byte, node.type


def _line_groups(root):
    """Report intact named ranges and the grammar fields they occupy."""
    found, todo = {}, [(root, None)]
    while todo:
        node, field = todo.pop()
        if node.is_named and node.start_point.row == node.end_point.row:
            span = node.start_byte, node.end_byte
            if node.child_count:
                found.setdefault(node.start_point.row, []).append((*span, node.type))
            if field:
                found.setdefault(node.start_point.row, []).append((*span, (node.parent.type, field)))
        if node.child_count:
            children = node.children
            for i in reversed(range(len(children))):
                child = children[i]
                if child.is_named or child.child_count:
                    todo.append((child, node.field_name_for_child(i)))
    return found


def lines(source, language, stage="source", *, outer_names=False):
    """Expose leaves, byte gaps, ancestry and both adjacent rows to the graph.

    A complete declaration on this line has its own fields and groups.
    With outer_names, only names outside such declarations supply context.
    """
    raw, root = _tree(source, language, stage)
    symbols = _local_symbols(source, language)
    expressions, _ = _expression_roles(source, language)
    groups = _line_groups(root)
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
        reserved = frozenset()
        subject = origin = None
        if pos < limit:
            node = root.named_descendant_for_byte_range(pos, limit)
            reserved, subject, origin = _environment(node, symbols)
            # Keep the original depths of syntax kinds. Also report named
            # ancestors, including a declaration on this line, inside out.
            owners = []
            while node:
                if node.is_named:
                    context.append(node.type)
                    name = node.child_by_field_name("name")
                    local = pos <= node.start_byte and node.end_byte <= limit
                    if name and name.end_byte <= limit and not (outer_names and local):
                        owners.append((node.type, name.text.decode()))
                node = node.parent
            context.extend(owners)
        cells, boundaries = [], {pos: 0}
        while pos < limit:
            while end <= pos:
                start, end, kind = next(spans, finish)
            token, stop = ("gap", start) if pos < start else (kind, end)
            stop = min(stop, limit)
            cells.append((f"{language}/{token}", raw[pos:stop].decode("utf-8")))
            pos = stop
            boundaries[pos] = len(cells)
        parts = tuple((boundaries[a], boundaries[b], name) for a, b, name in groups.get(i, ())
                      if a in boundaries and b in boundaries and a < b)
        result.append(Line(line[:size].decode(), cells, raw[limit:offset + len(line)].decode(),
                           tuple(context), i + 1, size + 1, groups=parts, reserved=reserved, subject=subject,
                           origin=origin, enclosed=_intersecting(expressions, (i, size), (i, limit - offset))))
        offset += len(line)
    return result


def _selected(root, kind, field="", *, nested=False):
    """Named occurrences of the requested kinds in source order, outermost by default."""
    kinds = frozenset(kind.split("|"))
    todo = [(root, False)]
    while todo:
        node, selected = todo.pop()
        if selected or (not field and node.type in kinds and node.is_named):
            yield node
            if not nested:
                continue
        matches = set(node.children_by_field_name(field)) if field and node.type in kinds else ()
        todo.extend((child, child in matches) for child in reversed(node.named_children))


def _outermost(root):
    """Enumerate each named node with its outermost grammatical roles."""
    # The same occurrence can be both a named group and a parent's
    # named field. Descendants of a selected occurrence are excluded
    # for that name alone, just as for an explicit selector.
    todo = [(root, None, frozenset())]
    while todo:
        node, field, ancestors = todo.pop()
        keys = {node.type}
        if field:
            keys.add(node.parent.type + "." + field)
        yield node, keys - ancestors
        parents = ancestors | keys
        for index in reversed(range(node.named_child_count)):
            todo.append((node.named_child(index), node.field_name_for_named_child(index), parents))


def _views(source, language, stage, catalog=None, path=None):
    """Index the same outermost grammar nodes as units(), by token offset."""
    raw, root = _tree(source, language, stage)
    tokens = {(start, end): kind for start, end, kind in _spans(root)}
    points = {0, len(raw)}
    for bounds in tokens:
        points.update(bounds)
    ranges = {}
    for node, keys in _outermost(root):
        bounds = node.start_byte, node.end_byte
        for key in keys:
            if node.end_byte > node.start_byte and re.fullmatch(r"\w+(?:\.\w+)?", key, re.ASCII):
                ranges.setdefault(key + "/*", []).append(bounds)
                if catalog is not None:
                    catalog.setdefault(key + "/*", []).append((raw, node, path))
                points.update(bounds)
    # A comment can end inside a gap between grammar leaves. Keep its
    # boundary as well so every named range refers to whole fields.
    offsets = sorted(points)
    positions = {x: i for i, x in enumerate(offsets)}
    fields = [(tokens.get((a, b), "gap"), raw[a:b].decode()) for a, b in zip(offsets, offsets[1:])]
    return fields, {key: [(positions[a], positions[b]) for a, b in spans] for key, spans in ranges.items()}


def _document_views(sources, order, language, stage, catalog=None):
    # Keep both snapshots in the same order. File boundaries have no
    # grammar range. No one selected span can straddle two documents.
    fields, ranges = [], {}
    for path in order:
        fields.append(("source document", path))
        items, views = _views(sources[path], language, stage, catalog, path)
        offset = len(fields)
        fields.extend(items)
        for key, spans in views.items():
            ranges.setdefault(key, []).extend((i + offset, j + offset) for i, j in spans)
    return fields, ranges


def _member_key(language, node):
    """Decode static field labels. Never evaluate a user expression."""
    if node.type == "pair":
        key = node.child_by_field_name("key")
        if key is None:
            return None
        if language == "python" and key.type == "string":
            import ast

            try:
                text = ast.literal_eval(key.text.decode())
            except (ValueError, SyntaxError):
                return None
            return text if isinstance(text, str) else None
        if language in ("javascript", "typescript", "tsx") and key.type == "property_identifier":
            return key.text.decode()
    if node.type == "shorthand_property_identifier":
        return node.text.decode()
    if node.type in ("field_initializer", "shorthand_field_initializer"):
        key = node.child_by_field_name("field")
        if key is None and len(node.named_children) == 1:
            key, = node.named_children
        if key is not None:
            return key.text.decode().removeprefix("r#")
    return None


def _spellings(*rows):
    """Report Python identifier spellings that differ from the compiler's names."""
    import unicodedata

    pairs = {}
    for row in rows:
        for kind, text in row.fields:
            if kind.startswith("python/") and not text.isascii() and text.isidentifier():
                name = unicodedata.normalize("NFKC", text)
                if text != name:
                    pairs[text] = name
    return pairs


def _item_names(language, node):
    """Identifier spellings inside a value, including opaque expressions."""
    if language != "python":
        return ()
    import unicodedata

    found, pending = set(), [node]
    while pending:
        part = pending.pop()
        if part.type == "identifier":
            found.add(unicodedata.normalize("NFKC", part.text.decode()))
        elif part.type in ("keyword_argument", "attribute"):
            # Neither a keyword label nor the final attribute name is a
            # local read. Keep the value or the base of the attribute.
            field = "value" if part.type == "keyword_argument" else "object"
            if (value := part.child_by_field_name(field)) is not None:
                pending.append(value)
        else:
            pending.extend(part.named_children)
    return tuple(sorted(found))


def _members(node, fields, language):
    """Report the direct members in this reading, with half-open field ranges."""
    body = node.child_by_field_name("body") if node.type == "struct_expression" else node
    if body is None or body.parent is None or body.type not in ("dictionary", "object", "field_initializer_list"):
        return None
    parent = body.parent
    tag = parent.child_by_field_name("name") if parent.type == "struct_expression" else None
    owner = (language, body.type, parent.type, tag.text.decode() if tag is not None else "")
    starts, ends, pos = {}, {}, node.start_byte
    for i, (_, text) in enumerate(fields):
        if text:
            starts[pos] = i
            pos += len(text.encode())
            ends[pos] = i + 1
    keys, ranges, names = [], [], []
    for child in body.named_children:
        key = _member_key(language, child)
        if key is None or child.start_byte not in starts or child.end_byte not in ends:
            return None
        keys.append(key)
        ranges.append((starts[child.start_byte], ends[child.end_byte]))
        names.append(_item_names(language, child))
    return dict(owner=owner, keys=keys, ranges=ranges, names=names)


def _children(raw, node, chain):
    # Open only the grammar levels requested by the observer. The text
    # of every other named subtree is one opaque field in its parent.
    offset = node.start_byte
    for i, child in enumerate(node.children):
        if i or child.start_byte > offset:
            # A missing separator and a nonempty one occupy the same role.
            yield "gap", raw[offset:child.start_byte].decode(), None
        if chain and chain[0] == child.type and child.child_count:
            yield from _children(raw, child, chain[1:])
        else:
            kind = child.type
            if child.is_named and not child.is_extra:
                kind = node.type + "." + (node.field_name_for_child(i) or "item")
            yield kind, raw[child.start_byte:child.end_byte].decode(), child if child.is_named else None
        offset = child.end_byte
    if offset < node.end_byte:
        yield node.type, raw[offset:node.end_byte].decode(), None


def _separators(parts):
    """Measure the exact slices between named children and the tokens in each slice."""
    named, extras = [], []
    tokens, fragments = [[]], [[]]
    for i, (role, text, child) in enumerate(parts):
        if child is not None and not child.is_extra:
            named.append(i)
            tokens.append([])
            fragments.append([])
        else:
            fragments[-1].append(text)
            if role == "gap" and not text.strip(" \t\r\n"):
                continue
            tokens[-1].append((role, text))
            if child is not None or role == "gap":
                extras.append(i)
    return named, ([tuple(run) for run in tokens], tuple(extras)), tuple("".join(group) for group in fragments)


def _repeated_children(node):
    # A child in a repeated grammar field can be a single named
    # token. Report these whole ranges in either reading of a unit.
    children = [(child, node.field_name_for_child(i)) for i, child in enumerate(node.children) if child.is_named]
    counts = Counter(role for _, role in children if role)
    return {child for child, role in children if counts[role] > 1}


def _terminals(raw, node, indent, *, inner_instruction=False):
    # Indent only gaps that round-trip relative to the opening line.
    # Never normalise the contents of a token, even on a continuation.
    fields, starts, ends = [], {}, {}
    offset = node.start_byte
    for start, end, kind in _spans(node):
        if offset < start:
            gap = raw[offset:start].decode()
            parts = gap.split("\n")
            if (inner_instruction and len(parts) > 2 and all(part in ("", "\r") for part in parts[1:-1])
                    and parts[-1].startswith(indent)):
                # Only reindent the final line. Empty lines stay empty.
                fields.append(("relative_tail", "\n".join([*parts[:-1], parts[-1][len(indent):]])))
            elif len(parts) > 1 and all(item.startswith(indent) for item in parts[1:]):
                fields.append(("relative_gap", "\n".join([parts[0], *(p[len(indent):] for p in parts[1:])])))
            else:
                fields.append(("gap", gap))
        starts[start] = len(fields)
        fields.append((kind, raw[start:end].decode()))
        ends[end] = len(fields)
        offset = end
    if offset < node.end_byte:
        fields.append(("gap", raw[offset:node.end_byte].decode()))
    # A document node can include whitespace outside its first and
    # last token. Those bytes already have fields in this observation.
    if fields:
        starts[node.start_byte] = 0
        ends[node.end_byte] = len(fields)
    repeated = _repeated_children(node)
    groups, todo = [], [node]
    while todo:
        part = todo.pop()
        # Named extras such as comments can be siblings of a whole
        # statement. Keep their own bounds when teaching an inner phrase.
        if part.child_count or part in repeated or (inner_instruction and part.is_extra):
            if part.is_named and part.start_byte in starts and part.end_byte in ends:
                groups.append((starts[part.start_byte], ends[part.end_byte], part.type))
            todo.extend(reversed(part.children))
    return fields, tuple(groups)


def _category_ids(grammar):
    parents = {}
    for parent in grammar.supertypes:
        for child in grammar.subtypes(parent):
            parents.setdefault(child, set()).add(parent)
    return parents


def _categories(grammar):
    """The parser's immediate supertype memberships for each grammar symbol."""
    return {child: " ".join(sorted(map(grammar.node_kind_for_id, ids)))
            for child, ids in _category_ids(grammar).items()}


def _families(grammar):
    """Read all the supertype paths, including paths via other supertypes."""
    parents = _category_ids(grammar)
    families = {}
    for symbol, ids in parents.items():
        seen, pending = set(), list(ids)
        while pending:
            parent = pending.pop()
            if parent not in seen:
                seen.add(parent)
                pending.extend(parents.get(parent, ()))
        families[symbol] = tuple(sorted(map(grammar.node_kind_for_id, seen)))
    return families


def _value_kinds(parts, indices, families):
    readings = []
    for i in indices:
        node = parts[i][2]
        children = [child for child in node.children if not child.is_extra]
        readings.append((node.type, families.get(node.kind_id, ()), sum(c.is_named for c in children),
                         bool(children and not children[0].is_named), bool(children and not children[-1].is_named)))
    return tuple(readings)


def _reading(raw, node, chain, *, categories, field_names=None, inner_instruction=False, child_shapes=None):
    """Expose the same fields for a proposed view and an explicit one."""
    if chain is None:
        leading = raw[node.start_byte - node.start_point.column:node.start_byte]
        indent = leading[:len(leading) - len(leading.lstrip(b" \t"))].decode()
        fields, groups = _terminals(raw, node, indent, inner_instruction=inner_instruction)
        return fields, groups, indent
    fields, parts = [], []
    repeated = _repeated_children(node) if categories is None else set()
    for role, text, child in _children(raw, node, chain):
        if field_names is not None and child is not None:
            names = _item_names("python", child)
            if names:
                field_names.append((len(fields), names))
        if child_shapes is not None:
            child_shapes.append(None if child is None or child.is_extra else
                                ((child.start_byte, child.end_byte), _field_shape(child, node.type)))
        # Expose the precise symbol and broader structural facts.
        # The graph retains only groups shared by the demonstrations.
        if categories is not None and child is not None:
            i = len(fields)
            parts.append((i, i + 1, child.type))
            parts.append((i, i + 1, ("tree", "branch" if child.child_count else "leaf")))
            parts.append((i, i + 1, ("supertypes", categories.get(child.kind_id, "()"))))
        elif child in repeated:
            parts.append((len(fields), len(fields) + 1, child.type))
        fields.append((role, text))
    return fields, tuple(parts), ""


def units(source, language, unit, stage="source", *, typed_children=False, nested=False, memberships=False,
          separated=False, read_names=False, named_extras=False, read_shapes=False, member_shapes=False,
          _historical=None):
    """Partition a document or expose all occurrences as overlapping byte ranges."""
    if not isinstance(unit, str) or not re.fullmatch(r"\w+(?:\|\w+)*(?:\.\w+)?(?:(?:/\w+)*|/\*)", unit, re.ASCII):
        raise ValueError("supply a syntax kind, alternatives such as string|identifier or a field such as call.function")
    terminals = unit.endswith("/*")
    root_name, *chain = unit.removesuffix("/*").split("/")
    kind, _, field = root_name.partition(".")
    kinds = kind.split("|")
    grammar = ts_ingest._language(language)
    if (len(chain) > 32 or len(kinds) > 32 or len(set(kinds)) != len(kinds)
            or any(grammar.id_for_node_kind(k, True) is None for k in (*kinds, *chain))
            or (field and not grammar.field_id_for_name(field))):
        raise ValueError(f"unknown, repeated or excessive {language} syntax unit")
    raw, root = _tree(source, language, stage)
    parameters = {} if terminals and nested and named_extras else None
    scopes = {} if terminals and named_extras else None
    compiler = _compiler_source(source, root, _historical) if _historical else source
    symbols = _local_symbols(compiler, language, parameters=parameters, scopes=scopes)
    expressions, access = _expression_roles(compiler, language, fields=typed_children)
    offsets = [0, *(m.end() for m in re.finditer(b"\n", raw)), len(raw)] if terminals and expressions else []
    rows, last = [], 0
    categories = _categories(grammar) if typed_children and not terminals else None
    families = _families(grammar) if separated else None
    keys = dict(_outermost(root)) if memberships else {}
    inventories = {}
    observed = 0
    for node in _selected(root, kind, field, nested=nested):
        observed += node.end_byte - node.start_byte
        if nested and (len(rows) >= 8192 or observed > 2 * 1024 * 1024):
            raise ValueError("the nested syntax ranges exceed the observation budget")
        padding, separators, kinds = (), (), ()
        field_names = [] if read_names and language == "python" else None
        contexts, declarations, ancestor, route = [], [], node, ()
        while ancestor:
            contexts.append(ancestor.type)
            # Syntactic containment is independent of compiler binding
            # facts. Keep both the nearest and more distant names.
            if typed_children and not terminals:
                name = ancestor.child_by_field_name("name")
                if name and ancestor.child_by_field_name("body"):
                    if not declarations:
                        route = _body_route(ancestor, language, inventories, file_items=True)
                    declarations.append((ancestor.type, name.text.decode()))
            if terminals and ancestor != node:
                name = ancestor.child_by_field_name("name")
                if name and name.end_byte <= node.start_byte:
                    contexts.append(ancestor.type + " " + raw[name.start_byte:name.end_byte].decode())
            ancestor = ancestor.parent
        shapes = [] if read_shapes or (member_shapes and len(route) == 2) else None
        if separated:
            parts = list(_children(raw, node, chain))
            named, separators, padding = _separators(parts)
            kinds = _value_kinds(parts, named, families)
            fields = [parts[i][:2] for i in named]
            groups, indent = (), ""
        else:
            fields, groups, indent = _reading(raw, node, None if terminals else chain, categories=categories,
                                              field_names=field_names, inner_instruction=named_extras, child_shapes=shapes)
        cells = [(f"{language}/{unit}/{role}", text) for role, text in fields]
        contexts.extend(("outermost", "/".join((key, *chain))) for key in sorted(keys.get(node, ())))
        contexts.extend(access.get((node.start_point, node.end_point), ()))
        line, col = node.start_point
        prefix = "" if nested else raw[last:node.start_byte].decode()
        extent = (node.start_byte, node.end_byte) if nested else None
        rows.append(Line(prefix, cells, "", tuple(contexts), line + 1, col + 1,
                         indent, groups, *_environment(node, symbols), extent, padding, separators, kinds,
                         enclosed=_intersecting(expressions, node.start_point, node.end_point),
                         members=None if terminals or separated else _members(node, fields, language),
                         field_names=tuple(field_names or ()), child_shapes=tuple(shapes or ()),
                         declarations=tuple(declarations), body_route=route))
        if offsets and not separated and rows[-1].enclosed:
            spans = tuple(_expression_fields(rows[-1], node, offsets, expressions))
            rows[-1] = replace(rows[-1], enclosed_spans=spans)
        if scopes and node.type == "function_definition" and rows[-1].origin:
            key = rows[-1].origin[0], rows[-1].subject[1]
            rows[-1] = replace(rows[-1], child_scope=scopes.get(key))
        if parameters and rows[-1].origin:
            key = rows[-1].origin[0], rows[-1].subject[1]
            rows[-1] = replace(rows[-1], local_scope=(tuple(sorted(symbols[key])), parameters[key]))
        last = node.end_byte
    if nested:
        return rows
    if rows:
        rows[-1] = replace(rows[-1], ending=raw[last:].decode())
    elif raw:
        rows.append(Line(source, [], "", (), 1, 1))
    return rows


def _outside_children(row, children):
    """Compare enclosing terminal readings with each edited child reduced to one slot."""
    offset = row.extent[0]
    slots = {offset: 0}
    for i, field in enumerate(row.fields, 1):
        offset += len(row.body([field]).encode())
        slots[offset] = i
    outside, indices, nested = [], {}, {}
    cursor = 0
    for child in children:
        start, end = child.extent
        if start not in slots or end not in slots or slots[start] < cursor or not child.groups:
            raise ValueError("a nested edit crossed a terminal boundary")
        shifted = tuple((i + slots[start], j + slots[start], role) for i, j, role in child.groups)
        nested[shifted[0]] = shifted
        for index in range(cursor, slots[start]):
            indices[index] = len(outside)
            outside.append(row.fields[index])
        indices[slots[start]] = len(outside)
        outside.append(None)
        cursor = slots[end]
    for index in range(cursor, len(row.fields)):
        indices[index] = len(outside)
        outside.append(row.fields[index])
    indices[len(row.fields)] = len(outside)
    # A single child can span its entire parent. Keep the outer groups
    # with the same bounds and skip exactly the verified descendants.
    groups, cursor = [], 0
    while cursor < len(row.groups):
        group = row.groups[cursor]
        i, j, role = group
        children = nested.pop(group, (group,))
        if (i not in indices or j not in indices or row.groups[cursor:cursor + len(children)] != children):
            raise ValueError("a nested edit changed the enclosing syntax")
        groups.append((indices[i], indices[j], role))
        cursor += len(children)
    if nested:
        raise ValueError("a nested edit lost its enclosing syntax")
    return outside, groups


def _read_removal(source, rows, updated, checked, change, delta):
    """Verify the graph's one omitted occurrence and the two exact field ranges."""
    i, j, slot = change["index"], change["removed"], change["column"]
    left, right = change["field"]
    old = (left, right), change["original"]
    new = (left, right + delta), change["result"]
    if not (i < j < len(rows) and rows[j].context[0] == rows[i].context[0]
            and left <= rows[j].extent[0] < rows[j].extent[1] <= right
            and change["original"][1] == 1 and rows[i].child_shapes[slot] == old):
        raise ValueError("the omitted occurrence is outside the demonstrated field")
    if change["result"][1] != 0 or checked[i].child_shapes[slot:slot + 1] != (new,):
        raise ValueError("the result does not have the demonstrated field structure")
    a, b = source.encode(), updated.encode()
    if a[:left] != b[:left] or a[right:] != b[right + delta:]:
        raise ValueError("the replacement changed more than the demonstrated field")
    return left, right, delta


def _read_capture(rows, checked, i, expected):
    """Reconcile both readings of one nested edit, including the compiler's free names."""
    error = "the nested definition or its lexical scope changed unexpectedly"
    for side, records in (("before", rows), ("after", checked)):
        if i + 1 >= len(records):
            raise ValueError(error)
        parent, child = records[i:i + 2]
        scope = parent.child_scope
        if (not scope or scope != expected[side] or len(scope["children"]) != 1
                or not parent.extent[0] < child.extent[0] < child.extent[1] <= parent.extent[1]):
            raise ValueError(error)
        nested = [span for span in parent.groups[1:] if span[2] == parent.groups[0][2]]
        if len(nested) != 1 or (side == "before" and nested[0] != tuple(expected["span"])):
            raise ValueError(error)
        a, b, kind = nested[0]
        if (child.subject != (kind, scope["children"][0]["name"])
                or parent.body(parent.fields[a:b]) != child.body(child.fields)):
            raise ValueError(error)
    return i + 1


def _render_occurrences(source, rows, replacements, parse, *, within=False, removal=None, captures=None):
    """Splice disjoint byte ranges. Verify every enclosing and enclosed reading."""
    if not replacements:
        return source, rows
    raw = source.encode()
    chunks, changes, last = [], [], 0
    for i in sorted(replacements):
        start, end = rows[i].extent
        if start < last:
            raise ValueError("the proposed syntax ranges overlap")
        body = rows[i].body(replacements[i]).encode()
        chunks.extend((raw[last:start], body))
        last = end
        changes.append((start, end, len(body) - (end - start)))
    chunks.append(raw[last:])
    updated = b"".join(chunks).decode()
    checked = parse(updated)
    error = "the rendered proposal changed a syntax boundary"
    if removal is not None:
        if within or set(replacements) != {removal["index"]} or len(rows) != len(checked) + 1:
            raise ValueError(error)
        changes = [_read_removal(source, rows, updated, checked, removal, changes[0][2])]
        # Preserve old indices for every check, including the caller's
        # verification of predicted group boundaries.
        checked.insert(removal["removed"], None)
    elif len(rows) != len(checked):
        raise ValueError(f"{error}. Expected {len(rows)} occurrences of the selected named group, "
                         f"found {len(checked)}")
    revised = set()
    for i, expected in (captures or {}).items():
        if not within or i not in replacements or removal is not None:
            raise ValueError(error)
        revised.add(_read_capture(rows, checked, i, expected))
    for i, (old, new) in enumerate(zip(rows, checked, strict=True)):
        if removal is not None and i == removal["removed"]:
            continue
        start, end = old.extent
        # The parent is checked in full. Only a separately accounted
        # child may change inside it. All other nested units stay intact.
        encloses = i not in replacements and any(start <= a and b <= end for a, b, _ in changes)
        enclosed = i not in replacements and any(a <= start and end <= b for a, b, _ in changes)
        if not enclosed:
            left = start + sum(d for _, b, d in changes if b <= start)
            right = end + sum(d for _, b, d in changes if b <= end)
            if new.extent != (left, right):
                raise ValueError(error)
        if not encloses and i not in revised and new.fields != list(map(tuple, replacements.get(i, old.fields))):
            raise ValueError(error)
        if old.context != new.context:
            raise ValueError(error)
        if within and encloses:
            # The graph verifies each replacement's groups in its own
            # coordinates. Compare the rest including all its ancestors.
            inside = [j for j in sorted(replacements) if start <= rows[j].extent[0] and rows[j].extent[1] <= end]
            if (_outside_children(old, [rows[j] for j in inside]) !=
                    _outside_children(new, [checked[j] for j in inside])):
                raise ValueError(error)
        elif i not in replacements and i not in revised and old.groups != new.groups:
            raise ValueError(error)
    return updated, checked


def _chains(*roots, max_depth=32):
    """All named child paths that units() can open at any supplied occurrence."""
    seen, todo = {()}, [(node, ()) for node in roots]
    while todo:
        node, path = todo.pop()
        if len(path) < max_depth:
            for child in node.named_children:
                if child.child_count and re.fullmatch(r"\w+", child.type, re.ASCII):
                    key = path + (child.type,)
                    seen.add(key)
                    todo.append((child, key))
    return sorted(seen)


def _observe_pairs(world, view, options, catalogs, families, *, structures=False, depth=1, used=(0, 0)):
    """Supply the grammar readings requested by the graph against one shared budget."""
    samples = []
    observed, size = used
    for option in options:
        key = option["unit"]
        occurrences = [(i, catalogs[0][key][i][:2], catalogs[1][key][i][:2]) for i in option["indices"]]
        roots = [node for _, (_, a), (_, b) in occurrences for node in (a, b)]
        chains = _chains(*roots, max_depth=depth) if structures else [None]
        observed += len(chains) * len(roots)
        size += len(chains) * sum(node.end_byte - node.start_byte for node in roots)
        if observed > 2048 or size > 2 * 1024 * 1024:
            if depth > 1:
                samples = []
                break
            raise ValueError("too many grammar views to compare, supply a unit")
        variants = []
        for chain in chains:
            pairs = []
            for i, old, new in occurrences:
                if chain is None:
                    a, b = (_reading(*pair, None, categories=None) for pair in (old, new))
                    pairs.append(dict(index=i, before=a[0], after=b[0], groups=a[1], result_groups=b[1],
                                      whole_document=old[1].parent is None or new[1].parent is None))
                else:
                    left, right = (list(_children(*entry, chain)) for entry in (old, new))
                    named, separators, _ = _separators(left)
                    result_named, result_separators, _ = _separators(right)
                    pairs.append(dict(index=i, before=[part[:2] for part in left], after=[part[:2] for part in right],
                                      named=named, result_named=result_named, separators=separators,
                                      result_separators=result_separators, value_kinds=_value_kinds(left, named, families)))
            if chain is None:
                samples.append(dict(unit=key, pairs=pairs, parent_field="." in key))
            else:
                unit = "/".join((key.removesuffix("/*"), *chain))
                variants.append(dict(unit=unit, depth=len(chain), opened=chain, pairs=pairs))
        if structures:
            samples.append(dict(unit=key, variants=variants))
    world.s.set_attr(view, "observations", samples)
    world.s.tick(max_steps=1024)
    return world.s.node(view)["attrs"].get("selection"), (observed, size)


def _observe_scope(world, view, scopes, catalog, families):
    """Expose just the differing addresses requested by the graph."""
    samples, size, count = [], 0, 0
    for scope in scopes:
        unit = scope["summary"]["unit"]
        chain = unit.split("/")[1:]
        rows = []
        for position in scope["positions"]:
            raw, node, path = catalog[scope["root"]][position[0]]
            size += node.end_byte - node.start_byte
            count += 1
            if size > 2 * 1024 * 1024 or count > 2048:
                raise ValueError("too many grammar views to compare, supply a unit")
            line, column = node.start_point
            point = dict(line=line + 1, column=column + 1)
            if path is not None:
                point["path"] = path
            parts = list(_children(raw, node, chain))
            named, separators, _ = _separators(parts)
            rows.append(dict(position=position, fields=[part[:2] for part in parts], point=point,
                             named=named, separators=separators, value_kinds=_value_kinds(parts, named, families)))
        samples.append(dict(unit=unit, rows=rows))
    world.s.set_attr(view, "observations", samples)
    world.s.tick(max_steps=1024)
    return world.s.node(view)["attrs"].get("selection")


def _observe_views(world, view, options, language, sources, catalogs):
    """Read the requested occurrences at each supported grammar depth."""
    material = [(s.encode(), _local_symbols(s, language)) for s in sources]

    categories = _categories(ts_ingest._language(language))
    samples = []
    for index, option in enumerate(options):
        key = option["unit"]
        name = key.removesuffix("/*")
        pair = [catalog[key][option["index"]][1] for catalog in catalogs]
        subjects = [_environment(n, m[1])[1] for n, m in zip(pair, material, strict=True)]
        for chain in [None, *_chains(*pair)]:
            if len(samples) >= 1024:
                raise ValueError("too many grammar views to compare, supply a unit")
            unit = key if chain is None else "/".join((name, *chain))
            a, b = (_reading(m[0], n, chain, categories=categories) for n, m in zip(pair, material, strict=True))
            samples.append(dict(unit=unit, index=index, before=a[0], after=b[0], groups=(a[1], b[1]),
                                terminals=int(chain is None),
                                depth=len(chain or ()), field=int("." in name),
                                subject=subjects[0], result_subject=subjects[1]))
    world.s.set_attr(view, "observations", samples)
    world.s.tick(max_steps=1024)
    return world.s.node(view)["attrs"].get("selection")


def _reported_selection(selection):
    """Keep the reader's token tuples internal to the saved graph."""
    def summary(item):
        if not item.get("separators"):
            return item
        public = dict(item, separators=True)
        public.pop("value_kinds", None)
        return public

    if contrast := selection.get("contrast"):
        return dict(selection, contrast=dict(contrast, yes=summary(contrast["yes"]), no=summary(contrast["no"])))
    return summary(selection)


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


def _site_address(site, role, multi):
    path = None
    if multi:
        if not isinstance(site, str) or ":" not in site:
            raise ValueError(f"supply PATH:LINE or PATH:LINE:BYTE for a {role} site across files")
        path, _, site = site.partition(":")
    if not isinstance(site, str) or not re.fullmatch(r"[1-9][0-9]{0,6}(:[1-9][0-9]{0,6})?", site):
        raise ValueError(f"use LINE or LINE:BYTE as the {role} site")
    line, _, column = site.partition(":")
    return path, int(line), int(column) if column else None


def _positions(current, candidates, sites, role, paths=None, *, coincident=False):
    """An explicit byte may expose several nested readings of that exact address."""
    if isinstance(sites, str) or len(sites) > 64:
        raise ValueError(f"supply up to 64 {role} sites")
    selected = set()
    for site in sites:
        path, line, column = _site_address(site, role, paths is not None)
        matches = [i for i in candidates if current[i].line == line
                   and (paths is None or paths[i] == path)
                   and (column is None or current[i].column == column)]
        if not matches or (len(matches) > 1 and not (coincident and column)) or selected.intersection(matches):
            raise ValueError(f"each {role} site must identify one distinct eligible occurrence")
        selected.update(matches)
    return sorted(selected)


def _pair_positions(current, edits, pairs, trigger, addresses):
    """Resolve the teacher's ordered coordinates without sorting a pair."""
    if len(pairs) > 32:
        raise ValueError("supply up to 32 pairs")

    def one(point):
        index, = _positions(current, edits, [point], "paired", addresses)
        return index

    linked = []
    for pair in pairs:
        if not isinstance(pair, (tuple, list)) or len(pair) != 2:
            raise ValueError("supply two changed sites in each pair")
        linked.append(tuple(map(one, pair)))
    source = None if trigger is None else one(trigger)
    points = [i for pair in linked for i in pair]
    if source is not None:
        points.append(source)
    if len(set(points)) != len(points):
        raise ValueError("use distinct changed sites for each pair and the new edit")
    return linked, source, points


def _question(world, snapshot, request_id):
    """Find a saved question on this exact source snapshot."""
    from substrate_rs import NodeID

    if type(request_id) is not int or not 0 <= request_id < 2**32:
        raise ValueError("expected a world-local edit request ID")
    request = NodeID(request_id)
    if request not in world.s.nodes("BindingRequest"):
        raise ValueError("unknown edit request in this agent")
    prior = world.s.node(request)["attrs"]
    lesson = prior.get("lesson")
    document = prior.get("document") or {}
    if (lesson is None or not world.inner.has_edge(lesson, "binding_request", request)
            or not prior.get("question")):
        raise ValueError("expected a request with an edit choice")
    if any(document.get(key) != value for key, value in snapshot.items()):
        raise ValueError("the edit question needs the same working file and contents")
    return request, lesson.value, document


def _observe_declarations(world, request, advice, sources, paths, current, inputs):
    """Supply the requested grammar views at compiler-reported definition sites."""
    locations = {}

    def read(index, unit):
        i = inputs[index]
        path = paths[i]
        key = path, unit
        if key not in locations:
            language = LANGUAGE[Path(path).suffix]
            try:
                if unit is None:
                    rows = lines(sources[path], language)
                else:
                    rows = units(sources[path], language, unit, typed_children=True, nested=True)
            except ValueError:
                # A lesson may use a different grammar.
                rows = ()
            view = locations[key] = {}
            for row in rows:
                if row.origin is not None:
                    view.setdefault(row.origin, []).append(dict(
                        unit=unit, fields=row.fields, context=row.context, groups=row.groups,
                        subject=row.subject, reserved=row.reserved))
        return locations[key].get(current[i].origin, [])

    readings = [[read(item["index"], option["unit"]) for option in item["options"]] for item in advice]
    world.s.set_attr(request, "observations", readings)
    world.s.tick(max_steps=1024)
    return world.s.node(request)["attrs"]


def _read_alternatives(world, request, path, inputs, read_proposal):
    """Read only the individual versions requested by the graph."""
    from domains import function_practice

    trial, = world.inner.neighbours(request, "checks_effect")
    experiment = world.s.node(trial)["attrs"]
    if not (plan := experiment.get("plan")):
        raise ValueError("the graph did not plan the function check")
    if plan["changes"]:
        readings = []
        for change in plan["changes"]:
            index = change["index"]
            text, _ = read_proposal(path, {inputs[index]: change["proposal"]["output"]})
            readings.append(dict(index=index, **function_practice.read_alternative(world, path, text, experiment)))
        world.s.set_attr(trial, "readings", readings)
        world.s.tick(max_steps=1024)
    result = world.s.node(request)["attrs"]
    if not result.get("effect") or not result.get("outcome"):
        raise ValueError("the graph did not finish checking the alternatives")
    return result


def preview(world, path, working, *, parent=None, lesson_id=None, lesson_ids=(), keep_lines=(),
            unit=None, teach_sites=(), target_sites=(), teach_pairs=(), follow_site=None,
            follow_keys=False, follow_rows=False, within=False, instruction=None, answer=None, observations=None, checker=None,
            scope_answer=None, omit_sites=(), heredoc=None):
    """Ingest a named working file and optional original. Return a preview only."""
    return preview_files(world, {path: working}, parents=None if parent is None else {path: parent},
                         lesson_id=lesson_id, lesson_ids=lesson_ids, keep_lines=keep_lines, unit=unit,
                         teach_sites=teach_sites, target_sites=target_sites, teach_pairs=teach_pairs,
                         follow_site=follow_site, follow_keys=follow_keys, follow_rows=follow_rows, within=within,
                         instruction=instruction, answer=answer, observations=observations, checker=checker,
                         scope_answer=scope_answer, omit_sites=omit_sites, heredoc=heredoc)


def preview_dependent(world, path, working, *, instruction, supply, lesson_id=None, target_sites=()):
    """Answer the graph's requests using in-memory versions of a single file."""
    from substrate_rs import NodeID

    binding_transfer.instruction_words(instruction)
    binding_transfer.instruction_words(supply)
    initial = preview_files(world, {path: working}, instruction=instruction, lesson_id=lesson_id,
                            target_sites=target_sites, _staged={})
    first = NodeID(initial["request_id"])
    plan = binding_transfer.compose(world, first, supply)

    def decision():
        record = world.s.node(plan)["attrs"]
        if record["pending"] or not record.get("decision"):
            raise ValueError("the graph did not finish checking the dependent edit")
        return record["decision"]

    def observe(command, text):
        staged = {}
        result = preview_files(world, {path: text}, lesson_id=command["lesson"].value,
                               instruction=" ".join(command["words"]), _staged=staged,
                               _targets=command.get("targets"))
        binding_transfer.report_step(world, plan, NodeID(result["request_id"]), result["after"])
        return result, staged[path]

    answer = decision()
    if answer["status"] == "supply":
        declaration, intermediate = observe(answer, working)
        answer = decision()
        if answer["status"] == "retry":
            retry, revised = observe(answer, intermediate)
            answer = decision()

    base = dict(request_id=plan.value, initial_request=first.value, instruction=instruction, supply=supply,
                method="dependent", given=[], kept=[], path=path, before=initial["before"])
    if answer["status"] != "preview":
        return dict(**base, status="needs_clarification", pattern=answer["status"],
                    lesson_ids=initial["lesson_ids"], questions=initial["questions"],
                    changed=[], patch="", after=initial["before"])
    document = world.s.node(first)["attrs"]["document"]
    index = answer["index"]
    use = dict(line=document["lines"][index])
    if "columns" in document:
        use["column"] = document["columns"][index]
    sites = declaration.get("changed_sites") or [dict(line=line) for line in declaration["changed"]]
    steps = [{key: r[key] for key in ("request_id", "lesson_ids", "before", "after", "instruction", "changed")}
             for r in (declaration, retry)]
    return dict(**base, status="preview", pattern="supported", steps=steps, questions=[],
                lesson_ids=declaration["lesson_ids"] + retry["lesson_ids"],
                supplied=answer["value"], subject=answer["subject"],
                changed_sites=[*sites, use], changed=sorted(set([*declaration["changed"], use["line"]])),
                after=retry["after"], patch=_patch(path, working, revised))


def source_files(sources, parents, limit):
    if not isinstance(sources, dict) or not 1 <= len(sources) <= limit:
        raise ValueError(f"supply 1 to {limit} named files")
    if parents is not None and (not isinstance(parents, dict) or sources.keys() != parents.keys()):
        raise ValueError("the working and original paths must be identical")
    files = []
    working_bytes = parent_bytes = 0
    for path, working in sources.items():
        if (not isinstance(path, str) or Path(path).suffix not in LANGUAGE
                or not re.fullmatch(r"[a-zA-Z0-9_./+-]{1,512}", path)
                or any(p.lower() in ("", ".", "..", ".git", ".ozagia") for p in path.split("/"))):
            raise ValueError("expected a supported source path")
        if not isinstance(working, str) or (parents is not None and not isinstance(parents[path], str)):
            raise ValueError("expected source text")
        raw = working.encode()
        working_bytes += len(raw)
        if parents is not None:
            parent_bytes += len(parents[path].encode())
        if max(working_bytes, parent_bytes) > MAX_BYTES:
            raise ValueError("source snapshots exceed 4 MiB")
        files.append({"path": path, "sha256": hashlib.sha256(raw).hexdigest()})
    return files


def _canonical_name(language, name):
    import unicodedata

    return unicodedata.normalize("NFKC", name) if language == "python" else name


def _body_route(node, language, inventory, *, file_items=False):
    """Read sibling counts for a named file item or a child in its body."""

    def immediate(scope):
        # A decorated declaration still contributes a spelling to its
        # surrounding namespace even if it has a different syntax path.
        for item in scope.named_children:
            for entry in (item, item.child_by_field_name("declaration"), item.child_by_field_name("definition")):
                if entry and entry.child_by_field_name("body"):
                    for name in entry.children_by_field_name("name"):
                        yield _canonical_name(language, name.text.decode())

    def facts(entry):
        name = entry.child_by_field_name("name")
        if name is None or name.type not in {"identifier", "type_identifier", "property_identifier"}:
            return ()
        scope = entry.parent
        if scope not in inventory:
            inventory[scope] = Counter(immediate(scope))
        text = name.text.decode()
        canonical = _canonical_name(language, text)
        return entry.type, text, canonical, inventory[scope][canonical]

    block = node.parent
    outer = block.parent if block else None
    if file_items and block and not outer:
        item = facts(node)
        return (item,) if item else ()
    if (not outer or not outer.parent or outer.parent.parent or outer.child_by_field_name("body") != block
            or not node.child_by_field_name("body")):
        return ()
    child, owner = facts(node), facts(outer)
    return (child, owner) if child and owner else ()


def _declared_ranges(source, language):
    """Expose all name fields, including repeated names and indirect declarations."""
    raw, root = _tree(source, language, "source revision")
    entries, stack, observed = [], [(root, None)], 0
    inventories = {}
    while stack:
        node, role = stack.pop()
        for index in reversed(range(node.named_child_count)):
            stack.append((node.named_child(index), node.field_name_for_named_child(index)))
        for child in node.children_by_field_name("name"):
            left, right = node.start_byte, node.end_byte
            observed += right - left
            outer = node.parent
            if role and outer.parent == root:
                observed += outer.end_byte - outer.start_byte - (right - left)
            if len(entries) >= 8192 or observed > 2 * 1024 * 1024:
                raise ValueError("the named syntax ranges exceed the observation budget")
            line, col = node.start_point
            name = raw[child.start_byte:child.end_byte].decode()
            entries.append(dict(name=name, canonical=_canonical_name(language, name), kind=node.type,
                                direct=node.parent == root, extent=(left, right), line=line + 1, column=col + 1,
                                sha256=hashlib.sha256(raw[left:right]).hexdigest()))
            if route := _body_route(node, language, inventories):
                entries[-1]["body_route"] = route
            if role and outer.parent == root:
                entries[-1]["container"] = (outer.type, role,
                                            hashlib.sha256(raw[outer.start_byte:left]).hexdigest(),
                                            hashlib.sha256(raw[right:outer.end_byte]).hexdigest())
    return entries


def _field_shape(child, unit):
    """Read the named syntax and the count of same-kind occurrences in this child."""
    shape = str(child)
    if len(shape) > 8192:
        return None
    return shape, sum(1 for _ in _selected(child, unit, nested=True))


def _source_scope(source, node):
    """Measure a whole file item and the full module's first compiler diagnostic."""
    item = node
    while item.parent and item.parent.parent:
        item = item.parent
    name = item.child_by_field_name("name")
    try:
        compile(source, "<historical module>", "exec", dont_inherit=True)
    except SyntaxError as error:
        problem = error.lineno or 0, error.end_lineno or error.lineno or 0
    except RecursionError as error:
        raise ValueError("cannot read the historical module") from error
    else:
        problem = None
    return dict(kind=item.type, name=name.text.decode() if name else None, error=problem,
                line=item.start_point.row + 1, column=item.start_point.column + 1, last=item.end_point.row + 1,
                extent=(item.start_byte, item.end_byte), sha256=hashlib.sha256(item.text).hexdigest())


def _compiler_source(source, root, reading):
    """Read back the graph's requested item and preserve every compiler line offset."""
    start, stop = reading["extent"]
    item = next((n for n in root.named_children if (n.start_byte, n.end_byte) == (start, stop)), None)
    if not item or _source_scope(source, item) != reading:
        raise ValueError("the historical definition changed")
    text = "\n" * item.start_point.row + item.text.decode()
    try:
        compile(text, "<historical definition>", "exec", dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError) as error:
        raise ValueError("cannot read the complete historical definition") from error
    return text


def _field_readings(source, language, selected):
    """Report named children, byte extents and Unicode offsets inside one selected declaration."""
    raw, root = _tree(source, language, "source revision")
    left, right = selected["extent"]
    node = root.named_descendant_for_byte_range(left, right)
    while node and node.type != selected["kind"]:
        node = node.parent
    body = raw[left:right]
    if (node is None or (node.start_byte, node.end_byte) != (left, right)
            or hashlib.sha256(body).hexdigest() != selected["sha256"]):
        raise ValueError("the selected declaration no longer matches its source")
    scope = _source_scope(source, node) if language == "python" else None
    text = body.decode()
    offsets = {left: 0}
    cursor = left
    for index, char in enumerate(text, 1):
        cursor += len(char.encode())
        offsets[cursor] = index
    stack, fields, measured = [node], [], 0
    while stack:
        node = stack.pop()
        stack.extend(reversed(node.named_children))
        for i, child in enumerate(node.named_children):
            key = node.field_name_for_named_child(i)
            if not key:
                continue
            a, b = node.start_byte, node.end_byte
            measured += b - a
            if measured > 2 * 1024 * 1024 or len(fields) >= 8192:
                raise ValueError("the named fields exceed the observation budget")
            line, col = node.start_point
            parent = dict(extent=(a, b), line=line + 1, column=col + 1, sha256=hashlib.sha256(raw[a:b]).hexdigest())
            fields.append(dict(context=(node.type, key, a - left, right - b), parent=parent, text=child.text.decode(),
                               start=offsets[child.start_byte], end=offsets[child.end_byte]))
    return dict(source=text, fields=fields, extent=(left, right), sha256=selected["sha256"], scope=scope)


def learn_committed(world, root, revision, path, name, instruction, *, lesson_id=None, infer_unit=False):
    """Observe one instructed change in two complete snapshots, without a checkout."""
    from domains.repository_snapshot import read_change

    if not isinstance(name, str) or not name.isprintable() or not name.strip() or len(name.encode()) > 256:
        raise ValueError("supply a declaration name of at most 256 bytes")
    if type(infer_unit) is not bool:
        raise ValueError("choose whether to identify a smaller unit")
    words = binding_transfer.instruction_words(instruction)
    parent, commit, before, after = read_change(root, revision, path)
    sources, parents = {path: after}, {path: before}
    file, = source_files(sources, parents, 1)
    language = LANGUAGE[Path(path).suffix]
    snapshot = dict(path=path, parent=parent, commit=commit,
                    before=hashlib.sha256(before.encode()).hexdigest(), after=file["sha256"])
    view = binding_transfer.compare_declarations(
        world, name, _canonical_name(language, name), _declared_ranges(before, language),
        _declared_ranges(after, language), snapshot=snapshot, instruction=words)
    selection = world.s.node(view)["attrs"].get("selection")
    if not selection:
        raise ValueError("the graph did not finish comparing declarations")
    details = {}
    if infer_unit and selection["status"] == "selected":
        details["declaration"] = selection
        readings = dict(original=_field_readings(before, language, selection["original"]),
                        revised=_field_readings(after, language, selection["revised"]))
        world.s.set_attr(view, "field_readings", readings)
        world.s.tick(max_steps=1024)
        selection = world.s.node(view)["attrs"].get("field_choice")
        if not selection:
            raise ValueError("the graph did not finish comparing fields")
    evidence = dict(**snapshot, name=name, view_id=view.value, **selection, **details)
    if selection["status"] != "selected":
        return dict(path=path, before=file["sha256"], after=file["sha256"], status="needs_clarification",
                    pattern=selection["status"], method="unit", request_id=view.value, lesson_ids=[],
                    given=[], kept=[], changed=[], questions=[], patch="", example=evidence)
    result = preview_files(world, sources, parents=parents, unit=selection["unit"], within=not infer_unit,
                           lesson_id=lesson_id, instruction=instruction, _declaration=(view, selection))
    return dict(result, example=evidence)


def _declared_unit(rows, record):
    """Read back the exact byte range and digest the graph requested."""
    found = [row for row in rows if row.extent == tuple(record["extent"])]
    if len(found) != 1:
        raise ValueError("the selected declaration no longer has one source range")
    row, = found
    if hashlib.sha256(row.render(row.fields).encode()).hexdigest() != record["sha256"]:
        raise ValueError("the selected declaration no longer matches its source")
    return found


def preview_files(world, sources, *, parents=None, lesson_id=None, lesson_ids=(), keep_lines=(),
                  unit=None, teach_sites=(), target_sites=(), teach_pairs=(), follow_site=None,
                  follow_keys=False, follow_rows=False, within=False, instruction=None, answer=None, observations=None,
                  checker=None, check_files=None, scope_answer=None, omit_sites=(), heredoc=None,
                  _staged=None, _targets=None, _sequence=None, _container=None, _word_cue=None, _declaration=None):
    """Ingest independent source snapshots as one ordered observation set."""
    limit = 16 if check_files is not None or checker is not None else MAX_PRACTICE_FILES
    if _word_cue is not None:
        limit = MAX_COMPARISON_FILES
    if omit_sites and answer is None:
        raise ValueError("omit sites only when answering a displayed group")
    files = source_files(sources, parents, limit)
    if follow_keys and (teach_pairs or follow_site is not None or lesson_id is not None or target_sites or keep_lines):
        raise ValueError("follow all keys without specifying pairs, lessons or positions")
    linked = bool(teach_pairs) or follow_site is not None or follow_keys
    recalling = follow_keys or (follow_site is not None and not teach_pairs and lesson_id is None)
    if linked:
        if parents is None or answer is not None or teach_sites or lesson_ids:
            raise ValueError("use paired changes with parents and without single teaching sites")
        if recalling and keep_lines:
            raise ValueError("name one paired lesson to correct with a protected line")
        if target_sites and follow_site is None:
            raise ValueError("supply a new edit to follow at the selected sites")
    multi = len(files) > 1
    snapshot = {"files": files} if multi else files[0]
    row_answer = (isinstance(answer, (list, tuple)) and len(answer) == 2
                  and binding_transfer.row_request(world, answer[0]) is not None)
    if follow_rows or row_answer:
        comparing = follow_rows and parents is not None and answer is None
        replying = row_answer and parents is None and not follow_rows
        if (multi or not (comparing or replying) or linked
                or instruction is not None or within or lesson_id is not None or lesson_ids or unit is not None
                or teach_sites or target_sites or keep_lines or observations is not None or scope_answer is not None
                or check_files is not None or checker is not None or omit_sites or heredoc is not None
                or _staged is not None or _targets is not None or _sequence is not None or _container is not None):
            raise ValueError("compare rows in one file with its original or answer the saved question alone")
        from domains import row_practice

        path = snapshot["path"]
        return row_practice.preview(world, sources[path], snapshot, answer=answer,
                                    parent=parents[path] if parents is not None else None)
    utterance = None
    instructed = instruction is not None
    if scope_answer is not None and (parents is None or unit != "auto" or within or instructed or _targets is not None):
        raise ValueError("a scope answer needs the same automatic comparison of working edits")
    runs = experiment = None
    if check_files is not None:
        if not callable(check_files) or checker is not None:
            raise ValueError("provide one checker for the complete set of files")
        checker = check_files if multi else lambda name, text: check_files({name: text})
    elif checker is not None and multi:
        raise ValueError("use check_files to measure a complete set of files")
    if checker is not None and (not callable(checker) or observations is not None or parents is not None
                                or linked or (target_sites and (not instructed or lesson_id is not None
                                                               or _staged is not None or _sequence is not None))
                                or (_staged is not None and _sequence is None)
                                or _targets is not None or teach_sites or len(lesson_ids) > 1
                                or not (instructed or lesson_id is not None or lesson_ids or answer is not None)):
        raise ValueError("test one saved edit lesson without supplied locations or observations")
    if observations is not None:
        if not instructed or within or parents is not None or target_sites or _targets is not None or _staged is not None:
            raise ValueError("observations need one learned instruction without supplied targets")
        if not isinstance(observations, dict) or set(observations) not in (
                {"sources", "runs"}, {"sources", "function"}):
            raise ValueError("supply source digests and either runs or a function")
        if observations["sources"] != {f["path"]: f["sha256"] for f in files}:
            raise ValueError("observations must match every working file exactly")
        if "runs" in observations:
            runs = observations["runs"]
            if not isinstance(runs, list):
                raise ValueError("supply a list of runs")
        else:
            from domains import function_practice

            if multi:
                raise ValueError("use one Python file to check the function")
            name, text = next(iter(sources.items()))
            experiment = function_practice.read_experiment(world, name, text, observations["function"])
    if instructed:
        if answer is not None or linked or lesson_ids:
            raise ValueError("teach or request one instructed edit at a time")
        if parents is not None and target_sites:
            raise ValueError("teach the instruction before selecting targets")
        binding_transfer.instruction_words(instruction)
        if parents is None and lesson_id is None:
            utterance = binding_transfer.interpret(world, instruction, checker=checker is not None)
            heard = world.s.node(utterance)["attrs"]
            if heard["status"] == "sequence":
                if (unit is not None or within or keep_lines or teach_sites or observations is not None
                        or (target_sites and checker is None)
                        or _staged is not None or _sequence is not None or _targets is not None or _container is not None):
                    raise ValueError("a learned sequence needs its own steps and locations")
                routine, = heard["routines"]
                if multi:
                    result = world.preview_file_sequence(sources, instruction=instruction, check_files=checker,
                                                         routine_id=routine.value, heredoc=heredoc, target_sites=target_sites)
                else:
                    path, = sources
                    result = world.preview_taught_edits(path, sources[path], instruction, checker=checker,
                                                        routine_id=routine.value, heredoc=heredoc, target_sites=target_sites)
                return dict(result, utterance_id=utterance.value)
            if checker is not None and target_sites:
                raise ValueError("test one saved edit lesson without supplied locations or observations")
            if heard["status"] != "selected":
                choices = sorted(n.value for n in heard.get("matches", ()))
                untouched = [dict(path=f["path"], before=f["sha256"], after=f["sha256"]) for f in files]
                metadata = {"files": untouched} if multi else untouched[0]
                if heard.get("routines"):
                    metadata["candidate_routines"] = [n.value for n in heard["routines"]]
                return dict(**metadata, status="needs_clarification", pattern=heard["status"], method="instruction",
                            request_id=utterance.value, lesson_ids=[], candidate_lessons=choices,
                            given=[], kept=[], changed=[], questions=[], patch="")
            match, = heard["matches"]
            lesson_id = match.value
    answer_to = choice = None
    if answer is not None:
        if (parents is not None or lesson_ids or lesson_id is not None or keep_lines
                or unit is not None or teach_sites or target_sites):
            raise ValueError("supply only the file and an answer")
        request_id, choice = answer
        answer_to, lesson_id, saved = _question(world, snapshot, request_id)
        prior = world.s.node(answer_to)["attrs"]["question"]
        if checker is not None and (choice != "use" or not prior.get("trial") or prior.get("new_context")
                                    or "targets" in saved or _sequence is not None):
            raise ValueError("test use on a suggested second example without selected targets")
        if prior.get("described"):
            instruction = " ".join(word for _, word in prior["instruction"])
            instructed = True
    if lesson_ids and (parents is not None or lesson_id is not None or (len(lesson_ids) > 1 and keep_lines)):
        raise ValueError("teach or correct one practice at a time")
    ids = list(lesson_ids) if lesson_id is None else [lesson_id]
    lessons = [_lesson(world, i) for i in ids]
    if len(lessons) > 16 or len(set(lessons)) != len(lessons):
        raise ValueError("choose at most sixteen distinct practices")
    if lessons:
        if any(bool(world.s.node(item)["attrs"].get("instructed")) != instructed for item in lessons):
            raise ValueError("supply an instruction only with an instructed practice")
        if any(bool(world.s.node(item)["attrs"].get("linked")) != linked for item in lessons):
            raise ValueError("use a paired lesson with paired examples or a new edit to follow")
        saved_units = {world.s.node(item)["attrs"].get("unit") for item in lessons}
        if len(saved_units) != 1 or (unit is not None and unit not in saved_units):
            raise ValueError("use the syntax unit recorded with every practice")
        unit, = saved_units

    if within and not lessons and parents is not None and unit is None:
        unit = "auto"
    if within and (linked or keep_lines or answer is not None or len(lessons) > 1
                   or (unit != "auto" and not (unit or "").endswith("/*"))
                   or (parents is None and (not lessons or teach_sites))):
        raise ValueError("look inside a unit with one terminal lesson or working examples")
    if answer_to is not None:
        within = saved.get("within", False)
        if heredoc is not None:
            raise ValueError("an answer uses the here document recorded in the question")
        heredoc = saved.get("heredoc")
    if heredoc is not None:
        heredoc = _body_spec(sources, heredoc)
        measuring = checker is not None or _staged is not None
        if unit == "auto" or observations is not None or linked or (measuring and _sequence is None):
            raise ValueError("read a literal body with ordinary lines or an explicit unit and no execution")

    view = _declaration[0] if _declaration else None
    selection = None
    if unit == "auto":
        if parents is None or answer is not None or linked or lessons or teach_sites:
            raise ValueError("choose a unit from working edits without a saved lesson, paired or partial examples")
        languages = {LANGUAGE[Path(path).suffix] for path in sources}
        if multi and (instructed or len(languages) != 1):
            raise ValueError("multiple files with auto need one language and no description")
        language, = languages
        catalogs = ({}, {})
        if multi or within:
            before, original = _document_views(parents, sources, language, "original input", catalogs[0])
            after, revised = _document_views(sources, sources, language, "working input", catalogs[1])
        else:
            path, = sources
            before, original = _views(parents[path], language, "original input", catalogs[0])
            after, revised = _views(sources[path], language, "working input", catalogs[1])
        structures = not within and not instructed
        families = _families(ts_ingest._language(language)) if structures else None
        revision = None
        if structures:
            keep_lines, target_sites = list(keep_lines), list(target_sites)
            revision = dict(working=files, original=[hashlib.sha256(parents[p].encode()).hexdigest() for p in sources],
                            keep=keep_lines, targets=target_sites)
        view = binding_transfer.compare_ranges(world, before, after, original=original, revised=revised,
                                               instruction=instruction, separate=multi, within=within,
                                               structures=structures, scope_revision=revision, scope_answer=scope_answer)
        selection = world.s.node(view)["attrs"].get("selection")
        if selection and selection["status"] == "inspect":
            if within or selection.get("structures"):
                selection, used = _observe_pairs(world, view, selection["options"], catalogs, families,
                                                 structures=selection.get("structures", False))
                if selection and selection["status"] == "inspect_children":
                    selection, _ = _observe_pairs(world, view, selection["options"], catalogs, families,
                                                  structures=True, depth=selection["depth"], used=used)
            else:
                selection = _observe_views(world, view, selection["options"], language,
                                           (parents[path], sources[path]), catalogs)
        if selection and selection["status"] == "inspect_scope":
            selection = _observe_scope(world, view, selection["scopes"], catalogs[1], families)
        if not selection or selection["status"] in {"inspect", "inspect_children", "inspect_scope"}:
            raise ValueError("the graph did not finish comparing units")
        if scope_answer is not None and not selection.get("answered"):
            raise ValueError("use one outstanding scope question with the same original and working files")
        unit = selection.get("unit")
        if unit is None:
            versions = [dict(path=f["path"], before=f["sha256"], after=f["sha256"]) for f in files]
            questions = []
            if contrast := selection.get("contrast"):
                questions.append(dict(**contrast["point"], unit_scope={s: contrast[s]["unit"] for s in ("yes", "no")}))
            return dict(**({"files": versions} if multi else versions[0]), status="needs_clarification",
                        pattern=selection["status"], method="unit",
                        selection=_reported_selection(selection), request_id=view.value, lesson_ids=[], given=[], kept=[],
                        changed=[], questions=questions, patch="")

    shared = (selection or {}).get("shared_units", [])
    separated = bool((selection or {}).get("separators"))
    for lesson in lessons:
        attrs = world.s.node(lesson)["attrs"]
        shared = sorted(set(shared).union(attrs.get("shared_units", ())))
        if lesson != lessons[0] and separated != bool(attrs.get("separators")):
            raise ValueError("use lessons with the same syntax representation")
        separated = bool(attrs.get("separators"))
    nested = bool(instructed and unit and (parents is None or _declaration))
    # An answer carries a request ID instead of the original site.
    # Remeasure the same fields for the graph's document comparison.
    single_target = ("target_fields" in saved if answer_to is not None else
                     target_sites and len(target_sites) == 1 and _staged is None)
    unlocated = ("member_fields" in saved if answer_to is not None else
                 not target_sites and _staged is None and checker is None)
    single_kind = bool(instructed and unit and not multi and not within and not heredoc
                       and re.fullmatch(r"\w+", unit, re.ASCII))
    read_shapes = single_kind and (parents is not None or single_target)
    member_shapes = single_kind and parents is None and unlocated

    edges = {}

    compiler_scope = _declaration[1].get("compiler_scope") if _declaration else None

    def split(path, text, stage, *, read_names=False, historical=None):
        language = LANGUAGE[Path(path).suffix]
        if heredoc is not None:
            marker, language = heredoc
            prefix, text, suffix, offset = _literal_body(text, marker, stage)
            if edges.setdefault(path, (prefix, suffix)) != (prefix, suffix):
                raise ValueError("the bytes outside the literal body must remain unchanged")
        elif _container is not None:
            # A host edit can move the section but cannot revise its contents.
            _, body, _, _ = _literal_body(text, _container[0], stage)
            if edges.setdefault(path, body) != body:
                raise ValueError("a host proposal changed the embedded source")
        if unit is None:
            rows = lines(text, language, stage)
        elif instructed:
            rows = units(text, language, unit, stage, typed_children=True, nested=nested, named_extras=within,
                         read_shapes=read_shapes, member_shapes=member_shapes, _historical=historical)
        else:
            rows = units(text, language, unit, stage, memberships=bool(shared), separated=separated,
                         read_names=read_names)
        return rows if heredoc is None else _place_body(rows, prefix, suffix, offset, nested)

    # Never allow a line, neighbouring context or syntax unit to
    # straddle a file boundary, even if the total count is preserved.
    paths, original, current, ranges = [], [], [], {}
    requested = world.s.node(_word_cue)["attrs"]["read_paths"] if multi and _word_cue is not None else sources
    for path, text in sources.items():
        # Unrequested files remain part of every test and render receipt.
        rows = split(path, text, "working input", read_names=parents is not None,
                     historical=compiler_scope and compiler_scope["revised"]) if path in requested else []
        old = split(path, parents[path], "original input",
                    historical=compiler_scope and compiler_scope["original"]) if parents is not None else rows
        if _declaration:
            old = _declared_unit(old, _declaration[1]["original"])
            rows = _declared_unit(rows, _declaration[1]["revised"])
        if len(old) != len(rows):
            if unit:
                raise ValueError("preserve the number of syntax units")
            raise ValueError("supply line replacements without adding or removing lines")
        ranges[path] = slice(len(current), len(current) + len(rows))
        paths.extend([path] * len(rows))
        original.extend(old)
        current.extend(rows)
    edits, inputs = [], []
    for index, (old, new) in enumerate(zip(original, current, strict=True)):
        if (old.prefix, old.ending, old.padding, old.separators) != (new.prefix, new.ending, new.padding, new.separators):
            if unit:
                raise ValueError("leave the bytes outside the selected syntax units unchanged")
            raise ValueError("keep indentation and line endings unchanged in demonstrations")
        if old.render(old.fields) != new.render(new.fields):
            if shared and old.context != new.context:
                raise ValueError("keep the surrounding roles of a shared example")
            if not old.fields or not new.fields:
                raise ValueError("supply nonempty replacements")
            edits.append(index)
        elif new.fields:
            inputs.append(index)
    if selection and (len(edits) != selection.get("examples", 1)
                      or sum(bool(row.fields or row.padding) for row in current) != selection["size"]):
        raise ValueError("the selected syntax ranges do not preserve the working examples")
    if len(edits) > 64 or (parents is not None and not edits):
        raise ValueError("supply between 1 and 64 working replacements")
    if parents is None and not lessons:
        raise ValueError("supply working edits or a saved practice")
    addresses = paths if multi else None
    if follow_keys:
        pairs, trigger, examples = [], None, edits
    elif linked:
        pairs, trigger, examples = _pair_positions(current, edits, teach_pairs, follow_site, addresses)
    else:
        examples = _positions(current, edits, teach_sites, "teaching", addresses) if teach_sites else edits
    targets = _targets
    if target_sites:
        selected = set(_positions(current, inputs, target_sites, "target", addresses, coincident=nested))
        targets = [j for j, i in enumerate(inputs) if i in selected]
    others = [i for i in edits if i not in examples]

    def address(i):
        return f"{paths[i]}:{current[i].line}" if multi else current[i].line

    def site_index(point):
        index, = _positions(current, inputs, [point], "observed", addresses)
        return inputs.index(index)

    keep = list(keep_lines)
    eligible = {address(i) for i in inputs} - {address(i) for i in edits}
    line_type = str if multi else int
    if len(keep) > 64 or any(type(i) is not line_type or i not in eligible for i in keep):
        raise ValueError("supply at most 64 nonempty unchanged lines to preserve")
    if not lessons and not recalling:
        lessons.append(binding_transfer.practice(world, ", ".join(sources), unit=unit, linked=linked,
                                                instructed=instructed))
    lesson = lessons[0] if len(lessons) == 1 else lessons or None
    if view is not None:
        world.s.add_edge(lesson, "uses_ranges", view)

    def site(index):
        path = paths[index]
        if _declaration:
            return f"{path}:{unit}:@{world.s.node(view)['attrs']['declaration']}"
        ordinal = index - ranges[path].start + 1
        if heredoc:
            path += f":{heredoc[0]}@{heredoc[1]}"
        return f"{path}:{unit}:{ordinal}" if unit else f"{path}:{ordinal}"

    def change(i):
        return original[i].fields, current[i].fields

    if linked:
        shown = [binding_transfer.observe(world, lesson, *change(i), follow=change(j),
                                          site=site(i), source=paths[i], context=original[j].context,
                                          follow_site=site(j)) for i, j in pairs]
    else:
        shown = [binding_transfer.observe(world, lesson, *change(i),
                                          members=(original[i].members, current[i].members),
                                          field_names=current[i].field_names,
                                          declarations=(original[i].declarations, current[i].declarations),
                                          routes=(original[i].body_route, current[i].body_route),
                                          compiler_scope=compiler_scope,
                                          field_shape=(original[i].child_shapes, current[i].child_shapes) if read_shapes else None,
                                          spellings=_spellings(original[i], current[i]),
                                          separators=original[i].separators, value_kinds=original[i].value_kinds,
                                          groups=original[i].groups, result_groups=current[i].groups,
                                          reserved=original[i].reserved, site=site(i), instruction=instruction,
                                          subject=original[i].subject, result_subject=current[i].subject,
                                          result_reserved=current[i].reserved,
                                          scopes=(original[i].child_scope, current[i].child_scope),
                                          source=paths[i], context=original[i].context, isolate=within) for i in examples]
    if compiler_scope:
        for example in shown:
            world.s.add_edge(example, "reads_definition", view)
    for i in inputs:
        if address(i) in keep:
            binding_transfer.keep(world, lesson, current[i].fields, site=site(i), context=current[i].context)
    if answer_to is not None:
        # A previously edited unit is evidence or an unrelated working change.
        # Neither becomes a target when the parent is no longer present.
        ids = {site(i): i for i in inputs}
        try:
            shown_sites = saved["examples"] if unit or multi or heredoc else (site(line - 1) for line in saved["given"])
            examples = [ids[key] for key in shown_sites]
            others = [ids[key] for key in saved.get("other", ())]
        except KeyError as exc:
            raise ValueError("the original examples are no longer addressable") from exc
        excluded = set(examples + others)
        inputs = [i for i in inputs if i not in excluded]
        keep = saved["kept"]
        targets = saved.get("targets")
    omit = [inputs.index(i) for i in _positions(current, inputs, omit_sites, "omitted", addresses)] if omit_sites else []
    document = {**snapshot, "given": list(dict.fromkeys(address(i) for i in examples)), "kept": keep,
                "lines": [current[i].line for i in inputs]}
    material = "\0".join(sources.values()) if instructed and parents is None else None
    if material is not None and (not material.isascii() or not instruction.isascii()):
        # Python resolves identifiers by NFKC. Measure the same words
        # in that spelling across the full input, including other files.
        import unicodedata
        words = [unicodedata.normalize("NFKC", word) for word in instruction.split()]
        document["normalized_words"] = words
        document["normalized_counts"] = binding_transfer.word_counts(
            world, unicodedata.normalize("NFKC", material), words)
    if any(not source.isascii() for source in sources.values()):
        spellings = [_spellings(current[i]) for i in inputs]
        if within or any(spellings):
            document["spellings"] = spellings
    if any(current[i].members for i in inputs):
        document["members"] = [current[i].members for i in inputs]
    if within and instructed and any(current[i].child_scope for i in inputs):
        document["child_scopes"] = [current[i].child_scope for i in inputs]
    if within and instructed and any(current[i].local_scope for i in inputs):
        document["local_scopes"] = [current[i].local_scope for i in inputs]
    if any(current[i].enclosed for i in inputs):
        document["enclosed"] = [sorted(current[i].enclosed) for i in inputs]
        if within and any(current[i].enclosed_spans for i in inputs):
            document["enclosed_spans"] = [current[i].enclosed_spans for i in inputs]
    if heredoc:
        document.update(heredoc=heredoc, examples=[site(i) for i in examples])
    if _sequence is not None:
        document["view"] = (heredoc[1] if heredoc else LANGUAGE[Path(files[0]["path"]).suffix], heredoc)
    if _staged is not None or (instructed and parents is None):
        document["origins"] = [current[i].origin for i in inputs]
    if within:
        document["within"] = True
    if multi:
        numbers = {path: i for i, path in enumerate(sources)}
        document.update(sources=[numbers[paths[i]] for i in inputs], examples=[site(i) for i in examples])
    if targets is not None:
        document["targets"] = targets
    if nested:
        document["extents"] = [current[i].extent for i in inputs]
        if any(current[i].declarations for i in inputs):
            document["declarations"] = [current[i].declarations for i in inputs]
        if any(current[i].body_route for i in inputs):
            document["body_routes"] = [current[i].body_route for i in inputs]
        if targets and read_shapes and parents is None:
            document["target_fields"] = [(j, pos, *child) for j in targets
                                         for pos, child in enumerate(current[inputs[j]].child_shapes) if child]
        elif member_shapes and "body_routes" in document:
            # Sparse inventory of fields containing further occurrences.
            # Only a positive count can describe an omitted child.
            fields = [(j, pos, *child) for j, i in enumerate(inputs) if len(current[i].body_route) == 2
                      for pos, child in enumerate(current[i].child_shapes) if child and child[1] and child[1][1]]
            if fields:
                document["member_fields"] = fields
    if others:
        document["other"] = [site(i) for i in others]
    if unit:
        document.update(unit=unit, columns=[current[i].column for i in inputs],
                        examples=[site(i) for i in examples], sites=[site(i) for i in inputs])
    if separated:
        document["separators"] = [current[i].separators for i in inputs]
        document["value_kinds"] = [current[i].value_kinds for i in inputs]
    if follow_keys:
        document["changes"] = [site(i) for i in examples]
    elif linked:
        document.update(pairs=[(site(i), site(j)) for i, j in pairs],
                        trigger=site(trigger) if trigger is not None else None)

    def read_proposal(path, replacements, removal=None, captures=None):
        span = ranges[path]
        if nested:
            changes = {i - span.start: value for i, value in replacements.items() if span.start <= i < span.stop}
            children = {i - span.start: value for i, value in (captures or {}).items() if span.start <= i < span.stop}
            return _render_occurrences(sources[path], current[span], changes, lambda text: split(path, text, "proposal"),
                                       within=within, removal=removal, captures=children)
        updated = "".join(current[i].render(replacements.get(i, current[i].fields))
                          for i in range(span.start, span.stop))
        if unit or updated != sources[path]:
            checked = split(path, updated, "proposal")
            if len(checked) != span.stop - span.start or any(
                    (shared and current[i].context != row.context) or
                    (current[i].padding, current[i].separators) != (row.padding, row.separators) or
                    (current[i].prefix, current[i].ending, list(map(tuple, replacements.get(i, current[i].fields)))) !=
                    (row.prefix, row.ending, row.fields) for i, row in enumerate(checked, span.start)):
                raise ValueError("the rendered proposal changed a syntax boundary")
            return updated, checked
        return updated, None

    def read_option(question):
        index = question["index"]
        if type(index) is not int or not 0 <= index < len(inputs):
            raise ValueError("the edit question has no matching record")
        i = inputs[index]
        path = paths[i]
        _, checked = read_proposal(path, {i: question["use"]})
        if checked is None:
            raise ValueError("the proposed example has no effect")
        row = checked[i - ranges[path].start]
        return dict(fields=row.fields, groups=row.groups, subject=row.subject, reserved=row.reserved)

    readback = None
    if choice == "use" and instructed and (prior.get("trial") or prior.get("rename")):
        readback = read_option(prior)
    if checker is not None:
        from domains import practice_checks

        experiment = dict(original=practice_checks.read_snapshot(checker, sources))
        if _sequence is not None:
            experiment["sequence"] = _sequence
        if _word_cue is not None:
            experiment["word_cue"] = _word_cue
    request = binding_transfer.request(world, lesson, (current[i].fields for i in inputs),
                                       changes=[change(i) for i in examples] if follow_keys else None, within=within,
                                       trigger=change(trigger) if linked and trigger is not None else None, unit=unit,
                                       groups=(current[i].groups for i in inputs),
                                       reserved=(current[i].reserved for i in inputs),
                                       subjects=(current[i].subject for i in inputs) if instructed else None,
                                       contexts=(current[i].context for i in inputs), document=document,
                                       introduced=shown if unit and not linked and not within and not instructed else (),
                                       instruction=instruction if parents is None else None,
                                       material=material,
                                       runs=runs, site_index=site_index, experiment=experiment,
                                       answer_to=answer_to, choice=choice, omit=omit, readback=readback)
    reply = world.s.node(request)["attrs"]
    if experiment is not None and checker is None:
        reply = _read_alternatives(world, request, files[0]["path"], inputs, read_proposal)
    if reply.get("advice"):
        reply = _observe_declarations(world, request, reply["advice"], sources, paths, current, inputs)
    if recalling:
        lessons = reply.get("selected", ())
    if answer_to is not None and not reply.get("answered"):
        if prior.get("check") and choice == "use":
            raise ValueError("this question needs the same --test-edits and original failures on the current lesson")
        if omit:
            raise ValueError("the question has changed or the omissions do not leave a valid subset of this group")
        raise ValueError("this edit question is no longer current")
    if answer_to is not None and checker is not None and not reply.get("approved_example"):
        raise ValueError("this session cannot check a confirmation. Teach the first example in a fresh session")

    required = {inputs[item["index"]]: item["result_groups"] for item in reply.get("result_groups", ())}

    def render_checked(path, replacements, boundaries, *, required_groups=required, removal=None, captures=None):
        span = ranges[path]
        updated, checked = read_proposal(path, replacements, removal, captures)
        if checked is not None:
            for i, expected in boundaries:
                if i in replacements and span.start <= i < span.stop:
                    if tuple(expected) not in checked[i - span.start].groups:
                        raise ValueError("the rendered proposal lost its named group")
            if instructed and not within and replacements:
                for i in replacements:
                    if span.start <= i < span.stop:
                        row = checked[i - span.start]
                        for group in required_groups[i]:
                            if group not in row.groups:
                                raise ValueError(
                                    f"the rendered instruction lost a demonstrated named group on line {row.line}. "
                                    "Check the supplied words or teach another example of the intended form")
            if within:
                for i, row in enumerate(checked, span.start):
                    if nested and i not in replacements:
                        continue  # already checked in the enclosing coordinates
                    groups = required_groups.get(i) if i in replacements else current[i].groups
                    if groups is None:
                        raise ValueError("the proposed replacement has no surrounding groups")
                    if row.groups != tuple(map(tuple, groups)):
                        raise ValueError("the rendered proposal changed the surrounding groups")
        return updated

    if checker is not None:
        reply, singles = practice_checks.respond(world, request, sources, paths, inputs, current, render_checked, checker)
        required.update({inputs[item["index"]]: item["result_groups"] for item in reply.get("result_groups", ())})

    def position(i):
        point = {"line": current[i].line}
        if multi:
            point["path"] = paths[i]
        if unit:
            point["column"] = current[i].column
        return point

    windows = {inputs[item["index"]]: item["window"] for item in reply.get("windows", ())}
    if within:
        required.update({i: window["groups"] for i, window in windows.items() if "groups" in window})
    changed, questions, predicted = [], [], {}
    for item in reply.get("predictions", ()):
        if item["index"] in omit or (targets is not None and item["index"] not in targets):
            raise ValueError("proposal exceeded the selected sites")
        i = inputs[item["index"]]
        changed.append(address(i))
        predicted[i] = item["output"]
    if locations := reply.get("locations"):
        prompt = {"candidates": [position(inputs[m["index"]]) for m in locations]}
        if reply.get("overlap"):
            prompt["overlap"] = True
        if possible := reply.get("possible_results"):
            prompt["possible_results"] = [position(inputs[i]) for i in possible]
        questions.append(prompt)
    question = reply.get("question")
    scope_options = None
    if question and question.get("site_sets"):
        choices = [dict(choice=g["choice"], sites=[position(inputs[j]) for j in g["covers"]])
                   for g in question["site_sets"]]
        changes, proposed, expected = [], {}, {}
        for item in question["site_items"]:
            i = inputs[item["index"]]
            proposed[i] = item["proposal"]["output"]
            expected[i] = item["proposal"]["result_groups"]
            changes.append(dict(**position(i), before=current[i].body(current[i].fields),
                                use=current[i].body(proposed[i])))
        for path in ranges:
            render_checked(path, proposed, [], required_groups=expected)
        scope_options = dict(groups=choices, changes=changes)
        if question.get("can_omit"):
            scope_options["can_omit"] = True
        if question.get("context_review"):
            scope_options["context"] = True
        if cue := question.get("cue"):
            scope_options["fixed"] = ["".join(text for _, text in fields) for fields in cue]
        if question.get("rename"):
            scope_options["rename"] = True
    elif question and (question.get("trial") or "use" not in question):
        i = inputs[question["index"]]
        labels = ("use",) if question.get("trial") else ("carry", "fixed")
        options = {key: current[i].body(question[key]) for key in labels if question.get(key) is not None}
        options["keep"] = current[i].body(current[i].fields)
        prompt = {**position(i), "options": options,
                  "covers": [position(inputs[j]) for j in question["covers"]]}
        if question.get("word"):
            for label in labels:
                render_checked(paths[i], {i: question[label]}, [])
            prompt["word"] = True
        if question.get("trial"):
            prompt["trial"] = True
            if check := question.get("check"):
                prompt.update(check_suite=check["parent"]["suite_sha256"],
                              source_owner=question["source_owner"], target_owner=question["target_owner"])
            if question.get("described"):
                read_option(question)
                prompt["described"] = True
            if fragment := question.get("fragment"):
                render_checked(paths[i], {i: question["use"]}, [])
                prompt["options"] = {"use": current[i].body(fragment["use"]),
                                     "keep": current[i].body(fragment["before"])}
                if question.get("new_context"):
                    prompt["new_context"] = True
            if part := question.get("part"):
                # The same spelling can associate differently inside a
                # larger expression. Check this before displaying a choice.
                render_checked(paths[i], {i: question["use"]}, [(i, question["boundary"])])
                label = part["group"]
                prompt["group"] = label if isinstance(label, str) else ".".join(label)
            if question.get("moved"):
                prompt["moved"] = True
        questions.append(prompt)
    if hint := reply.get("demonstration"):
        questions.append({**position(inputs[hint["index"]]), "like": position(examples[hint["example"]]),
                          "similar": hint["count"]})
    for item in reply.get("disputes", ()):
        i = inputs[item["index"]]
        claims = [{"lesson": claim["lesson"].value, "decision": claim["decision"],
                   "output": current[i].body(claim["output"]) if claim["output"] else None}
                  for claim in item["objections"]]
        questions.append({**position(i), "claims": claims})
    for item in reply.get("conflicts", ()):
        questions.append({**position(inputs[item["index"]]), "computations": item["choices"]})
    for item in reply.get("contrasts", ()):
        i = inputs[item["index"]]
        questions.append({**position(i),
                          "alternatives": [[current[i].fields[j][1] for j in group]
                                           for group in item["positions"]]})
    for item in reply.get("uncertain", ()):
        i = inputs[item["index"]]
        if "novel" in item:
            evidence = {"new_roles": item["novel"]}
        elif "roles" in item:
            evidence = {"missing_roles": item["roles"], "context": current[i].context}
            if "source_owner" in item:
                details = [dict(**position(inputs[site["index"]]), owner=site["owner"], exact=site["exact"])
                           for site in item["owner_sites"]]
                evidence.update(source_owner=item["source_owner"], target_owner=item["target_owner"],
                                owner_sites=details, covers=[position(inputs[j]) for j in item["covers"]])
        else:
            evidence = {"scope": [current[i].fields[j][1] for j in item["positions"]]}
        if question and "use" in question and question["index"] == item["index"]:
            evidence["options"] = {"use": current[i].body(question["use"]),
                                   "keep": current[i].body(current[i].fields)}
        questions.append({**position(i), "covers": [address(inputs[j]) for j in item["covers"]],
                          **evidence})
    for item in reply.get("ambiguous", ()):
        i = inputs[item["index"]]
        questions.append({**position(i), "sites": [j + 1 for j in item["positions"]]})
    needs = {item["index"]: item["missing"] for item in reply.get("needs", ())}
    advice = {item["index"]: item["options"] for item in reply.get("checked", ())}
    for item in reply.get("exceptions", ()):
        index = item["index"]
        prompt = {**position(inputs[index]), "exception": item["reasons"]}
        if "bindings" in item:
            prompt["bindings"] = item["bindings"]
        if index in needs:
            options = [dict(lesson=a["lesson"].value, words=a["words"]) for a in advice.get(index, ())]
            prompt.update(missing=needs[index]["value"], subject=needs[index]["subject"], suggestions=options)
        questions.append(prompt)
    if set(keep).intersection(changed):
        raise ValueError("the preview contradicts a protected line")
    patches, versions = [], []
    boundaries = [(inputs[item["index"]], item["boundary"]) for item in reply.get("boundaries", ())]
    removal = reply.get("nested_edit")
    if removal is not None:
        removal = {**removal, "index": inputs[removal["index"]], "removed": inputs[removal["removed"]]}
    captures = {i: w["capture"] for i, w in windows.items() if i in predicted and w.get("capture")}
    for info, path in zip(files, ranges, strict=True):
        updated = render_checked(path, predicted, boundaries, removal=removal, captures=captures)
        if _staged is not None:
            _staged[path] = updated
        patches.append(_patch(path, sources[path], updated))
        versions.append(dict(path=path, before=info["sha256"],
                             after=hashlib.sha256(updated.encode()).hexdigest()))

    patch = "".join(patches)
    if patch and (_staged is None or _sequence is not None) and world.s.node(request)["type"] == "BindingRequest":
        reply = binding_transfer.rendered(world, request, versions, hashlib.sha256(patch.encode()).hexdigest())
        if reply["outcome"] != "preview":
            unchanged = [dict(v, after=v["before"]) for v in versions]
            return dict(**({"files": unchanged} if multi else unchanged[0]),
                        status=reply["outcome"], pattern="refuted", method=reply.get("method"),
                        request_id=request.value, lesson_ids=[item.value for item in lessons],
                        given=document["given"], kept=keep, changed=[], questions=[], patch="",
                        refutations=binding_transfer.refutations(reply))
    metadata = {"files": versions} if multi else versions[0]
    if removal is not None:
        metadata["removed_occurrence"] = dict(unit=unit, **position(removal["removed"]))
    if utterance is not None:
        metadata["utterance_id"] = utterance.value
    if instructed:
        metadata.update(instruction=instruction, word_roles=reply.get("word_roles") or [])
        if basis := reply.get("output_basis"):
            metadata.update(output_basis=basis, insertions=[
                {**position(inputs[item["index"]]), **item["insertion"]} for item in reply.get("insertions", ())
            ])
    if selection:
        metadata.update(selection=_reported_selection(selection))
    if shared:
        metadata.update(shared_units=shared)
    if separated:
        metadata.update(kept_layout=True)
    if heredoc:
        metadata.update(heredoc=heredoc)
    if unit:
        metadata.update(unit=unit)
    if unit or multi:
        metadata.update(given_sites=[position(i) for i in examples], changed_sites=[position(i) for i in predicted])
    if omit:
        metadata.update(omitted_sites=[position(inputs[i]) for i in omit])
    if targets is not None:
        metadata.update(target_sites=[])
        for i in targets:
            point = position(inputs[i])
            if not metadata["target_sites"] or metadata["target_sites"][-1] != point:
                metadata["target_sites"].append(point)
    if others:
        metadata.update(other_sites=[position(i) for i in others])
    if within:
        def region(i, bounds):
            row = current[i]
            start, end = bounds["start"], bounds["end"]
            first = row.line + row.body(row.fields[:start]).count("\n")
            last = first + row.body(row.fields[start:end]).count("\n")
            return {**position(i), "first": first, "last": last}

        metadata["windows"] = [region(i, bounds) for i, bounds in windows.items()]
        if shown:
            metadata["taught_parts"] = []
            for i, node in zip(examples, shown, strict=True):
                frame = world.s.node(node)["attrs"].get("frame") or {}
                if frame.get("valid"):
                    metadata["taught_parts"].append(region(i, {
                        "start": frame["left"], "end": len(current[i].fields) - frame["right"]}))
    if follow_keys:
        metadata["links"] = [{
            "source": position(examples[link["source"]]), "reason": link["reason"],
            "sites": [position(inputs[i]) for i in link.get("sites") or ()],
            "lessons": [n.value for n in link["lessons"]],
        } for link in reply.get("links", ())]
    elif linked:
        metadata.update(teach_pairs=document["pairs"], follow_site=document["trigger"])
    if reply.get("calculations"):
        metadata["calculations"] = reply["calculations"]
    if checker is not None:
        probes = {}
        if patch and _sequence is None:
            metadata["comparison"] = binding_transfer._record_outcomes(
                world, request, experiment["original"], reply["effect"]["candidate"])
            if answer_to is not None and metadata["comparison"].get("approved_question") != answer_to.value:
                raise ValueError("the measured change has no receipt for the approved example")
            if not multi:
                metadata.update(practice_checks.callers(world, request, checker, path, updated))
            if singles and reply["effect"].get("unchanged_outcomes"):
                probes = practice_checks.contrast(world, request, document, reply["effect"], sources, singles)
        metadata["checks"] = practice_checks.describe(
            reply["effect"], experiment["original"], lambda j: position(inputs[j]), probes)
    elif effect := reply.get("effect"):
        metadata["effect"] = dict(name=experiment["name"], status=effect["status"],
                                  count=effect["count"], baseline=effect["baseline"],
                                  tested=[dict(**position(inputs[t["index"]]), **t["checks"])
                                          for t in effect["tested"]],
                                  matches=[position(inputs[i]) for i in effect["matches"]])
        if question := effect.get("question"):
            questions.append(dict(function=experiment["name"], **question))
    if finding := reply.get("finding"):
        metadata["finding"] = dict(status=finding["status"], failed=finding["failed"],
                                   sites=[position(inputs[j]) for j in finding["sites"]])
        if gap := finding.get("question"):
            questions.append(dict(**position(inputs[gap["index"]]), run=gap["run"], step=gap["step"]))
    if scope_options:
        metadata["scope_options"] = scope_options
    if reply.get("answered_indices"):
        metadata.update(answered_sites=[position(inputs[j]) for j in reply["answered_indices"]], choice=choice)
    elif reply.get("answered"):
        metadata.update(answered_site=position(inputs[reply["answered_index"]]), choice=choice)
    if reply.get("grouping"):
        metadata["grouping"] = reply["grouping"]
    if reply.get("groupings"):
        metadata["groupings"] = [{"lesson": entry["lesson"].value, **entry["selection"]}
                                 for entry in reply["groupings"]]
    return {**metadata, "status": reply.get("outcome", "pending"), "pattern": reply["status"],
            "method": reply.get("method"),
            "request_id": request.value, "lesson_ids": [item.value for item in lessons],
            "given": document["given"], "kept": keep, "changed": list(dict.fromkeys(changed)),
            "questions": questions, "patch": patch}
