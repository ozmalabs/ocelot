"""Guided follow-up edits on six inspected revisions. Never execute the historical files."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from . import binding_transfer as study, syntax_units as units
from .repair.fixtures import write
from .run import require
from .transfer.inputs import digest

# Teacher-authored working files. Each bracketed addition marks one
# demonstration. Adjacent marks in the list of edits form an ordered pair.
EXAMPLES = {
    "bb566c62": (31, 60, """\
def publish(
    count: int = 4,« packed: bool = False,»
):
    return paint(
        size=size«,packed=packed»)
def display(
    width: int = 8,« muted: bool = False,»
):
    return build(
        title=title«,muted=muted»)
"""),
    "411119bf": (32, 59, """\
def print_badge(
    visible: bool = True,« large: bool = True,»
):
    return paint(
        size=size,«large=large,»
    )
def print_photo(
    framed: bool = True,« glossy: bool = True,»
):
    return build(
        title=title,«glossy=glossy,»
    )
"""),
    "642a3218": (169, 204, """\
def badge(angle=None«, frame=None»):
    return draw(
        size=style.size,«frame=frame,»
    )
def panel(level=3, aspect=None«, border=None»):
    return put(
        title=page.title,«border=border,»
    )
"""),
    "b9e7c342": (3, 25, """\
function tile({width«,text,tone»}) {
  const card={height«,text,tone»};
}
function panel(page,{top,left«,label,font»}) {
  const style={bottom,right«,label,font»};
}
"""),
    "978393b1": (34, 70, """\
function tile({name = 'tile'«, paint»}) {
  const show = start(ready()«, paint»);
}
function card(x, {width, key = 'card'«, draw»}) {
  const result = mount(1, () => run(x)«, draw»);
}
"""),
    "f6ba5bee": (39, 55, '''\
all_names = [
    "owl",« "fox",»
]
birds = ["owl"«, "fox"»]
labels = [
    "hare", "tern",« "auk",»
]
lists = ["fish", "tern"«, "auk"»]
'''),
}


def example(lesson):
    old = re.sub("«[^»]+»", "", lesson)
    new = lesson.replace("«", "").replace("»", "")
    edits = study.worked.pairs(old, new, (4,), adjacent=True)
    require(edits, "invalid teaching file")
    a, b, c, d = [line for line, _, _ in edits]
    return old, new, ["--teach-pair", a, b, "--teach-pair", c, d]


def teach(folder, item, lesson, previous=None):
    old, new, flags = example(lesson)
    work = folder / "work"
    path = item["path"]
    source = work / path
    source.parent.mkdir(parents=True)
    teacher = work / ("teaching" + source.suffix)
    source.write_bytes(item["parent"].encode())
    teacher.write_bytes(old.encode())
    for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "Original"]):
        subprocess.run(["git", "-c", "user.name=Teacher", "-c", "user.email=teacher@example.invalid",
                        "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgSign=false", *args],
                       cwd=work, check=True, timeout=20)
    source.write_bytes(item["working"].encode())
    teacher.write_bytes(new.encode())

    def cli(file, *options):
        command = [sys.executable, "-m", "scripts.ocelot_code", "--json", "--root", str(work),
                   "--file", file, "--learn-edits", *map(str, options)]
        result = subprocess.run(command, capture_output=True, timeout=90)
        require(result.returncode in {0, 2} and result.stdout, "preview failed")
        return json.loads(result.stdout)

    state = folder / "lesson"
    prior = ["--load-session", previous] if previous else []
    trained = cli(teacher.name, *flags, *prior, "--save-session", state)
    require(trained["given"] == [flags[i] for i in (1, 2, 4, 5)] and not trained["patch"], "training drift")
    record = dict(pairs=2, teacher_bytes=len((old + new).encode()), evidence=digest([old, new, flags]),
                  trained=trained["pattern"])
    return state, trained["lesson_ids"][0], record, source, cli


def trial(item, first, destination, taught, library=None, labels=None):
    state, lesson, record, source, cli = taught
    path = item["path"]
    instruction = ["--load-session", library or state, "--follow-site", first]
    if not library:
        instruction.extend(["--lesson", lesson])
    unguided = cli(path, *instruction)
    require(not unguided["patch"], "unexpected prediction with no destination")
    candidates = [c["line"] for q in unguided["questions"] for c in q.get("candidates", [])]
    preview = cli(path, *instruction, "--target-site", destination)
    require(source.read_bytes() == item["working"].encode(), "source was modified")
    require(preview["given"] == [first] and set(preview["changed"]) <= {destination}, "wrong scope")
    actual = study.apply(item, preview)
    source.write_bytes(actual.encode())
    again = cli(path, *instruction)
    require(not again["patch"], "unexpected patch on resubmission")
    if library:
        require(preview["lesson_ids"] == unguided["lesson_ids"], "target affected lesson selection")
        record.update(matches=sorted(labels[n] for n in preview["lesson_ids"]), questions=len(preview["questions"]))
    record.update(first=first, destination=destination, candidates=len(candidates), found=destination in candidates,
                  status=preview["pattern"], changed=preview["changed"], result=study.sha(actual.encode()))
    return record, actual


def run(branch, output, library=None):
    manifest = json.loads((study.REPORT / "branch-history.json").read_bytes())
    rows = units.checked(branch / "selection.json", manifest["selection"])
    records = {}
    taught, labels, sources, submissions = {}, {}, {}, {}
    state = None
    with tempfile.TemporaryDirectory() as folder:
        for label in reversed(EXAMPLES) if library == "reverse" else EXAMPLES:
            key, = [k for k, r in manifest["sources"].items() if r["revision"].startswith(label)]
            item = units.checked(branch / (key + ".json"), rows[key]["input"])
            sources[label] = key, item
            result = teach(Path(folder) / label, item, EXAMPLES[label][2], state)
            taught[label] = result
            if library:
                state, lesson = result[:2]
                require(lesson not in labels, "a lesson was overwritten")
                labels[lesson] = label
        for label, (first, destination, _) in EXAMPLES.items():
            key, item = sources[label]
            records[label], submissions[label] = trial(item, first, destination, taught[label], state, labels)
    for label, record in records.items():
        key = sources[label][0]
        reference = units.checked(branch / (key + ".held"), rows[key]["held"])
        record["exact"] = submissions[label] == reference
        print(label, record["trained"], record["status"], record["candidates"], record["found"], record["exact"],
              record.get("matches", []))
    print(write(output, records))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--library", choices=("forward", "reverse"), help="share one session and omit lesson IDs")
    args = parser.parse_args()
    run(args.branch, args.output, args.library)
