# PulseHype

**Multi-source content dashboard** for Hacker News and selected RSS feeds.

PulseHype keeps measured engagement separate from feed items that do not publish engagement data. Hacker News stories receive a score based on their reported story score, comment count, and age. RSS stories show their source and publication time; votes, comments, and hype are displayed as unavailable rather than fabricated.

## Run locally

```bash
git clone https://github.com/Gitcoder12/PulseHype.git
cd PulseHype
pip install -r requirements.txt
python backend/main.py
```

Open http://127.0.0.1:5000.

The built-in Flask server binds to loopback and runs with debugging disabled. For deployment, use a production WSGI server:

```bash
waitress-serve --listen=0.0.0.0:5000 backend.main:app
```

## Features

- Hacker News top stories with measured story scores and comment counts.
- RSS feeds for world news, gaming, movies, and other configured topics.
- A Hacker News hype score based on measured engagement and post age.
- Lightweight keyword-based title sentiment labels. These labels are heuristic signals, not verified sentiment analysis.
- Feed filtering, sorting, charts, caching, and JSON export.
- Article links are accepted only when they use absolute HTTP or HTTPS URLs.

## Hype score

The score is calculated for Hacker News items only:

```text
velocity = (story_score + 3 × comment_count) / (age_hours + 2)^1.5
hype = clamp(round(velocity / 8), 5, 99)
```

RSS providers do not supply Hacker News vote or comment counters. RSS items therefore have `ups`, `num_comments`, and `hype` set to `null`; the interface displays an em dash and does not include them in the measured hype distribution.

## API

| Endpoint | Description |
|---|---|
| `GET /` | Dashboard |
| `GET /api/health` | Service status and configured sources |
| `GET /api/feeds` | Available feed names |
| `GET /api/feed/<name>` | Items for a selected feed |
| `GET /api/trending` | Highest-scoring Hacker News items |

Examples:

```bash
curl http://127.0.0.1:5000/api/feed/technology
curl http://127.0.0.1:5000/api/trending
```

## Implementation boundaries

- Sources are Hacker News and RSS. Reddit is not currently integrated.
- RSS publication times and titles come from the feed; no engagement numbers are invented.
- Hype scores use Hacker News reported metrics and are not comparable to RSS items.
- Sentiment is a small keyword heuristic, not a calibrated model.
- The Flask development server is for local use. Use Waitress or another production WSGI server when exposing the application.

## Technology

- Frontend: HTML, CSS, and vanilla JavaScript.
- Backend: Flask.
- Data: Hacker News API and configured RSS feeds.
- Production WSGI: Waitress.
- Tests: Python unittest and Node.js syntax validation.

## License

MIT
