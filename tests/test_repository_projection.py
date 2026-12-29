"""A different package and clients with independent labels, endpoints and limits."""
import shutil
import subprocess
import sys

import pytest

from domains import repository_coding as coding
from domains.repository_checks import isolated
from scripts.ocelot_code import explain


pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="requires native editor")
ACTION = "workbench/dials.py"
PARENT = "workbench/base.py"
BRIDGE = "workbench/room.py"
VIEW = "workbench/card.py"
LEASE = "workbench/people.py"
WEB = "portal/policy.js"
APP = "desk/src/menu.rs"
PATH = ("from Dial.scale via Workplace.show to paint for personal sharing "
        "under Grant.live matching turn and guest.address")
OFFER = "Offer 4 recipes of caption up to 16 characters and level " + PATH
READ = "Offer recipes of caption and level " + PATH + "\nUse limits from menuItems and extracts with approves"

TABLE = {
    PARENT: """class Instrument:
    def __init__(self, code, *, access):
        self.code = code
        self.access = access

    def approves(self, guest):
        return self.access(guest)
""",
    ACTION: """from .base import Instrument

RANGES = {('a', 'heat'): (1, 7)}

class Dial(Instrument):
    def scale(self, pair, reading):
        if pair not in RANGES:
            return None
        lo, hi = RANGES[pair]
        if not lo <= reading <= hi:
            return None
        return dict(state=reading)
""",
    LEASE: """from dataclasses import dataclass

@dataclass(frozen=True)
class Guest:
    address: str

@dataclass(frozen=True)
class Pass:
    turn: int
    guest: Guest

class Grant:
    def __init__(self, device):
        self.device = device
        self.turn = 0
        self.stale = False
        self.reset(Guest("office"))

    def reset(self, visitor):
        self.turn += 1
        self.record = Pass(self.turn, visitor) if visitor else None

    def accepts(self, visitor):
        return self.device.approves(visitor)

    def live(self):
        if self.record and (self.stale or not self.accepts(self.record.guest)):
            self.reset(None)
        return self.record
""",
    BRIDGE: """from dataclasses import dataclass
from .card import paint

@dataclass(frozen=True)
class Notice:
    manager: object
    turn: int
    dial: object

class Workplace:
    def __init__(self, office, manager):
        self.offices = {"office": office}
        self.book = {("a", "heat"): ("office", Notice(manager, manager.turn, manager.device))}
        self.available = True

    def can_use(self, room, code, write):
        return self.available

    def show(self, room):
        office = self.offices[room]
        readings = {k: 5 for k in ["a"] if self.can_use(room, k, True)}
        active = {pair: note for pair, (where, note) in self.book.items()
                  if where == room and pair[0] in readings}
        adjustments = {}
        for pair, note in list(active.items()):
            details = note.dial.scale(pair, readings[pair[0]])
            if details is None:
                continue
            adjustments[pair] = details
        doc = paint([("a", "heat")], scales=adjustments, sharing=office.sharing)
        return doc
""",
    VIEW: """def paint(pairs, *, scales=None, sharing=None):
    out = {}
    def cards():
        for (area, aspect), index in zip(pairs, [7]):
            value = (scales or {}).get((area, aspect))
            if value:
                record = dict(value)
                out.setdefault("scales", {})[str(index)] = record
    cards()
    return out
""",
}

CLIENTS = {
    WEB: r"""export function menuItems(items,low,high) {
  if (!Array.isArray(items) || items.length > 3 || !items.every(item =>
    item && Object.keys(item).length===2 && Number.isInteger(item.level) &&
    item.level >= low && item.level <= high &&
    typeof item.caption === 'string' && item.caption.trim()===item.caption &&
    /^.{1,9}$/u.test(item.caption)) ||
    new Set(items.map(it => it.caption)).size !== items.length ||
    new Set(items.map(it => it.level)).size !== items.length) return [];
  return items;
}
""",
    APP: """fn extracts(records: &Value) -> Vec<(u32, String)> {
    let Some(entries) = records.as_array().filter(|xs| xs.len() <= 3) else {
        return vec![];
    };
    let mut pairs: Vec<(u32,String)> = vec![];
    for x in entries {
        let (Some(n), Some(title)) = (natural(&x["level"]), x["caption"].as_str()) else {
            return vec![];
        };
        if !(1..=7).contains(&n) || title.trim()!=title ||
            !(1..=9).contains(&title.chars().count()) ||
            pairs.iter().any(|(k, t)| *k == n || t == title) {
            return vec![];
        }
        pairs.push((n, title.to_owned()));
    }
    pairs
}
""",
}

RUN = """import sys
from types import SimpleNamespace
sys.path.insert(0,"/src")
from workbench.dials import Dial
from workbench.people import Grant
from workbench.room import Workplace
calls = []
items = [dict(caption='Warm',level=2), dict(caption='Quiet',level=6)]
def options(guest,pair):
    calls.append((guest.address, pair))
    return items
def ticket(reader, share):
    control = Dial(0, access=lambda person: True, recipes=reader)
    owner = Grant(control)
    return Workplace(SimpleNamespace(sharing=share), owner), owner
table, owner = ticket(options,'personal')
public, _ = ticket(options,'public')
assert public.show("office") == {"scales":{"7":{"state":5}}} and not calls
first = table.show("office")
assert first["recipes"] == {"7":items} and calls == [("office",("a","heat"))]
items[0]["level"] = 5
assert first["recipes"]["7"][0]["level"] == 2
assert table.show("office")["recipes"] == {"7":items}
items[1]["level"] = 0
assert table.show("office")["recipes"] == {"7":[]}
owner.stale = True
calls.clear()
assert "recipes" not in table.show("office") and not calls
"""
STRICT = """
table, owner = ticket(options, 'personal')
items[:] = [dict(caption='Same',level=1),dict(caption='Same',level=2)]
assert table.show("office")["recipes"]["7"] == []
items[:] = [dict(caption='x'*10,level=1)]
assert table.show("office")["recipes"]["7"] == []
items[:] = [dict(caption=f'dish{i}',level=i) for i in range(1,5)]
assert table.show("office")["recipes"]["7"] == []
items.pop()
assert table.show("office")["recipes"]["7"] == items
owner.device.access = lambda person: False
calls.clear()
assert owner.device.recipes(owner.record.guest, ("a","heat")) == [] and not calls
try:
    ticket(False, "personal")
except ValueError:
    pass
else:
    raise AssertionError("accepted invalid provider")
"""


def changed(files, command):
    result = coding.discover("Offer recipe labels", files, instructions=command)
    assert result["status"] == "proposed", result.get("reason")
    revisions = {v["path"]: v["updated"] for v in result["revisions"] if "updated" in v}
    assert set(revisions) == {ACTION, BRIDGE, VIEW}
    merged = {**files, **revisions}
    replay = coding.propose(command, merged)
    assert replay["status"] == "already_satisfied" and not replay["patch"]
    return result, merged


@pytest.mark.parametrize("command", [READ, OFFER])
def test_room_projection(tmp_path, capsys, command):
    files = {**TABLE, **CLIENTS} if command == READ else TABLE
    result, edited = changed(files, command)
    assert set(r["path"] for r in result["revisions"]) == set(files)
    graph = result["native_graph"]
    sites = [n for n in graph["nodes"] if n["type"] == "CodeProjectionSite"]
    assert len(sites) == 2 * len(files)
    assert len({s["attrs"]["sha256"] for s in sites}) == 1
    explain(graph)
    summary = capsys.readouterr().err
    assert "Check Grant.live before and after reading." in summary
    if command == READ:
        assert "menuItems on line 1 accepts up to 3" in summary
        assert "extracts on line 1 accepts up to 3" in summary
    if not shutil.which("bwrap"):
        pytest.skip("fixture execution requires bubblewrap")
    for name, text in edited.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    script = RUN + (STRICT if command == READ else "")
    subprocess.run([*isolated(tmp_path), sys.executable, "-ISB", "-c", script],
                   stdin=subprocess.DEVNULL, timeout=10, check=True)


@pytest.mark.parametrize("path, before, after", [
    (BRIDGE, "where == room", "where != room"),
    (BRIDGE, "and pair[0] in readings", "or pair[0] in readings"),
    (BRIDGE, "for pair, note", "for hint, note"),
    (BRIDGE, "office.sharing", "office.default"),
    (BRIDGE, "self.can_use(room, k, True)", "self.can_use(room, k, False)"),
    (BRIDGE, "scales=adjustments", "scales={}"),
    (BRIDGE, "turn: int", "turn: str"),
    (BRIDGE, "from .card", "from wrong"),
    (BRIDGE, "doc = paint", "_prepare_recipes = 1\n        doc = paint"),
    (LEASE, "self.turn += 1", "self.turn += 0"),
    (LEASE, "self.reset(None)", "self.reset(self.record.guest)"),
    (LEASE, "self.turn, visitor", "self.turn, self.record.guest"),
    (LEASE, "def live(self)", "def live(self, force)"),
    (LEASE, "self.device.approves", "self.device.other"),
    (LEASE, "not self.accepts", "self.accepts"),
    (LEASE, "return self.device", "return not self.device"),
    (LEASE, "return self.device", "return True or self.device"),
    (LEASE, "return self.device", "return not isinstance(self.device, Other) or self.device"),
    (LEASE, "return self.device", "return not isinstance(visitor, Instrument) or self.device"),
    (LEASE, "return self.device", "return lambda: self.device"),
    (LEASE, "approves(visitor)", "approves(visitor) or True"),
    (LEASE, "return self.device", "if visitor: return True\n        return self.device"),
    (PARENT, "def approves", "def safe"),
    (PARENT, "*, access", "*, access, recipes"),
    (ACTION, "lo <= reading", "lo < reading"),
    (ACTION, "(1, 7)", "(8, 7)"),
    (ACTION, "    def scale", "    def recipes(self): pass\n\n    def scale"),
    (VIEW, "scales=None", "_prepare_recipes=None, scales=None"),
    (VIEW, "str(index)", "str(9)"),
    (VIEW, "(area, aspect))", "(area, other))"),
    (VIEW, "if value:", "if not value:"),
    (WEB, "items.length > 3", "items.length >= 3"),
    (WEB, "new Set(items.map(it => it.level", "newSet(items.map(it => it.level"),
    (WEB, "typeof item.caption === 'string'", "typeof item.caption === 'number'"),
    (WEB, "Object.keys(item).length===2", "Object.keys(item).length===3"),
    (WEB, "/^.{", "/^[0-9]{"),
    (WEB, "item &&", "item && item.caption[0]==='_' &&"),
    (WEB, "items.length > 3", "items.length > 5"),
    (WEB, "item.level >= low", "item.level > low"),
    (WEB, "it => it.caption", "it => it.level"),
    (WEB, "{1,9}", "{1,19}"),
    (WEB, "return []", "return items"),
    (APP, "len() <= 3", "len() < 3"),
    (APP, "1..=9", "1..=8"),
    (APP, "1..=9", "1..9"),
    (APP, "t == title", "t != title"),
    (APP, '"level"', '"value"'),
    (APP, '"level"', '"le vel"'),
    (APP, '"caption"', '"cap tion"'),
    (APP, "    pairs\n", "    pairs.clear();\n    pairs\n"),
    (APP, "entries {", "other {"),
])
def test_proof_must_follow_the_actual_bindings(path, before, after):
    files = {**TABLE, **CLIENTS}
    assert files[path].count(before) == 1
    files[path] = files[path].replace(before, after)
    result = coding.propose(READ, files)
    assert result["status"] == "needs_clarification" and not result["patch"]


def test_fresh_bounds_and_changed_reader_cannot_reuse_an_old_proof():
    files = {**TABLE, **CLIENTS}
    _, updated = changed(files, READ)
    new = {WEB: CLIENTS[WEB].replace("{1,9}", "{1,5}"), APP: CLIENTS[APP].replace("1..=9", "1..=5")}
    _, other = changed({**files, **new}, READ)
    assert "len(text) <= 5" in other[ACTION]
    for path in (ACTION, BRIDGE, VIEW):
        partial = {**updated, path: files[path]}
        assert coding.propose(READ, partial)["status"] == "needs_clarification"
    altered = updated[BRIDGE].replace("is _row_selected", "is not _row_selected")
    for drift in [new, {BRIDGE: altered}, {APP: ""}]:
        response = coding.propose(READ, {**updated, **drift})
        assert response["status"] == "needs_clarification" and not response["patch"]


def test_duplicate_reader_or_missing_witness():
    files = {**TABLE, **CLIENTS}
    for addition in [{"dup.js": files[WEB]}, {"lib/second.rs": files[APP]},
                     {"another/dials.py": files[ACTION]}]:
        result = coding.discover("Add recipes", {**files, **addition}, instructions=READ)
        assert not result["patch"] and "ambiguous" in result["reason"]
    for path in tuple(files):
        rest = {k: v for k, v in files.items() if k != path}
        assert coding.propose(READ, rest)["status"] == "needs_clarification"
