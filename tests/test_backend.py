"""Deterministic offline tests for PulseHype backend scoring, caching, and API routes."""

from __future__ import annotations

import time

import pytest

from backend import main as ph


@pytest.fixture(autouse=True)
def clear_cache():
    ph._cache.clear()
    yield
    ph._cache.clear()


def test_sentiment_classification_labels():
    assert ph.sentiment("Amazing breakthrough solved the problem")["label"] == "positive"
    assert ph.sentiment("Terrible crash and fraud scandal exposed")["label"] == "negative"
    assert ph.sentiment("Breaking exclusive viral announcement")["label"] == "mixed"
    assert ph.sentiment("Routine database index update")["label"] == "neutral"
    assert ph.sentiment("")["label"] == "neutral"


def test_hype_score_bounds_and_recency_decay():
    now = time.time()
    fresh = ph.hype_score({"ups": 600, "num_comments": 250, "created_utc": now - 600})
    old = ph.hype_score({"ups": 600, "num_comments": 250, "created_utc": now - 72 * 3600})
    low = ph.hype_score({"ups": 0, "num_comments": 0, "created_utc": now - 3600})
    huge = ph.hype_score({"ups": 999999, "num_comments": 999999, "created_utc": now})

    assert 5 <= low <= 99
    assert 5 <= huge <= 99
    assert huge == 99
    assert low == 5
    assert fresh > old


def test_enrich_populates_required_contract_fields():
    post = {
        "id": "p1",
        "title": "Awesome AI launch",
        "ups": 120,
        "num_comments": 30,
        "url": "https://example.com/post",
        "source": "hackernews",
    }
    enriched = ph.enrich(post)
    assert enriched["id"] == "p1"
    assert enriched["permalink"] == "https://example.com/post"
    assert enriched["sentiment"]["label"] == "positive"
    assert 5 <= enriched["hype"] <= 99


def test_health_and_feeds_endpoints():
    client = ph.app.test_client()
    r_health = client.get("/api/health")
    assert r_health.status_code == 200
    body = r_health.get_json()
    assert body["status"] == "ok"
    assert body["service"] == "PulseHype"

    r_feeds = client.get("/api/feeds")
    assert r_feeds.status_code == 200
    assert "hackernews" in r_feeds.get_json()["feeds"]


def test_feed_endpoint_deduplicates_and_uses_cache(monkeypatch):
    calls = {"hn": 0}

    def fake_fetch_hn(limit: int = 40):
        calls["hn"] += 1
        now = time.time()
        return [
            {"id": "dup1", "title": "Great launch", "ups": 200, "num_comments": 40, "created_utc": now, "url": "https://a.test"},
            {"id": "dup1", "title": "Great launch duplicate", "ups": 200, "num_comments": 40, "created_utc": now, "url": "https://a.test"},
            {"id": "u2", "title": "Routine update", "ups": 20, "num_comments": 2, "created_utc": now, "url": "https://b.test"},
        ]

    monkeypatch.setattr(ph, "fetch_hn", fake_fetch_hn)
    client = ph.app.test_client()

    first = client.get("/api/feed/hackernews")
    assert first.status_code == 200
    data1 = first.get_json()
    assert data1["cached"] is False
    assert data1["count"] == 2
    assert calls["hn"] == 1

    second = client.get("/api/feed/hackernews")
    assert second.status_code == 200
    data2 = second.get_json()
    assert data2["cached"] is True
    assert data2["count"] == 2
    assert calls["hn"] == 1


def test_unknown_feed_returns_empty_without_network(monkeypatch):
    monkeypatch.setattr(ph, "fetch_hn", lambda limit=40: [])
    monkeypatch.setattr(ph, "fetch_rss", lambda urls, label, limit=30: [])
    client = ph.app.test_client()
    resp = client.get("/api/feed/nonexistent_feed")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["count"] == 0
    assert payload["posts"] == []
