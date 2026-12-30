"""Check the field experiment's selection and execution limits on synthetic files."""
from evaluation.repository_coding import field_transfer as fields


def test_only_plain_reads_on_a_named_receiver_can_be_damaged():
    raw = b"""row.left, row.right = row.right, row.left
bag["first"] = bag["last"]
row.run()
bag["run"]()
two.inner.first
bag['two words']
bag["es\\u0063aped"]
bag[name]
bag[0]
row.__dict__
"""
    sites = sorted(fields.reads(raw), key=lambda site: site.start)
    assert [(s.kind, s.receiver, s.word) for s in sites] == [
        ("attribute", "row", "right"), ("attribute", "row", "left"),
        ("index", "bag", "last"), ("attribute", "two", "inner")]


def test_a_mistake_leaves_another_copy_and_preserves_other_source_bytes():
    project = fields.PROJECTS["ozma"]
    raw = 'left("β", entry["marker"], entry[\'marker\'], entry["id"])\r\n'.encode()
    first = list(fields.sample(project, raw))
    assert first == list(fields.sample(project, raw))
    case, = first
    assert case["word"] == "marker" and case["wrong"] == "id"
    assert case["column"] in (raw.index(b"entry"), raw.index(b"entry", raw.index(b"entry") + 1))
    changed = fields.damage(raw, case)
    assert changed.count(b"marker") == 1 and changed.count(b"id") == 2
    assert fields.permitted(changed, raw, "index", "entry")
    assert not fields.permitted(changed, raw, "attribute", "entry")
    assert not fields.permitted(changed, raw.replace(b"\r", b""), "index", "entry")


def test_choose_distinct_faults_and_never_mix_receivers():
    project = fields.PROJECTS["ozma-sdk"]
    assert not list(fields.sample(project, b"a.left, a.left, b.right"))
    assert not list(fields.sample(project, b"a.left, a.right"))
    assert not list(fields.sample(project, b"a.x, a.y, a.z, a.q, a.r, a.s, a.x"))
    cases = list(fields.sample(project, b"a.x, a.y, a.z, a.q, a.r, a.x, a.y, a.z, a.q, a.r"))
    assert len(cases) == len({c["word"] for c in cases}) == 4
    assert cases == sorted(cases, key=lambda c: c["id"])


def test_allow_one_substitution_at_up_to_two_uses_and_nothing_else():
    raw = b"r.a, r.a, r.a, r.long, r.c, s.a, r.a()"
    permitted = raw.replace(b"r.a", b"r.long", 2)
    assert fields.permitted(raw, permitted, "attribute", "r")
    assert fields.permitted(raw, raw, "attribute", "r")
    for changed in (permitted + b" # changed", raw.replace(b"r.a", b"r.long", 3),
                    raw.replace(b"r.a", b"r.absent", 1), raw.replace(b"s.a", b"s.long"),
                    raw.replace(b"r.a()", b"r.c()"), raw.replace(b"r.a, r.a", b"r.long, r.c"),
                    raw.replace(b"r.a", b"s.a", 1), raw.replace(b"r.a", b"r['c']", 1)):
        assert not fields.permitted(raw, changed, "attribute", "r")
        assert not fields.permitted(raw, changed, "attribute", None)


def test_withheld_object_still_needs_a_known_word_on_the_same_object_and_no_other_edit():
    raw = b"left.id, right.id, right.name, left.name, other.code"
    proposed = raw.replace(b"right.id", b"right.name")
    assert fields.permitted(raw, proposed, "attribute", None)
    assert not fields.permitted(raw, proposed, "attribute", "left")
    assert not fields.permitted(raw, raw.replace(b".id", b".name"), "attribute", None)
    assert not fields.permitted(raw, raw.replace(b"left.id", b"left.code"), "attribute", None)


def test_apply_the_measured_bytes_in_a_separate_copy():
    from hashlib import sha256

    import pytest

    project = fields.PROJECTS["ozma"]
    patch = (f"--- a/{project.module}\n+++ b/{project.module}\n"
             "@@ -1 +1 @@\n-a = row.old\n+a = row.new\n")
    answer = dict(patch=patch, after=sha256(b"a = row.new\n").hexdigest())
    fields.replay_patch(project, b"a = row.old\n", answer)
    with pytest.raises(RuntimeError, match="patch and tested bytes differ"):
        fields.replay_patch(project, b"a = row.old\n", dict(answer, after="0" * 64))


def test_historical_field_instruction_hides_the_address_and_keeps_a_whole_file_comparison():
    from evaluation.repository_coding.call_history import field_candidates

    source = 'pair("π", box["before"])\nbox["before"] = 3\nuse(box[\'before\'], other.before)\n'
    isolated = source.replace("before", "after", 1)
    whole = "# extra\n" + isolated + "use(other)\n"
    answer, = field_candidates(source, whole, {0: 1})
    assert answer == ("read box before as after", "1:12", isolated, isolated.replace("'before'", "'after'"))
    assert not list(field_candidates(source, whole, {0: 0}))


def test_a_matching_spelling_does_not_make_an_unrelated_change_a_field_exercise():
    from evaluation.repository_coding.call_history import field_candidates

    source = "number = stock.count\n"
    for target in ("rate = stock.total", "number = stock.total()", "number = other.count",
                   "number = stock.total + 1", "number = stock['total']"):
        assert not list(field_candidates(source, target + "\n", {0: 0}))
    expected = "number = stock.total\n"
    assert list(field_candidates(source, expected, {0: 0})) == [
        ("choose total over count on stock", "1:10", expected, expected)]
    assert not list(field_candidates("stock.count = 1\n", "stock.total = 1\n", {0: 0}))


def test_both_operations_are_allowed_but_one_trial_cannot_mix_them():
    raw = b"left.id, left.name, left['id'], left['name']"
    key = raw.replace(b"'id'", b"'name'")
    field = raw.replace(b".id", b".name")
    assert fields.permitted(raw, key, None, None)
    assert fields.permitted(raw, field, None, None)
    assert not fields.permitted(raw, key.replace(b".id", b".name"), None, None)
    assert not fields.permitted(raw, field.replace(b"'name'", b"'id'"), None, None)
    assert not fields.permitted(raw, raw.replace(b".id", b".other"), None, None)
    assert not fields.permitted(raw, raw.replace(b"'id'", b"'unknown'"), None, None)
