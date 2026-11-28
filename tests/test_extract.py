import json

from dcmap.extract import extract_document, parse
from dcmap.schema import EnergyClaim

SITE = {"site_id": "s1", "name": "Northfield Campus", "operator": "ExampleCloud",
        "city": "Northfield", "region": "Ohio", "country": "US"}


def fake_llm_response():
    return json.dumps({
        "is_about_site": True,
        "energy": [
            {"source": "gas", "status": "planned", "capacity_mw": "450 MW", "on_site": True,
             "quote": "ExampleCloud said on Tuesday it will build three natural gas turbines with a combined 450 megawatts",
             "confidence": 0.95},
            {"source": "battery", "status": "planned", "capacity_mw": 200, "on_site": True,
             "quote": "The company also plans a 200 MW battery storage system next to the turbines",
             "confidence": 0.9},
            # hallucinated: not in the text
            {"source": "nuclear", "status": "planned", "capacity_mw": "1 GW", "on_site": False,
             "quote": "ExampleCloud signed a 1 GW nuclear power purchase agreement last month.",
             "confidence": 0.6},
        ],
        "opposition": [
            {"type": "lawsuit", "actors": ["Northfield Clean Air Coalition"], "concerns": ["air quality"],
             "quote": "The Northfield Clean Air Coalition has filed a lawsuit challenging the county's air permit",
             "confidence": 0.9},
        ],
    })


def test_parse_handles_code_fences():
    raw = "```json\n" + fake_llm_response() + "\n```"
    assert parse(raw).is_about_site


def test_capacity_strings_are_converted():
    c = EnergyClaim(source="nuclear", capacity_mw="1.2 GW", quote="x" * 20, confidence=0.5)
    assert c.capacity_mw == 1200.0


def test_hallucinated_quote_is_flagged(article_text):
    claims = extract_document(SITE, {"url": "https://news.example/a", "domain": "news.example", "text": article_text},
                              llm=lambda s, u: fake_llm_response())
    by_label = {c.label: c for c in claims}
    assert by_label["gas"].grounded and by_label["gas"].capacity_mw == 450
    assert by_label["battery"].grounded
    assert not by_label["nuclear"].grounded
    assert by_label["lawsuit"].kind == "opposition" and by_label["lawsuit"].grounded


def test_off_topic_document_returns_nothing(article_text):
    resp = json.dumps({"is_about_site": False, "energy": [], "opposition": []})
    assert extract_document(SITE, {"url": "u", "text": article_text}, llm=lambda s, u: resp) == []


def test_retry_on_invalid_json(article_text):
    calls = []

    def flaky(system, user):
        calls.append(user)
        return "not json" if len(calls) == 1 else fake_llm_response()

    claims = extract_document(SITE, {"url": "u", "text": article_text}, llm=flaky)
    assert len(calls) == 2 and claims
    assert "previous answer was invalid" in calls[1]
