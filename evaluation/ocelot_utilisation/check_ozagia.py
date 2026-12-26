"""Compare a trusted local Ozma WASM build with the profile shipped in Ozagia."""

import argparse
import hashlib
import json
from pathlib import Path

from ozagia.integrations.ozma.ocelot import ENGINE, PIN, sdk

from domains import ozma_reasoning


def comparable(record, request, pin):
    """Verify profile-bound identity before removing it from the comparison."""
    assert record["profile"] == pin
    finding, = record["findings"]
    assert finding["profile"] == pin
    assert finding["kind"] == "may_affect" and finding["relations"] == ["consumes"]
    facts = {n["id"]: sdk.digest(n) for n in request["nodes"]}
    reference = dict(finding)
    identifier = reference.pop("id")
    assert identifier == sdk.digest([reference, [facts[x] for x in finding["premises"]]])
    del reference["profile"]
    result = dict(record)
    del result["profile"]
    result["findings"] = [reference]
    return result


def compare(wasm):
    digest = hashlib.sha256(wasm.read_bytes()).hexdigest()
    local = sdk.Ocelot(wasm, digest)
    records = []
    for key in ("1", "2"):
        caller, target = f"caller{key}", f"calculation{key}"
        request = sdk.request(
            [
                {"id": caller, "kind": "Python", "revision": "r1"},
                {"id": target, "kind": "Python", "revision": "r2"},
            ],
            [[caller, "consumes", target]],
            [target],
        )
        packaged = sdk.assess(ENGINE, request)
        actual = sdk.assess(local, request)
        assert comparable(actual, request, digest) == comparable(packaged, request, PIN)
        assert actual["findings"][0]["subject"] == caller
        records.append(actual)
    result = ozma_reasoning.analogies(*records)
    assert [a["status"] for a in result["analogies"]] == ["hypothesis"]
    assert set(result["seeds"]) == {"analogy_search", "qualia_space", "shape_vocabulary"}
    return {
        "packaged_ozagia_sha256": PIN,
        "local_ozma_profile_sha256": digest,
        "equal_graphs_and_findings_excluding_profile_and_derived_id": len(records),
        "verified_finding_ids": 2 * len(records),
        "analogy": "hypothesis",
        "seeds": result["seeds"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wasm", type=Path, help="Local trusted ocelot_ozma.wasm")
    print(json.dumps(compare(parser.parse_args().wasm), sort_keys=True, indent=2))
