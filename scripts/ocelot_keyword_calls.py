"""Optional call observations for the disposable CPython suite guest."""
from collections import deque
import dis
import inspect
from pathlib import Path
import runpy
import sys
from types import FunctionType


_helpers = runpy.run_path(str(Path(__file__).with_name("ocelot_unittest.py")))
_CALLS = {dis.opmap[op] for op in ("CALL_KW", "CALL_FUNCTION_EX") if op in dis.opmap}


class Result(_helpers["Result"]):
    """Record whether each traceback was delivered as a subtest failure."""

    def addSubTest(self, test, subtest, err):
        self.trace.subtest = True
        try:
            super().addSubTest(test, subtest, err)
        finally:
            self.trace.subtest = False


def _keywords(code, offset):
    # Decode the caller's compiled tuple of literal names. Calls
    # unpacking a dictionary use another opcode and have no such tuple.
    previous = None
    for item in dis.get_instructions(code):
        if item.offset == offset:
            if (item.opname == "CALL_KW" and previous is not None and previous.opname == "LOAD_CONST"
                    and type(previous.argval) is tuple and all(type(k) is str for k in previous.argval)):
                return previous.argval, item.arg - len(previous.argval)
            break
        if item.opname != "EXTENDED_ARG":
            previous = item
    return None


class Trace(_helpers["Trace"]):
    """Join the innermost traceback to its own frame and CALL instruction."""

    tool = 3

    def __init__(self, root):
        super().__init__(root)
        self.calls = deque(maxlen=64)
        self.events = []
        self.subtest = False
        self.monitoring = sys.argv[1:2] == ["trace"] and "CALL_KW" in dis.opmap
        if self.monitoring:
            monitor = sys.monitoring
            monitor.use_tool_id(self.tool, "ocelot-call")
            monitor.register_callback(self.tool, monitor.events.CALL, self._call)
            monitor.set_events(self.tool, monitor.events.CALL)

    def _call(self, code, offset, function, arg0):
        if code.co_filename.startswith(self.prefix) and code.co_code[offset] in _CALLS:
            declaration = None
            if type(function) is FunctionType:
                target = function.__code__
                if target.co_filename.startswith(self.prefix):
                    declarations = target.co_argcount + target.co_kwonlyargcount
                    declaration = dict(
                        path=target.co_filename[len(self.prefix):], name=target.co_name,
                        qualified=target.co_qualname, line=target.co_firstlineno,
                        formal=list(target.co_varnames[:declarations]), positional=target.co_argcount,
                        positional_only=target.co_posonlyargcount, defaults=len(function.__defaults__ or ()),
                        named_defaults=sorted(function.__kwdefaults__ or ()),
                        variadic=bool(target.co_flags & (inspect.CO_VARARGS | inspect.CO_VARKEYWORDS)))
            # Keep a bounded tail in the guest. A later call at the same
            # address supersedes an earlier one, including a foreign call.
            self.calls.append((sys._getframe(1), offset, declaration))

    def traceback(self, exc):
        super().traceback(exc)
        if not self.monitoring or len(self.events) > 32:
            return
        target = None
        tb = exc[2]
        while tb.tb_next is not None:
            tb = tb.tb_next
        for frame, offset, declaration in reversed(self.calls):
            if frame is tb.tb_frame and offset == tb.tb_lasti:
                if declaration is None:
                    break
                if frame.f_code.co_code[offset] == dis.opmap.get("CALL_FUNCTION_EX"):
                    # The frame identifies the declared target. Never inspect
                    # the argument tuple or mapping, even for a literal.
                    target = dict(**declaration, error=exc[0].__name__, unpacked=True)
                elif (keys := _keywords(frame.f_code, offset)) is not None:
                    names, supplied = keys
                    target = dict(**declaration, error=exc[0].__name__, keywords=list(names), supplied=supplied)
                break
        self.events.append((self.subtest, exc[0].__name__, target))

    def records(self, check):
        if self.monitoring:
            self.monitoring = False
            monitor = sys.monitoring
            monitor.set_events(self.tool, 0)
            monitor.register_callback(self.tool, monitor.events.CALL, None)
            monitor.free_tool_id(self.tool)
        self.calls.clear()
        rows = super().records(check)
        # A truncated trace must never look like complete evidence.
        if len(self.events) > 32:
            return rows
        for path in sorted({call["path"] for _, _, call in self.events if call}):
            row = next((row for row in rows if row["path"] == path), None)
            if row is None:
                row = dict(check=check, path=path, lines=[], frames=[])
                rows.append(row)
            events = []
            for subtest, error, call in self.events:
                foreign = call is not None and call["path"] != path
                event = dict(subtest=subtest, error=error, foreign=foreign)
                if call and not foreign:
                    event["call"] = {k: v for k, v in call.items() if k != "path"}
                events.append(event)
            if len(events) == 1:
                row["call"] = events[0]["call"]
            else:
                row["events"] = events
        return rows
