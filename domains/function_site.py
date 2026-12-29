"""Lossless file locations and a graph renderer for one integer expression.

Only the named function crosses the reader boundary. The graph decides
whether to keep it, offer a replacement or withhold a suggestion.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass
import hashlib
from pathlib import PurePosixPath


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

    def observation(self):
        return dict(path=self.path, sha256=hashlib.sha256(self.raw).hexdigest(),
                    start=self.start, end=self.end, line=self.line, expression=self.expression)

    def function(self, expression):
        return f"def {self.name}({', '.join(self.parameters)}):\n    return {expression}\n"

    def patch(self, replacement):
        from domains.code_practice import _patch

        if not replacement:
            return ""
        updated = self.raw[:self.start] + replacement.encode() + self.raw[self.end:]
        ast.parse(updated.decode("utf-8-sig"))
        return _patch(self.path, self.raw.decode(), updated.decode())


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


def locate(path, working, name, parameters):
    """Address the return value by Python's UTF-8 byte offsets."""
    if path is None and working is None:
        return None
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
    expr = statements[0].value
    _check_expression(expr, parameters)
    lines = raw.split(b"\n")
    start = sum(len(line) + 1 for line in lines[:expr.lineno - 1]) + expr.col_offset
    end = sum(len(line) + 1 for line in lines[:expr.end_lineno - 1]) + expr.end_col_offset
    if b"#" in raw[start:end]:
        raise ValueError("cannot replace an expression containing comments without losing them")
    return Site(path, raw, start, end, expr.lineno, name, tuple(parameters), ast.unparse(expr))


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
