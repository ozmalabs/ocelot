"""Exercise the same graph and the assessment boundary without a sibling checkout."""
import pytest

from evaluation.repository_coding import reused_ids as lab


STORY = lab.Story("bays", "taken", "pass_id", "code", "Bay", "PassError", "depot",
                  "MissingBay", "release", "assign", "other")
SOURCES = {
    "shop/state.py": '''class Record:
    def initialize(self):
        plan()
        self.bays: dict[str, Bay] = {}
        notify()

def restore(cache, record, payload):
    pass_id = int(record)
    if pass_id in cache.bays:
        raise PassError(f"project link {pass_id!r} already exists")
    remember_time()
    cache.bays[pass_id] = decode(record, payload)
''',
    "shop/allocate.py": '''def open_bay(code, account):
    def accept(stock):
        stock.depot(account)
        return update()
    return accept
''',
    "test_allocation.py": '''def test_invalid(session, intent, first):
    prepare()
    with pytest.raises(MissingBay):
        session.release(intent, first["pass_id"])
''',
}


def test_a_saved_instruction_across_three_fresh_files(tmp_path):
    session = tmp_path / "school"
    lab.teach(session)
    phrase = STORY.phrase()
    answer, runs = lab.preview(session, SOURCES, phrase=phrase, history=STORY.history)
    result = lab.apply(SOURCES, answer)
    assert runs == 11
    assert "self.taken: set[str] = set()" in result["shop/state.py"]
    assert "if pass_id in cache.taken:" in result["shop/state.py"]
    assert "cache.bays[pass_id] = decode(record, payload)\n    cache.taken.add(pass_id)" in result["shop/state.py"]
    assert "if code in stock.taken:" in result["shop/allocate.py"]
    assert 'session.assign(intent, "other", pass_id=first["pass_id"])' in result["test_allocation.py"]
    withheld, _ = lab.preview(session, SOURCES, phrase=phrase.replace("request code", "request unknown"),
                              history=STORY.history)
    assert not withheld["patch"] and withheld["pattern"] == "no_alternative"
    assert all(row["before"] == row["after"] for row in withheld["files"])


def test_unreviewed_bytes_are_rejected_even_when_they_leave_the_syntax_unchanged():
    old = dict.fromkeys(lab.PATHS, "n = 1\n")
    code = dict.fromkeys(lab.PATHS, "def f():\n        return 7\n")
    notes = "".join("        " + line for line in lab.NOTES.splitlines(True))
    expected = {**code, lab.STATE: "def f():\n" + notes + "        return 7\n"}
    assert not lab.score(old, code, expected, expected)[lab.STATE]["exact"]
    with pytest.raises(RuntimeError, match="unreviewed"):
        lab.score(old, {**code, lab.STORE: code[lab.STORE] + "\n"}, expected, expected)
    with pytest.raises(RuntimeError, match="reviewed"):
        lab.score(old, code, {**expected, lab.TEST: old[lab.TEST]}, expected)
