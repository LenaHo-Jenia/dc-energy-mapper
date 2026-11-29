from dcmap.linking import matches_site

SITE = {"name": "Colossus", "operator": "xAI", "city": "Memphis", "region": "Tennessee",
        "search_terms": "xAI Colossus Memphis"}
SUSQ = {"name": "Cumulus / Susquehanna campus", "operator": "Amazon Web Services", "city": "Salem Township",
        "region": "Pennsylvania", "search_terms": "Susquehanna data center Amazon Talen"}


def test_same_project_variants_match():
    assert matches_site("Colossus 2", SITE)
    assert matches_site("xAI's Southaven turbines", SITE)
    assert matches_site("", SITE) and matches_site("this site", SITE)


def test_other_project_is_rejected():
    assert not matches_site("Meta Hyperion data center", SITE)
    assert not matches_site("Oklo / Switch advanced nuclear deal", SUSQ)


def test_generic_words_do_not_count():
    assert not matches_site("another data center campus", SUSQ)


def test_regional_clusters_accept_any_facility():
    assert matches_site("Equinix Profile Park", {"name": "Dublin region", "operator": "Multiple", "city": "Dublin"})


def test_power_plant_serving_site_is_kept():
    meta = {"name": "Prometheus", "operator": "Meta", "city": "New Albany", "region": "Ohio",
            "search_terms": "Meta Prometheus New Albany"}
    assert not matches_site("Socrates North power plant", meta)
    assert matches_site("Socrates North power plant", meta, serves_site=True)
