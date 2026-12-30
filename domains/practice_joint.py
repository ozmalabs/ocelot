"""Render the versions identified by the graph, retaining only source fragments for this request."""
from collections import Counter
import hashlib
from itertools import accumulate
from pathlib import Path

from domains import binding_transfer, code_practice, practice_checks


def parts(pair):
    if "sites" in pair:
        yield from pair["sites"]
        return
    yield pair["left"]
    yield pair["right"]
    if "extra" in pair:
        yield pair["extra"]


class Versions:
    def __init__(self, source):
        self.raw = source.encode()
        self.lines = source.splitlines(keepends=True)
        self.offsets = list(accumulate((len(line.encode()) for line in self.lines), initial=0))
        self.parts = {}

    def record(self, pin, text, extent=None):
        changed = text.splitlines(keepends=True)
        start = 0
        stop, end = len(self.lines), len(changed)
        while start < min(stop, end) and self.lines[start] == changed[start]:
            start += 1
        while stop > start and end > start and self.lines[stop - 1] == changed[end - 1]:
            stop -= 1
            end -= 1
        display = [start, stop]
        lo, hi = self.offsets[start], self.offsets[stop]
        replacement = "".join(changed[start:end]).encode()
        # Only a parser observation can supply columns. Preserve the
        # complete original unit even when just one character differs.
        if extent is not None and stop == end == start + 1 and lo <= extent[0] < extent[1] <= hi:
            a, b = extent
            left, right = self.raw[lo:a], self.raw[b:hi]
            cut = len(replacement) - len(right)
            if cut < len(left) or replacement[:len(left)] != left or replacement[cut:] != right:
                raise ValueError("the measured change crosses the recorded syntax boundary")
            display.append(a - lo)
            lo, hi, replacement = a, b, replacement[len(left):cut]
        span = [lo, hi, *display]
        self.parts[(pin, *span)] = replacement
        return span

    def render(self, pair):
        return self.splice(parts(pair))

    def splice(self, items):
        # Read all ranges against the same original byte positions.
        fragments = []
        for item in items:
            key = (item["sha256"], *item["span"])
            if key not in self.parts:
                raise ValueError("the measured source range changed")
            fragments.append((*item["span"][:2], self.parts[key]))
        boundary = len(self.raw) + 1
        result = self.raw
        for start, stop, replacement in sorted(fragments, reverse=True):
            if stop > boundary or start == boundary:
                raise ValueError("the requested source ranges overlap")
            result = result[:start] + replacement + result[stop:]
            boundary = start
        return result.decode()


def required_sites(sites, files):
    """Translate CLI addresses into the original zero-based byte coordinates."""
    if not isinstance(sites, (tuple, list)) or len(sites) > 6:
        raise ValueError("supply up to six target sites for joint checks")
    points, seen = [], {}
    for site in sites:
        path, line, column = code_practice._site_address(site, "target", len(files) > 1)
        if path is not None and path not in files:
            raise ValueError("use a supplied source path for each target site")
        columns = seen.setdefault((path, line), set())
        if column in columns or None in columns or (columns and column is None):
            raise ValueError("supply distinct target sites without repeating a whole line")
        columns.add(column)
        points.append(dict(path=path, line=line - 1, column=column - 1 if column else None))
    return points or None


def snapshot(files):
    if len(files) == 1:
        return hashlib.sha256(next(iter(files.values())).encode()).hexdigest()
    return binding_transfer._sources(practice_checks._pins(files).items())


class FileVersions:
    """Keep the path attached to every fragment, including on identical files."""

    def __init__(self, files, checker):
        self.files = files
        self.single = next(iter(files)) if len(files) == 1 else None
        self.by_path = {name: Versions(text) for name, text in files.items()}
        self.checker = checker

    def __call__(self, *args):
        return self.checker(*args)

    def record(self, name, pin, text, extent):
        return self.by_path[name].record(pin, text, extent)

    def render(self, pair):
        changes = {}
        for item in parts(pair):
            changes.setdefault(item.get("path", self.single), []).append(item)
        result = self.files.copy()
        for name, items in changes.items():
            result[name] = self.by_path[name].splice(items)
            code_practice._tree(result[name], code_practice.LANGUAGE[Path(name).suffix], "combined proposal")
        return result

    def measure(self, pair):
        files = self.render(pair)
        key = "sha256" if self.single else "sources"
        return {"pair": pair, key: snapshot(files), "report": practice_checks.read_snapshot(self.checker, files)}


def describe(attrs, command):
    # Print byte columns when several placements share a source line.
    def display(item):
        span = item["span"]
        return span[2:] if len(span) > 2 else span

    lines = Counter((p.get("path"), display(p)[0]) for step in attrs.get("history", ())
                    for p in (step.get("sample") or {}).get("tested", ()) if p.get("span"))

    def location(item):
        start, stop, *columns = display(item)
        location = dict(index=item["index"], start=start + 1, stop=stop + 1)
        if columns and lines[item.get("path"), start] > 1:
            location["column"] = columns[0] + 1
        if "step" in item:
            location["step"] = item["step"]
        if "path" in item:
            location["path"] = item["path"]
        return location

    def sites(pair):
        return [location(item) for item in parts(pair)]

    rows = [dict(sites=sites(r["pair"]), after=r.get("sources", r.get("sha256")), failed=r["report"]["failed"])
            for key in ("joint_readings", "additional_readings") for r in attrs.get(key) or ()]
    choice = command.get("pair")
    result = dict(tested=rows, selected=sites(choice) if choice else [])
    if question := attrs.get("joint_question"):
        sites = []
        for vote in question["sites"]:
            address = vote["point"]
            item = dict(line=address["line"] + 1, support=vote["support"])
            if address["path"] is not None:
                item["path"] = address["path"]
            if address["column"] is not None:
                item["column"] = address["column"] + 1
            sites.append(item)
        result["question"] = dict(total=question["total"], sites=sites)
    if questions := command.get("unchanged_outcomes"):
        result["unchanged_outcomes"] = [dict(location(q["site"]), comparisons=q["comparisons"]) for q in questions]
    if choice and "reasons" in choice:
        result["reasons"] = [dict(check=reason["check"], sites=sites(reason)) for reason in choice["reasons"]]
    if choice and "basis" in choice:
        result["repeat"] = dict(step=choice["repeated"], basis=list(choice["basis"]))
        if "persisted" in choice:
            result["repeat"]["persisted"] = list(choice["persisted"])
    return result
