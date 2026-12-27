"""Post-trial probes. Never feed these observations to a first submission."""
import ast
from dataclasses import replace
import json
from pathlib import Path

from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from . import grade
from .inputs import methods, tree
from .seal import load_case, selected


# These are new tests from the review. Keep them out of the frozen grading path.
LIBRARY = {
    "2ff5c5a2": """
    def test_longer_second(self):
        with self.assertRaises(mi.UnequalIterablesError):
            mi.sort_together(([8, 4], 'xyz'), strict=True)

    def test_normal_alignment(self):
        self.assertEqual(mi.sort_together(([8, 4], 'xyz')), [(4, 8), ('y', 'x')])
""",
    "42021782": """
    def test_omitted(self):
        self.assertIsNone(mi.first_true(iter(())))

    def test_explicit(self):
        self.assertIs(mi.first_true([0], False), False)

    def test_match(self):
        self.assertEqual(mi.first_true([0, 'a'], 'b'), 'a')
""",
    "e7331924": """
    def test_less_only(self):
        class Point:
            def __lt__(self, other):
                return False
        self.assertFalse(mi.is_sorted([Point(), Point()], strict=True))

    def test_directions(self):
        for desc in (False, True):
            self.assertTrue(mi.is_sorted([2, 2], reverse=desc))
            self.assertEqual(mi.is_sorted([4, 2], strict=True, reverse=desc), desc)
""",
    "7c8576f3": """
    def test_iterator(self):
        self.assertEqual(sorted(mi.distinct_permutations(iter('xyy'))),
                         [tuple(s) for s in ('xyy', 'yxy', 'yyx')])

    def test_repeated(self):
        self.assertEqual(list(mi.distinct_permutations([2, 2])), [(2, 2)])
""",
    "22cf656c": """
    def test_negative(self):
        def unused():
            raise AssertionError('read past limit')
            yield
        self.assertIs(mi.exactly_n(unused(), -4), False)

    def test_consumption(self):
        items = iter([1, 0, 1, 1, 8])
        self.assertIs(mi.exactly_n(items, 2), False)
        self.assertEqual(next(items), 8)

    def test_none(self):
        self.assertIs(mi.exactly_n([0, 0], 0), True)
""",
    "76f51e4f": """
    def test_lazy(self):
        def stream():
            yield 9
            raise AssertionError('eager consumption')
        out = mi.repeat_each(stream(), 3)
        self.assertEqual([next(out) for _ in range(3)], [9, 9, 9])

    def test_exhaust(self):
        self.assertEqual(list(mi.repeat_each(iter('yz'), 1)), ['y', 'z'])
""",
    "c2114352": """
    def test_backwards(self):
        from datetime import date, timedelta
        end = date(2001, 3, 1)
        day = timedelta(days=1)
        self.assertEqual(list(mi.numeric_range(end, end-2*day, -day)), [end, end-day])

    def test_integer(self):
        self.assertEqual(list(mi.numeric_range(-3, 5, 3)), [-3, 0, 3])
""",
    "f661ed5a": """
    def test_cancel(self):
        self.assertEqual(list(mi.running_mean([1e30, -3.0, 8.0], maxlen=1)), [1e30, -3, 8])

    def test_window(self):
        self.assertEqual(list(mi.running_mean([3, 1, -3], maxlen=2)), [3, 2, -1])
""",
    "de5ba0e9": """
    def test_value(self):
        self.assertEqual(mi.last([1, 2, 3], ['other']), 3)

    def test_empty(self):
        sentinel = ['other']
        self.assertIs(mi.last([], sentinel), sentinel)

    def test_negative_key(self):
        self.assertEqual(mi.last({-1: 5, 6: 7}), 6)

    def test_reverse_only(self):
        class Backwards:
            def __reversed__(self):
                return iter([7])
        self.assertEqual(mi.last(Backwards()), 7)
""",
    "7de169f7": """
    def test_reverse_only(self):
        class Backwards:
            def __reversed__(self):
                return iter([7])
        self.assertEqual(mi.last(Backwards()), 7)

    def test_disabled(self):
        class Values:
            __reversed__ = None
            def __iter__(self):
                return iter((2, 3))
        self.assertEqual(mi.last(Values(), ['other']), 3)

    def test_empty(self):
        marker = [9]
        self.assertIs(mi.last(iter(()), marker), marker)
""",
}

EXERCISES = {
    "bucketsort": """
    def test_sparse(self):
        self.assertEqual(run([6, 2, 0, 2], 7), [0, 2, 2, 6])
""",
    "find_in_sorted": """
    def test_found(self):
        self.assertEqual(run([-5, -1, 0, 2, 8, 10], -5), 0)

    def test_gap(self):
        self.assertEqual(run([-3, 0, 9], 4), -1)
""",
    "kth": """
    def test_repeat(self):
        data = [3, 8, 3, 1, 6, 3]
        self.assertEqual([run(data, i) for i in range(len(data))], sorted(data))
""",
    "lcs_length": """
    def test_offset(self):
        self.assertEqual(run('xbcy', 'qabc'), 2)

    def test_single(self):
        self.assertEqual(run('tttx', 't'), 1)
""",
    "lis": """
    def test_best_before_end(self):
        self.assertEqual(run([2, 3, 6, 8, 1]), 4)
""",
    "pascal": """
    def test_edges(self):
        self.assertEqual(run(7)[-1], [1, 6, 15, 20, 15, 6, 1])
""",
    "rpn_eval": """
    def test_subtraction(self):
        self.assertEqual(run([6.0, 11.0, '-']), -5.0)

    def test_division(self):
        self.assertEqual(run([-10.0, 2.0, '/']), -5.0)

    def test_nested(self):
        self.assertEqual(run([8.0, 2.0, '/', 1.5, '-']), 2.5)
""",
}


def supplement(case, group, name):
    path = "review_probes.py"
    if group == "library":
        prefix, body = "import more_itertools as mi", LIBRARY[name[:8]]
    else:
        prefix, body = f"from python_programs.{name} import {name} as run", EXERCISES[name]
    code = f"import unittest\n{prefix}\nclass Review(unittest.TestCase):\n{body}"
    return replace(case, fixtures={**case.fixtures, path: code}, names=methods(path, code))


def body(code):
    """Ignore one trailing standalone string after code, never a return value."""
    root = tree(code)
    if len(root.body) > 1:
        tail = root.body[-1]
        if isinstance(tail, ast.Expr) and isinstance(tail.value, ast.Constant) and isinstance(tail.value.value, str):
            root.body.pop()
    return ast.dump(root)


def review(args):
    inputs = selected(args.selection)
    manifest = json.loads(args.submissions.read_bytes())
    if manifest["selection_sha256"] != sha(args.selection.read_bytes()):
        raise ValueError("different selection")
    reports = []
    for group, keys in (("library", LIBRARY), ("exercises", EXERCISES)):
        entries = {e["id"]: e for e in manifest["groups"][group]}
        for row in inputs[group]:
            name = row["id"]
            if group == "exercises" and name not in keys:
                continue
            case = supplement(load_case(args, group, row, reference=True), group, name)
            parent, reference = case.measure(case.source), case.measure(case.reference)
            if not all(reference.values()):
                raise ValueError(f"reference failed extra tests on {name}: {reference}")
            candidates = {}
            for _, key, answer in grade.runs(entries[name], group, args.submissions.with_suffix(".private"),
                                             case.ticket, case.source):
                revision = grade.patch(case.source, answer)
                if revision:
                    files = {**case.source, revision["path"]: revision["updated"]}
                    token = corpus_id(files)
                    if token not in candidates:
                        candidates[token] = dict(
                            conditions=[], outcomes=case.measure(files),
                            same_body=all(body(files[k]) == body(case.reference[k]) for k in files))
                    candidates[token]["conditions"].append(key)
            reports.append(dict(id=name, parent=parent, reference=reference, candidates=candidates))
    return write(args.output, dict(schema="ocelot.transfer.probes.v1", probes_sha256=sha(Path(__file__).read_bytes()),
                                   submissions_sha256=sha(args.submissions.read_bytes()), cases=reports))
