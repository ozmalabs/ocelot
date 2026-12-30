"""Move one demonstrated literal into the signature of another function."""
from contextlib import closing
from hashlib import sha256

import pytest

from domains.practice_keywords import declarations
from evaluation.repository_coding.binding_transfer import apply
from substrate.world_adapter import WorldAdapter


FILE = "order.py"
LIMITS = (
    ("boxes", "lot", "maximum", "128", ""),
    ("drinks", "cups", "size", "128", "owner, "),
)


def teach(w, examples=LIMITS, *, mode="count", verb="adjust"):
    lesson = None
    for fn, item, option, value, prefix in examples:
        def source(changed):
            parameter = ""
            if changed:
                marker = "" if mode == "list" else "*, "
                parameter = f", {marker}{option}={value}"
            term = option if changed else value
            expression = f"1 <= len({item}) <= {term}"
            if mode == "list":
                expression = f"wrap({item}, [{term}])"
            return f"def {fn}({prefix}{item}{parameter}):\n    return {expression}\n"

        info = w.preview_working_edits(FILE, source(True), parent=source(False), lesson_id=lesson, within=True,
                                       unit="function_definition/*", instruction=f"{verb} {option}")
        lesson, = info["lesson_ids"]
    return info


@pytest.fixture(scope="module")
def course(tmp_path_factory):
    session = tmp_path_factory.mktemp("lessons") / "checked"
    with closing(WorldAdapter(seeds=())) as w:
        result = teach(w)
        assert result["pattern"] == "supported"
        w.save(session)
    return session


def request(w, source, expected=None, *, keyword="ceiling", budget=6):
    readings = []
    item, = [d for d in declarations(source) if d["name"] == "bill"]
    del item["decorated"]
    record = dict(item, qualified="bill", error="TypeError", keywords=[keyword], supplied=item["positional"])

    def checker(path, text):
        readings.append(text)
        ok = text == expected
        return dict(sources={path: sha256(text.encode()).hexdigest()}, suite_sha256="a" * 64,
                    passed=["old", "new"] if ok else ["old"], failed=[] if ok else ["new"])

    def trace(path, text):
        assert source == text
        return checker(path, text), [dict(check="new", path=path, lines=[], call=record)]

    response = w.compare_working_lessons(FILE, source, checker=checker, coverage=trace, trial_budget=budget,
                                         rejected_keyword=True)
    assert len(readings) == response["lesson_comparison"]["runs"] <= budget
    return response, readings


OLD = """def bill(store, zone, selection):
    # preserve 128, including this comment
    width = 128 << store.scale
    if 1 <= len(selection.items) <= 128:
        return store.issue(width)
    return None
"""
NEW = OLD.replace("selection):", "selection, *, ceiling=128):").replace(" <= 128:", " <= ceiling:")
DECOY = OLD.replace("bill(", "quote(")


def test_only_the_comparison_in_the_implicated_function_after_restart(course):
    with closing(WorldAdapter.load(course)) as w:
        before, after = DECOY + OLD, DECOY + NEW
        response, readings = request(w, before, after)
        assert readings == [before, before, before, after, before, after]
        assert apply(dict(path=FILE, working=before), response) == after
        assert response["instruction"] == "adjust ceiling"
        role, = response["word_roles"]
        assert role["parameter"] and not role.get("forwarding")
        assert response["completion"]["location"]["parameter"]["default"] == "128"


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("vary,lessons", [
    (False, LIMITS), (True, (LIMITS[0], (*LIMITS[1][:3], "200", LIMITS[1][-1]))),
])
def test_copy_a_different_number_only_when_the_teaching_varies(reverse, vary, lessons):
    before, after = (text.replace("128", "47") for text in (OLD, NEW))
    with closing(WorldAdapter(seeds=())) as w:
        assert teach(w, lessons[::-1] if reverse else lessons)["pattern"] == "supported"
        response, readings = request(w, before, after)
        assert readings == [before, before] + ([before, after] * 2 if vary else [])
        assert bool(response["patch"]) == vary


@pytest.mark.parametrize("source", [
    OLD.replace(" <= 128:", " < 128:"),
    OLD.replace(" <= 128:", " <= 128.0:"),
    OLD.replace(" <= 128:", " <= 128 + 1:"),
    OLD.replace(" <= 128:", " <= max(128, 5):"),
    OLD.replace("    width =", "    test = 1 <= len(zone) <= 128\n    width ="),
    OLD.replace("    width =", "    ceiling = 5\n    width ="),
    OLD.replace("    width =", "    ceiling = 5\n    width =").replace("ceiling", "ｃeiling"),
    OLD.replace("    width =", "    def sub(): return 4\n    width ="),
    OLD.replace("    width =", "    temp = [j for j in zone]\n    width ="),
    OLD.replace("    width =", "    f = lambda: 1\n    width ="),
    OLD.replace("selection):", "selection=None):"),
    OLD.replace("selection):", "selection,):"),
])
def test_refuse_a_different_role_ambiguous_site_or_shadowing(course, source):
    with closing(WorldAdapter.load(course)) as w:
        reply, calls = request(w, source)
        assert not reply["patch"] and all(v == source for v in calls)


def test_same_number_elsewhere_does_not_supply_the_missing_occurrence(course):
    with closing(WorldAdapter.load(course)) as w:
        different = OLD.replace("<= 128:", "<= 12:")
        reply, calls = request(w, different)
        assert not reply["patch"] and calls == [different] * 2


def test_keep_the_default_and_old_signature_without_the_optional_keyword_marker():
    examples = [(a, b, c, "None", p) for a, b, c, _, p in LIMITS]
    with closing(WorldAdapter(seeds=())) as w:
        assert teach(w, examples, mode="list", verb="start")["pattern"] == "supported"
        before = "def bill(rows):\n    first, rest = split(rows)\n    return mix(first, combine([None], rest))\n"
        after = before.replace("rows):", "rows, fill=None):").replace("[None]", "[fill]")
        reply, calls = request(w, before, after, keyword="fill")
        assert reply["instruction"] == "start fill" and reply["patch"]
        assert calls == [before, before, before, after, before, after]


def test_an_unsuccessful_change_is_only_an_experiment(course):
    with closing(WorldAdapter.load(course)) as w:
        reply, calls = request(w, OLD)
        assert reply["pattern"] == "no_match" and not reply["patch"] and calls.count(NEW) == 2


def test_check_the_full_cost_before_any_changed_version(course):
    with closing(WorldAdapter.load(course)) as w:
        reply, calls = request(w, OLD, NEW, budget=5)
        assert reply["pattern"] == "over_budget" and calls == [OLD] * 2


GUARDED = """def bill(customer, items, notify=None):
    if 1 <= len(items) <= 128:
        return customer

    def extra():
        return 1 <= len(items) <= 128

    return [extra() for item in items]
"""
SAFE = GUARDED.replace("notify=None)", "notify=None, *, ceiling=128)").replace(
    "<= 128:", "<= normalize(ceiling):")


def protected(w, *, checks=("normalize", "normalize"), reverse=False):
    lesson = None
    examples = (
        ("arrange", "orders", "count", "stamp", ""),
        ("pack", "boxes", "bound", "seal", "team, "),
    )
    for i in (1, 0) if reverse else (0, 1):
        fn, key, word, action, prefix = examples[i]
        before = (f"def {fn}({prefix}{key}, {action}=None):\n"
                  f"    if 1 <= len({key}) <= 128:\n        return {action}\n"
                  f"    def details():\n        return {key}\n    return details()\n")
        use = f"{checks[i]}({word})" if checks[i] else word
        revised = before.replace("=None)", f"=None, *, {word}=128)").replace("<= 128", f"<= {use}")
        result = w.preview_working_edits(FILE, revised, parent=before, within=True, unit="function_definition/*",
                                         instruction=f"enforce {word}", lesson_id=lesson)
        lesson, = result["lesson_ids"]
    return result


@pytest.mark.parametrize("reverse", [False, True])
def test_preserve_the_demonstrated_call_and_the_whole_nested_function(reverse, tmp_path):
    saved = tmp_path / "prior"
    with closing(WorldAdapter(seeds=())) as w:
        assert protected(w, reverse=reverse)["pattern"] == "supported"
        w.save(saved)
    with closing(WorldAdapter.load(saved)) as w:
        before = "def normalize(limit):\n    return max(1, limit)\n\n" + GUARDED
        after = before.replace(GUARDED, SAFE)
        reply, calls = request(w, before, after)
        assert reply["instruction"] == "enforce ceiling"
        assert reply["completion"]["location"]["parameter"]["helper"] == "normalize"
        assert calls == [before, before, before, after, before, after]
        assert apply(dict(path=FILE, working=before), reply) == after


@pytest.mark.parametrize("checks", [("normalize", "clamp"), ("normalize", ""), ("abs", "normalize")])
def test_refuse_disagreement_on_the_new_use(checks):
    with closing(WorldAdapter(seeds=())) as w:
        result = protected(w, checks=checks)
        assert result["pattern"] != "supported"
        reply, calls = request(w, GUARDED, SAFE)
        assert not reply["patch"] and calls == [GUARDED, GUARDED]


@pytest.mark.parametrize("source", [
    GUARDED.replace("notify=None", "notify=False"),
    GUARDED.replace("notify=None", "notify"),
    GUARDED.replace("notify=None", "normalize=None"),
    GUARDED.replace("return customer", "return normalize(customer)"),
    GUARDED.replace("def extra()", "def extra(ceiling=7)"),
    GUARDED.replace("<= 128:", "<= 17:"),
    GUARDED.replace("    if 1", "    test = len(items) <= 128\n    if 1"),
    GUARDED.replace("def extra()", "def normalize()").replace("extra()", "normalize()"),
])
def test_never_transfer_a_check_to_another_scope_or_name(source):
    with closing(WorldAdapter(seeds=())) as w:
        assert protected(w)["pattern"] == "supported"
        reply, calls = request(w, source)
        assert not reply["patch"] and all(t == source for t in calls)
