"""Mechanical signature and call records for the comparison rules."""
import ast


def declarations(source):
    rows = []
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = node.args
            positional = args.posonlyargs + args.args
            names = [arg.arg for arg in positional + args.kwonlyargs]
            defaults = sorted(arg.arg for arg, value in zip(args.kwonlyargs, args.kw_defaults, strict=True)
                              if value is not None)
            rows.append(dict(name=node.name, line=node.lineno, decorated=bool(node.decorator_list),
                             formal=names, positional=len(positional), positional_only=len(args.posonlyargs),
                             defaults=len(args.defaults), named_defaults=defaults,
                             variadic=bool(args.vararg or args.kwarg)))
    return rows


def observation(data, length):
    """Accept only bounded metadata. Never pass argument values through."""
    def text(value):
        return isinstance(value, str) and value.isprintable() and 1 <= len(value.encode()) <= 1024

    names = ("name", "qualified", "error")
    groups = ("formal", "named_defaults")
    sizes = ("positional", "positional_only", "defaults")
    fields = {*names, *groups, *sizes, "line", "variadic"}
    if isinstance(data, dict) and data.get("unpacked") is True:
        fields.add("unpacked")
    else:
        groups += ("keywords",)
        sizes += ("supplied",)
        fields.update(("keywords", "supplied"))
    if (not isinstance(data, dict) or set(data) != fields
            or type(data["line"]) is not int or not 1 <= data["line"] <= length
            or any(not text(data[k]) for k in names)
            or any(type(data[k]) is not int or not 0 <= data[k] <= 128 for k in sizes)
            or any(not isinstance(data[k], list) or len(data[k]) > 128 or not all(map(text, data[k])) for k in groups)
            or type(data["variadic"]) is not bool):
        raise ValueError("expected the signature and names of an observed call")
    return data


def events(data, length):
    """Decode ordered observations for one method with more than one failure."""
    if not isinstance(data, list) or not 2 <= len(data) <= 32:
        raise ValueError("supply two to 32 tracebacks for a failed method")
    rows = []
    for event in data:
        required = {"error", "subtest", "foreign"}
        if (not isinstance(event, dict) or set(event) not in (required, required | {"call"})
                or type(event["subtest"]) is not bool or type(event["foreign"]) is not bool
                or not isinstance(event["error"], str) or not event["error"].isprintable()
                or not 1 <= len(event["error"].encode()) <= 1024):
            raise ValueError("expected a bounded subtest observation")
        row = dict(event)
        if "call" in row:
            call = observation(row["call"], length)
            if row["foreign"] or call["error"] != row["error"]:
                raise ValueError("inconsistent subtest observation")
        rows.append(row)
    return rows
