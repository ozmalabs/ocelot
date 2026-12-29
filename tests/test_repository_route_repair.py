"""Multi-module trials inferred from calls rejected before Python function entry."""
from contextlib import closing
import shutil

import pytest

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha, suite_checks, verify_proposal
from domains.repository_pytest import pytest_checks
from scripts.ocelot_code import explain
from tests.test_repository_routes import API, COMMON, COPY, FILES, INPUT, OUTPUT

pytestmark = pytest.mark.skipif(not coding._ENGINE.is_file() or not shutil.which("bwrap"),
                                reason="requires native editor and bubblewrap")
TICKET = "Propagate the ceiling to checked operations"
POLICY = "Policy " + COPY.split(" using ")[1]
COMPLETE = INPUT + '''
    def test_separate(self):
        self.assertFalse(maybe(self.store, lambda: None, enabled=False, ceiling=4))
'''


def suite(tmp_path, body=COMPLETE):
    path = tmp_path / "test_client.py"
    path.write_text(COMMON + body)
    return [path]


def nodes(answer, kind):
    return [n["attrs"] for n in answer["native_graph"]["nodes"] if n["type"] == kind]


def withheld(answer):
    assert answer["status"] == "needs_clarification", answer.get("reason")
    assert not answer["patch"] and not answer["revisions"]
    assert not nodes(answer, "CodeProposal")


@pytest.mark.parametrize("observer", [suite_checks, pytest_checks])
def test_recover_hidden_call_and_verify_joint_change_after_restart(tmp_path, capsys, observer):
    from substrate.world_adapter import WorldAdapter

    # Duplicates outside the import root are not candidate sites.
    files = {**FILES, **{"source/" + k: v.replace("\n", "\r\n") for k, v in FILES.items()}}
    paths = suite(tmp_path)
    session = tmp_path / "session"
    with closing(WorldAdapter(seeds=())) as agent:
        with observer(files, paths, python_root="source", routes=True) as checks:
            answer = agent.repair_code_change(TICKET, files, checks=checks, budget=3)
        assert answer["status"] == "proposed", answer.get("reason")
        assert answer["trials"] == 3 and answer["public_checks"] == "improved_twice"
        assert answer["corpus_sha256"] == corpus_id(files)
        agent.save(session)
    candidates = nodes(answer, "CodeRepairCandidate")
    assert [c["replacement"] for c in candidates] == [
        "Route ceiling from Store.batch via store to maybe record",
        "Route ceiling from Store.batch via store to maybe record replace_all",
    ]
    edits = {r["path"]: r["updated"] for r in answer["revisions"]}
    assert set(edits) == {"source/demo/api.py", "source/demo/extra.py", "source/demo/record.py"}
    assert all("\n" not in text.replace("\r\n", "") for text in edits.values())
    records = nodes(answer, "CodeRepairObservation")
    assert [n["status"] for n in records] == ["baseline", "incomplete", "improved", "improved"]
    assert [n["failed"] for n in records] == ["3", "2", "0", "0"]
    assert len({n["trial"] for n in records}) == 4
    assert records[2]["sha256"] == records[3]["sha256"] == corpus_id(edits)
    assert records[1]["sha256"] != corpus_id(edits)
    assert {n["name"] for n in nodes(answer, "CodeRejectedCaller")} == {"record", "maybe", "replace_all"}
    assert "plan_sha256" not in nodes(answer, "CodeProposal")[0]
    explain(answer["native_graph"])
    report = capsys.readouterr().err
    assert "candidate incomplete" in report and candidates[1]["replacement"] in report
    with closing(WorldAdapter.load(session)) as agent:
        result = verify_proposal(agent, answer["request_id"], answer, files, python_root="source", suite_files=paths)
        assert result["status"] == "improved" and len(result["fixed"]) == 3
        assert result["preserved"] == 1


def test_export_needs_explicit_policy_and_identical_suite_on_resume(tmp_path):
    from substrate.world_adapter import WorldAdapter

    paths = suite(tmp_path, OUTPUT)
    session = tmp_path / "session"
    with closing(WorldAdapter(seeds=())) as agent, suite_checks(FILES, paths, routes=True) as checks:
        ask = agent.repair_code_change("Bound copies by ceiling", FILES, checks=checks)
        withheld(ask)
        assert "Policy" in ask["reason"] and "Ledger.data" in ask["reason"] and ask["trials"] == 0
        assert nodes(ask, "CodeRejectedCaller") == [{"name": "Store.save"}]
        agent.save(session)
    with closing(WorldAdapter.load(session)) as agent:
        req = ask["request_id"]
        with suite_checks(FILES, paths) as normal, suite_checks(FILES, paths, routes=True) as original:
            with pytest.raises(ValueError, match="same route suite"):
                agent.clarify_code_repair(req, FILES, detail=POLICY, checks=normal)
            paths[0].write_text(COMMON + OUTPUT + "\n")
            with suite_checks(FILES, paths, routes=True) as changed:
                with pytest.raises(ValueError, match="same route suite"):
                    agent.clarify_code_repair(req, FILES, detail=POLICY, checks=changed)
            proposal = agent.clarify_code_repair(req, FILES, detail=POLICY, checks=original, budget=2)
        assert proposal["status"] == "proposed", proposal.get("reason")
        assert proposal["clarifies"] == req
        assert nodes(proposal, "CodeRepairCandidate")[0]["replacement"] == COPY
        assert proposal["trials"] == 2
        assert {r["path"] for r in proposal["revisions"]} == {"demo/api.py", "demo/ledger.py"}


def test_no_progress_or_not_enough_time_never_releases_partial_files(tmp_path):
    for body, reason in [(INPUT, "separate checks"), (COMPLETE, "partial route")]:
        with suite_checks(FILES, suite(tmp_path, body), routes=True) as checks:
            answer = coding.repair(TICKET, FILES, checks=checks, budget=2)
        withheld(answer)
        assert reason in answer["reason"] and answer["trials"] == 1


@pytest.mark.parametrize("ticket", ["Do not add ceiling support", "Support unrelated work", "Observe the ceiling",
                                   TICKET + "\n" + POLICY])
def test_rejection_does_not_override_scope(tmp_path, ticket):
    with suite_checks(FILES, suite(tmp_path), routes=True) as checks:
        answer = coding.repair(ticket, FILES, checks=checks)
    withheld(answer)
    assert answer["trials"] == 0


@pytest.mark.parametrize("other", [{"other.py": API}, {"second.py": "def record(store): pass\n"}])
def test_ambiguous_declaration_is_not_resolved_by_rank(tmp_path, other):
    files = {**FILES, **other}
    with suite_checks(files, suite(tmp_path), routes=True) as checks:
        answer = coding.repair(TICKET, files, checks=checks)
    withheld(answer)
    assert answer["trials"] == 0


def test_joint_observer_only_accepts_whole_matching_revisions(tmp_path):
    files = {**FILES, **{"pkg/" + k: v for k, v in FILES.items()}}
    paths = suite(tmp_path)

    def change(path):
        updated = files[path] + "\n"
        return dict(path=path, updated=updated, before=sha(files[path].encode()), after=sha(updated.encode()))

    first, second = change("pkg/demo/api.py"), change("pkg/demo/ledger.py")
    with suite_checks(files, paths, routes=True, python_root="pkg") as checks:
        probe = dict(token="trial", phase="candidate", trace_revision=True, suite_sha256=checks.suite_sha256,
                     corpus_sha256=checks.corpus, revision=None, revisions=[first, second])
        for bad in [dict(revisions=[first]), dict(revisions=[first, first]), dict(revisions=[second, first]),
                    dict(revisions=[change("demo/api.py"), second]), dict(revision=first),
                    dict(revisions=[first, dict(second, before="f" * 64)]),
                    dict(revisions=[first, dict(second, updated="")]),
                    dict(revisions=[first, dict(second, path="pkg/test_client.py")]),
                    dict(revisions=[first, dict(second, path="pkg/../demo/ledger.py")]),
                    dict(phase="parent"), dict(phase="confirmation"), dict(only=[]), dict(watch=[])]:
            with pytest.raises(ValueError):
                checks({**probe, **bad})
        assert checks.names is None
        result = checks(probe)
        assert result["snapshot_sha256"] == corpus_id({r["path"]: r["updated"] for r in probe["revisions"]})
        assert checks.measure()["failed"] == result["failed"]
    with suite_checks(files, paths, python_root="pkg") as plain:
        with pytest.raises(ValueError, match="joint revisions"):
            plain(dict(probe, suite_sha256=plain.suite_sha256))
    for flags in (dict(conditions=True), dict(records=True)):
        with pytest.raises(ValueError, match="route trials"), suite_checks(files, paths, routes=True, **flags):
            pytest.fail("unexpected mode combination")


@pytest.mark.parametrize("fault", ["unstable", "stale", "wrong_snapshot", "regression", "bad_frame", "wrong_suite"])
def test_mixed_observations_cannot_release_any_file(tmp_path, fault):
    class Observe:
        routes = True
        protected = ()
        token = None

        def __call__(self, trial):
            result = checks(trial)
            phase = trial["phase"]
            if phase == "parent" and fault == "bad_frame":
                bad = next(n for n in result["failed"] if n.endswith(".test_extra"))
                result["traces"].append(dict(check=bad, path="demo/record.py", lines=[6], frames=[6]))
            if phase == "candidate":
                self.token = result["token"]
                if fault == "regression":
                    result["failed"].append(result["passed"].pop())
            if phase == "confirmation":
                if fault == "unstable":
                    result["failed"].append(result["passed"].pop())
                elif fault == "stale":
                    result["token"] = self.token
                elif fault == "wrong_snapshot":
                    result["snapshot_sha256"] = trial["revisions"][0]["after"]
                elif fault == "wrong_suite":
                    result["suite_sha256"] = "f" * 64
            return result

    with suite_checks(FILES, suite(tmp_path), routes=True) as checks:
        observe = Observe()
        observe.suite_sha256 = checks.suite_sha256
        answer = coding.repair(TICKET, FILES, checks=observe, budget=3)
    withheld(answer)
    if fault == "bad_frame":
        assert "entered record" in answer["reason"]
    elif fault == "regression":
        assert answer["trials"] == 1
    else:
        assert answer["trials"] == 3
