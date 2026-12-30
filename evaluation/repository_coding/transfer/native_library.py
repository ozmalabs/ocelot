"""Give a saved learner only a module and three checks. Seal both answers before grading."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import signal
from tempfile import TemporaryDirectory

from domains.repository_checks import RUNNER, sha, unittest_checks
from ..repair.fixtures import write
from . import inputs


BUDGET = 64
SECONDS = 240
CONDITIONS = ("lessons", "bindings")
DEVELOPMENT = "82274df6116298ff79a1395a339bfc1c4476fb62700f809ef41b2de01f9195e8"
FRESH = "db475096015745dc487e6ed965e8f0c42d0b9d892adc1e64498d961505c0c4a4"
ROOT = Path(__file__).resolve().parents[3]


def cohort(selection):
    if selection is None:
        path = ROOT / "evaluation/reports/ocelot_transfer_20261227"
        rows = []
        for origin in (path, path / "holdout"):
            rows.extend(json.loads((origin / "selection.json").read_bytes())["library"])
        expected = DEVELOPMENT
    else:
        rows = json.loads(selection.read_bytes())["library"]
        expected = FRESH
    if inputs.digest(rows) != expected or any(len(row["public"]) != 3 for row in rows):
        raise ValueError("use the frozen inventory")
    return rows


def load_case(repo, row, six, *, reference=False):
    case = inputs.library(repo, row, six, reference=reference)
    if (any(row[k] != value for k, value in case.identity().items())
            or not set(row["public"]).issubset(case.names)):
        raise ValueError("changed inputs")
    return case


class PublicChecks:
    """The graph calls for original or changed bytes. Count even failed measurements."""

    def __init__(self, suite, path, source):
        self.suite = suite
        self.path = path
        self.source = source
        self.runs = []

    def measure(self, path, source, trace):
        if path != self.path or len(self.runs) >= BUDGET or trace and source != self.source:
            raise ValueError("measurement outside the supplied task")
        current = dict(source=sha(source.encode()), trace=trace)
        self.runs.append(current)
        revision = None if self.source == source else dict(path=path, updated=source)
        result = self.suite.measure(revision, trace=trace)
        if "invalid" in result or sorted(result["passed"] + result["failed"]) != sorted(self.suite.names):
            raise ValueError("invalid observation")
        report = dict(sources={path: current["source"]}, suite_sha256=self.suite.suite_sha256,
                      passed=result["passed"], failed=result["failed"])
        current.update(outcome=inputs.digest(report), failed=len(report["failed"]))
        if not trace:
            return report
        rows = [r for r in result["traces"] if r["path"] == path]
        present = {r["check"] for r in rows}
        rows.extend(dict(check=k, path=path, lines=[]) for k in report["failed"] if k not in present)
        current.update(visits=inputs.digest(rows))
        return report, rows

    def __call__(self, path, source):
        return self.measure(path, source, False)

    def coverage(self, path, source):
        return self.measure(path, source, True)


def respond(state, observer, mode):
    from substrate.world_adapter import WorldAdapter

    if mode not in CONDITIONS:
        raise ValueError("unknown study condition")
    with closing(WorldAdapter.load(state)) as w:
        result = w.compare_working_lessons(observer.path, observer.source, checker=observer, coverage=observer.coverage,
                                           trial_budget=BUDGET, compare_bindings=mode == "bindings")
    report = result["lesson_comparison"]
    if report["runs"] != len(observer.runs) or bool(result["patch"]) != (report["status"] == "selected"):
        raise ValueError("inconsistent measurement report")
    chosen = {k: result[k] for k in ("before", "after", "patch", "status", "changed")}
    plans = report.get("planned", report["alternatives"])
    # Keep words and test source private. Retain the disposition of every eligible lesson.
    return dict(**chosen, decision=report["status"], eligible=report["eligible"], total=report["total"],
                alternatives=[[r["request"].split()[0], r["status"]] for r in plans],
                instruction_sha256=inputs.digest(result.get("instruction")), bound=report["upper_bound"])


def limited(state, observer, mode):
    def expire(signum, frame):
        raise TimeoutError

    previous = signal.signal(signal.SIGALRM, expire)
    try:
        signal.alarm(SECONDS)
        return respond(state, observer, mode)
    except Exception as exc:
        return dict(decision="error", reason=type(exc).__name__)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


def filename(index, mode):
    return f"{index:02d}-{mode}.json"


def manifest(rows):
    return dict(schema="ocelot.library.answers.v1", inventory=inputs.digest(rows),
                runner=sha(RUNNER.read_bytes()), seed=sha((ROOT / "seeds/binding_transfer.json").read_bytes()),
                examples=sha(Path(__file__).with_name("native_examples.py").read_bytes()),
                conditions=list(CONDITIONS), budget=BUDGET, seconds=SECONDS)


def seal(repo, six, selection, output):
    from .native_examples import teach

    rows = cohort(selection)
    plan = manifest(rows)
    output.mkdir(mode=0o700)
    answers = []
    with TemporaryDirectory() as tmp:
        state = Path(tmp) / "taught"
        teach(state)
        # Each request starts from the same unmodified session.
        for i, row in enumerate(rows):
            case = load_case(repo, row, six)
            path = row["module"]
            for mode in CONDITIONS:
                with unittest_checks({**case.source, **case.fixtures}, row["public"]) as checks:
                    observer = PublicChecks(checks, path, case.source[path])
                    answer = limited(state, observer, mode)
                    private = dict(task=inputs.digest(row), mode=mode, answer=answer, observations=observer.runs)
                    answers.append(write(output / filename(i, mode), private))
            print(f"{i + 1}/{len(rows)} pairs recorded", flush=True)
    print(write(output / "sealed.json", dict(**plan, answers=answers)))


def options(grade=False):
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("six", type=Path)
    parser.add_argument("private", type=Path)
    if grade:
        parser.add_argument("output", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--development", action="store_true")
    group.add_argument("--selection", type=Path, help="fresh preflight JSON")
    return parser.parse_args()


if __name__ == "__main__":
    args = options()
    seal(args.repo, args.six, args.selection, args.private)
