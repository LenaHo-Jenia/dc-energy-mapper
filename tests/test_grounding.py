from dcmap.grounding import grounding_score, is_grounded


def test_exact_quote_scores_100(article_text):
    q = "The company also plans a 200 MW battery storage system next to the turbines to smooth out demand peaks."
    assert grounding_score(q, article_text) == 100.0


def test_curly_quotes_and_whitespace_are_normalised(article_text):
    q = "A spokesperson said the site would “eventually”   switch to power from a small modular reactor"
    ok, score = is_grounded(q, article_text)
    assert ok, score


def test_paraphrase_is_rejected(article_text):
    q = "ExampleCloud confirmed a 1 GW nuclear plant will be built at Northfield next year."
    ok, score = is_grounded(q, article_text)
    assert not ok and score < 90


def test_empty_inputs():
    assert grounding_score("", "abc") == 0.0
    assert grounding_score("abc", "") == 0.0


def test_long_document_window_search(article_text):
    long_doc = ("filler text about something else entirely. " * 800) + article_text
    q = "The Northfield Clean Air Coalition has filed a lawsuit challenging the county's air permit for the plant."
    assert grounding_score(q, long_doc) >= 99
