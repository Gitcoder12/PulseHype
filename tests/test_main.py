"""Tests for PulseHype source integrity and safe feed rendering."""

import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import backend.main as service


class FeedIntegrityTests(unittest.TestCase):
    def tearDown(self):
        service._cache.clear()

    def test_rss_does_not_receive_synthetic_engagement(self):
        feed = SimpleNamespace(
            entries=[
                {
                    "title": "A real RSS headline",
                    "id": "entry-1",
                    "link": "https://example.com/story",
                }
            ]
        )
        with patch.object(service.feedparser, "parse", return_value=feed):
            posts = service.fetch_rss(["https://feed.example/rss"], "worldnews")

        self.assertEqual(len(posts), 1)
        self.assertIsNone(posts[0]["ups"])
        self.assertIsNone(posts[0]["num_comments"])

        enriched = service.enrich(posts[0])
        self.assertIsNone(enriched["ups"])
        self.assertIsNone(enriched["num_comments"])
        self.assertIsNone(enriched["hype"])

    def test_invalid_rss_article_url_is_removed(self):
        feed = SimpleNamespace(
            entries=[
                {
                    "title": "Unsafe link",
                    "id": "entry-2",
                    "link": "javascript:alert(1)",
                }
            ]
        )
        with patch.object(service.feedparser, "parse", return_value=feed):
            posts = service.fetch_rss(["https://feed.example/rss"], "worldnews")

        self.assertIsNone(posts[0]["url"])
        self.assertIsNone(service.enrich(posts[0])["url"])

    def test_http_and_https_urls_are_accepted(self):
        self.assertEqual(
            service.safe_http_url("https://example.com/story?id=1"),
            "https://example.com/story?id=1",
        )
        self.assertEqual(service.safe_http_url("http://example.com"), "http://example.com")

    def test_non_http_urls_and_credentials_are_rejected(self):
        for value in (
            "javascript:alert(1)",
            "data:text/html,hello",
            "ftp://example.com/file",
            "//example.com/story",
            "https://user:password@example.com/story",
            "https://example.com:invalid/story",
        ):
            with self.subTest(value=value):
                self.assertIsNone(service.safe_http_url(value))

    def test_hype_score_is_only_computed_from_hacker_news_metrics(self):
        now = time.time()
        rss_post = {
            "source": "rss",
            "ups": 500,
            "num_comments": 100,
            "created_utc": now,
        }
        hn_post = {
            "source": "hackernews",
            "ups": 500,
            "num_comments": 100,
            "created_utc": now,
        }

        self.assertIsNone(service.hype_score(rss_post))
        self.assertIsInstance(service.hype_score(hn_post), int)

    def test_mixed_feed_keeps_rss_but_does_not_score_it(self):
        now = time.time()
        hn_post = {
            "id": "hn-1",
            "title": "Hacker News item",
            "ups": 40,
            "num_comments": 12,
            "created_utc": now,
            "url": "https://news.ycombinator.com/item?id=1",
            "source": "hackernews",
        }
        rss_post = {
            "id": "rss-1",
            "title": "RSS item",
            "ups": 999,
            "num_comments": 999,
            "created_utc": now,
            "url": "https://example.com/story",
            "source": "rss",
        }

        with (
            patch.object(service, "fetch_hn", return_value=[hn_post]),
            patch.object(service, "fetch_rss", return_value=[rss_post]),
        ):
            response = service.app.test_client().get("/api/feed/all")

        self.assertEqual(response.status_code, 200)
        posts = response.get_json()["posts"]
        self.assertEqual(posts[0]["source"], "hackernews")
        rss_result = next(post for post in posts if post["source"] == "rss")
        self.assertIsNone(rss_result["ups"])
        self.assertIsNone(rss_result["num_comments"])
        self.assertIsNone(rss_result["hype"])

    def test_local_server_is_loopback_only_and_debug_is_disabled(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(service.app, "run") as run:
                service.run_local()

        run.assert_called_once_with(host="127.0.0.1", port=5000, debug=False)


if __name__ == "__main__":
    unittest.main()
