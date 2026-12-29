"""Compare the sealed first proposal and later policy against the published change."""
import argparse
import json
from pathlib import Path

from .focus import (
    COMMAND, EXTRA, NEW, PARENT, REVISION, SMOKE, STATE, TESTS, apply, check, check_creations, coding, corpus_id,
    fixture, git, require, sha, version, write,
)

FIRST = "4f1558f9bbd62b1b177a3d7efc79268993f4a6785bc1dc4ebc0ba51ec8457f76"
POLICY = Path(__file__).with_name("focus_policy.py")
DETAIL = (COMMAND.replace("128", "255") + "\nRequire printable owners and items"
          "\nKeep the owner on repeat selections\nSerialize through completion")


def checks(files):
    # A callback in the first model can re-enter an async lock. Bound the
    # call for *every* implementation. This is the only change to that model.
    call = '        await choose(app, "c")\n    assert app.active_node_id is None'
    model = EXTRA.read_text()
    require(model.count(call) == 1, "unexpected removal case")
    limited = model.replace(call, call.replace('await choose(app, "c")',
                                               'await asyncio.wait_for(choose(app, "c"), 2)'))
    result = check({**files, "tests/test_smoke.py": SMOKE, "tests/test_model.py": limited,
                    "tests/test_policy.py": POLICY.read_text()})
    rows = result["results"]
    groups = {}
    for path, n in [(TESTS, 10), ("tests/test_smoke.py", 1), ("tests/test_model.py", 10),
                    ("tests/test_policy.py", 26)]:
        tests = {k.removeprefix(path + "::"): v for k, v in rows.items() if k.startswith(path + "::")}
        require(len(tests) == n, "incomplete controller suite")
        groups[path] = dict(count=len(tests), failed=sorted(k for k, v in tests.items() if v != "passed"))
    require(len(rows) == 47, "unexpected check")
    return groups


def generate(repo, files, command, expected=None):
    inputs = {name: files[name] for name in (STATE, TESTS)}
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    response = coding.discover(ticket, inputs, instructions=command)
    require(response["status"] == "proposed", response.get("reason") or "no proposal")
    patch = sha(response["patch"].encode())
    require(expected is None or expected == patch, "editor changed its earlier proposal")
    check_creations(repo, response, commit=PARENT)
    edited = apply(files, response)
    replay = coding.propose(command, {k: edited[k] for k in [STATE, NEW, TESTS]})
    require(replay["status"] == "already_satisfied" and not replay["patch"], "history replay drift")
    return edited, dict(patch_sha256=patch, command=command, instruction_bytes=len(command.encode()),
                        replay=replay["status"])


def published(repo, files):
    return {**files, **{k: version(repo, REVISION, k) for k in [STATE, NEW]}}


def controls(files):
    """Mutate only the generated code. Compare on suites that express the revised policy."""
    header = EXTRA.read_text().split('class Visits:')[0]
    inputs = {**files, "tests/test_model.py": header, "tests/test_policy.py": POLICY.read_text()}
    mutations = [
        (STATE, "skip_removal", "self.focus_history.discard(node_id, self.active_node_id)", "pass"),
        (STATE, "early_completion", "            self.active_node_id = node_id",
         "            _complete_focus_history()\n            self.active_node_id = node_id"),
        (STATE, "missing_completion", "            _complete_focus_history()", "            pass"),
        (STATE, "owner_ignored", "self.active_node_id, node_id, user_id)", "self.active_node_id, node_id, None)"),
        (NEW, "insufficient_bound", "maxlen=MAX_TRANSITIONS + 1", "maxlen=MAX_TRANSITIONS"),
        (NEW, "owner_break", "if target == current:", "if False:"),
        (NEW, "inherited_chain", "or owner != self._owner", "or False"),
        (NEW, "owner_domain", "owner.isprintable()", "True"),
        (NEW, "item_domain", "target.isprintable()", "True"),
        (NEW, "read_wrong_owner", "user_id != self._owner", "False"),
        (NEW, "active_mismatch", "active_node_id != self._visits[-1][0]", "False"),
        (NEW, "skip_gap", "                break\n            out.append", "                continue\n            out.append"),
        (NEW, "bad_timestamp", '"timestamp": stamp', '"timestamp": 1'),
    ]
    result = {}
    for key, label, match, replacement in mutations:
        require(files[key].count(match) == 1, "fault site drifted for " + label)
        broken = {**inputs, key: files[key].replace(match, replacement)}
        replay = coding.propose(DETAIL, {k: broken[k] for k in [STATE, NEW, TESTS]})
        outcomes = check(broken)["results"]
        require(len(outcomes) == 36, "unexpected mutation inventory")
        failures = [n for n, v in outcomes.items() if v == "failed"]
        require(failures, "no test failed with " + label)
        result[label] = dict(published_failures=sum(k.startswith(TESTS) for k in failures),
                             policy_failures=sum(k.startswith("tests/test_policy.py") for k in failures),
                             replay=replay["status"])
    return result


def run(siblings, output):
    engine = sha(coding._ENGINE.read_bytes())
    repo = siblings / "ozma"
    files = fixture(repo)
    initial, first = generate(repo, files, COMMAND, FIRST)
    guided, second = generate(repo, files, DETAIL)
    actual = published(repo, files)
    rows = {}
    for name, source in [("initial", initial), ("guided", guided), ("published", actual)]:
        rows[name] = dict(outputs={k: sha(source[k].encode()) for k in [STATE, NEW]}, outcomes=checks(source))
    expected = rows["published"]["outcomes"]
    require(rows["guided"]["outcomes"] == expected and not expected[TESTS]["failed"]
            and not expected["tests/test_policy.py"]["failed"], "policy disagreement")
    require(rows["initial"]["outcomes"]["tests/test_model.py"]["failed"] == [], "first model drift")
    repeat = check(guided)
    require(len(repeat["results"]) == 10 and set(repeat["results"].values()) == {"passed"}, "repeat failure")
    faults = controls(guided)
    require(engine == sha(coding._ENGINE.read_bytes()), "editor changed during comparison")
    return write(output, dict(schema="ocelot.behaviour.focus-policy.v1", parent=PARENT, id=REVISION,
                              engine_sha256=engine, first=first, guided=second, guest_inputs_sha256=corpus_id(files),
                              model_sha256=sha(EXTRA.read_bytes()), policy_sha256=sha(POLICY.read_bytes()),
                              checks=rows, repeat=repeat, controls=faults))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings, args.output))
