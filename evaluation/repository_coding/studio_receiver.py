"""Ask the saved graph to learn where to find a receiver. Only --check executes Studio."""
import argparse
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from . import binding_transfer as study
from .guided_ozma import cli, original
from .repair.fixtures import write
from .run import environment, execute, require, unpack
from .taught_words import teach
from .two_substitutions import partial

COMMIT = "a0851648f535028d75e911abfc40c97a805d3453"
PARENT = "63d154cff56b92df0555a7bc4bde8bf38c0a1f3b"
SOURCE = "graph/gpu_desktop.py"
ASK = "change native render_bytes to render"


def lessons(varied):
    for index, (lib, old, new, receiver, arg, member) in enumerate([
        ("lib", "fetch_bytes", "fetch", "device", "frame", "view"),
        ("assets", "encode_bytes", "encode", "screen", "scene", "lens"),
    ]):
        prefix = "answer = " if varied and index else f"def draw({receiver}, {arg}):\n    return "
        args = f"({arg}, {receiver}.{member})\n"
        yield f"change {lib} {old} to {new}", prefix + f"{lib}.{old}" + args, prefix + f"{receiver}.{new}" + args


def propose(work, source, unit="auto", varied=True):
    examples = list(lessons(varied))
    original(work, {SOURCE: source, **{f"{i}.py": old for i, (_, old, _) in enumerate(examples)}})
    session, teaching = teach(work, [], unit, ".py", examples)
    args = ("--file", SOURCE, *session, "--ask-edit")
    response = cli(work, *args, ASK)
    require((work / SOURCE).read_bytes() == source.encode(), "preview modified the source")
    actual = study.apply(dict(path=SOURCE, working=source), response)
    result = dict(teaching=teaching, pattern=response["pattern"], status=response["status"],
                  changed=response["changed"], digest=response["after"])
    if response.get("questions"):
        result["questions"] = response["questions"]
    if response["patch"]:
        control = cli(work, *args, "change absent render_bytes to render")
        require(not control["patch"], "wrong receiver")
        (work / SOURCE).write_bytes(actual.encode())
        repeat = cli(work, *args, ASK)
        require(not repeat["patch"], "repeated change")
        result.update(absent=control["status"], repeat=repeat["status"])
    return actual, result


# Keep this independent of the examples and of the historical diff. The
# upstream pixel checks can also pass with a brand-new renderer per frame.
OBSERVE = """
import json
from unittest.mock import Mock
import gpu_desktop as gpu

app = object.__new__(gpu.GpuDesktop)
app.path, app.pinned, app.frames = "example", None, 0
app.label, app.photo = Mock(), Mock()
app.render = Mock(return_value=b"injected")
gpu.native.render_bytes = Mock(return_value=b"one-off")
gpu.terminal.read_snapshot = Mock()
seen = []
for revision in (1, 2, 1):
    snapshot = dict(source="lesson", revision=revision, aperture=dict(id=0, scope="base", generation=1))
    gpu.terminal.read_snapshot.return_value = snapshot
    app.camera = (float(revision), 0.25, 0.5)
    app.refresh(schedule=False)
    gpu.terminal.read_snapshot.assert_called_with(app.path, True)
    if len(seen) < 2:
        renderer, = [fn for fn in (app.render, gpu.native.render_bytes) if fn.call_count]
        renderer.assert_called_once_with(snapshot, app.camera)
        app.photo.assert_called_once_with(data=renderer.return_value, format="PPM")
        app.label.configure.assert_called_once_with(image=app.photo.return_value, text="")
        seen.append(renderer.return_value.decode())
        renderer.reset_mock()
        app.photo.reset_mock()
        app.label.reset_mock()
app.render.assert_not_called()
gpu.native.render_bytes.assert_not_called()
app.photo.assert_not_called()
if app.frames != 2 or app.image is not None or app.revision != 2:
    raise ValueError("expected two frames followed by a rejected stale snapshot")
print(json.dumps(seen))
"""


def observe(studio, versions):
    results = {}
    for name, source in versions.items():
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            graph = root / "graph"
            env = environment(root)
            unpack(studio, root, COMMIT, ["graph"])
            (root / SOURCE).write_bytes(source.encode())
            _, log = execute(graph, env, ["node", "--test", "tests/gpu-desktop.test.mjs"])
            totals = {k: int(n) for k, n in re.findall(r"(?m)^(?:ℹ |# )(tests|pass|fail|skipped) (\d+)", log)}
            require(totals.get("tests") == 4 and totals.get("fail") == 0
                    and totals["pass"] >= 1 and totals["pass"] + totals["skipped"] == 4, log[-900:])
            _, calls = execute(graph, env, ["python3", "-c", OBSERVE])
            results[name] = dict(upstream=totals, renderers=json.loads(calls))
    before, after = results["given"], results["proposed"]
    require(before["upstream"] == after["upstream"], "upstream pass or skip count changed")
    require(before["renderers"] == ["one-off"] * 2 and after["renderers"] == ["injected"] * 2,
            "refresh should use the supplied renderer")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("studio", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--check", action="store_true", help="run trusted Node, GPU and Python checks")
    args = parser.parse_args()
    parent = study.version(args.studio, PARENT, SOURCE)
    target = study.version(args.studio, COMMIT, SOURCE)
    entry = dict(id=COMMIT, parent=PARENT, path=SOURCE)
    source, scope = partial(args.studio, entry, parent, target, "python")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        actual, learned = propose(root / "auto", source)
        narrow, limited = propose(root / "names", source, unit="attribute")
        returns, similar = propose(root / "returns", source, varied=False)
    require(source == narrow == returns and limited["teaching"]["last_status"] == "unbound_output"
            and similar["questions"][0]["missing_roles"], "check the teaching controls")
    require(source != actual == target, "unexpected proposal")
    result = dict(**entry, request=ASK, scope=scope, given=study.sha(source.encode()),
                  automatic=learned, narrow=limited, returns=similar)
    if args.check:
        result["checks"] = observe(args.studio, dict(given=source, proposed=actual))
    print(write(args.report, result))


if __name__ == "__main__":
    main()
