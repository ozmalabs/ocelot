"""Check the generated Rust change in an isolated, dependency-free library."""
import argparse
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import apply, write
from ..run import require
from ..transfer.inputs import git, version

PARENT = "50f348a26ae605ca162b1dbe0598ed3c05ae80b9"
REVISION = "72851ff0beda7fd6bc20ecc1022adbd3aa0658f9"
BASE = "ozma-appliance-native/vendor/ozma-video/src/"
SOURCE = BASE + "tiles.rs"
COMMAND = "Collect up to 16 regions from changed tiles in LocalTiles.update"
FIRST = "2136d1034adb6d2ee56627bab612fd6fee71e4ca85cee326d07caaa901a1973a"
EXTRA = Path(__file__).with_name("region_checks.rs")
TESTS = "#[cfg(test)]\nmod tests {"
INCLUDE = '\n#[cfg(test)]\n#[path = "region_checks.rs"]\nmod region_checks;\n'


def host(*args):
    return subprocess.run(args, capture_output=True, text=True, timeout=20, check=True).stdout.strip()


def test_library(sources):
    """Run trusted Rust tests without Cargo downloads, project scripts or host data."""
    root = Path(host("rustc", "--print", "sysroot")).resolve(strict=True)
    with TemporaryDirectory() as tmp:
        files, target = Path(tmp) / "src", Path(tmp) / "target"
        files.mkdir()
        target.mkdir()
        for name, text in sources.items():
            require(re.fullmatch(r"[a-z_]+\.rs", name), "unexpected Rust path")
            (files / name).write_text(text)
        guest = ["bwrap", "--new-session", "--die-with-parent", "--unshare-net", "--unshare-pid",
                 "--unshare-ipc", "--clearenv", "--ro-bind", "/usr", "/usr",
                 "--ro-bind", root, "/toolchain", "--ro-bind", files, "/src",
                 "--bind", target, "/target", "--dir", "/tmp", "--dir", "/home",
                 "--dev", "/dev", "--proc", "/proc", "--setenv", "HOME", "/home",
                 "--setenv", "PATH", "/toolchain/bin:/usr/bin", "--chdir", "/src"]
        for location in ("/lib", "/lib64"):
            if Path(location).is_dir():
                guest.extend(["--ro-bind", Path(location).resolve(), location])

        def invoke(*args):
            return subprocess.run([*guest, *args], capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL, timeout=30)

        build = invoke("rustc", "--edition=2021", "--test", "lib.rs", "-o", "/target/check")
        if build.returncode:
            errors = sorted(re.findall(r"^error\[(E\d+)\]", build.stderr, re.MULTILINE))
            require(errors, "compiler or guest failed\n" + build.stderr[:800])
            return dict(errors=errors)
        run = invoke("/target/check", "--test-threads=1", "--format=pretty")
        tests = re.findall(r"^test (\S+) \.\.\. (ok|FAILED)$", run.stdout, re.MULTILINE)
        require(tests and len(set(k for k, _ in tests)) == len(tests)
                and re.search(rf"^running {len(tests)} tests?$", run.stdout, re.MULTILINE)
                and run.returncode == (101 if any(v == "FAILED" for _, v in tests) else 0),
                "unexpected test exit or incomplete Rust results\n" + (run.stderr + run.stdout)[:800])
        return dict(checks={name: status == "ok" for name, status in tests})


def generate(repo, *, command=COMMAND, expected=FIRST):
    require(git(repo, "rev-parse", REVISION + "^").strip() == PARENT, "unexpected parent")
    files = {BASE + f: version(repo, PARENT, BASE + f) for f in ("lib.rs", "live.rs", "tiles.rs")}
    subject = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    attempt = coding.discover(subject, files)
    require(attempt["status"] == "needs_clarification" and not attempt["patch"], "ticket result changed")
    answer = coding.discover(subject, files, instructions=command)
    revision, = answer["revisions"]
    updated = revision["updated"]
    require(answer["status"] == "proposed" and revision["path"] == SOURCE
            and revision["before"] == sha(files[SOURCE].encode())
            and revision["after"] == sha(updated.encode()) == expected
            and updated.split(TESTS)[1:] == files[SOURCE].split(TESTS)[1:],
            "different edit or a modified test")
    with TemporaryDirectory() as tmp:
        target = Path(tmp) / SOURCE
        target.parent.mkdir(parents=True)
        target.write_text(files[SOURCE])
        apply(Path(tmp), f"diff --git a/{SOURCE} b/{SOURCE}\n" + answer["patch"], SOURCE.split("/")[0])
        require(target.read_text() == updated, "applied patch differs from proposal")
        host("rustfmt", "--edition", "2021", "--check", target.as_posix())
    repeat = coding.propose(command, {SOURCE: updated})
    require(repeat["status"] == "already_satisfied" and not repeat["patch"], "repeat changed region plan")
    evidence = [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == "CodeTileRegions"]
    require(len(evidence) == 2 and evidence[0] == evidence[1], "selection changed on replay")
    record = dict(request=subject, initial=attempt["status"], instruction=command,
                  source_sha256=corpus_id(files), after_sha256=expected, evidence=evidence[0],
                  patch_sha256=sha(answer["patch"].encode()), repeat=repeat["status"])
    return {Path(k).name: v for k, v in files.items()}, updated, record


def compare(files, updated, tests, extra):
    def check(change, include=False):
        require(change.count(TESTS) == 1, "expected a single unit test module")
        src = {**files, "tiles.rs": change.split(TESTS)[0] + tests}
        if include:
            src["region_checks.rs"] = extra
            src["tiles.rs"] += INCLUDE
        return test_library(src)

    original = test_library(files)["checks"]
    require(len(original) == 10 and all(original.values()), "parent library failure")
    before = check(files["tiles.rs"])
    require(before == {"errors": ["E0425"] + ["E0599"] * 5}, "expected missing public API")
    public = check(updated)["checks"]
    complete = check(updated, True)["checks"]
    require(len(public) == 11 and len(complete) == 15 and all(complete.values()) and all(public.values())
            and original.keys() <= public.keys() <= complete.keys(), "candidate failure")
    controls = {}
    for name, old, broken in [
        ("skip_seed", "self.regions[0] = (0, 0, width, height);", ""),
        ("no_reset", "self.regions_len = 0;", ""),
        ("every_update_is_full", "if regions_overflow {", "if tiles != 0 {"),
        ("skip_vertical_merge", "*top + *rows == y", "false"),
        ("early_overflow", "self.regions_len == MAX_REGIONS", "self.regions_len == MAX_REGIONS - 1"),
        ("no_fallback", "if regions_overflow {", "if false {"),
        ("omit_last_run", "if !changed || x1 == end_x", "if !changed"),
    ]:
        require(updated.count(old) == 1, "mutation target changed")
        partial = updated.replace(old, broken)
        replay = coding.propose(COMMAND, {SOURCE: partial})
        require(replay["status"] == "needs_clarification" and not replay["patch"], "incomplete edit accepted")
        observed = check(partial, True)["checks"]
        require(observed.keys() == complete.keys() and not all(observed.values()), "missed region fault")
        controls[name] = dict(withheld_on_replay=True, published_failures=sum(not observed[k] for k in public),
                              extra_failures=sum(not observed[k] for k in complete.keys() - public.keys()))
    return dict(parent_checks=len(original), parent_with_new_api=before, candidate_checks=len(public),
                with_extra=len(complete), controls=controls)


def run(siblings, output):
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozma"
    files, updated, plan = generate(repo)
    reference = version(repo, REVISION, SOURCE)
    require(reference.count(TESTS) == 1, "unexpected test layout")
    tests = TESTS + reference.split(TESTS)[1]
    extra = EXTRA.read_text()
    outcomes = compare(files, updated, tests, extra)
    published = test_library({**files, "tiles.rs": reference + INCLUDE, "region_checks.rs": extra})["checks"]
    require(len(published) == outcomes["with_extra"] and engine == sha(coding._ENGINE.read_bytes()),
            "unexpected inventory or editor change")
    return write(output, dict(schema="ocelot.behaviour.regions.v1", parent=PARENT, id=REVISION,
                              source=SOURCE, rustc=host("rustc", "--version"), engine_sha256=engine,
                              **plan, **outcomes, tests_sha256=sha(tests.encode()), extra_sha256=sha(extra.encode()),
                              published_with_extra=published, published_sha256=sha(reference.encode())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
