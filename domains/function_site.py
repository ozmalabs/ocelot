"""Lossless file locations and a graph renderer for one integer expression.

Expose a named return, an addressed condition or the readable conditions
over named inputs. The graph chooses any location and replacement.
"""
from __future__ import annotations

import ast
import builtins
from dataclasses import dataclass, replace
import dis
import hashlib
from pathlib import PurePosixPath
import re
import sys
from types import CodeType
import warnings


@dataclass(frozen=True)
class Site:
    path: str
    raw: bytes
    start: int
    end: int
    line: int
    name: str
    parameters: tuple[str, ...]
    expression: str
    column: int | None = None
    inputs: tuple[tuple[str, bool, tuple[str, ...]], ...] | None = None
    comparison: tuple[bytes, bytes, bytes] | None = None
    application: dict | None = None
    binders: tuple[str, ...] = ()

    def observation(self):
        data = dict(path=self.path, sha256=hashlib.sha256(self.raw).hexdigest(),
                    start=self.start, end=self.end, line=self.line, expression=self.expression)
        if self.column is not None:
            data["column"] = self.column
        if self.inputs is not None:
            data["inputs"] = [dict(name=n, lexical=seen, reads=list(reads)) for n, seen, reads in self.inputs]
        if self.comparison is not None:
            data["measurement"] = self.raw[self.start:self.end].decode()
        if self.application is not None:
            data["application"] = self.application
        return data

    def function(self, expression):
        if self.application is not None:
            expression = _abstract(self, expression)
        return f"def {self.name}({', '.join(self.parameters)}):\n    return {expression}\n"

    def patch(self, replacement):
        from domains.code_practice import _patch

        if not replacement:
            return ""
        return _patch(self.path, self.raw.decode(), self.updated(replacement))

    def updated(self, replacement):
        """Prepare the same source bytes for a trusted check and the final preview."""
        ast.parse(replacement, mode="eval")
        if self.comparison is not None:
            # The measured operand is opaque. Fill only two token slots
            # in the original expression and never duplicate a read.
            match = re.fullmatch(r"([a-z]\w*) (==|!=|<=|>=|<|>) (-?\d+)", replacement, re.ASCII)
            if not match or match[1] != self.parameters[0] or abs(int(match[3])) >= 2**31:
                raise ValueError("expected a single comparison of the measured input to an integer")
            prefix, gap, suffix = self.comparison
            replacement = (prefix + match[2].encode() + gap + match[3].encode() + suffix).decode()
        updated = self.raw[:self.start] + replacement.encode() + self.raw[self.end:]
        parsed = ast.parse(updated.decode("utf-8-sig"))
        if self.application is not None:
            expected = ast.dump(ast.parse(replacement, mode="eval").body)
            matches = [n for n in ast.walk(parsed) if isinstance(n, ast.expr) and n.lineno == self.line
                       and n.col_offset + 1 == self.column and ast.dump(n) == expected]
            if len(matches) != 1:
                raise ValueError("the replacement changed its expression boundary")
        elif self.column is not None:
            # The entire expression must occupy the same condition in
            # the reparsed file. Parsing the expression alone is weaker.
            guard = _condition(parsed, self.line, self.column)
            if ast.dump(guard) != ast.dump(ast.parse(f"({replacement})", mode="eval").body):
                raise ValueError("the replacement changed its condition boundary")
        return updated.decode()


@dataclass(frozen=True)
class ReturnSites:
    """Render several independent return expressions in the same byte snapshot."""
    sites: tuple[Site, ...]

    @property
    def raw(self):
        return self.sites[0].raw

    @property
    def path(self):
        return self.sites[0].path

    def updated(self, expressions):
        parts = sorted(zip(self.sites, expressions, strict=True), key=lambda p: p[0].start, reverse=True)
        raw, boundary = self.raw, len(self.raw)
        for site, expression in parts:
            if site.raw != self.raw or site.path != self.path or site.end > boundary:
                raise ValueError("expected disjoint return expressions in one source snapshot")
            raw = raw[:site.start] + expression.encode() + raw[site.end:]
            boundary = site.start
        module = ast.parse(raw.decode("utf-8-sig"))
        for site, expression in parts:
            actual = _return(module, site.name, site.parameters)
            if ast.dump(actual) != ast.dump(ast.parse(expression, mode="eval").body):
                raise ValueError("the replacement changed its return expression boundary")
        return raw.decode()


class _Bindings(ast.NodeVisitor):
    """Collect module bindings, including conditional imports and definitions."""
    def __init__(self):
        self.names = []

    def visit_FunctionDef(self, node):
        self.names.append(node.name)
        # Definitions create a local body. Their decorators, defaults,
        # annotations and base expressions can still bind module names.
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, ast.stmt):
                self.visit(child)

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.visit(node.args)

    def visit_Name(self, node):
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names.append(node.id)

    def visit_alias(self, node):
        self.names.append(node.asname or node.name.split(".")[0])

    def visit_ExceptHandler(self, node):
        self.names.append(node.name)
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        self.names.append(node.name)
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        self.names.append(node.rest)
        self.generic_visit(node)


def _application(module, site, call, layout):
    """Observe an explicitly marked call and the compiler's reads at that site."""
    if len(call.args) != len(site.parameters) or call.keywords:
        raise ValueError("mark the expression with one positional argument per parameter")
    names = _Bindings()
    names.visit(module)
    globals_ = [site.name, "tuple", "zip"]
    declarations = {n for part in ast.walk(module) if isinstance(part, ast.Global) for n in part.names}
    if hasattr(builtins, site.name) or any(n in names.names or n in declarations for n in [*globals_, "*"]):
        raise ValueError("use an undefined marker and unshadowed tuple and zip")
    arguments = []
    for arg in call.args:
        root = arg
        while isinstance(root, ast.Attribute):
            root = root.value
        text = ast.unparse(arg)
        if not isinstance(root, ast.Name) or not text.isascii() or len(text) > 256:
            raise ValueError("use local names or dotted paths of at most 256 characters")
        arguments.append(dict(text=text, root=root.id, reads=_reads(site, root.id)))
    lookups = [dict(name=k, reads=_reads(site, k)) for k in globals_]
    observed = dict(arguments=arguments, lookups=lookups)
    binders = (layout["record"],) if "record" in layout else tuple(k for k, _ in layout["fields"])
    return replace(site, application=observed, binders=binders)


def _abstract(site, text):
    """Translate concrete operand reads back to the original input vocabulary."""
    names = {a["text"]: name for a, name in zip(site.application["arguments"], site.parameters, strict=True)}

    class Reader(ast.NodeTransformer):
        def visit_Name(self, node):
            if isinstance(node.ctx, ast.Load):
                key = ast.unparse(node)
                if key in names:
                    return ast.Name(id=names[key], ctx=ast.Load())
                if key not in (*site.binders, "zip", "tuple"):
                    raise ValueError("the inline draft used an unknown operand")
            return node

        visit_Attribute = visit_Name

    return ast.unparse(Reader().visit(ast.parse(text, mode="eval").body))


def _check_expression(expr, parameters):
    allowed = (ast.Name, ast.Load, ast.Constant, ast.BinOp, ast.UnaryOp, ast.Add,
               ast.Sub, ast.Mult, ast.USub, ast.Call, ast.IfExp,
               ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.And)
    builtins = set()
    parts = list(ast.walk(expr))
    if len(parts) > 128:
        raise ValueError("supply a return expression of at most 128 syntax nodes")
    predicates = set()
    for part in parts:
        if isinstance(part, ast.IfExp):
            test = part.test
            comparisons = [test]
            if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
                predicates.add(test)
                comparisons = test.values
            if not all(isinstance(c, ast.Compare) for c in comparisons):
                raise ValueError("use explicit integer comparisons as conditions")
            predicates.update(comparisons)
        if isinstance(part, ast.Call):
            if (not isinstance(part.func, ast.Name) or part.func.id not in ("min", "max")
                    or len(part.args) < 2 or part.keywords):
                raise ValueError("only positional min and max calls are supported")
            builtins.add(part.func)
        if isinstance(part, ast.Name) and part.id not in parameters and part not in builtins:
            raise ValueError("the expression may only reference its arguments and min or max")
        if isinstance(part, ast.Constant) and (type(part.value) is not int or abs(part.value) >= 2**31):
            raise ValueError("use only integer constants of magnitude below 2**31")
        if part not in predicates and not isinstance(part, allowed):
            raise ValueError(f"unsupported expression component {type(part).__name__}")


def _conditions(module):
    for node in ast.walk(module):
        if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)):
            yield node.test
        elif isinstance(node, ast.comprehension):
            yield from node.ifs
        elif isinstance(node, ast.match_case) and node.guard is not None:
            yield node.guard


def _condition(module, line, column):
    matches = [n for n in _conditions(module) if n.lineno == line
               and (column is None or n.col_offset + 1 == column)]
    if len(matches) != 1:
        raise ValueError("identify one complete condition by starting line and optional byte column")
    return matches[0]


def _inputs(module, expr):
    """Names already read here, parameters and enclosing loop bindings."""
    names = {n.id for n in ast.walk(expr) if isinstance(n, ast.Name)}
    parents = {c: n for n in ast.walk(module) for c in ast.iter_child_nodes(n)}

    def include(target):
        names.update(n.id for n in ast.walk(target) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))

    child = expr
    while node := parents.get(child):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and child in node.body:
                args = node.args
                names.update(a.arg for a in args.posonlyargs + args.args + args.kwonlyargs)
            break
        if isinstance(node, (ast.For, ast.AsyncFor)) and child in node.body:
            include(node.target)
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            for item in node.generators:
                if item is child and expr in ast.walk(item.iter):
                    break
                include(item.target)
                if item is child:
                    break
        child = node
    return names


def _reads(site, name):
    """Read the compiler's instructions for one identifier at this byte span."""
    if sys.implementation.name != "cpython" or sys.version_info < (3, 12):
        return ()
    raw = site.raw[:site.start] + name.encode() + site.raw[site.end:]
    column = site.column - 1
    position = (site.line, site.line, column, column + len(name.encode()))
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = compile(raw.decode("utf-8-sig"), "<condition>", "exec", dont_inherit=True, optimize=0)
    except (SyntaxError, ValueError, OverflowError, RecursionError):
        return ()
    pending, instructions = [module], []
    while pending:
        code = pending.pop()
        pending.extend(c for c in code.co_consts if isinstance(c, CodeType))
        if name in code.co_varnames + code.co_names + code.co_freevars + code.co_cellvars:
            instructions.extend(i.opname for i in dis.get_instructions(code)
                                if i.argval == name and i.positions == position)
    return tuple(instructions)


def _check_condition(expr, parameters):
    if isinstance(expr, ast.Constant) and type(expr.value) is bool:
        return
    comparisons = expr.values if isinstance(expr, ast.BoolOp) and isinstance(expr.op, (ast.And, ast.Or)) else [expr]
    if len(comparisons) > 2:
        raise ValueError("use at most two comparisons")
    for test in comparisons:
        if (not isinstance(test, ast.Compare) or len(test.ops) != 1
                or not isinstance(test.ops[0], (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq))):
            raise ValueError("use a boolean literal or integer comparisons optionally joined by 'and' or 'or'")
        for part in (test.left, test.comparators[0]):
            if isinstance(part, ast.Name) and part.id in parameters:
                continue
            if isinstance(part, ast.UnaryOp) and isinstance(part.op, ast.USub):
                part = part.operand
            if not isinstance(part, ast.Constant) or type(part.value) is not int or abs(part.value) >= 2**31:
                raise ValueError("compare only the named inputs and small integer literals")


def _measure(site, expr):
    """Expose one supplied reading in place of the intact left operand."""
    if (not isinstance(expr, ast.Compare) or len(expr.ops) != 1
            or not isinstance(expr.left, (ast.Name, ast.Attribute, ast.Subscript, ast.Call))
            or not isinstance(expr.comparators[0], (ast.Constant, ast.UnaryOp))):
        raise ValueError("measure a name, attribute, lookup or call compared to one integer")
    abstract = ast.Compare(left=ast.Name(id=site.parameters[0], ctx=ast.Load()),
                           ops=expr.ops, comparators=expr.comparators)
    _check_condition(abstract, site.parameters)
    left, right = (_span(site.path, site.raw, node, site.name, site.parameters, None)
                   for node in (expr.left, expr.comparators[0]))
    operators = list(re.finditer(rb"==|!=|<=|>=|<|>", site.raw[left.end:right.start]))
    if len(operators) != 1:
        raise ValueError("expected one comparison operator")
    op, = operators
    template = (site.raw[site.start:left.end + op.start()], site.raw[left.end + op.end():right.start],
                site.raw[right.end:site.end])
    return replace(site, expression=ast.unparse(abstract), comparison=template)


def _return(module, name, parameters):
    defs = [n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == name]
    names = _Bindings()
    names.visit(module)
    if len(defs) != 1 or names.names.count(name) != 1:
        raise ValueError("name exactly one unambiguous top-level function")
    if any(n in names.names for n in ("*", "min", "max")):
        raise ValueError("use a module with unshadowed min and max and no wildcard imports")
    fn, = defs
    args = fn.args
    if (fn.decorator_list or args.defaults or args.kwonlyargs or args.vararg or args.kwarg
            or [a.arg for a in args.posonlyargs + args.args] != list(parameters)):
        raise ValueError("the undecorated function must have the exact positional parameters")
    statements = fn.body[1:] if ast.get_docstring(fn, clean=False) is not None else fn.body
    if len(statements) != 1 or not isinstance(statements[0], ast.Return) or statements[0].value is None:
        raise ValueError("the function body must consist of a single return expression")
    return statements[0].value


def _check_collection(module, expr, parameters, layout):
    # The return site must be a literal placeholder or a single
    # comprehension over the declared inputs with no other calls.
    names = _Bindings()
    names.visit(module)
    if any(name in names.names for name in ("tuple", "zip")):
        raise ValueError("collection previews require unshadowed tuple and zip")
    if isinstance(expr, (ast.Tuple, ast.List)) and not expr.elts:
        return
    mapping = "record" in layout and not layout["tuple"] and isinstance(expr, ast.DictComp)
    if "record" in layout and not layout["tuple"] and isinstance(expr, ast.Dict) and not expr.keys:
        return
    if isinstance(expr, ast.Call) and isinstance(expr.func, ast.Name) and expr.func.id == "tuple":
        if expr.keywords or len(expr.args) != 1 or not isinstance(expr.args[0], ast.GeneratorExp):
            raise ValueError("expected a single tuple generator")
        expr = expr.args[0]
    elif not mapping and not isinstance(expr, ast.ListComp):
        raise ValueError("expected an empty collection or a collection comprehension")
    if len(expr.generators) != 1 or expr.generators[0].is_async:
        raise ValueError("expected one synchronous generator")
    generator = expr.generators[0]
    source = generator.iter
    if layout["zipped"]:
        if (not isinstance(source, ast.Call) or not isinstance(source.func, ast.Name) or source.func.id != "zip"
                or source.keywords or len(source.args) != 2 or any(not isinstance(a, ast.Name) for a in source.args)
                or [a.id for a in source.args] != list(parameters[:2])):
            raise ValueError("expected zip over the two sequence parameters")
    elif not isinstance(source, ast.Name) or source.id != parameters[0]:
        raise ValueError("expected the declared row parameter")
    fields = [name for name, _ in layout["fields"]]
    record = layout.get("record")

    def field(node):
        if record is None:
            return node.id if isinstance(node, ast.Name) else None
        if (isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id == record
                and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str)):
            return node.slice.value
        return None

    target = generator.target
    binders = [record] if record else fields
    items = [target] if len(binders) == 1 else target.elts if isinstance(target, ast.Tuple) else []
    if any(not isinstance(a, ast.Name) for a in items) or [a.id for a in items] != binders:
        raise ValueError("use the declared fields and record variable")
    if mapping:
        whole = isinstance(expr.value, ast.Name) and expr.value.id == record
        if dict(layout["fields"]).get(field(expr.key)) != "text" or (not whole and field(expr.value) not in fields):
            raise ValueError("use a text key and return the record or a declared field")
    elif field(expr.elt) not in fields:
        raise ValueError("use the declared fields and return one of them")
    integers = {n for n, kind in layout["fields"] if kind == "integer"}
    scalars = parameters[2 if layout["zipped"] else 1:]

    def numeric(node):
        return field(node) in integers or (isinstance(node, ast.Name) and node.id in scalars)

    for test in generator.ifs:
        if (not isinstance(test, ast.Compare) or len(test.ops) != 1
                or not isinstance(test.ops[0], (ast.Eq, ast.NotEq, ast.Lt, ast.Gt, ast.LtE, ast.GtE))
                or any(not numeric(a) for a in [test.left, *test.comparators])):
            raise ValueError("expected comparison of integer fields or parameters")


def locate(path, working, name, parameters, *, predicate=False, target_site=None, discover=False, threshold=False,
           collection=None):
    """Address one expression or expose all readable guards over the requested vocabulary."""
    if discover and (not predicate or path is None or target_site is not None):
        raise ValueError("supply observations with a predicate and one file without a target site")
    if target_site is not None and (path is None or (not predicate and collection is None)):
        raise ValueError("select a condition or a collection marker in a file")
    if path is None and working is None:
        return None
    if threshold and (target_site is None or len(parameters) != 1 or not predicate or discover):
        raise ValueError("address one comparison for a measured integer input")
    if (not isinstance(path, str) or not path.endswith(".py") or PurePosixPath(path).is_absolute()
            or any(p.lower() in ("", ".", "..", ".git", ".ozagia") for p in path.split("/"))
            or not path.isprintable() or "\\" in path or '"' in path or not isinstance(working, str)):
        raise ValueError("provide a relative Python file name and UTF-8 working text")
    raw = working.encode()
    if len(raw) > 256 * 1024 or b"\r" in raw.replace(b"\r\n", b""):
        raise ValueError("provide at most 256 KiB with LF or CRLF line endings")
    try:
        module = ast.parse(working.removeprefix("\ufeff"))
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("cannot parse the working module") from exc
    if discover:
        rows = []
        for expr in sorted(_conditions(module), key=lambda e: (e.lineno, e.col_offset)):
            try:
                _check_condition(expr, parameters)
            except ValueError:
                continue  # Outside the input grammar, e.g. a call or a string comparison.
            if len(rows) == 128:
                raise ValueError("more than 128 readable conditions, supply an explicit site")
            names = frozenset(p.id for p in ast.walk(expr) if isinstance(p, ast.Name))
            site = _span(path, raw, expr, name, parameters, expr.col_offset + 1)
            rows.append((names, site))
        return tuple(rows)
    column = None
    if target_site is None:
        expr = _return(module, name, parameters)
    else:
        if (type(target_site) not in (int, str)
                or not re.fullmatch(r"[1-9][0-9]*(?::[1-9][0-9]*)?", str(target_site))):
            raise ValueError("give the expression position as LINE or LINE:BYTE")
        line, _, byte = str(target_site).partition(":")
        if collection is not None:
            calls = [n for n in ast.walk(module) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                     and n.func.id == name and n.lineno == int(line)
                     and (not byte or n.col_offset + 1 == int(byte))]
            if len(calls) != 1:
                raise ValueError("identify one marked call by line and optional byte column")
            call, = calls
            site = _span(path, raw, call, name, parameters, call.col_offset + 1)
            if b"#" in raw[site.start:site.end]:
                raise ValueError("a marked call cannot contain comments")
            return _application(module, site, call, collection)
        expr = _condition(module, int(line), int(byte) if byte else None)
        column = expr.col_offset + 1
    if collection is not None:
        _check_collection(module, expr, parameters, collection)
    elif not threshold:
        if predicate:
            _check_condition(expr, parameters)
        else:
            _check_expression(expr, parameters)
    site = _span(path, raw, expr, name, parameters, column)
    if b"#" in raw[site.start:site.end]:
        raise ValueError("cannot replace an expression containing comments without losing them")
    if threshold:
        return _measure(site, expr)
    if column is not None:
        lexical = _inputs(module, expr)
        existing = {p.id for p in ast.walk(expr) if isinstance(p, ast.Name)}
        site = replace(site, inputs=tuple((p, p in lexical, () if p in existing else _reads(site, p))
                                         for p in parameters))
    return site


def _span(path, raw, expr, name, parameters, column):
    lines = raw.split(b"\n")
    start = sum(len(line) + 1 for line in lines[:expr.lineno - 1]) + expr.col_offset
    end = sum(len(line) + 1 for line in lines[:expr.end_lineno - 1]) + expr.end_col_offset
    if raw.startswith(b"\xef\xbb\xbf"):
        start += 3 if expr.lineno == 1 else 0
        end += 3 if expr.end_lineno == 1 else 0
    return Site(path, raw, start, end, expr.lineno, name, tuple(parameters), ast.unparse(expr), column)


def render(world, tree):
    """Render the expanded Term via an isolated Python expression grammar."""
    from substrate import Cat, Join, Slot, Surface

    language = "python_integer_expression"
    lang = world.language(language)
    if lang is None:
        lang = world.seed_python_renderer(language=language)
        for head in ("Min", "Max"):
            template = Cat(items=(
                Surface(kind="text", payload=head.lower() + "("),
                Join(separator=Surface(kind="text", payload=", "), items=Slot(name="items")),
                Surface(kind="text", payload=")")))
            world.install_render_rule(language, head, template=template, binding_pattern=["items"])
    root = world.inner.add_term_subgraph(tree)
    return world.inner.evaluate({"type": "Render", "term": {"type": "Var", "name": "root"},
                                 "lang": {"type": "Var", "name": "render_lang"}},
                                {"root": root, "render_lang": lang})
