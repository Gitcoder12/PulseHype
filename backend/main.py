"""
PulseHype Backend v1.4
100% clean: Hacker News + RSS only. Zero Reddit references.
"""

from __future__ import annotations

import os
import time
import hashlib
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

import requests
import feedparser
from flask import Flask, jsonify, send_from_directory

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app = Flask(__name__, static_folder=ROOT, static_url_path="")

def safe_http_url(value: Any) -> Optional[str]:
    """Return an absolute HTTP(S) URL, rejecting unsafe or malformed schemes."""
    if not isinstance(value, str):
        return None

    candidate = value.strip()
    if not candidate or any(ord(character) < 32 for character in candidate):
        return None

    try:
        parsed = urlsplit(candidate)
        hostname = parsed.hostname
        parsed.port  # Force validation of malformed ports.
    except ValueError:
        return None

    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not hostname
        or parsed.username is not None
        or parsed.password is not None
    ):
        return None

    return candidate


CACHE_TTL = 60
_cache: Dict[str, tuple] = {}

HN_FEEDS = {"all", "technology", "hackernews", "science", "programming"}

RSS_FEEDS = {
    "worldnews": [
        "http://feeds.bbci.co.uk/news/world/rss.xml",
        "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
    ],
    "gaming": [
        "https://www.ign.com/rss/articles/feed",
        "https://www.pcgamer.com/rss/",
    ],
    "movies": [
        "https://variety.com/feed/",
        "https://www.hollywoodreporter.com/feed/",
    ],
    "funny": [
        "https://feeds.theonion.com/onion/daily",
    ],
}


def _get_cached(key: str) -> Optional[Any]:
    if key in _cache:
        ts, data = _cache[key]
        if time.time() - ts < CACHE_TTL:
            return data
    return None


def _set_cache(key: str, data: Any) -> None:
    _cache[key] = (time.time(), data)


POSITIVE = {
    "amazing", "incredible", "love", "great", "awesome", "best", "happy",
    "wonderful", "fantastic", "excellent", "brilliant", "perfect", "success",
    "win", "breakthrough", "revolutionary", "solved", "fixed", "beautiful",
    "epic", "legend", "goat", "ai", "openai",
}
NEGATIVE = {
    "hate", "terrible", "awful", "worst", "broken", "failed", "dead",
    "crisis", "disaster", "banned", "scam", "fraud", "attack", "kill",
    "death", "war", "crash", "toxic", "horrible", "outrage", "shocking",
    "exposed", "scandal", "layoff",
}
HYPE = {
    "viral", "breaking", "leaked", "exclusive", "finally", "confirmed",
    "official", "huge", "massive", "major", "historic", "just", "now",
}


def sentiment(title: str) -> Dict[str, Any]:
    lower = (title or "").lower()
    pos = sum(1 for w in POSITIVE if w in lower)
    neg = sum(1 for w in NEGATIVE if w in lower)
    hype = sum(1 for w in HYPE if w in lower)
    if pos > neg:
        return {"label": "positive", "icon": "🟢", "score": pos}
    if neg > pos:
        return {"label": "negative", "icon": "🔴", "score": neg}
    if hype > 0:
        return {"label": "mixed", "icon": "🟡", "score": hype}
    return {"label": "neutral", "icon": "🔵", "score": 0}


def hype_score(post: Dict) -> Optional[int]:
    """Score measured Hacker News engagement only; RSS has no vote counters."""
    if post.get("source") != "hackernews":
        return None

    ups = post.get("ups")
    comments = post.get("num_comments")
    created = post.get("created_utc")
    if (
        isinstance(ups, bool)
        or not isinstance(ups, (int, float))
        or isinstance(comments, bool)
        or not isinstance(comments, (int, float))
        or isinstance(created, bool)
        or not isinstance(created, (int, float))
    ):
        return None

    hour_age = max(1.0, (time.time() - created) / 3600.0)
    velocity = (ups + comments * 3) / ((hour_age + 2) ** 1.5)
    return min(99, max(5, round(velocity / 8)))


def enrich(post: Dict) -> Dict:
    source = post.get("source", "rss")
    url = safe_http_url(post.get("url")) or safe_http_url(post.get("permalink"))
    permalink = safe_http_url(post.get("permalink")) or url

    if source == "hackernews":
        ups = post.get("ups")
        comments = post.get("num_comments")
        ratio = post.get("upvote_ratio")
    else:
        # RSS feeds do not publish Hacker News votes or comment counts.
        ups = None
        comments = None
        ratio = None

    created = post.get("created_utc")
    if isinstance(created, bool) or not isinstance(created, (int, float)):
        created = time.time()

    enriched = {
        "id": post.get("id"),
        "title": post.get("title"),
        "subreddit": post.get("subreddit", "news"),
        "author": post.get("author", "unknown"),
        "ups": ups,
        "num_comments": comments,
        "upvote_ratio": ratio,
        "created_utc": created,
        "permalink": permalink,
        "url": url,
        "over_18": False,
        "link_flair_text": None,
        "source": source,
    }
    enriched["hype"] = hype_score(enriched)
    enriched["sentiment"] = sentiment(post.get("title", ""))
    return enriched


def fetch_hn(limit: int = 40) -> List[Dict]:
    try:
        print("[HN] Fetching topstories.json ...")
        ids = requests.get(
            "https://hacker-news.firebaseio.com/v0/topstories.json",
            timeout=10,
        ).json()[:limit]

        posts = []
        for story_id in ids:
            try:
                item = requests.get(
                    f"https://hacker-news.firebaseio.com/v0/item/{story_id}.json",
                    timeout=5,
                ).json()
                if not item or item.get("type") != "story" or not item.get("title"):
                    continue
                posts.append({
                    "id": str(item["id"]),
                    "title": item["title"],
                    "subreddit": "hackernews",
                    "author": item.get("by", "unknown"),
                    "ups": item.get("score", 0) or 0,
                    "num_comments": item.get("descendants", 0) or 0,
                    "created_utc": item.get("time", time.time()),
                    "permalink": f"https://news.ycombinator.com/item?id={item['id']}",
                    "url": item.get("url") or f"https://news.ycombinator.com/item?id={item['id']}",
                    "source": "hackernews",
                })
            except Exception as e:
                print(f"[HN] item {story_id} failed: {e}")
                continue

        print(f"Fetched {len(posts)} HN posts")
        print("SUCCESSFULLY FETCHED LIVE DATA")
        return posts
    except Exception as e:
        print(f"[HN] FATAL: {e}")
        return []


def _parse_date(entry) -> float:
    for attr in ("published_parsed", "updated_parsed"):
        t = getattr(entry, attr, None)
        if t:
            try:
                return time.mktime(t)
            except Exception:
                pass
    return time.time()


def fetch_rss(urls: List[str], label: str, limit: int = 30) -> List[Dict]:
    posts = []
    for url in urls:
        try:
            print(f"[RSS] Fetching {url}")
            feed = feedparser.parse(url)
            if not feed.entries:
                print(f"[RSS] No entries from {url}")
                continue
            for entry in feed.entries[:limit]:
                title = entry.get("title", "").strip()
                if not title:
                    continue
                link = entry.get("link", "")
                uid = entry.get("id") or entry.get("guid") or link or title
                pid = hashlib.md5(str(uid).encode()).hexdigest()[:12]
                posts.append({
                    "id": pid,
                    "title": title,
                    "subreddit": label,
                    "author": entry.get("author", label),
                    "ups": None,
                    "num_comments": None,
                    "created_utc": _parse_date(entry),
                    "permalink": link,
                    "url": safe_http_url(link),
                    "source": "rss",
                })
            print(f"[RSS] Got {len(feed.entries)} entries from {url}")
            print("SUCCESSFULLY FETCHED LIVE DATA")
        except Exception as e:
            print(f"[RSS] Failed {url}: {e}")
            continue
    return posts


@app.route("/")
def index():
    return send_from_directory(ROOT, "index.html")


@app.route("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "service": "PulseHype",
        "version": "1.4.0",
        "sources": ["hackernews", "rss"],
    })


@app.route("/api/feeds")
def list_feeds():
    return jsonify({
        "feeds": ["all", "technology", "hackernews", "worldnews", "gaming", "movies", "science", "funny"]
    })


@app.route("/api/feed/<feed_name>")
def get_feed(feed_name: str):
    cache_key = f"feed:{feed_name}"
    cached = _get_cached(cache_key)
    if cached is not None:
        print(f"[CACHE] {feed_name} → {len(cached)} posts")
        return jsonify({"feed": feed_name, "cached": True, "posts": cached, "count": len(cached)})

    raw: List[Dict] = []

    if feed_name in HN_FEEDS or feed_name == "all":
        raw.extend(fetch_hn(40 if feed_name == "all" else 30))

    if feed_name in RSS_FEEDS:
        raw.extend(fetch_rss(RSS_FEEDS[feed_name], feed_name, limit=25))

    if feed_name == "all":
        raw.extend(fetch_rss(RSS_FEEDS["worldnews"], "worldnews", limit=10))
        raw.extend(fetch_rss(RSS_FEEDS["gaming"], "gaming", limit=8))

    if not raw:
        print(f"[WARN] No posts for feed={feed_name}")
        return jsonify({"feed": feed_name, "cached": False, "posts": [], "count": 0})

    seen = set()
    unique = []
    for p in raw:
        pid = p.get("id")
        if pid and pid not in seen:
            seen.add(pid)
            unique.append(enrich(p))

    unique.sort(key=lambda x: (x["hype"] is not None, x["hype"] or 0, x["created_utc"]), reverse=True)
    _set_cache(cache_key, unique)
    print(f"[API] /api/feed/{feed_name} → {len(unique)} posts")
    return jsonify({"feed": feed_name, "cached": False, "posts": unique, "count": len(unique)})


@app.route("/api/trending")
def trending():
    cache_key = "trending"
    cached = _get_cached(cache_key)
    if cached is not None:
        return jsonify({"posts": cached})

    raw = fetch_hn(25)
    unique = [enrich(p) for p in raw]
    unique.sort(key=lambda x: (x["hype"] is not None, x["hype"] or 0, x["created_utc"]), reverse=True)
    top = unique[:15]
    _set_cache(cache_key, top)
    print(f"[API] /api/trending → {len(top)} posts")
    return jsonify({"posts": top})


def run_local() -> None:
    """Run the built-in server for local development only."""
    host = os.getenv("PULSEHYPE_HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    app.run(host=host, port=port, debug=False)


if __name__ == "__main__":
    print("=" * 55)
    print("PulseHype v1.5  |  Hacker News + RSS")
    print("Local development server: http://127.0.0.1:5000")
    print("Use a production WSGI server for deployment.")
    print("=" * 55)
    run_local()
