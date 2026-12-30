"""Render the versions identified by the graph, retaining only source fragments for this request."""
import hashlib
from pathlib import Path

from domains import code_practice, practice_checks


def parts(pair):
    yield pair["left"]
    yield pair["right"]
    if "extra" in pair:
        yield pair["extra"]


class Versions:
    def __init__(self, source, checker):
        self.lines = source.splitlines(keepends=True)
        self.checker = checker
        self.parts = {}

    def __call__(self, path, text):
        return self.checker(path, text)

    def record(self, pin, text):
        changed = text.splitlines(keepends=True)
        start = 0
        stop, end = len(self.lines), len(changed)
        while start < min(stop, end) and self.lines[start] == changed[start]:
            start += 1
        while stop > start and end > start and self.lines[stop - 1] == changed[end - 1]:
            stop -= 1
            end -= 1
        self.parts[pin] = start, stop, changed[start:end]
        return [start, stop]

    def render(self, pair):
        lines = self.lines.copy()
        # Apply the requested source ranges from the bottom up.
        fragments = []
        for item in parts(pair):
            start, stop, replacement = self.parts[item["sha256"]]
            if item["span"] != [start, stop]:
                raise ValueError("the measured source range changed")
            fragments.append((start, stop, replacement))
        boundary = len(lines) + 1
        for start, stop, replacement in sorted(fragments, reverse=True):
            if stop > boundary or start == boundary:
                raise ValueError("the requested source ranges overlap")
            lines[start:stop] = replacement
            boundary = start
        return "".join(lines)

    def measure(self, path, pair):
        text = self.render(pair)
        code_practice._tree(text, code_practice.LANGUAGE[Path(path).suffix], "combined proposal")
        return dict(pair=pair, sha256=hashlib.sha256(text.encode()).hexdigest(),
                    report=practice_checks.read(self.checker, path, text))


def describe(attrs, command):
    def location(item):
        start, stop = item["span"]
        return dict(index=item["index"], start=start + 1, stop=stop + 1)

    def sites(pair):
        return [location(item) for item in parts(pair)]

    rows = [dict(sites=sites(r["pair"]), after=r["sha256"], failed=r["report"]["failed"])
            for key in ("joint_readings", "additional_readings") for r in attrs.get(key) or ()]
    choice = command.get("pair")
    result = dict(tested=rows, selected=sites(choice) if choice else [])
    if choice and "basis" in choice:
        result["repeat"] = dict(step=choice["repeated"], basis=list(choice["basis"]))
    return result
