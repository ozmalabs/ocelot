"""A separately named catalogue. No Ozagia source or tests required."""
from contextlib import closing
import json
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import verify_proposal
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires the native editor and bubblewrap")

SOURCE = '''def scan(library, shelf, *, edition):
    page = library.window(shelf, count=37)
    if page['owner'] != shelf or page['version'] != edition or page['partial'] is not False:
        raise ValueError("incomplete")
    rows = {row['sku']: row for row in page['listings']}
    for row in rows.values():
        if row['group'] != 'book' or row['version'] != edition:
            raise ValueError("unexpected item")
    return rows


class Display:
    def __init__(self, library):
        self.library = library
        self.shelf = 'west'
        self.edition = 3
        self.titles = {'x'}
        self.policy = {'summary': 'y'}

    def locked(self):
        return self.library.busy

    def situation(self, *, quota):
        detail = self.library.read(self.shelf)
        missing = tuple(detail['missing'])
        seen = tuple(detail['seen'])
        if self.locked():
            phase = 'waiting'
        elif missing:
            phase = 'audit'
        else:
            phase = 'open'
        return {'phase': phase, 'missing': missing, 'seen': seen, 'permission': 'none'}

    def prior(self):
        detail = self.library.read(self.shelf)
        page = self.library.window(self.shelf, count=3)
        results = [item for item in page['listings'] if item['sku'] in self.titles]
        anchor = self.policy['summary']
        finished = [row for row in detail['history'] if row['flag'] == 'filed']
        if self.locked() or self.library.read(self.shelf)['sequence'] != detail['sequence']:
            raise ValueError("changed")
        return anchor, finished, results
'''
FILES = {"src/catalogue.py": SOURCE, "unused.py": SOURCE}
TICKET = "Recommend a label for this shelf"
CASES = [
    ["audit", [["same", "missing", "seen", "review"], ["present", "seen", "partial"]], "wait"],
    ["open", [["ready", "scan", "book", "read"], ["covers", "history", "filed", "summary", "finish"]], "idle"],
]
DETAIL = "Decision `" + json.dumps(dict(otherwise="hold", cases=CASES)) + "`"
GUIDE = "Decide advise in Display from situation using `"
POLICY = dict(watch="sequence", result=["label", "hold"], cases=CASES)

COMMON = '''from catalogue import Display


class Library:
    busy = False

    def __init__(self):
        self.detail = dict(missing=[], seen=[], sequence=1, history=[])
        self.page = dict(owner='west', version=3, partial=False, listings=[])
        self.calls = []
        self.after = lambda: None

    def read(self, shelf):
        assert shelf == 'west'
        return self.detail.copy()

    def window(self, shelf, *, count):
        self.calls.append((shelf, count))
        self.after()
        return self.page.copy()


def test_control():
    assert Display(Library()).situation(quota=1)['phase'] == 'open'
'''
EXAMPLES = '''

def test_label():
    screen = Display(Library())
    assert screen.advise(quota=1) == {'label': 'idle', 'permission': 'none'}


def test_missing():
    lib = Library()
    lib.detail.update(missing=['x'], seen=['x'])
    assert Display(lib).advise(quota=3)['label'] == 'review'
'''
CHALLENGES = '''

def advised(lib):
    return Display(lib).advise(quota=2)['label']


def populated():
    lib = Library()
    lib.page.update(listings=[dict(group='book', sku='x', version=3)])
    lib.detail.update(history=[dict(sku=k, flag='filed', version=3) for k in 'xy'])
    return lib


def test_precedence():
    lib = populated()
    assert advised(lib) == 'read'
    assert lib.calls == [('west', 37)]
    lib.page['listings'][0]['sku'] = 'z'
    assert advised(lib) == 'finish'
    lib.detail['history'][1]['version'] = 2
    assert advised(lib) == 'idle'
    lib.detail['history'][1]['version'] = 3
    lib.detail['history'][0]['flag'] = 'missing'
    assert advised(lib) == 'idle'


def test_evidence():
    lib = populated()
    lib.detail.update(missing=['x', 'y'])
    assert advised(lib) == 'wait'
    lib.detail.update(seen=['x'])
    assert advised(lib) == 'partial'
    lib.detail.update(seen=['x', 'y'])
    assert advised(lib) == 'review'
    lib.busy = True
    assert advised(lib) == 'hold'
    assert lib.calls == []


def test_unusable_window():
    for pair in [dict(owner='south'), dict(version=9), dict(partial=True), dict(partial=0)]:
        lib = populated()
        lib.page.update(pair)
        assert advised(lib) == 'hold'
    lib = populated()
    lib.page['listings'].append(dict(group='book', sku='z', version=1))
    assert advised(lib) == 'hold'


def test_changed():
    lib = populated()
    lib.after = lambda: lib.detail.update(sequence=2)
    assert advised(lib) == 'hold'
    lib.after = lambda: setattr(lib, 'busy', True)
    assert advised(lib) == 'hold'
'''


def suite(tmp_path, body=EXAMPLES):
    path = tmp_path / "test_shelf.py"
    path.write_text(COMMON + body)
    return [path]


def request(text=SOURCE, policy=POLICY):
    return coding.propose(GUIDE + json.dumps(policy) + "`", {"src/catalogue.py": text})


def updated(text=SOURCE, policy=POLICY):
    answer = request(text, policy)
    assert answer["status"] == "proposed", answer.get("reason")
    return answer["revisions"][0]["updated"]


def withheld(answer):
    assert answer["status"] == "needs_clarification" and not answer["patch"], answer.get("patch")


def test_distinct_vocabulary_and_repeated_request():
    text = updated(SOURCE.replace("\n", "\r\n"))
    assert "\n" not in text.replace("\r\n", "")
    assert request(text)["status"] == "already_satisfied"


def test_recommendation_after_a_question_and_a_restart(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    paths = suite(tmp_path)
    state = tmp_path / "world"
    with closing(WorldAdapter(seeds=())) as agent:
        with pytest_checks(FILES, paths, python_root="src", records=True) as checks:
            ask = agent.repair_code_change(TICKET, FILES, checks=checks, budget=2)
        withheld(ask)
        assert "Display.advise" in ask["reason"] and "audit, open, waiting" in ask["reason"], ask["reason"]
        assert "review" not in ask["reason"] and ask["trials"] == 0
        agent.save(state)
    with closing(WorldAdapter.load(state)) as agent:
        req = ask["request_id"]
        with pytest_checks(FILES, paths, python_root="src", records=True) as checks:
            with pytest_checks(FILES, suite(tmp_path, EXAMPLES + "\n"), python_root="src", records=True) as changed:
                with pytest.raises(ValueError, match="same trusted record"):
                    agent.clarify_code_repair(req, FILES, detail=DETAIL, checks=changed)
            answer = agent.clarify_code_repair(req, FILES, detail=DETAIL, checks=checks, budget=2)
        assert answer["status"] == "proposed", answer.get("reason")
        assert answer["trials"] == 2 and answer["public_checks"] == "improved_twice"
        revision, = answer["revisions"]
        assert revision["path"] == "src/catalogue.py" and revision["updated"] == updated()
        graph = answer["native_graph"]
        assert sum(n["type"] == "CodeDecisionTable" for n in graph["nodes"]) == 2
        assert sum(e["type"] == "decides_by" for e in graph["edges"]) == 2
        explain(graph)
        report = capsys.readouterr().err
        assert all(word in report for word in ("Display.advise", "situation", "sequence", "window", "review"))
        checked = verify_proposal(agent, answer["request_id"], answer, FILES, python_root="src",
                                  pytest_files=suite(tmp_path, CHALLENGES))
    assert checked["status"] == "improved" and len(checked["fixed"]) == 4


@pytest.mark.parametrize("old,new", [
    ("count=37", "count=0"),
    ("!= shelf or", "!= edition or"),
    ("partial'] is not False", "partial'] == True"),
    ("row['version'] != edition", "other['version'] != edition"),
    ("in rows.values()", "in other.values()"),
    ("    for row", "    rows = other\n    for row"),
    ("row['group'] != 'book'", "row['group'] == 'book'"),
    ("row['flag'] == 'filed'", "book['flag'] == 'filed'"),
    ("item['sku'] in self.titles", "item['sku'] in self.books + self.titles"),
    ("detail['history']", "other['history']"),
    ("if self.locked() or", "if not self.locked() or"),
    ("raise ValueError(\"changed\")", "pass"),
    ("        if self.locked() or", "        detail = {}\n        if self.locked() or"),
    ("return self.library.busy", "self.library.busy = True\n        return True"),
    ("seen = tuple", "self.seen = tuple"),
    ("if self.locked():", "self.library.discard(self.shelf)\n        if self.locked():"),
    ("'permission': 'none'", "'permission': 'write'"),
    ("self.policy =", "self.advise = None\n        self.policy ="),
    ("self, *, quota", "self, *, choice"),
    ("class Display:", "class Display(Base):"),
    ("def scan", "any = set\ndef scan"),
])
def test_unrelated_and_incomplete_witnesses(old, new):
    assert old in SOURCE
    withheld(request(SOURCE.replace(old, new)))


@pytest.mark.parametrize("override", [
    dict(cases=[]), dict(cases=CASES * 2), dict(watch="latest"),
    dict(cases=[["other", [], "idle"]]), dict(result=["phase", "hold"]),
    dict(result=["authority", "hold"]), dict(result=["label", "run()"]),
    dict(cases=[["open", [["covers", "history", "filed", "summary", "finish"]], "idle"]]),
    dict(cases=[["audit", [["same", "seen", "seen", "review"]], "idle"]]),
    dict(cases=[["audit", [["present", "permission", "review"]], "idle"]]),
    dict(cases=[["audit", [["present", "seen", "review"]] * 2, "idle"]]),
    dict(cases=[["audit", [["call", "seen", "review"]], "idle"]]),
    dict(extra=[]),
])
def test_require_a_complete_new_policy(override):
    withheld(request(policy={**POLICY, **override}))


def test_replay_does_not_use_the_new_method_as_an_example():
    text = updated()
    for old, new in [("choice = 'review'", "choice = 'idle'"), ("count=37", "count=38"),
                     ("detail['sequence']", "detail['other']"), ("self.policy['summary']", "None"),
                     ("library.window(self.shelf, count=3)", "library.mirror(self.shelf, count=3)")]:
        assert old in text
        withheld(request(text.replace(old, new, 1)))
    other = updated(policy=dict(POLICY, cases=[["audit", [["empty", "seen", "ask"]], "skip"]]))
    assert "if not report['seen']:" in other and "choice = 'ask'" in other and ".window(self.shelf, count=37)" not in other


@pytest.mark.parametrize("ticket,examples,records", [
    (TICKET, EXAMPLES, False),
    ("Never recommend a label", EXAMPLES, True),
    ("Recommend a date", EXAMPLES, True),
    (TICKET, EXAMPLES.replace("quota=3", "hours=3"), True),
    (TICKET, EXAMPLES.replace("quota=1", "1"), True),
    (TICKET, EXAMPLES.replace(", 'permission': 'none'", ""), True),
    (TICKET, EXAMPLES.replace("'label':", "'other':"), True),
    (TICKET, EXAMPLES.replace("== {", "!= {"), True),
])
def test_no_implicit_authority_or_partial_signature(tmp_path, ticket, examples, records):
    with pytest_checks(FILES, suite(tmp_path, examples), python_root="src", records=records) as checks:
        answer = coding.repair(ticket + "\n" + DETAIL, FILES, checks=checks, budget=2)
    withheld(answer)
    assert answer["trials"] == 0
