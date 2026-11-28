import json

from dcmap.extract import extract_document, parse
from dcmap.schema import EnergyClaim

SITE = {"site_id": "s1", "name": "Northfield Campus", "operator": "ExampleCloud",
        "city": "Northfield", "region": "Ohio", "country": "US"}


def fake_llm_response():
    return json.dumps({
        "is_about_site": True,
        "energy": [
            {"source": "gas", "facility": "Northfield Campus", "status": "planned", "capacity_mw": "450 MW", "on_site": True,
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


def test_claim_about_other_facility_is_marked(article_text):
    resp = json.dumps({"is_about_site": True, "energy": [
        {"source": "solar", "facility": "OtherCo Lakeside facility", "status": "planned",
         "quote": "another operator announced a solar farm for its facility in Lakeside County", "confidence": 0.8}],
        "opposition": []})
    [c] = extract_document(SITE, {"url": "u", "text": article_text}, llm=lambda s, u: resp)
    assert c.grounded and not c.site_match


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


def test_openai_llm_http(monkeypatch):
    import dcmap.extract as ex

    calls = []

    class Resp:
        def __init__(self, code, payload=None, text=""):
            self.status_code, self._p, self.text, self.headers = code, payload, text, {}
            self.ok = code < 400

        def json(self):
            return self._p

    replies = [Resp(400, text="response_format not supported"),
               Resp(429), Resp(200, {"choices": [{"message": {"content": '{"is_about_site": false}'}}]})]

    def fake_post(url, json, headers, timeout):
        calls.append(dict(json))
        return replies.pop(0)

    import requests
    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(ex.time, "sleep", lambda s: None)
    monkeypatch.setattr(ex, "_resolved_model", "some-model")
    out = ex.openai_llm("sys", "user")
    assert out == '{"is_about_site": false}'
    assert "response_format" in calls[0] and "response_format" not in calls[-1]


def test_parse_strips_reasoning_block():
    raw = "<think>let me look at the text</think>" + fake_llm_response()
    assert parse(raw).is_about_site


def test_resolve_model_falls_back(monkeypatch):
    import requests
    import dcmap.extract as ex

    class R:
        ok = True
        def json(self):
            return {"data": [{"id": "qwen/qwen3-32b"}, {"id": "openai/gpt-oss-20b"}]}

    monkeypatch.setattr(requests, "get", lambda *a, **k: R())
    monkeypatch.setattr(ex, "_resolved_model", None)
    assert ex.resolve_model() == "openai/gpt-oss-20b"


def test_quota_switches_model(monkeypatch):
    import requests
    import dcmap.extract as ex

    class Resp:
        def __init__(self, code, payload=None, headers=None):
            self.status_code, self._p, self.text = code, payload, ""
            self.headers, self.ok = headers or {}, code < 400

        def json(self):
            return self._p

    sent = []
    replies = [Resp(429, headers={"retry-after": "900"}),
               Resp(200, {"choices": [{"message": {"content": "{}"}}]})]

    def fake_post(url, json, headers, timeout):
        sent.append(json["model"])
        return replies.pop(0)

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(ex.time, "sleep", lambda s: None)
    monkeypatch.setattr(ex, "_resolved_model", "big-model")
    monkeypatch.setattr(ex, "_fallbacks", ["small-model"])
    assert ex.openai_llm("s", "u") == "{}"
    assert sent == ["big-model", "small-model"]


def test_cached_llm_reuses_replies(tmp_path, monkeypatch):
    import dcmap.extract as ex

    monkeypatch.setattr(ex, "LLM_CACHE", tmp_path)
    calls = []
    llm = ex.cached_llm(lambda s, u: calls.append(u) or '{"x": 1}')
    assert llm("s", "u") == llm("s", "u") == '{"x": 1}'
    assert len(calls) == 1
