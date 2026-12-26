"""Grounded grammar and optional lexical data have distinct provenance."""
from domains import function_word_reference as words
from substrate.world_adapter import WorldAdapter


def test_grammar_supplies_an_article_when_the_pos_index_is_absent(monkeypatch):
    monkeypatch.setattr(words.wikt, "wiktionary_pos", lambda *args: [])
    article = words.classify("The", "en")
    assert (article["function"], article["source"], article["definiteness"]) == (
        "determiner", "grammar", "definite")
    assert words.classify("an", "en")["definiteness"] == "indefinite"
    assert words.classify("the", "es") is None
    assert words.classify("inventedarticle", "en") is None
    agent = WorldAdapter(seeds=())
    assert agent.full_text_for({"event": "be", "agent": "garden", "patient": "quiet",
                                "role_kinds": {"patient": "adjective"}}) == "The garden is quiet."


def test_explicit_part_of_speech_takes_precedence(monkeypatch):
    monkeypatch.setattr(words.wikt, "wiktionary_pos", lambda *args: ["noun"])
    assert words.classify("a", "en") is None
    monkeypatch.setattr(words.wikt, "wiktionary_pos", lambda *args: ["article"])
    assert words.classify("the", "en")["source"] == "wiktionary"
