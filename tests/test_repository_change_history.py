"""Source-guided asynchronous state history across two production files."""
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import isolated, sha

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="requires the native editor")

PLAYER = """import asyncio


class Player:
    def __init__(self):
        self.songs = {}
        self.playing = None
        self.guard = asyncio.Lock()
        self.changes = []

    async def choose(self, song: str):
        async with self.guard:
            if song not in self.songs:
                raise ValueError(song)
            self.playing = song
        await asyncio.sleep(0)
        self.changes.append(song)

    async def erase(self, ref):
        async with self.guard:
            old = self.songs.pop(ref, None)
            if self.playing == ref:
                self.playing = None
        return old
"""
TESTS = """from play_log import RETAIN
from player import Player


def shown(player, who="x", available=frozenset("abcd")):
    return player.journey.read(audience=available, listener=who, now=player.playing)


async def sample(player, sequence):
    for value in sequence:
        await player.choose(value, listener="x")


async def test_handovers():
    player = Player()
    player.songs.update({key: key for key in "abcd"})
    await sample(player, "aba")
    assert len(shown(player)) == RETAIN
    await player.erase("a")
    await sample(player, "cd")
    entry, = shown(player)
    assert entry == {"tag": "player.listen", "to_song": "d", "when": entry["when"], "from_song": "c"}
"""
GOAL = ("Remember 2 completed changes to Player.playing per listener up to 4 characters "
        "in lib/play_log.py using tests/test_player.py")
HOST = "lib/player.py"
OUTPUT = "lib/play_log.py"
SPEC = "tests/test_player.py"
FILES = {HOST: PLAYER, SPEC: TESTS}
TICKET = "Remember playback for one listener."


def proposal(files=FILES):
    result = coding.discover(TICKET, files, instructions=GOAL)
    assert result["status"] == "proposed", result["reason"]
    return result


def updated(result, files=FILES):
    return {**files, **{r["path"]: r["updated"] for r in result["revisions"] if "updated" in r}}


def test_recheck_after_installation():
    result = proposal()
    after = updated(result)
    assert after[SPEC] == TESTS
    assert after[HOST] != PLAYER
    assert result["patch"].count("--- /dev/null\n+++ b/lib/play_log.py\n") == 1
    assert {r["path"]: r["before"] for r in result["revisions"]} == {
        HOST: sha(PLAYER.encode()), SPEC: sha(TESTS.encode()), OUTPUT: "absent"
    }
    assert coding.propose(GOAL, FILES)["patch"] == result["patch"]
    repeat = coding.propose(GOAL, after)
    assert repeat["status"] == "already_satisfied", repeat.get("reason")
    assert not repeat["patch"]
    nodes = result["native_graph"]["nodes"]
    rules = [n["attrs"] for n in nodes if n["type"] == "CodeChangeHistory"]
    assert len(rules) == 1 and rules[0]["writer"] == "choose"
    assert rules[0]["reader"] == "read" and rules[0]["owner"] == "listener"
    edges = [edge["type"] for edge in result["native_graph"]["edges"]]
    assert edges.count("edits") == 2 and edges.count("satisfied_by") == 3
    assert edges.count("implements_history") == 6


def test_state_supplied_by_fixture_and_shared_module_header():
    header = "# SPDX-License-Identifier: MIT\n"
    tests = TESTS.replace("async def test_handovers():\n    player = Player()",
                          "def player():\n    subject = Player()\n    return subject\n\n"
                          "async def test_handovers(player):")
    inputs = {HOST: header + PLAYER, SPEC: header + tests}
    after = updated(proposal(inputs), inputs)
    assert after[OUTPUT].startswith(header)
    assert coding.propose(GOAL, after)["status"] == "already_satisfied"
    refuse({**inputs, SPEC: tests.replace("return subject", "return other")})


def refuse(files=FILES, instruction=GOAL):
    result = coding.discover(TICKET, files, instructions=instruction)
    assert result["status"] == "needs_clarification", (result["status"], instruction)
    assert result["reason"] and not result["patch"] and not result["revisions"]
    assert not any(n["type"] == "CodeProposal" for n in result["native_graph"]["nodes"])


@pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").is_file(),
                    reason="needs an offline Python guest")
@pytest.mark.parametrize("linebreak", ["\n", "\r\n"])
def test_git_preview_and_runtime(tmp_path, linebreak):
    files = {k: v.replace("\n", linebreak) for k, v in FILES.items()}
    files["lib/other.py"] = "class Queue: pass\n"
    answer = proposal(files)
    for name, contents in files.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(contents.encode())
    patch = answer["patch"].encode()

    def apply(*args):
        return subprocess.run(["git", "apply", "--no-index", *args, "-"], cwd=tmp_path,
                              input=patch, capture_output=True, timeout=10)

    existing = tmp_path / OUTPUT
    existing.touch()
    assert apply("--check").returncode
    existing.unlink()
    assert not apply("--check").returncode
    result = apply()
    assert not result.returncode, result.stderr
    for name, text in updated(answer, files).items():
        assert (tmp_path / name).read_bytes() == text.encode()
    assert apply("--check").returncode
    code = """import asyncio, sys
sys.path[:0] = ['/src/lib', '/src/tests']
from test_player import Player, test_handovers, sample, shown

async def run():
    await test_handovers()
    player = Player()
    player.songs.update({name:name for name in 'abcd'})
    await sample(player, 'abbaac')
    assert player.changes == list('abbaac')
    assert [row['from_song'] for row in shown(player)] == ['a', 'b']
    assert not shown(player, 'y')
    assert not shown(player, available={'b', 'c'})
    assert await player.erase('b') == 'b'
    assert len(shown(player)) == 1
    await player.choose('d')
    assert not shown(player)
    await player.choose('a', listener='12345')
    await player.choose('c', listener='12345')
    assert not shown(player, '12345')
asyncio.run(run())
"""
    subprocess.run([*isolated(tmp_path), "/usr/bin/python3", "-ISB", "-c", code], check=True, timeout=15)


@pytest.mark.parametrize("other", [
    {OUTPUT: ""}, {OUTPUT: "pass\n"}, {"lib/play_log/__init__.py": "\n"},
    {"lib/also.py": PLAYER}, {"lib/play_log.py/inner.py": "\n"},
    {SPEC: ""}, {HOST: ""},
])
def test_missing_or_ambiguous(other):
    refuse({**FILES, **other})


@pytest.mark.parametrize("old,new", [
    ("Remember 2", "Remember 0"), ("4 characters", "9999 characters"),
    ("lib/play_log.py", "elsewhere/play_log.py"), ("lib/play_log.py", "lib/../play_log.py"),
    ("per listener", "per audience"), ("Player.playing", "Player.songs"),
    ("Player.playing", "Queue.playing"), ("characters", "bytes"),
    ("using", "and call using"), ("lib/play_log.py", "lib/play_log.js"),
])
def test_malformed_request(old, new):
    refuse(instruction=GOAL.replace(old, new))


@pytest.mark.parametrize("old,new", [
    ("class Player:", "class Player(dict):"), ("class Player:", "class Player:\n    __slots__ = ()"),
    ("self.changes = []", "self.journey = []"), ("self.changes = []", "self.playing = 'other'"),
    ("self.changes = []", "self.playing, self.x = None, 3"),
    ("self.changes = []", "self.songs.clear()"),
    ("self.changes = []", "del self.songs['x']"), ("self.changes = []", "setattr(self, 'playing', key)"),
    ("self.changes.append(song)", "return song"), ("self.changes.append(song)", "self.changes.append(listener)"),
    ("self.changes.append(song)", "self.changes.append(_complete_journey)"),
    ("song not in self.songs", "song not in self.changes"), ("raise ValueError(song)", "pass"),
    ("if self.playing == ref:", "if self.playing != ref:"), ("pop(ref, None)", "pop('other', None)"),
    ("async def choose", "def choose"), ("song: str", "song: int"), ("song: str", "song: str, *args"),
    ("self.playing = song", "self.playing = str(song)"), ("asyncio.Lock()", "asyncio.Semaphore()"),
    ("import asyncio", "import asyncio\nfrom something import PlayLog"),
])
def test_unbound_state_change(old, new):
    assert old in PLAYER
    refuse({**FILES, HOST: PLAYER.replace(old, new)})


@pytest.mark.parametrize("old,new", [
    ("from player import", "from other import"), ("import RETAIN", "import LIMIT"),
    ("player = Player()", "player = Other()"), ("entry, = shown(player)", "entry, = shown(another)"),
    ("now=player.playing", "now=other.playing"), ("listener=who", "listener=available"),
    ("entry, = shown", "entry, = another"), ("to_song", "to_playlist"),
    ("from_song", "to_song"), ('"d"', '"c"'), ("player.listen", 'label{var}'),
    ('entry["when"]', 'current()'), ("== RETAIN", "== 2"),
    ("player.choose", "player.skip"), ("assert entry ==", "assert entry !="),
])
def test_disconnected_example(old, new):
    assert old in TESTS
    refuse({**FILES, SPEC: TESTS.replace(old, new)})


def test_partial_or_inconsistent_installation():
    changed = updated(proposal())
    refuse({**FILES, HOST: changed[HOST]})
    refuse({**FILES, OUTPUT: changed[OUTPUT]})
    for path, old, new in [
        (OUTPUT, "RETAIN = 2", "RETAIN = 3"),
        (OUTPUT, "later, stamp = previous, entry", "break"),
        (HOST, "_complete_journey()", "pass"), (HOST, "journey.discard", "journey.ignore"),
        (HOST, "self.playing, song, listener", "self.playing, song, None"),
        (HOST, "self.changes.append(song)\n        _complete_journey()",
         "_complete_journey()\n        self.changes.append(song)"),
    ]:
        assert old in changed[path]
        refuse({**changed, path: changed[path].replace(old, new)})


def test_pinned_creation_checks_include_unselected_paths(tmp_path, capsys):
    import json
    from scripts.ocelot_code import main, preview

    args = ["--root", str(tmp_path), "--ticket", TICKET, "--instruction", GOAL, "--json",
            "--file", HOST, "--file", SPEC]
    for path, text in FILES.items():
        (tmp_path / path).parent.mkdir()
        (tmp_path / path).write_text(text)

    def git(*command):
        return subprocess.run(["git", "-c", "user.email=preview@example.invalid", "-c", "user.name=Test",
                               "-c", "commit.gpgsign=false", *command], cwd=tmp_path, capture_output=True,
                              text=True, check=True, timeout=10).stdout.strip()

    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "Parent with examples")
    parent = git("rev-parse", "HEAD")
    expected = preview(tmp_path, list(FILES), GOAL)
    assert expected["status"] == "proposed"
    (tmp_path / OUTPUT).symlink_to("missing")
    with pytest.raises(ValueError, match="unoccupied"):
        preview(tmp_path, list(FILES), GOAL)
    (tmp_path / OUTPUT).unlink()
    (tmp_path / OUTPUT).touch()
    git("add", OUTPUT)
    git("commit", "-qm", "Occupied path")
    with pytest.raises(SystemExit):
        main(args)
    assert "already exists" in capsys.readouterr().err
    assert main([*args, "--revision", parent, "--explain"]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out)["patch"] == expected["patch"]
    assert "last 2 completed changes to Player.playing" in captured.err
    assert "Remove stale visits during erase" in captured.err
    assert (tmp_path / OUTPUT).read_bytes() == b""


@pytest.mark.skipif(not shutil.which("bwrap"), reason="needs an offline Python guest")
def test_verified_creation_after_restart(tmp_path):
    from contextlib import closing
    from domains.repository_checks import verify_proposal
    from substrate.world_adapter import WorldAdapter

    suite = tmp_path / "test_audio.py"
    suite.write_text("""import asyncio
import unittest
from player import Player


class Playback(unittest.TestCase):
    def test_legacy(self):
        player = Player()
        player.songs["a"] = 1
        asyncio.run(player.choose("a"))
        self.assertEqual(player.changes, ["a"])

    def test_owner(self):
        player = Player()
        player.songs.update(a=1, b=2)
        asyncio.run(player.choose("a", listener="A"))
        asyncio.run(player.choose("b", listener="A"))
        self.assertEqual(len(player.journey.read(listener="A", audience={"a", "b"}, now="b")), 1)
""")
    checkpoint = tmp_path / "saved"
    with closing(WorldAdapter(seeds=())) as agent:
        result = agent.discover_code_change(TICKET, FILES, instructions=GOAL)
        assert result["status"] == "proposed", result["reason"]
        agent.save(checkpoint)
    with closing(WorldAdapter.load(checkpoint)) as restored:
        rid = result["request_id"]
        replay = restored.replay_code_change(rid, FILES)
        assert replay["patch"] == result["patch"]
        params = dict(python_root="lib", suite_files=[suite])
        report = verify_proposal(restored, rid, result, FILES, **params)
        assert report["status"] == "improved"
        before = report["observations"]["parent"]
        after = report["observations"]["candidate"]
        assert before["sources"][OUTPUT] == "absent"
        assert after["sources"][OUTPUT] == sha(updated(result)[OUTPUT].encode())
        assert len(before["passed"]) == 1 and len(after["passed"]) == 2
        with pytest.raises(ValueError, match="snapshot"):
            verify_proposal(restored, rid, result, {**FILES, OUTPUT: ""}, **params)
        with pytest.raises(ValueError, match="revision"):
            tampered = [{**r, "before": sha(b"")} if r["path"] == OUTPUT else r for r in result["revisions"]]
            verify_proposal(restored, rid, {**result, "revisions": tampered}, FILES, **params)


PRINTABLE = "Require printable owners and items"
RETAIN = "Keep the owner on repeat selections"
LOCK = "Serialize through completion"


@pytest.mark.parametrize("choices", [[], [PRINTABLE], [RETAIN], [LOCK], [LOCK, PRINTABLE, RETAIN]])
def test_explicit_policies(choices, capsys):
    from scripts.ocelot_code import explain

    goal = "\n".join([GOAL, *choices])
    outcome = coding.discover(TICKET, FILES, instructions=goal)
    assert outcome["status"] == "proposed", outcome.get("reason")
    revised = updated(outcome)
    assert ("target.isprintable()" in revised[OUTPUT]) == (PRINTABLE in choices)
    assert ("owner = self._owner" in revised[OUTPUT]) == (RETAIN in choices)
    assert ("\n            await asyncio.sleep(0)" in revised[HOST]) == (LOCK in choices)
    assert ("\n            _complete_journey()" in revised[HOST]) == (LOCK in choices)
    assert coding.propose(goal, revised)["status"] == "already_satisfied"
    explain(outcome["native_graph"])
    explanation = capsys.readouterr().err
    assert ("callbacks never reacquire it" in explanation) == (LOCK in choices)
    assert ("previous owner" in explanation) == (RETAIN in choices)
    assert ("printable owner" in explanation) == (PRINTABLE in choices)
    if choices:
        refuse(revised)
        refuse(instruction=goal + "\n" + choices[0])


def test_reindentation_preserves_literals_comments_and_recheck():
    player = PLAYER.replace("self.changes.append(song)", "# Record it\n        self.changes.append(\n"
                            "            song  # the choice\n        )").rstrip()
    files = {**FILES, HOST: player}
    goal = GOAL + "\n" + LOCK
    response = coding.propose(goal, files)
    assert response["status"] == "proposed", response.get("reason")
    code = updated(response, files)[HOST]
    assert "\n            # Record it\n            self.changes.append(\n                song  # the choice" in code
    assert code.endswith("return old")
    refuse({**FILES, OUTPUT: updated(response)[OUTPUT],
            HOST: code.replace("            _complete_journey()", "        _complete_journey()")}, goal)
    for stmt in ("await self.erase(song)", "await self.guard.acquire()", 'print("""a\nb""")'):
        changed = {**FILES, HOST: PLAYER.replace("await asyncio.sleep(0)", stmt)}
        refuse(changed, goal)
    refuse(instruction=GOAL + "\nSerialize sometimes")
