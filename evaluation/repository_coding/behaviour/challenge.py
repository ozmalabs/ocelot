"""Probe passing alternatives and a regressing patch after the first comparison.

These checks were designed after seeing solutions. They test disagreement,
never promote a patch to the original automatic score.
"""
import argparse
from pathlib import Path

from domains.repository_checks import sha
from ..repair.fixtures import write
from ..run import require
from ..transfer import grade as patches
from ..transfer.sibling_history import observe, results
from . import cases, grade, large, submit

PROBES = {
    "f8fbb41e4134f460d2d5ac67088596bdfacf7cc8": """
from pydash import join


class OnlyIterable:
    def __bool__(self):
        raise AssertionError('not a truth value')

    def __iter__(self):
        yield 'salt'
        yield 'pepper'


class FalseIterable(OnlyIterable):
    def __bool__(self):
        return False


def test_no_truth_check():
    assert join(OnlyIterable(), '/') == 'salt/pepper'


def test_falsy_contents():
    assert join(FalseIterable(), '/') == 'salt/pepper'


def test_none():
    assert join(None, '/') == ''
""",
    "d0a00fb86062f1b80f0f256fef3b9ff46f6d9bd6": """
from pydash import sample_size


def test_zero_is_a_count():
    assert sample_size(['only'], 0) == []


def test_none_is_default():
    assert sample_size(['only'], None) == ['only']


def test_fewer_than_requested():
    assert sorted(sample_size(['a', 'b'], 10)) == ['a', 'b']
""",
    "609cabe932a1ea1423b24568644945abb1b8bb84": """
from boltons.setutils import IndexedSet


def test_item_after_gap():
    items = IndexedSet(range(32))
    items.remove(4)
    assert items[8] == 9
""",
    "8c3fc2850693eacd2f2f8c95e7581adbb65b1269": """
from boltons.strutils import pluralize


def test_other_final_consonant():
    assert pluralize('cat') == 'cats'
""",
    "25e8d6b18ecba58d358c8f46a5cea554f99bdfb2": """
from boltons.listutils import BarrelList


def test_second_segment():
    items = BarrelList()
    items.lists = [[0, 1, 2], [3, 4, 5]]
    items.insert(4, 'A')
    assert list(items) == [0, 1, 2, 3, 'A', 4, 5]
""",
    "467fb8dfa466b2bf7daa678f6829fb01ec8fe840": """
import pytest
from click.testing import CliRunner


class MissingDefault(CliRunner):
    def get_default_prog_name(self, cli):
        raise RuntimeError('no name')


class Command:
    def main(self, *args, **kwargs):
        pass


def test_runner_default_failure_escapes():
    with pytest.raises(RuntimeError, match='no name'):
        MissingDefault().invoke(Command())
""",
    "d251cb0abc9b0dbda2402d4d831c18718cfb51bf": """
from click.types import ParamType


class Dynamic(ParamType):
    calls = 0

    @property
    def name(self):
        self.calls += 1
        return str(self.calls)


def test_property_read_once():
    assert Dynamic().to_info_dict()['name'] == '1'


def test_property_read_twice():
    assert Dynamic().to_info_dict()['name'] == '2'
""",
}


def check(case, files, probe):
    if isinstance(case, large.Batched):
        with case._stage(files, {"test_additional.py": probe}) as checks:
            return results(checks.measure())
    with observe(files, {"test_additional.py": probe}, "pytest", case.root) as checks:
        return results(checks.measure())


def compare(libraries, selection, revised, calibration):
    rows, key = submit.selection(selection, calibration)
    entries, metadata = grade.verify(revised, rows["cases"], "revised", key)
    items = []
    for row, entry in zip(rows["cases"], entries, strict=True):
        if row["id"] not in PROBES:
            continue
        case = submit.load(libraries, row)
        record = grade.read(revised, entry, row, "public", "revised")
        edit = patches.patch(case.files, record["answer"])
        probe = PROBES[row["id"]]
        variants = dict(parent=case.files, reference=cases.reference(libraries, row, case),
                        candidate={**case.files, edit["path"]: edit["updated"]})
        observations = {label: check(case, files, probe) for label, files in variants.items()}
        require(all(set(v) == set(observations["reference"]) for v in observations.values()),
                "unexpected extra test selection")
        items.append(dict(id=row["id"], additional_sha256=sha(probe.encode()), observations=observations,
                          patch_sha256=sha(record["answer"]["patch"].encode())))
    require(len(items) == (2 if calibration or key == submit.LARGE else 3), "wrong challenge set")
    return dict(schema="ocelot.behaviour.challenge.v1", calibration=calibration,
                submissions_sha256=metadata["submissions_sha256"], probes=items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("libraries", "selection", "revised", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--calibration", action="store_true")
    args = parser.parse_args()
    print(write(args.output, compare(args.libraries, args.selection, args.revised, args.calibration)))


if __name__ == "__main__":
    main()
