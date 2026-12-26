"""A checked, paired code lesson must survive restart and bind to its actual request."""
from contextlib import closing
import hashlib
import secrets

from domains import code_reading, independent_adequacy
from domains.adequacy_probe_selection import select_disagreement_probe
from domains.adequacy_provider_auth import sign_label
from substrate.world_adapter import WorldAdapter

REQUEST = "Write a function that doubles a number."
LESSON = "def double(n):\n    return n * 2\n"
PROVIDER = "test-double-oracle"


def _evidence(agent, key):
    _, native, _ = code_reading._resolve(agent)
    reading = code_reading.read_function(agent, LESSON, "double")
    term = reading["term"]
    other = code_reading.read_function(agent, "def unchanged(n):\n    return n\n", "unchanged")
    candidate = independent_adequacy.candidate_id_for_write_shape(
        LESSON, "double", reading["args"], term, REQUEST)
    inputs = [{"n": 0}, {"n": 3}]
    source_ids = ["test-lesson"]
    choice = select_disagreement_probe(
        candidate, term, [other["term"]], [], inputs, native.evaluate, seed="lesson")
    assert choice["input"] == {"n": 3}
    context = {"challenger_terms": [other["term"]], "acquisition_rows": [],
               "admissible_inputs": inputs, "acquisition_source_ids": source_ids,
               "seed": "lesson", "selection": choice}
    request = independent_adequacy.propose_audit_request(
        candidate, term, [], [choice["input"]], acquisition_source_ids=source_ids,
        count=1, seed=choice["selection_id"])
    probe, = request["probes"]
    label = {"source_id": PROVIDER, "label_id": "double-3", "expected": 6,
             "oracle_sha256": hashlib.sha256(b"test oracle n+n").hexdigest()}
    signed = sign_label(label, request["request_id"], probe["probe_id"], probe["input_sha256"], key)
    rows = [{"probe_id": probe["probe_id"], "inputs": probe["inputs"], "labels": [signed]}]
    receipt = independent_adequacy.adjudicate_audit_receipt(
        request, candidate, term, rows, native.evaluate, acquisition_source_ids=source_ids)
    return {"request": request, "audit_rows": rows, "receipt": receipt,
            "probe_selection_context": context}


def _adopted(agent):
    return [n for n in agent.s.nodes("ShapeSignature")
            if agent.s.node(n)["attrs"].get("name") == "taught_double"]


def test_verified_lesson_requires_provider_and_discriminating_input_on_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("OZMA_SEED_PERSIST_DISABLED", "1")
    key = secrets.token_bytes(32)
    trusted = {PROVIDER: key}
    pending = tmp_path / "pending.json"
    with closing(WorldAdapter(trusted_adequacy_provider_keys=trusted,
                              require_discriminating_code_example_probe=True)) as agent:
        assert "don't hold a shape" in agent.converse(REQUEST)
        request = agent._last_turn_inbound
        evidence = _evidence(agent, key)
        agent.save(pending)

    with closing(WorldAdapter.load(pending)) as unconfigured:
        assert unconfigured.require_discriminating_code_example_probe
        assert unconfigured.require_authenticated_code_examples
        assert not unconfigured._trusted_adequacy_provider_keys
        reply = unconfigured.converse(LESSON, code_example_evidence=evidence)
        assert "provider-authenticated" in reply
        assert not _adopted(unconfigured)

    with closing(WorldAdapter.load(pending, trusted_adequacy_provider_keys=trusted)) as incomplete:
        partial = {k: v for k, v in evidence.items() if k != "probe_selection_context"}
        reply = incomplete.converse(LESSON, code_example_evidence=partial)
        assert "discriminating probe" in reply
        assert not _adopted(incomplete)

    learned = tmp_path / "learned.json"
    with closing(WorldAdapter.load(pending, trusted_adequacy_provider_keys=trusted)) as configured:
        reply = configured.converse(LESSON, code_example_evidence=evidence)
        assert "learned the shape 'taught_double'" in reply
        assert len(_adopted(configured)) == 1
        mid = configured._last_turn_inbound
        lesson, = configured.inner.neighbours(mid, "selected_code_lesson")
        assert list(configured.inner.neighbours(lesson, "answers_request")) == [request]
        assert configured.graph_turn_reply(mid) == reply
        configured.save(learned)

    with closing(WorldAdapter.load(learned)) as restored:
        assert len(_adopted(restored)) == 1
        assert "def generated_function(n):" in restored.converse(REQUEST)
        outcome = restored.s.node(restored._last_turn_inbound)["attrs"]
        assert outcome["code_write_independent_contract_passed"] == 1.0
