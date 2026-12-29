"""Follow a reviewed print order through independent selectors and a proof."""
from contextlib import closing
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import verify_proposal
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires the native editor and bubblewrap")

SOURCE = '''def pick(desk, order, *, edition, paper, titles, limit=2):
    lines = []
    for ticket in desk.sequence(order):
        if ticket not in titles:
            continue
        title = titles[ticket]
        lines.append({'ticket': ticket, 'title': title})
        if len(lines) >= limit:
            break
    return {'edition': edition, 'paper': paper, 'lines': lines, 'power': 'none'}


def typeset(desk, order, *, edition, paper, titles, initials, limit=2):
    opts = dict(edition=edition, paper=paper, titles=titles, limit=limit)
    layout = pick(desk, order, **opts)
    cards = {}
    for entry in layout['lines']:
        cards[entry['title']] = initials[entry['ticket']]
    if pick(desk, order, **opts) != layout:
        raise ValueError('different cards')
    return {**layout, 'cards': cards}


def validate(desk, order, folder, *, edition, paper, titles, required, limit=2):
    layout = pick(desk, order, edition=edition, paper=paper, titles=titles, limit=limit)
    expected = {line['ticket']: line['title'] for line in layout['lines']}
    if not expected or required != expected:
        raise ValueError('unexpected cards')
    if folder != set(expected.values()):
        raise ValueError('unknown folder')
    return layout


class Printer:
    def __init__(self, desk):
        self.desk = desk
        self.order = 91
        self.edition = 3
        self.titles = {'a': 'river', 'b': 'wood', 'c': 'sky'}

    def closed(self):
        return self.desk.offline

    def suggest(self, *, copies):
        detail = self.desk.read(self.order)
        stage = 'hold'
        if copies > 0:
            stage = 'draft'
        if self.closed() or self.desk.read(self.order)['generation'] != detail['generation']:
            stage = 'hold'
        return {'step': stage, 'power': 'none'}

    def proof(self, folder, *, copies, paper, required, limit=2):
        result = validate(self.desk, self.order, folder, edition=self.edition, paper=paper,
                          titles=self.titles, required=required, limit=limit)
        return result
'''
FILES = {"lib/press.py": SOURCE, "unrelated.py": SOURCE}
TICKET = "Assemble reviewed cards for a print order"
DETAIL = "Batch requires step draft"
INSTRUCTION = "Prepare preview_order in Printer from typeset through proof when suggest returns step draft as layout"

COMMON = '''import pytest
import press


class Desk:
    offline = False
    generation = 1

    def __init__(self):
        self.reads = 0

    def sequence(self, order):
        self.reads += 1
        assert order == 91
        return 'abc'

    def read(self, order):
        return {'generation': self.generation}


def test_old():
    assert press.Printer(Desk()).suggest(copies=2)['step'] == 'draft'
'''

TEST = '''

def test_assembled():
    printer = press.Printer(Desk())
    folder = {'river', 'wood'}
    data = dict(copies=3, paper='silk', initials={'a': 'EM', 'b': 'AH', 'c': 'JD'})
    stack = printer.preview_order(folder, **data)
    assert stack['cards'] == {'river': 'EM', 'wood': 'AH'}
    assert stack['power'] == 'none'
    assert stack['layout']['paper'] == 'silk'


def test_no_copies():
    printer = press.Printer(Desk())
    folder = {'river'}
    with pytest.raises(ValueError):
        printer.preview_order(folder, copies=0, paper='silk', initials={'a': 'EM'}, limit=1)
'''
EXTRA = '''

def test_first():
    desk = Desk()
    printer = press.Printer(desk)
    supplied = {'a': 'EM', 'c': 'JD'}
    result = printer.preview_order({'river'}, copies=1, paper='blue', initials=supplied, limit=1)
    assert supplied == {'a': 'EM', 'c': 'JD'}
    assert len(printer.titles) == 3
    assert result['cards'] == {'river': 'EM'}
    assert result['layout']['lines'] == [{'ticket': 'a', 'title': 'river'}]
    assert result['layout']['edition'] == 3 and desk.reads == 4


def test_no_promotion():
    desk = Desk()
    printer = press.Printer(desk)
    for bad in ({'b': 'OK'}, {'a': 'OK', 'd': 'OK'}, [], None):
        with pytest.raises(ValueError):
            printer.preview_order({'wood'}, copies=1, paper='red', initials=bad, limit=1)
    assert desk.reads == 1


@pytest.mark.parametrize('change', ['paper', 'unexpected', 'same_object'])
def test_replanned(monkeypatch, change):
    printer = press.Printer(Desk())
    original = press.typeset
    returned = []
    def plan(*args, **kwargs):
        assert kwargs['titles'] == {'a': 'river'} and kwargs['initials'] == {'a': 'EM'}
        result = original(*args, **kwargs)
        if change == 'paper':
            result['paper'] = 'other'
        if change == 'unexpected':
            result['extra'] = True
        returned.append(result)
        return result
    monkeypatch.setattr(press, 'typeset', plan)
    def run():
        return printer.preview_order({'river'}, copies=1, paper='blue', initials={'a': 'EM', 'b': 'AH'}, limit=1)
    if change == 'same_object':
        assert run()['cards'] == {'river': 'EM'}
    else:
        with pytest.raises(ValueError):
            run()
    assert 'cards' in returned[0]


@pytest.mark.parametrize('change', ['stale', 'offline', 'mismatch'])
def test_recheck(change):
    desk = Desk()
    printer = press.Printer(desk)
    original = printer.proof
    def preview(*args, **kwargs):
        result = original(*args, **kwargs)
        if change == 'offline':
            desk.offline = True
        if change == 'stale':
            desk.generation += 1
        if change == 'mismatch':
            result['lines'] = []
        return result
    printer.proof = preview
    with pytest.raises(ValueError):
        printer.preview_order({'river'}, copies=1, paper='red', initials={'a': 'EM'}, limit=1)
'''


def suite(tmp_path, tests=TEST):
    path = tmp_path / "test_press.py"
    path.write_text(COMMON + tests)
    return [path]


def propose(text=SOURCE, instruction=INSTRUCTION):
    return coding.propose(instruction, {"press.py": text})


def updated(text=SOURCE):
    answer = propose(text)
    assert answer["status"] == "proposed", answer.get("reason")
    return answer["revisions"][0]["updated"]


def withheld(answer):
    assert answer["status"] == "needs_clarification" and not answer["patch"], answer.get("patch")


def test_replay_on_renamed_roles():
    text = updated(SOURCE.replace("\n", "\r\n"))
    assert "\n" not in text.replace("\r\n", "")
    assert propose(text)["status"] == "already_satisfied"
    assert "def preview_order(self, folder, *, copies, paper, initials, limit=2)" in text


def test_question_reproducible_plan_and_new_checks(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    tests = suite(tmp_path)
    state = tmp_path / "store"
    with closing(WorldAdapter(seeds=())) as world:
        with pytest_checks(FILES, tests, python_root="lib", records=True) as checks:
            ask = world.repair_code_change(TICKET, FILES, checks=checks, budget=2)
        withheld(ask)
        assert "Printer.preview_order" in ask["reason"] and "draft" in ask["reason"], ask["reason"]
        assert ask["trials"] == 0
        world.save(state)
    with closing(WorldAdapter.load(state)) as world:
        req = ask["request_id"]
        with pytest_checks(FILES, tests, records=True) as original, \
                pytest_checks(FILES, tests, python_root="lib", records=True) as checks:
            with pytest.raises(ValueError, match="original Python import root"):
                world.clarify_code_repair(req, FILES, detail=DETAIL, checks=original)
            with pytest_checks(FILES, suite(tmp_path, TEST + "\n"), python_root="lib", records=True) as other:
                with pytest.raises(ValueError, match="same trusted record"):
                    world.clarify_code_repair(req, FILES, detail=DETAIL, checks=other)
            answer = world.clarify_code_repair(req, FILES, detail=DETAIL, checks=checks, budget=2)
        assert answer["status"] == "proposed" and answer["clarifies"] == req, answer.get("reason")
        assert answer["trials"] == 2 and answer["public_checks"] == "improved_twice"
        revision, = answer["revisions"]
        assert revision["path"] == "lib/press.py" and revision["updated"] == updated()
        graph = answer["native_graph"]
        assert sum(n["type"] == "CodeReviewedSelection" for n in graph["nodes"]) == 2
        assert sum(e["type"] == "next_step" for e in graph["edges"]) == 20
        assert sum(e["type"] == "checked_against" for e in graph["edges"]) == 2
        explain(graph)
        report = capsys.readouterr().err
        assert all(name in report for name in ("test_press.py", "Printer.preview_order", "pick", "typeset", "validate"))
        result = verify_proposal(world, answer["request_id"], answer, FILES, python_root="lib",
                                 pytest_files=suite(tmp_path, EXTRA))
    assert result["status"] == "improved" and len(result["fixed"]) == 8, result


@pytest.mark.parametrize("old,new", [
    ("titles[ticket]", "other[ticket]"),
    ("title = titles[ticket]", "title = titles[ticket]\n        title = 'oops'"),
    ("lines.append", "other.append"),
    ("'title': title", "'title': ticket"),
    ("{'ticket': ticket", "{'wrong': ticket"),
    ("'power': 'none'", "'power': 'go'"),
    ("'lines': lines", "'lines': []"),
    ("pick(desk, order, **opts) !=", "pick(desk, order, **opts) =="),
    ("    layout = pick(desk, order, **opts)", "    opts['limit'] = 1\n    layout = pick(desk, order, **opts)"),
    ("edition=edition, paper=paper", "edition=paper, paper=edition"),
    ("**layout,", "**other,"),
    ("'cards': cards", "'lines': cards"),
    ("return {**layout", "layout.clear()\n    return {**layout"),
    ("expected = {", "required = {}\n    expected = {"),
    ("required != expected", "required == expected"),
    ("required != expected", "True and required != expected"),
    ("line['ticket']: line['title']", "line['title']: line['ticket']"),
    ("for line in layout['lines']", "for line in layout['paper']"),
    ("for line in layout['lines']", "for line in layout['lines'] if line"),
    ("raise ValueError('unexpected cards')", "pass"),
    ("return layout", "return layout.copy()"),
    ("required, limit=2):\n        result", "required, limit=3):\n        result"),
    ("result = validate", "required = {}\n        result = validate"),
    ("titles=self.titles", "titles=self.other"),
    ("required=required", "required=self.titles"),
    ("limit=limit)\n        return result", "limit=1)\n        return result"),
    ("'generation'] != detail", "'generation'] == detail"),
    ("stage = 'draft'", "stage = 'other'"),
    ("stage = 'hold'\n        return", "stage = 'draft'\n        return"),
    ("self.edition = 3", "self.edition = 3\n        self.suggest = None"),
    ("class Printer:", "class Printer(Base):"),
    ("def pick", "dict = list\ndef pick"),
    ("def pick", "typeset = None\ndef pick"),
    ("    def proof", "    @staticmethod\n    def proof"),
])
def test_missing_or_conflicting_equations(old, new):
    assert old in SOURCE
    withheld(propose(SOURCE.replace(old, new)))


@pytest.mark.parametrize("old,new", [
    ("initial = self.desk", "initial = other.desk"),
    ("step'] != 'draft'", "step'] == 'draft'"),
    ("titles=chosen", "titles=self.titles"),
    ("initials=trusted", "initials=initials"),
    ("required=chosen", "required=self.titles"),
    ("inspected != selected", "False"),
    ("planned != {**selected", "False and planned != {**selected"),
    ("'generation'] != initial", "'generation'] == initial"),
    ("'layout': inspected", "'layout': planned"),
])
def test_partial_method_is_not_reused(old, new):
    text = updated()
    assert text.count(old) == 1
    withheld(propose(text.replace(old, new)))


@pytest.mark.parametrize("ticket,detail,example,records", [
    (TICKET, DETAIL, TEST, False),
    ("Assemble cards", DETAIL, TEST, True),
    ("Do not assemble reviewed cards", DETAIL, TEST, True),
    (TICKET, "Batch requires step hold", TEST, True),
    (TICKET, "Batch requires choice draft", TEST, True),
    (TICKET, DETAIL + "\nOther change", TEST, True),
    (TICKET, DETAIL, TEST.replace("copies=3", "unknown=3"), True),
    (TICKET, DETAIL, TEST.replace("limit=1", "other=1"), True),
    (TICKET, DETAIL, TEST.replace("stack['layout']", "stack['cards']"), True),
    (TICKET, DETAIL, TEST.replace("assert stack['power']", "stack = {}\n    assert stack['power']"), True),
])
def test_require_matching_scope_and_permission(tmp_path, ticket, detail, example, records):
    with pytest_checks(FILES, suite(tmp_path, example), records=records, python_root="lib") as checks:
        answer = coding.repair(f"{ticket}\n{detail}", FILES, checks=checks, budget=2)
    withheld(answer)
    assert answer["trials"] == 0
