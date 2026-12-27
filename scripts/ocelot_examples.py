"""Execute a fixed set of trusted function calls inside the disposable guest."""
import contextlib
import copy
import importlib
import io
import json
from pathlib import Path
import resource
import sys


def encode(value, depth=0):
    """Ordinary JSON data only. Preserve distinctions such as False vs 0."""
    if depth > 8:
        raise ValueError("nested result")
    if type(value) is list and len(value) <= 128:
        for v in value:
            encode(v, depth + 1)
    elif type(value) is dict and len(value) <= 128 and all(type(k) is str for k in value):
        for v in value.values():
            encode(v, depth + 1)
    elif value is not None and type(value) not in (str, bool):
        if type(value) is not int or not -(1 << 63) <= value < 1 << 63:
            raise ValueError("unsupported return value")
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if len(text.encode()) > 4096:
        raise ValueError("oversized result")
    return text


def run(spec, trace_calls):
    sys.path.insert(0, "/")
    from check import Trace

    sys.path.insert(0, "/src")
    module, name = spec["function"].rsplit(".", 1)
    loaded = importlib.import_module(module)
    if not Path(loaded.__file__).resolve().is_relative_to("/src"):
        raise ValueError("expected a module loaded from the snapshot")
    function = getattr(loaded, name)
    if not callable(function):
        raise ValueError("expected a callable")
    data = dict(passed=[], failed=[])
    if "questions" in spec:
        values = []
        for args in spec["questions"]:
            try:
                # A later call must not mutate an earlier observation.
                result = json.loads(encode(function(*copy.deepcopy(args))))
            except Exception:
                values.append(dict(args=args, status="unavailable"))
            else:
                values.append(dict(args=args, status="returned", value=result))
        return {**data, "predictions": values}
    data.update(traces=[], diagnostics={})
    for index, case in enumerate(spec["examples"]):
        key = f"example_{index}"
        trace = Trace(Path("/src"))
        message = None
        if trace_calls:
            sys.settrace(trace)
        try:
            result = function(*copy.deepcopy(case["args"]))
        except Exception as err:
            trace.traceback(sys.exc_info())
            message = type(err).__name__ + ": call raised"
        finally:
            sys.settrace(None)
        if not message:
            try:
                if encode(result) != encode(case["expected"]):
                    message = "AssertionError: observed a different value"
            except (ValueError, UnicodeError, RecursionError):
                message = "TypeError: expected an ordinary JSON value"
        data["failed" if message else "passed"].append(key)
        if trace_calls:
            if message:
                data["diagnostics"][key] = message
            data["traces"].extend(trace.records(key))
    return data


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CPU, (4, 5))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_FSIZE, (8 << 20, 8 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with contextlib.redirect_stdout(io.StringIO()):
        measured = run(json.loads(Path("/inputs.json").read_bytes()), sys.argv[1] == "trace")
    print(json.dumps(measured))
