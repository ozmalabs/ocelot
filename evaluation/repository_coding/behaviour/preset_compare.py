"""Exercise two generated controllers and the published controller through two real readers."""
import argparse
import json
from pathlib import Path

from domains import repository_coding as coding
from domains.repository_checks import corpus_id, sha
from ..repair.fixtures import write
from ..run import require
from ..transfer.inputs import git, version
from . import preset_clients as clients
from .preset_trial import EXTRA, PROBES, apply, assess
from .presets import COMMAND, FILES, PARENT, READERS, REVISION, TESTS, check, fixture


FIRST = "010912de841e1568eb39cc830474bc2fdeab561978fe982a897b75001e4a86ad"
POLICY = Path(__file__).with_name("preset_policy.py")
DETAIL = ("Offer presets of label and value from ManipulationAction.adjustment via MeshActivities.surface "
          "to build_surface for solo audience under ActivityOwner.current matching term and seat.endpoint"
          "\nUse limits from ownerPresets and shortcuts with allowed")


def digest(rows):
    return sha(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode())


def generate(ticket, files, command, consumers):
    selected = {**{k: files[k] for k in (*FILES, *READERS)}, **consumers}
    answer = coding.discover(ticket, selected, instructions=command)
    require(answer["status"] == "proposed", answer["reason"])
    patch = sha(answer["patch"].encode())
    require(command != COMMAND or patch == FIRST, "first proposal changed")
    edited = apply(files, answer, consumers=consumers)
    replay = coding.propose(command, {k: edited[k] if k in edited else consumers[k] for k in selected})
    require(replay["status"] == "already_satisfied" and not replay["patch"], "unstable replay")
    production = {k: v for k, v in files.items() if k.endswith(".py") and "/tests/" not in k}
    inputs = {**production, **consumers}
    unassisted = coding.discover(ticket, inputs)
    wide = coding.discover(ticket, inputs, instructions=command)
    require(wide["status"] == "proposed" and wide["patch"] == answer["patch"], "wide search changed output")
    return edited, dict(command=command, instruction_bytes=len(command.encode()), patch_sha256=patch,
                        git_inputs_sha256=corpus_id(selected), selected=sorted(selected), replay=replay["status"],
                        wide_count=len(inputs), wide_sha256=corpus_id(inputs), wide_patch_sha256=sha(wide["patch"].encode()),
                        ticket_only=unassisted["status"], ticket_patch=bool(unassisted["patch"]))


def cases(files, tests):
    observations = assess(files, tests)
    observations["policy"] = check({**files, TESTS: tests, EXTRA: POLICY.read_text()}, "test_options.py")
    groups = {}
    for name, row in observations.items():
        result = row["results"]
        failed = {k.rsplit(".", 1)[-1]: v for k, v in result.items() if v != "passed"}
        groups[name] = dict(count=len(result), failed=failed)
    require(len(observations["policy"]["results"]) == 14, "unexpected policy inventory")
    for k in ["compatibility", "public", "repeat"]:
        require(not groups[k]["failed"], "regression on " + k)
    return groups


def controls(files, tests, sources):
    """Change one generated expression at a time. Don't count the obsolete bound as detection."""
    route, view, provider = FILES
    table = [
        (provider, "no_provider", "self._presets = presets", "self._presets = None"),
        (provider, "excess_rows", "len(rows) > 6", "len(rows) > 7"),
        (provider, "wide_label", "len(text) <= 12", "len(text) <= 13"),
        (provider, "duplicate_label", "item['label'] == text", "False"),
        (provider, "duplicate_value", "or number in seen", "or False"),
        (provider, "boolean", "type(number) is not int", "not isinstance(number, int)"),
        (provider, "no_direct_grant", "self.allowed(actor) is not True", "False"),
        (provider, "swallow_errors", "except (LookupError, OSError, ValueError):", "except Exception:"),
        (provider, "shared_mutable_row", "result.append({'label': text, 'value': number})", "result.append(row)"),
        (route, "missing_recheck", "if _row_binding() is _row_selected else None", "if True else None"),
        (route, "wrong_seat", "_row_selected.seat, _row_slot", "None, _row_slot"),
        (route, "missing_term", "_row_active.term == _row_claim.term", "True"),
        (route, "missing_destination", "_row_active.seat.endpoint == name", "True"),
        (route, "missing_control", "self._can(name, _row_slot[0], True)", "True"),
        (route, "missing_claim", "_row_live[1] is _row_claim", "True"),
        (route, "missing_endpoint", "self.endpoints.get(name) is endpoint", "True"),
        (route, "wrong_audience", "endpoint.audience != 'solo' or _row_slot", "endpoint.audience == 'solo' or _row_slot"),
        (view, "action_number", "str(number)] = _rows_presets", "str(number + 1)] = _rows_presets"),
    ]
    staging = {**files, TESTS: tests, EXTRA: PROBES.read_text() + "\n" + POLICY.read_text()}
    baseline = check(staging, "test_options.py")["results"]
    require(len(baseline) == 31 and [k.split(".")[-1] for k, v in baseline.items() if v != "passed"] == ["test_limits"],
            "unexpected development probe outcomes")
    results = {}
    for site, name, template, fault in table:
        require(files[site].count(template) == 1, "changed fault site " + name)
        broken = {**staging, site: files[site].replace(template, fault)}
        replay = coding.propose(DETAIL, {**{k: broken[k] for k in (*FILES, *READERS)}, **sources})
        require(replay["status"] == "needs_clarification" and not replay["patch"], "accepted drift " + name)
        observed = check(broken, "test_options.py")["results"]
        require(observed.keys() == baseline.keys(), "changed inventory for " + name)
        failures = sorted(k.split(".")[-1] for k, v in observed.items() if v != "passed" and baseline[k] == "passed")
        require(failures, "undetected fault " + name)
        results[name] = dict(failed=failures, replay=replay["status"])
    return results


def round_trip(variants, tests, readers, crates):
    vectors = clients.vectors()
    projected = {name: clients.controller(source, tests, vectors) for name, source in variants.items()}
    pooled = [row for outcome in projected.values() for row in outcome]
    browser = clients.browser(readers, pooled)
    native = clients.native(readers, pooled, crates)
    require(len(pooled) == len(browser) == len(native), "consumer inventory drift")
    result = {}
    for i, (name, batch) in enumerate(projected.items()):
        section = slice(i * len(batch), (i + 1) * len(batch))
        def changed(other):
            return sum(digest(a) != digest(b) for a, b in zip(batch, other, strict=True))
        result[name] = dict(projections_sha256=digest(batch), nonempty=sum(map(bool, batch)),
                            different_from_published=changed(projected["published"]),
                            browser_changed=changed(browser[section]), native_changed=changed(native[section]),
                            browser_sha256=digest(browser[section]), native_sha256=digest(native[section]))
    require(result["guided"]["nonempty"] > 0, "empty output")
    require(not any(result["guided"][k] for k in ("browser_changed", "native_changed", "different_from_published")),
            "merely passing the controller tests is insufficient")
    return dict(cases=len(vectors), input_sha256=digest(vectors), outputs=result)


def run(repo, output):
    crates = clients.artifacts()
    engine = sha(coding._ENGINE.read_bytes())
    files, tests = fixture(repo)
    ticket = git(repo, "log", "-1", "--format=%s", REVISION).strip()
    readers = clients.readers(repo)
    initial, first = generate(ticket, files, COMMAND, {})
    guided, second = generate(ticket, files, DETAIL, readers)
    actual = {**files, **{k: version(repo, REVISION, k) for k in FILES}}
    variants = dict(initial=initial, guided=guided, published=actual)
    outcomes = {k: dict(outputs={name: sha(version[name].encode()) for name in FILES}, checks=cases(version, tests))
                for k, version in variants.items()}
    require(not outcomes["guided"]["checks"]["policy"]["failed"], "revised policy failed")
    require(not outcomes["initial"]["checks"]["additional"]["failed"], "initial conditions changed")
    handoff = round_trip(variants, tests, readers, crates)
    faults = controls(guided, tests, readers)
    require(engine == sha(coding._ENGINE.read_bytes()), "editor changed during trial")
    return write(output, dict(schema="ocelot.behaviour.presets.consumers.v1", id=REVISION, parent=PARENT, ticket=ticket,
                              guest_inputs_sha256=corpus_id(files), engine_sha256=engine, tests_sha256=sha(tests.encode()),
                              additional_sha256=sha(PROBES.read_bytes()), policy_sha256=sha(POLICY.read_bytes()),
                              readers=clients.DIGESTS, initial=first, guided=second, outcomes=outcomes,
                              controls=faults, round_trip=handoff))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--siblings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.siblings / "ozma", args.output))
