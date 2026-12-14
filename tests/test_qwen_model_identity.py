import hashlib

import pytest

from scripts import qwen_model_identity


def test_model_pin_detects_shard_replacement(monkeypatch, tmp_path):
    shard = tmp_path / "weights.gguf"
    shard.write_bytes(b"first weights")
    monkeypatch.delenv("OZMA_NO_LLM", raising=False)
    monkeypatch.setattr(qwen_model_identity.QwenTeacher, "verify_model", lambda self: None)
    monkeypatch.setattr(qwen_model_identity, "loaded_shards", lambda: (1, [(shard, shard)]))

    original = qwen_model_identity.fingerprint()
    assert original[shard.name]["sha256"] == hashlib.sha256(b"first weights").hexdigest()
    assert qwen_model_identity.fingerprint(original) == original
    qwen_model_identity.assert_loaded(original)

    shard.write_bytes(b"other weights")
    with pytest.raises(RuntimeError, match="deployment changed"):
        qwen_model_identity.assert_loaded(original)
    updated = qwen_model_identity.fingerprint(original)
    assert updated[shard.name]["sha256"] == hashlib.sha256(b"other weights").hexdigest()
