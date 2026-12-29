"""Optional observation of primitive shapes at named lines in a disposable guest.

Loaded as /check.py only for an explicit conditions probe. Never call
repr, comparisons or truth hooks on an application object. Neither values
nor frames leave the callback.
"""
import json
from pathlib import Path
import runpy
import sys

base = runpy.run_path("/original.py")
Result = base["Result"]
WATCH = {(site["path"], site["line"]): site["names"] for site in json.loads(Path("/watch.json").read_bytes())}


def shape(value):
    cls = type(value)
    if value is None:
        return "none"
    if cls is bool:
        return "yes" if value else "no"
    if cls is int or cls is float:
        if value != value:
            return "other"
        return "negative" if value < 0 else "positive" if value > 0 else "zero"
    if cls is str or cls is bytes or cls is list or cls is tuple or cls is dict or cls is set or cls is frozenset:
        return "filled" if value else "empty"
    return "other"


def sample(local, names, line):
    shapes = [shape(local[n]) if n in local else "unbound" for n in names]
    row = dict(line=line, after=0, shapes=shapes)
    # Shape admitted only exact int and float here, excluding NaN and
    # bool. Never hash or order user-defined objects, even subclasses.
    numbers = {i: local[names[i]] for i, kind in enumerate(shapes)
               if kind in ("negative", "zero", "positive")}
    if len(numbers) > 1:
        order = {v: i for i, v in enumerate(sorted(set(numbers.values())))}
        ranks = [None] * len(names)
        for i, value in numbers.items():
            ranks[i] = order[value]
        row["ranks"] = ranks
    return row


class Trace(base["Trace"]):
    def __init__(self, root):
        super().__init__(root)
        self.events = {}
        self.pending = {}
        # The coverage monitor records only the first visit to a line.
        # Also observe transitions and repeated visits for this probe.
        if getattr(sys, "monitoring", None) is not None:
            sys.settrace(self)

    def __call__(self, frame, event, arg):
        name = frame.f_code.co_filename
        if not name.startswith(self.prefix):
            return None
        if event == "line":
            path = name[len(self.prefix):]
            line = frame.f_lineno
            self.lines.setdefault(path, set()).add(line)
            previous = self.pending.pop(id(frame), None)
            if previous is not None:
                previous["after"] = line
            names = WATCH.get((path, line))
            if names:
                visits = self.events.setdefault(path, {}).setdefault(line, [])
                # The ninth visit indicates incomplete evidence. Keep no
                # further information about this location in this check.
                if len(visits) < 9:
                    row = sample(frame.f_locals, names, line)
                    visits.append(row)
                    self.pending[id(frame)] = row
        elif event == "return":
            line = self.returned(frame.f_code, frame.f_lasti)
            previous = self.pending.pop(id(frame), None)
            if line and previous is not None and line != previous["line"]:
                previous["after"] = line
        elif event == "exception":
            self.pending.pop(id(frame), None)
        return self

    def records(self, check):
        sys.settrace(None)
        records = super().records(check)
        for item in records:
            if lines := self.events.get(item["path"]):
                item["visits"] = [row for rows in lines.values() for row in rows]
        return records
