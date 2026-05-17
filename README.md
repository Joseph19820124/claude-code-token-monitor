# Claude Code Token Monitor

A local dashboard for analyzing your [Claude Code](https://claude.com/claude-code) token usage on Linux/macOS. Parses the JSONL conversation logs that Claude Code writes to `~/.claude/projects/` and visualizes token consumption, model breakdown, and approximate API cost.

Inspired by the macOS [APIMonitor](https://github.com/Joseph19820124/APIMonitor) menu-bar app — same idea, but reads local files instead of calling the Anthropic billing API, so it works without admin/organization credentials.

## Features

- **Today / 7-day / 30-day** token totals
- **Daily stacked chart** of input / output / cache-read / cache-creation tokens
- **Model breakdown** doughnut + table (Sonnet, Haiku, Opus, etc.)
- **Estimated cost** based on public Anthropic API pricing (Max-plan users will see this as "what you'd pay on pay-as-you-go")
- **Bonus `/jobs` page**: scrapes a public Telegram remote-jobs channel and serves it through the same Flask app with full-text search and pagination
- Auto-refresh every 60s, no external dependencies beyond Flask + Chart.js

## Screenshots

Dashboard shows daily token usage, model distribution, and a per-model breakdown table. Dark theme out of the box.

## Quick start

```bash
git clone https://github.com/Joseph19820124/claude-code-token-monitor
cd claude-code-token-monitor
pip install flask
python3 app.py
```

Then open <http://localhost:7900>.

The app reads from `~/.claude/projects/**/*.jsonl` — no configuration needed if you've used Claude Code on this machine.

## Architecture

| File | Purpose |
|------|---------|
| `app.py` | Flask backend. Walks `~/.claude/projects/`, parses JSONL assistant messages, aggregates by day/model, exposes `/api/stats` and `/api/jobs`. |
| `templates/index.html` | Token dashboard (Chart.js bar chart + doughnut + model table). |
| `templates/jobs.html` | Telegram jobs viewer with live search + pagination. |
| `scraper.py` | Optional: scrapes a public Telegram channel preview (`t.me/s/<channel>`) into SQLite. Wire it up with cron for incremental updates. |

### Pricing model

Cost estimates use public Anthropic API pricing (per 1M tokens):

| Model family | Input | Output | Cache read | Cache creation |
|---|---|---|---|---|
| Opus 4.x | $15 | $75 | $1.5 | $18.75 |
| Sonnet 4.x | $3 | $15 | $0.30 | $3.75 |
| Haiku 4.x | $0.80 | $4 | $0.08 | $1.00 |

These reflect what the same conversation would cost on the pay-as-you-go API; if you're on the Max plan, treat them as "equivalent retail value" rather than your actual bill.

## Deploying behind HTTPS

The instance was set up behind nginx + Let's Encrypt:

```nginx
server {
    listen 443 ssl;
    server_name your-domain.tld;
    ssl_certificate /etc/letsencrypt/live/your-domain.tld/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.tld/privkey.pem;
    location / {
        proxy_pass http://127.0.0.1:7900;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

Then `sudo certbot --nginx -d your-domain.tld`.

## Telegram scraper (optional)

The `/jobs` route is an experiment: it uses Telegram's public web preview (`t.me/s/<channel_name>`) to scrape job postings from a channel without needing the Bot API or a logged-in account. To enable it:

```bash
# Optional env vars
export TG_CHANNEL="Remote_job_foya"
export JOBS_DB_PATH="$PWD/jobs.db"

# One-shot scrape (also creates jobs.db)
python3 scraper.py

# Hourly cron for incremental updates
crontab -l | { cat; echo "0 * * * * TG_CHANNEL=Remote_job_foya JOBS_DB_PATH=$PWD/jobs.db /usr/bin/python3 $PWD/scraper.py >> $PWD/logs/scraper.log 2>&1"; } | crontab -
```

Environment variables:
- `TG_CHANNEL`: Telegram channel name (without `@`), default `Remote_job_foya`
- `JOBS_DB_PATH`: SQLite path for scraped messages, default `<repo>/jobs.db`
- `SCRAPER_UA`: custom User-Agent string (optional)

The scraper uses `INSERT OR IGNORE` on the message ID, so re-running just appends new posts.

## License

MIT — do whatever you want.
