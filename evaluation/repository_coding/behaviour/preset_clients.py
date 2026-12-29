"""Run two pinned client functions on controller output, with no network or host project."""
import json
from pathlib import Path
import subprocess
import tempfile

from domains.repository_checks import isolated, sha
from ..run import require
from ..transfer.inputs import version
from .presets import GUEST, REVISION, TESTS, guest
from .regions import host


JS = "web/display/tv-home/manipulation.js"
RS = "ozma-appliance-native/src/adjustment.rs"
DIGESTS = {
    JS: "915256c3dba4fbefd244720b4773314e00ebf06abe22e5491ac7a2907f0db84f",
    RS: "ed0c0689581a87ab7cdb316bcea9c85303964fdf4223bb647e494ba6be5143b4",
}
PROJECT = GUEST.partition("suite =")[0] + '''
sys.path.insert(0, "/src/controller/tests")
from test_mesh_manipulation import AdjustmentFixture, compile_example
source = AdjustmentFixture()
source.setup_adjustments()
rows = []
source.setup_link("lights", "brightness", presets=lambda seat, slot: rows)
values = []
for rows in json.load(sys.stdin):
    view = source.mesh.surface("panel")
    compile_example(view)
    content = view["definition"]["meta"]["ozma_ir"]["composition"]
    values.append(content.get("presets", {}).get("41"))
print(json.dumps(values))
'''
NODE = '''
import {readFileSync} from "node:fs";
const inputs = JSON.parse(readFileSync(0,"utf8"));
console.log(JSON.stringify(inputs.map(items => ownerPresets(items, 0, 100))));
'''
RUST = '''
fn main() {
    let cases: Vec<Value> = serde_json::from_reader(std::io::stdin()).unwrap();
    let out: Vec<_> = cases.iter().map(|rows| shortcuts(Some(rows), "brightness", 0, 100, 1)
        .into_iter().map(|(value,label)|serde_json::json!({"label":label, "value":value}))
        .collect::<Vec<_>>()).collect();
    serde_json::to_writer(std::io::stdout(), &out).unwrap();
}
'''


def readers(repo):
    sources = {k: version(repo, REVISION, k) for k in DIGESTS}
    require({k: sha(v.encode()) for k, v in sources.items()} == DIGESTS, "client sources changed")
    return sources


def vectors():
    def entry(i):
        return {"label": f"R{i}", "value": i}

    results = [[], None, {}, [{"label": "N", "value": 0}], [entry(100)]]
    for size in range(1, 10):
        for width in range(1, 35):
            results.append([dict(label="Ø" * (width - 1) + str(i), value=i) for i in range(size)])
    for value in [0, 1, 99, 100, 101, 2, -1, "1", None, False, 3.75]:
        results.append([entry(2), {"label": "B", "value": value}])
    for word in ["", None, " a", "a ", "a\nb", "a\u200bb", "R2", "瓶", "🦉" * 12, "🦉" * 13]:
        results.append([entry(2), {"label": word, "value": 7}])
    results.extend([[entry(5), bad] for bad in [1, None, [], dict(label="Z"), dict(value=4), dict(entry(4), icon="x")]])
    return results


def controller(files, tests, rows):
    run = guest({**files, TESTS: tests}, PROJECT, data=json.dumps(rows))
    require(run.returncode == 0, run.stderr[-1200:])
    result = json.loads(run.stdout)
    require(len(rows) == len(result), "incomplete controller projection")
    return result


def browser(sources, rows):
    text = sources[JS]
    start = text.index("export function ownerPresets(")
    reader = text[start:text.index("\n}", start) + 2]
    with tempfile.TemporaryDirectory() as root:
        run = subprocess.run([*isolated(root), "node", "--input-type=module", "-e", reader + NODE],
                             capture_output=True, timeout=20, input=json.dumps(rows), text=True, check=True)
        return json.loads(run.stdout)


def artifacts():
    """Use the editor's locked offline build for the serde_json dependency."""
    reply = host("cargo", "build", "--offline", "--locked", "--manifest-path", "runners/coding/Cargo.toml",
                 "--message-format=json")
    paths = set()
    libs = set()
    for row in map(json.loads, reply.splitlines()):
        for name in row.get("filenames", []):
            if name.endswith(".rlib"):
                paths.add(Path(name))
                if row["target"]["name"] == "serde_json":
                    libs.add(Path(name).name)
    require(bool(libs), "build the offline editor first")
    return paths, sorted(libs)[0]


def native(sources, rows, crates):
    text = sources[RS]
    start = text.index("const TIMER_MINUTES:")
    end = text.index("\n}", text.index("fn shortcuts(", start)) + 2
    number = text.index("fn number(")
    code = "use serde_json::Value;\n" + text[start:end] + "\n" + text[number:text.index("\n}", number) + 2] + RUST
    root = Path(host("rustc", "--print", "sysroot")).resolve(strict=True)
    paths, lib = crates
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "src", Path(tmp) / "out"
        src.mkdir()
        out.mkdir()
        (src / "read.rs").write_text(code)
        args = [*isolated(src), "--ro-bind", root, "/tools", "--bind", out, "/out",
                "--setenv", "PATH", "/tools/bin:/usr/bin", "--dir", "/crates"]
        for dep in sorted(paths):
            args.extend(["--ro-bind", dep, "/crates/" + dep.name])
        build = subprocess.run([*args, "rustc", "--edition=2021", "read.rs", "-L", "dependency=/crates",
                                "--extern", "serde_json=/crates/" + lib, "-o", "/out/read"],
                               capture_output=True, timeout=30, stdin=subprocess.DEVNULL, text=True)
        require(build.returncode == 0, build.stderr[-1400:])
        run = subprocess.run([*isolated(out), "./read"], input=json.dumps(rows), capture_output=True,
                             text=True, timeout=20, check=True)
        return json.loads(run.stdout)
