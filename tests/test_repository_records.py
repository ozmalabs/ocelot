"""Supplying trusted tests and letting the editor inspect them are separate choices."""

from contextlib import closing
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, suite_checks
from domains.repository_pytest import pytest_checks
from scripts import ocelot_code as cli

guest = pytest.mark.skipif(not shutil.which("bwrap") or not Path("/usr/bin/python3").exists(),
                           reason="requires bubblewrap and system python3")
native = pytest.mark.skipif(not coding._ENGINE.is_file(), reason="build runners/coding")

SOURCE = """def accept(item):
    if (item['group'] != 'park'
            or item.get('shape') != 'circle'
            or item.get('size') != 7):
        raise ValueError('bad map key')
    return item
"""
SOURCES = {"src/legend.py": SOURCE}
SAMPLE = "point = {'group': 'park', 'shape': 'square', 'size': 7}\n"
TESTS = """import unittest
from legend import accept
# arbitrary fixture comments stay out of the graph
""" + SAMPLE + """
class Legend(unittest.TestCase):
    def test_current(self):
        self.assertEqual(accept(point), point)

    def test_wrong_shape(self):
        with self.assertRaisesRegex(ValueError, 'bad map key'):
            accept(dict(point, shape='triangle'))
"""


@pytest.fixture
def cases(tmp_path):
    file = tmp_path / "test_legend.py"
    file.write_text(TESTS)
    return file


@pytest.mark.parametrize("observe", [suite_checks, pytest_checks])
def test_reading_examples_is_explicit_and_pins_the_same_bytes_as_execution(cases, observe):
    with observe(SOURCES, [cases], python_root="src") as checks:
        assert checks.records is None
        digest = checks.suite_sha256
    with pytest.raises(ValueError, match="boolean"), observe(SOURCES, [cases], python_root="src", records="no"):
        pytest.fail("ambiguous opt-in")
    with observe(SOURCES, [cases], python_root="src", records=True) as checks:
        cases.write_text("raise AssertionError()\n")
        assert checks.suite_sha256 == digest
        assert checks.records == {cases.name: TESTS}
        assert (checks.root / cases.name).read_text() == TESTS
        with pytest.raises(TypeError):
            checks.records[cases.name] = ""


@pytest.mark.parametrize("options", [
    [],
    ["--repair-test", "t.C.test_point"],
    ["--repair-examples", "examples.json"],
    ["--load-session", "history", "--repair-from", "1", "--repair-suite", "t.py"],
    ["--load-session", "history", "--repair-from", "1", "--repair-pytest", "t.py"],
])
def test_reading_examples_requires_a_full_file_suite(options, capsys):
    with pytest.raises(SystemExit) as error:
        cli.main(["--ticket", "Match current keys", "--repair", "--repair-records", *options])
    assert error.value.code == 2
    assert "--repair-records needs" in capsys.readouterr().err


@native
@guest
def test_conflicting_file_can_only_withhold_the_change(cases, tmp_path):
    competing = tmp_path / "test_control.py"
    competing.write_text(TESTS.replace("square", "circle").replace("accept(point)", "dict(point)"))
    with suite_checks(SOURCES, [cases, competing], python_root="src", records=True) as checks:
        result = coding.repair("Match current keys", SOURCES, checks=checks)
        assert result["status"] == "needs_clarification" and result["trials"] == 0
        assert not result["revisions"] and not result["patch"]


@native
@guest
@pytest.mark.parametrize("style", ["suite", "pytest"])
@pytest.mark.parametrize("tracked", [False, True])
def test_record_edit_explains_one_replacement_and_survives_review(cases, tmp_path, capsys, style, tracked):
    from substrate.world_adapter import WorldAdapter

    repo = tmp_path / "work"
    source = repo / "src/legend.py"
    source.parent.mkdir(parents=True)
    source.write_text(SOURCE)

    def git(*cmd):
        return subprocess.check_output(
            ["git", "-C", repo, "-c", "user.name=Tester", "-c", "user.email=example@example.invalid",
             "-c", "commit.gpgsign=false", *cmd], text=True).strip()

    git("init", "-q")
    suite = source.with_name(cases.name)
    if tracked:
        suite.write_text("raise AssertionError('old tests')\n")
    git("add", "src")
    git("commit", "-qm", "parent")
    parent = git("rev-parse", "HEAD")
    common = ["--root", str(repo), "--python-root", "src"]
    selected = str(cases)
    if tracked:
        suite.write_text(TESTS)
        source.write_text("raise AssertionError('wrong source revision')\n")
        git("commit", "-qam", "changed")
        child = git("rev-parse", "HEAD")
        suite.write_text("raise AssertionError('working directory tests')\n")
        common += ["--tests-at", child]
        selected = "src/" + suite.name
    initial = source.read_bytes()
    saved, reply, review = (tmp_path / name for name in ("saved", "reply.json", "review"))
    assert cli.main([*common, "--revision", parent, "--ticket", "Match current keys", "--repair",
                     f"--repair-{style}", selected, "--repair-records", "--trial-budget", "2", "--save-session", str(saved),
                     "--json", "--explain"]) == 0
    raw = capsys.readouterr()
    assert "Compare item.shape with test_legend.py:4" in raw.err
    assert "arbitrary fixture comments" not in raw.out
    answer = json.loads(raw.out)
    assert answer["commit"] == parent and answer["corpus_sha256"] == corpus_id(SOURCES)
    if tracked:
        assert answer["test_commit"] == child and answer["separated_tests"] == answer["test_files"] == [selected]
    else:
        assert "test_commit" not in answer
    assert answer["status"] == "proposed" and answer["public_checks"] == "improved_twice"
    assert answer["trials"] == 2 and answer["files"] == 1
    assert answer["revisions"][0]["updated"] == SOURCE.replace("circle", "square")
    goal, = [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == "CodeRepairGoal"]
    assert goal["records_sha256"] == corpus_id({cases.name: TESTS})
    reply.write_text(raw.out)
    assert cli.main([*common, f"--verify-{style}", selected, "--load-session", str(saved),
                     "--proposal-json", str(reply), "--record-checks", str(answer["request_id"]),
                     "--save-session", str(review)]) == 0
    checked = json.loads(capsys.readouterr().out)
    if tracked:
        assert checked["test_commit"] == child and checked["separated_tests"] == [selected]
        assert "working directory tests" in suite.read_text()
    assert checked["status"] == "improved" and checked["preserved"] == 1
    assert len(checked["fixed"]) == 1 and checked["fixed"][0].endswith("test_current")
    assert source.read_bytes() == initial and cases.read_text() == TESTS
    with closing(WorldAdapter.load(review)) as world:
        assert coding.activity(world)["reported_comparisons"]["improved"] == 1


ORDERS = """def match(actual, expected, numbers):
    return all(type(actual[k]) is int for k in numbers) and actual == expected


def audit(batch):
    order_west_id = batch.get('order_west_id')
    order_east_id = batch.get('order_east_id')
    packing = batch.get('packing')
    delivery = batch.get('delivery')
    invoice = batch.get('invoice')
    receipt = batch.get('receipt')
    ready = (
        type(order_west_id) is int
        and order_west_id == 7
        and type(order_east_id) is int
        and order_east_id == 9
        and match(packing, {'order_id': order_west_id, 'city': 'Lima', 'unit_count': 1}, ('order_id', 'unit_count'))
        and match(delivery, {'order_id': order_east_id, 'city': 'Rome', 'unit_count': 1}, ('order_id', 'unit_count'))
        and match(invoice, {'order_id': order_east_id, 'city': 'Rome', 'unit_count': 1}, ('order_id', 'unit_count'))
        and match(receipt, {'order_id': order_west_id, 'city': 'Lima', 'unit_count': 1}, ('order_id', 'unit_count'))
    )
    if not ready:
        raise AssertionError("unexpected count")
"""
ORDER_FIXTURE = """import unittest
from orders import audit

sample = {
    'order_west_id': 7, 'order_east_id': 9, 'order_west_count': 3, 'order_east_count': 5,
    'packing': {'order_id': 7, 'city': 'Lima', 'unit_count': 3},
    'delivery': {'order_id': 9, 'city': 'Rome', 'unit_count': 5},
    'invoice': {'order_id': 9, 'city': 'Rome', 'unit_count': 5},
    'receipt': {'order_id': 7, 'city': 'Lima', 'unit_count': 3},
}


class Dispatch(unittest.TestCase):
    def test_current(self):
        audit(sample)

    def test_wrong_route(self):
        with self.assertRaises(AssertionError):
            audit(dict(sample, order_east_id=4))
"""
RULE = "Require a positive integer unit_count per order_id."
TICKET = "Use current order counts"
ORDER_SOURCES = {"src/orders.py": ORDERS}


@guest
@native
def test_saved_record_question_requires_same_tests_and_rebinds_without_copying_sample_values(tmp_path, capsys):
    from substrate.world_adapter import WorldAdapter

    tests = tmp_path / "test_orders.py"
    tests.write_text(ORDER_FIXTURE)
    saved = tmp_path / "question"
    with closing(WorldAdapter(seeds=())) as world:
        with suite_checks(ORDER_SOURCES, [tests], python_root="src", records=True) as checks:
            first = world.repair_code_change(TICKET, ORDER_SOURCES, checks=checks)
        assert first["status"] == "needs_clarification" and not first["trials"]
        assert RULE in first["reason"] and "4 records" in first["reason"]
        assert not first["patch"] and not first["revisions"]
        world.save(saved)

    with closing(WorldAdapter.load(saved)) as world:
        request = first["request_id"]
        for content, enabled in [(ORDER_FIXTURE + "\n", True), (ORDER_FIXTURE, False)]:
            tests.write_text(content)
            with suite_checks(ORDER_SOURCES, [tests], python_root="src", records=enabled) as checks:
                with pytest.raises(ValueError, match="same trusted record files"):
                    world.clarify_code_repair(request, ORDER_SOURCES, checks=checks, detail=RULE)
                assert checks.names is None
        with pytest_checks(ORDER_SOURCES, [tests], python_root="src", records=True) as checks:
            with pytest.raises(ValueError, match="same trusted record files"):
                world.clarify_code_repair(request, ORDER_SOURCES, checks=checks, detail=RULE)
            assert checks.names is None
        for reply in ("Yes", "Do not use " + RULE, RULE.replace("unit_count", "price"), RULE + "\n" + RULE):
            with suite_checks(ORDER_SOURCES, [tests], python_root="src", records=True) as checks:
                declined = world.clarify_code_repair(request, ORDER_SOURCES, checks=checks, detail=reply)
                assert declined["trials"] == 0 and not declined["revisions"]
        with suite_checks(ORDER_SOURCES, [tests], python_root="src", records=True) as checks:
            answer = world.clarify_code_repair(request, ORDER_SOURCES, checks=checks, detail=RULE)
        assert answer["status"] == "proposed" and answer["trials"] == 2
        assert answer["clarifies"] == request
        cli.explain(answer["native_graph"])
        log = capsys.readouterr().err
        assert "Match unit_count by order_id using test_orders.py:4" in log
        assert "order_west_count on lines 17, 20" in log and "order_east_count on lines 18, 19" in log
        revised = answer["revisions"][0]["updated"]
        assert "'unit_count': 1" not in revised
        for side in ("west", "east"):
            field = f"order_{side}_count"
            assert f"{field} = batch.get('{field}')" in revised
            assert f"type({field}) is int" in revised and f"{field} > 0" in revised
            assert revised.count("'unit_count': " + field) == 2
        # Use another consistent example only after the change is saved.
        tests.write_text(ORDER_FIXTURE.replace(": 3", ": 11").replace(": 5", ": 13"))
        from domains.repository_checks import verify_proposal

        report = verify_proposal(world, answer["request_id"], answer, ORDER_SOURCES,
                                 suite_files=[tests], python_root="src")
        assert report["fixed"] == ["test_orders.Dispatch.test_current"] and report["preserved"] == 1


@guest
@native
@pytest.mark.parametrize("mutation", [
    lambda t: t.replace("'unit_count': 3", "'unit_count': 5", 1),
    lambda t: t.replace("'order_east_count': 5", "'other': 5"),
    lambda t: t.replace("'city': 'Rome'", "'city': 'Lima'", 1),
    lambda t: t.replace("'order_id': 9", "'order_id': 7", 1),
    lambda t: t.replace(": 3", ": 5"),
    lambda t: t.replace("'unit_count': 3", "'unit_count': 3, **{}", 1),
    lambda t: t.replace("'packing':", "'other':", 1),
    lambda t: t + "\nother = {'order_west_id': 7, 'order_east_id': 9, 'order_west_count': 8}\n",
])
def test_partial_or_conflicting_examples_do_not_authorize_a_link(tmp_path, mutation):
    tests = tmp_path / "test_orders.py"
    tests.write_text(mutation(ORDER_FIXTURE))
    with suite_checks(ORDER_SOURCES, [tests], python_root="src", records=True) as checks:
        answer = coding.repair(TICKET + "\n" + RULE, ORDER_SOURCES, checks=checks)
    assert answer["status"] == "needs_clarification" and not answer["trials"]
    assert not answer["revisions"]


@guest
@native
@pytest.mark.parametrize("old,new", [
    ("    packing =", "    order_west_count = 11\n    packing ="),
    ("    packing =", "    order_east_id = 9\n    packing ="),
    ("    packing =", "    batch = dict(batch)\n    packing ="),
    ("    order_east_id =", "    spare = 4\n    order_east_id ="),
    ("    ready =", "    extra = {'unit_count': 1}\n    ready ="),
    ("type(order_west_id) is int", "isinstance(order_west_id, int)"),
    ("'unit_count': 1}", "'unit_count': 2}"),
    ("('order_id', 'unit_count')", "('order_id',)"),
    ("'order_id': order_west_id", "'order_id': 7"),
    ("    if not ready:", "    if not ready and batch:"),
])
def test_unbound_or_partial_links_never_apply_a_subset(tmp_path, old, new):
    tests = tmp_path / "test_orders.py"
    tests.write_text(ORDER_FIXTURE)
    modified = {"orders.py": ORDERS.replace(old, new, 1)}
    assert ORDERS != modified["orders.py"]
    with suite_checks(modified, [tests], records=True) as checks:
        answer = coding.repair(TICKET + "\n" + RULE, modified, checks=checks)
    assert answer["status"] == "needs_clarification" and not answer["trials"]
    assert not answer["revisions"]


@guest
@native
@pytest.mark.parametrize("remove,add", [(6, None), (14, None), (17, None), (None, 18)])
def test_repeated_use_inference_requires_every_relevant_trace(tmp_path, remove, add):
    tests = tmp_path / "test_orders.py"
    tests.write_text(ORDER_FIXTURE)
    with suite_checks(ORDER_SOURCES, [tests], python_root="src", records=True) as checks:
        measure = checks.measure

        def change_trace(revision=None, *, trace=False):
            observed = measure(revision, trace=trace)
            if trace:
                hit, = [t for t in observed["traces"] if t["check"].endswith("test_current")]
                if remove:
                    hit["lines"].remove(remove)
                if add:
                    hit["lines"].append(add)
            return observed

        checks.measure = change_trace
        answer = coding.repair(TICKET + "\n" + RULE, ORDER_SOURCES, checks=checks)
    assert not answer["trials"] and not answer["revisions"]


@guest
@native
def test_crlf_and_full_file_scope_survive_a_coordinated_repair(tmp_path):
    tests = tmp_path / "test_orders.py"
    tests.write_text(ORDER_FIXTURE)
    files = {"orders.py": ORDERS.replace("\n", "\r\n")}
    with suite_checks(files, [tests], records=True) as checks:
        declined = coding.repair("In elsewhere(), use counts\n" + RULE, files, checks=checks)
        assert not declined["trials"] and not declined["revisions"]
        result = coding.repair("In audit(), use counts\n" + RULE, files, checks=checks)
    assert result["status"] == "proposed", result["reason"]
    assert "\n" not in result["revisions"][0]["updated"].replace("\r\n", "")


REGISTER = """def check(ok, text):
    if not ok:
        raise ValueError(text)

def unpack(packet, stop):
    box = packet.get('box', {})
    check(set(box.get('marks')) == {'lime', 'teal'}, 'marks')
    check(box.get('total') == 6, 'size')
    check(box.get('style') == 'tall', 'style')
    if stop == 1:
        return 'box'
    tag = packet.get('tag', {})
    check(tag == {'sku_key': 6, 'left': 'no', 'label': 'A', 'first': False}, 'label')
    if stop == 2:
        return 'tag'
    check(packet.get('labels') == {'steps': ['aa', 'zz'], 'rows': 9}, 'order')
    return 'labels'
"""
REGISTER_CASES = """import unittest
from boxes import unpack


def packet():
    return {
        'box': {'marks': ['teal', 'aqua', 'lime'], 'total': 6, 'style': 'tall'},
        'tag': {'sku_name': 'fizzy', 'left': 'no', 'label': 'A', 'first': False},
        'labels': {'steps': ['aa', 'mm', 'zz'], 'rows': 9},
    }


class Labels(unittest.TestCase):
    def test_box(self):
        self.assertEqual(unpack(packet(), 1), 'box')

    def test_tag(self):
        self.assertEqual(unpack(packet(), 2), 'tag')

    def test_complete(self):
        self.assertEqual(unpack(packet(), 3), 'labels')

    def test_order(self):
        data = packet()
        data['labels']['steps'].reverse()
        with self.assertRaisesRegex(ValueError, 'order'):
            unpack(data, 3)

    def test_control(self):
        data = packet()
        data['box']['marks'] = ['aqua']
        with self.assertRaisesRegex(ValueError, 'marks'):
            unpack(data, 3)
"""


@native
@guest
@pytest.mark.parametrize("observer", [suite_checks, pytest_checks])
def test_record_changes_follow_new_traces_on_each_overlay(tmp_path, observer, capsys):
    text = REGISTER.replace("\n", "\r\n")
    files = {"boxes.py": text}
    tests = tmp_path / "test_parcels.py"
    tests.write_text(REGISTER_CASES)
    with observer(files, [tests], records=True) as checks:
        calls = []
        original = checks.observe

        def remember(probe, revision):
            calls.append((probe["phase"], probe.get("trace_revision", False)))
            return original(probe, revision)

        checks.observe = remember
        result = coding.repair("Accept updated parcels", files, checks=checks, budget=4)
        assert calls == [("parent", False), ("candidate", True), ("candidate", True),
                         ("candidate", False), ("confirmation", False)]
        revision, = result["revisions"]
        expected = (text.replace("'lime', 'teal'", "'lime', 'teal', 'aqua'")
                    .replace("'sku_key': 6", "'sku_name': 'fizzy'").replace("'aa', 'zz'", "'aa', 'mm', 'zz'"))
        assert revision["updated"] == expected and result["public_checks"] == "improved_twice"
        cli.explain(result["native_graph"])
        seen = capsys.readouterr().err
        assert "Step 1 would add a set member in box.marks" in seen
        assert "Step 2 would replace a field and its value in tag.sku_key -> sku_name" in seen
        assert "Step 3 would insert a list item in labels.steps" in seen
        assert seen.count("candidate incomplete") == 2 and "confirmation improved" in seen
        assert (checks.root / "boxes.py").read_bytes() == text.encode()


@native
@guest
@pytest.mark.parametrize("variation,limit", [("contradiction", 1), ("lost_fix", 2), ("budget", 2)])
def test_partial_record_changes_never_escape_even_when_more_checks_pass(tmp_path, variation, limit):
    cases = REGISTER_CASES
    if variation == "contradiction":
        cases += """
def alternate():
    return {'tag': {'sku_name': 'other', 'left': 'no', 'label': 'A', 'first': False}}
"""
    if variation == "lost_fix":
        cases += """
    def test_expect_old_tag_failure(self):
        with self.assertRaisesRegex(ValueError, 'label'):
            unpack(packet(), 2)
"""
    tests = tmp_path / "test_parcels.py"
    tests.write_text(cases)
    files = {"boxes.py": REGISTER}
    with suite_checks(files, [tests], records=True) as checks:
        result = coding.repair("Update parcels", files, checks=checks, budget=3 if variation == "budget" else 9)
    assert result["status"] == "needs_clarification" and result["trials"] == limit
    assert not result["revisions"] and not result["patch"]
    receipts = [n["attrs"] for n in result["native_graph"]["nodes"] if n["type"] == "CodeRepairObservation"]
    assert int(receipts[-1]["passed"]) > int(receipts[0]["passed"])
    assert not any(n["type"] == "CodeProposal" for n in result["native_graph"]["nodes"])


@guest
@pytest.mark.parametrize("records,probe", [
    (False, {}), (True, {"only": ["a"]}), (True, {"questions": []}),
    (True, {"phase": "confirmation"}), (True, {"trace_revision": "yes"}),
])
def test_revision_traces_require_explicit_records_and_the_whole_candidate(tmp_path, records, probe):
    tests = tmp_path / "test_parcels.py"
    tests.write_text(REGISTER_CASES)
    with suite_checks({"boxes.py": REGISTER}, [tests], records=records) as checks:
        with pytest.raises(ValueError, match="complete record candidate"):
            checks.observe({"trace_revision": True, "phase": "candidate", **probe}, {})
