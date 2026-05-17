# Claude Code Token Monitor

A local dashboard for analyzing your [Claude Code](https://claude.com/claude-code) token usage on Linux/macOS. Parses the JSONL conversation logs that Claude Code writes to `~/.claude/projects/` and visualizes token consumption, model breakdown, and approximate API cost.

Inspired by the macOS [APIMonitor](https://github.com/Joseph19820124/APIMonitor) menu-bar app — same idea, but reads local files instead of calling the Anthropic billing API, so it works without admin/organization credentials.

## Features

- **Today / 7-day / 30-day** token totals
- **Daily stacked chart** of input / output / cache-read / cache-creation tokens
- **Model breakdown** doughnut + table (Sonnet, Haiku, Opus, etc.)
- **Estimated cost** based on public Anthropic API pricing (Max-plan users will see this as "what you'd pay on pay-as-you-go")
- Auto-refresh every 60s, no external dependencies beyond Flask + Chart.js

## Quick start

```bash
git clone https://github.com/Joseph19820124/claude-code-token-monitor
cd claude-code-token-monitor
pip install flask
python3 app.py
```

Then open <http://localhost:7900>.

The app reads from `~/.claude/projects/**/*.jsonl` — no configuration needed if you've used Claude Code on this machine.

To change the port or data location, use env vars:

```bash
PORT=8080 CLAUDE_PROJECTS_DIR=/some/other/path python3 app.py
```

## Architecture

| File | Purpose |
|------|---------|
| `app.py` | Flask backend. Walks `~/.claude/projects/`, parses JSONL assistant messages, aggregates by day/model, exposes `/api/stats`. |
| `templates/index.html` | Dashboard (Chart.js stacked bar + doughnut + model table). |

### Pricing model

Cost estimates use public Anthropic API pricing (per 1M tokens):

| Model family | Input | Output | Cache read | Cache creation |
|---|---|---|---|---|
| Opus 4.x | $15 | $75 | $1.5 | $18.75 |
| Sonnet 4.x | $3 | $15 | $0.30 | $3.75 |
| Haiku 4.x | $0.80 | $4 | $0.08 | $1.00 |

These reflect what the same conversation would cost on the pay-as-you-go API. If you're on the Max plan, treat them as "equivalent retail value" rather than your actual bill.

## Deploying behind HTTPS

Behind nginx + Let's Encrypt:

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

## License

MIT
