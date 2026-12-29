"""Exercise saved edit practices on the inspected SDK change through the public CLI."""
from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile

from . import binding_transfer as study
from .run import require


def examples(style, condition):
    def sample(name):
        test = condition.format(name)
        if style == "continued":
            return f"if (ok\n    or {test}\n):\n    pass\n"
        return f"if type({name}) is not int or {test}:\n    pass\n"
    return sample("x") + sample("y")


def trial(inputs, sdk, scratch):
    selection = json.loads((study.REPORT / "selection.json").read_bytes())
    entry, = (item for item in selection["files"] if item["id"].startswith("333fa18"))
    data = study.case(inputs, entry)
    target = data["path"]
    source = scratch / "work"
    source.mkdir()
    tracked = source / target
    tracked.parent.mkdir(parents=True)
    tracked.write_bytes(data["parent"].encode())
    samples = ("continued", "inline")
    for form in samples:
        (source / f"{form}.py").write_text(examples(form, "{} < 0"), encoding="utf-8")

    def git(*args):
        subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=teacher@example.invalid",
                        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", *args],
                       cwd=source, stdout=subprocess.DEVNULL, check=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "Unchanged input")
    tracked.write_bytes(data["working"].encode())
    for form in samples:
        (source / f"{form}.py").write_text(examples(form, "not 0 <= {} < 2**63"), encoding="utf-8")

    def cli(path, *args, load=None, save=None):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--json",
                   "--root", str(source), "--file", path, *map(str, args)]
        if load:
            command.extend(["--load-session", str(scratch / load)])
        if save:
            command.extend(["--save-session", str(scratch / save)])
        result = subprocess.run(command, stdout=subprocess.PIPE, timeout=90)
        require(result.returncode in {0, 2} and result.stdout, "preview failed")
        return json.loads(result.stdout)

    def check(output):
        before = tracked.read_bytes().decode()
        actual = study.apply(dict(path=target, working=before), output)
        require(tracked.read_bytes().decode() == before, "agent wrote to source")
        tracked.write_bytes(actual.encode())
        return {"given": len(output["given"]), "lines": len(output["changed"]),
                "sites": len(output.get("changed_sites", output["changed"])),
                "questions": len(output["questions"]), "result": output["after"]}

    first = cli(target, "--learn-edits", "--unit", "comparison_operator/call/argument_list", save="first")
    results = [check(first)]
    common = tracked.read_bytes()
    recalls = []
    previous = "first"
    for form in samples:
        new = cli(form + ".py", "--learn-edits", load=previous, save=form)
        require(len(new["given"]) == 2 and not new["changed"], "different teacher")
        recalls.extend(["--recall-edits", new["lesson_ids"][0]])
        change = cli(target, *recalls[-2:], load=form)
        results.append(check(change))
        previous = form
    final = tracked.read_bytes()
    tracked.write_bytes(common)
    combined = check(cli(target, *recalls, load=previous))
    require(tracked.read_bytes() == final, "joint review differs from separate previews")
    answer = study.version(sdk, entry["id"], target).encode()
    require(study.sha(answer) == entry["target_sha256"], "different target")
    return dict(commit=entry["id"], examples=2 + len(samples) * 2, stages=results, combined=combined, exact=final == answer)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        print(json.dumps(trial(Path(sys.argv[1]), Path(sys.argv[2]), Path(tmp)), sort_keys=True, indent=2))
