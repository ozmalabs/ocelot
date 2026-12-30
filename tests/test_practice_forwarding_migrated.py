"""Follow a demonstrated connection between a parameter and a keyword use."""
from contextlib import closing
from hashlib import sha256

import pytest

from domains.practice_keywords import declarations
from evaluation.repository_coding.transfer import keyword_history as history
from substrate.world_adapter import WorldAdapter


FILE = "target.py"


@pytest.fixture
def model(tmp_path):
    path = tmp_path / "saved"
    history.teach(path)
    with closing(WorldAdapter.load(path)) as w:
        yield w


def ask(w, before, expected="", *, name="choose", option="receipt", alter=None):
    calls = []
    item, = [record for record in declarations(before) if record["name"] == name]
    del item["decorated"]
    call = dict(item, qualified=name, keywords=[option], supplied=item["positional"], error="TypeError")

    def check(path, text):
        assert path == FILE
        calls.append(text)
        if alter:
            alter(len(calls))
        return dict(sources={path: sha256(text.encode()).hexdigest()}, suite_sha256="4" * 64,
                    failed=[] if text == expected else ["add"],
                    passed=["old", "add"] if text == expected else ["old"])

    def trace(path, text):
        assert text == before
        return check(path, text), [dict(check="add", path=path, lines=[], call=call)]

    answer = w.compare_working_lessons(FILE, before, checker=check, coverage=trace,
                                       trial_budget=10, rejected_keyword=True)
    assert answer["lesson_comparison"]["runs"] == len(calls)
    assert answer["lesson_comparison"]["eligible"] == 2
    return answer, calls


@pytest.mark.parametrize("shape,instruction", [
    ("=None", "send receipt"), (": str | None = None", "relay receipt"),
])
def test_recognize_typed_and_plain_variations_of_the_demonstrated_function(model, shape, instruction):
    before = f"def choose(item, *, buyer{shape}):\n    return deliver(item, buyer=buyer)\n"
    target = before.replace(f"buyer{shape}", f"buyer{shape}, receipt{shape}").replace(
        "buyer=buyer", "buyer=buyer, receipt=receipt")
    result, calls = ask(model, before, target)
    assert result["instruction"] == instruction and result["patch"]
    assert calls.count(target) == 2 and len(calls) == 6
