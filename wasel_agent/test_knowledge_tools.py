"""test_knowledge_tools.py : checks that search_knowledge_base behaves.

HOW TO RUN (Ollama must be running with bge-m3, and wasel_kb/chroma_db must exist):
    cd wasel_agent
    python test_knowledge_tools.py
"""
import knowledge_tools
from knowledge_tools import _asks_about_sending, _pick_language, search_knowledge_base


def sections(result, source=None):
    return [r["section"] for r in result["results"] if source in (None, r["source"])]


def test_english_question_gets_english_chunks_only():
    result = search_knowledge_base("What are your working hours?")
    assert result["found"] is True and result["language"] == "en"
    assert result["results"][0]["section"] == "Working hours"
    assert all(r["text"].isascii() for r in result["results"])


def test_arabic_question_gets_arabic_chunks_only():
    result = search_knowledge_base("ما هي ساعات العمل؟")
    assert result["language"] == "ar"
    assert not any(r["text"].isascii() for r in result["results"])


def test_mixed_question_searches_arabic():
    result = search_knowledge_base("ازاي أعمل cancel للطلب؟")
    assert result["language"] == "ar"
    assert any("cancellation-and-refunds" == r["topic"] for r in result["results"])


def test_language_can_be_given_explicitly():
    assert _pick_language("hello", "ar") == "ar"
    assert _pick_language("مرحبا", "en") == "en"
    assert _pick_language("ازاي أعمل cancel", "mixed") == "ar"
    assert _pick_language("hello", "klingon") == "en"        # unknown value -> detect


def test_normal_question_returns_five_chunks_and_no_item_rules():
    result = search_knowledge_base("What are your working hours?")
    assert len(result["results"]) == 5
    assert result["item_rules_added"] is False
    assert all(r["source"] == "search" for r in result["results"])


def test_can_i_send_cash_always_includes_item_rules():
    result = search_knowledge_base("Can I send cash to my brother?")
    assert result["item_rules_added"] is True
    rules = [r for r in result["results"] if r["source"] == "item_rules"]
    assert all(r["topic"] == "package-rules" for r in rules)
    assert any("Cash" in r["text"] for r in rules)           # the prohibited list is there
    assert result["results"][0]["source"] == "item_rules"    # and it comes first


def test_arabic_can_i_send_a_phone_includes_item_rules():
    # This question failed in plain search (N03).
    result = search_knowledge_base("ينفع أبعت موبايل؟")
    assert result["item_rules_added"] is True
    assert any("الأسلحة" in r["text"] for r in result["results"] if r["source"] == "item_rules")


def test_mixed_can_i_send_a_laptop_includes_item_rules():
    # This question failed in plain search (K43).
    result = search_knowledge_base("عايز أبعت laptop ينفع؟")
    assert result["item_rules_added"] is True
    assert any("الأسلحة" in r["text"] for r in result["results"] if r["source"] == "item_rules")


def test_item_rules_are_not_added_for_other_questions():
    for question in [
        "How much does a 12 km delivery cost?",      # "delivery" is not "deliver"
        "ازاي أعمل cancel للطلب؟",
        "How can I contact customer support?",
    ]:
        assert search_knowledge_base(question)["item_rules_added"] is False, question


def test_send_word_detection():
    assert _asks_about_sending("Can I send perfume?")
    assert _asks_about_sending("is it ALLOWED to ship a pet")
    assert _asks_about_sending("هل يمكنني أرسل طرد فيه كحول؟")      # alef with hamza
    assert _asks_about_sending("عايز ابعت فلوس")                    # alef without hamza
    assert not _asks_about_sending("Where is my order?")


def test_no_duplicate_chunks():
    result = search_knowledge_base("Can I send a fragile item? what are the package rules")
    texts = [r["text"] for r in result["results"]]
    assert len(texts) == len(set(texts))


def test_empty_or_junk_query_does_not_crash():
    for junk in ["", "   ", None, 123, [], {}]:
        result = search_knowledge_base(junk)
        assert result["found"] is False and result["reason"] == "empty_query", junk
    assert search_knowledge_base("x" * 5000)["found"] in (True, False)   # long text is cut, no crash


def test_broken_knowledge_base_returns_a_clean_error():
    original = knowledge_tools.get_store

    def broken():
        raise ConnectionError("Ollama is not running")

    knowledge_tools.get_store = broken
    try:
        result = search_knowledge_base("What are your working hours?")
    finally:
        knowledge_tools.get_store = original
    assert result["found"] is False and result["reason"] == "knowledge_base_unavailable"


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in sorted(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
        print("ok  ", name)
    print(f"\nAll tests passed ({len(tests)}).")
