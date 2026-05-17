import os
import json
import glob
import sqlite3
from datetime import datetime, date, timedelta, timezone
from collections import defaultdict
from flask import Flask, jsonify, render_template, request

app = Flask(__name__)

CLAUDE_DIR = os.path.expanduser('~/.claude/projects')
JOBS_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'jobs.db')

# API pricing per 1M tokens (for cost estimation)
PRICING = {
    'claude-opus-4':          {'input': 15.0,  'output': 75.0,  'cache_read': 1.5,   'cache_creation': 18.75},
    'claude-opus-4-5':        {'input': 15.0,  'output': 75.0,  'cache_read': 1.5,   'cache_creation': 18.75},
    'claude-sonnet-4':        {'input': 3.0,   'output': 15.0,  'cache_read': 0.30,  'cache_creation': 3.75},
    'claude-sonnet-4-5':      {'input': 3.0,   'output': 15.0,  'cache_read': 0.30,  'cache_creation': 3.75},
    'claude-sonnet-4-6':      {'input': 3.0,   'output': 15.0,  'cache_read': 0.30,  'cache_creation': 3.75},
    'claude-haiku-4-5':       {'input': 0.80,  'output': 4.0,   'cache_read': 0.08,  'cache_creation': 1.0},
    'claude-haiku-4':         {'input': 0.80,  'output': 4.0,   'cache_read': 0.08,  'cache_creation': 1.0},
    'claude-3-5-sonnet':      {'input': 3.0,   'output': 15.0,  'cache_read': 0.30,  'cache_creation': 3.75},
    'claude-3-5-haiku':       {'input': 0.80,  'output': 4.0,   'cache_read': 0.08,  'cache_creation': 1.0},
    'claude-3-opus':          {'input': 15.0,  'output': 75.0,  'cache_read': 1.5,   'cache_creation': 18.75},
}

DEFAULT_PRICING = {'input': 3.0, 'output': 15.0, 'cache_read': 0.30, 'cache_creation': 3.75}


def get_pricing(model: str) -> dict:
    model_lower = model.lower()
    for key, p in PRICING.items():
        if key in model_lower:
            return p
    return DEFAULT_PRICING


def compute_cost(usage: dict, model: str) -> float:
    p = get_pricing(model)
    return (
        (usage.get('input_tokens', 0) or 0)                  * p['input']          / 1e6 +
        (usage.get('output_tokens', 0) or 0)                 * p['output']         / 1e6 +
        (usage.get('cache_read_input_tokens', 0) or 0)       * p['cache_read']     / 1e6 +
        (usage.get('cache_creation_input_tokens', 0) or 0)   * p['cache_creation'] / 1e6
    )


def parse_all_jsonl():
    daily = defaultdict(lambda: {
        'input_tokens': 0, 'output_tokens': 0,
        'cache_read_tokens': 0, 'cache_creation_tokens': 0,
        'total_tokens': 0, 'messages': 0, 'cost_usd': 0.0,
        'models': defaultdict(int),
    })
    models = defaultdict(lambda: {
        'input_tokens': 0, 'output_tokens': 0,
        'cache_read_tokens': 0, 'cache_creation_tokens': 0,
        'total_tokens': 0, 'messages': 0, 'cost_usd': 0.0,
    })
    sessions = set()

    for jsonl_file in glob.glob(f'{CLAUDE_DIR}/**/*.jsonl', recursive=True):
        try:
            with open(jsonl_file, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if entry.get('type') != 'assistant':
                        continue

                    msg = entry.get('message', {})
                    usage = msg.get('usage')
                    if not usage:
                        continue

                    ts = entry.get('timestamp', '')
                    if not ts:
                        continue

                    try:
                        dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
                    except ValueError:
                        continue

                    day = dt.date().isoformat()
                    model = msg.get('model', 'unknown')
                    sid = entry.get('sessionId', '')
                    if sid:
                        sessions.add(sid)

                    i_t = usage.get('input_tokens', 0) or 0
                    o_t = usage.get('output_tokens', 0) or 0
                    cr_t = usage.get('cache_read_input_tokens', 0) or 0
                    cc_t = usage.get('cache_creation_input_tokens', 0) or 0
                    total = i_t + o_t + cr_t + cc_t
                    cost = compute_cost(usage, model)

                    d = daily[day]
                    d['input_tokens'] += i_t
                    d['output_tokens'] += o_t
                    d['cache_read_tokens'] += cr_t
                    d['cache_creation_tokens'] += cc_t
                    d['total_tokens'] += total
                    d['messages'] += 1
                    d['cost_usd'] += cost
                    d['models'][model] += total

                    m = models[model]
                    m['input_tokens'] += i_t
                    m['output_tokens'] += o_t
                    m['cache_read_tokens'] += cr_t
                    m['cache_creation_tokens'] += cc_t
                    m['total_tokens'] += total
                    m['messages'] += 1
                    m['cost_usd'] += cost
        except Exception:
            continue

    return daily, models, len(sessions)


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/stats')
def stats():
    daily, model_totals, total_sessions = parse_all_jsonl()

    today_str = date.today().isoformat()
    seven_ago = (date.today() - timedelta(days=6)).isoformat()
    thirty_ago = (date.today() - timedelta(days=29)).isoformat()

    sorted_days = sorted(daily.keys())

    def sum_field(field, since):
        return sum(daily[d][field] for d in sorted_days if d >= since)

    today_d = daily.get(today_str, {})

    # Last 30 days chart data (fill missing dates with zeros)
    chart_days = []
    d = date.today() - timedelta(days=29)
    while d <= date.today():
        ds = d.isoformat()
        dd = daily.get(ds, {})
        chart_days.append({
            'date': ds,
            'input_tokens': dd.get('input_tokens', 0),
            'output_tokens': dd.get('output_tokens', 0),
            'cache_read_tokens': dd.get('cache_read_tokens', 0),
            'cache_creation_tokens': dd.get('cache_creation_tokens', 0),
            'total_tokens': dd.get('total_tokens', 0),
            'messages': dd.get('messages', 0),
            'cost_usd': round(dd.get('cost_usd', 0), 4),
        })
        d += timedelta(days=1)

    model_list = []
    for model, data in model_totals.items():
        model_list.append({
            'model': model,
            'input_tokens': data['input_tokens'],
            'output_tokens': data['output_tokens'],
            'cache_read_tokens': data['cache_read_tokens'],
            'cache_creation_tokens': data['cache_creation_tokens'],
            'total_tokens': data['total_tokens'],
            'messages': data['messages'],
            'cost_usd': round(data['cost_usd'], 4),
        })
    model_list.sort(key=lambda x: x['total_tokens'], reverse=True)

    return jsonify({
        'today': {
            'total_tokens': today_d.get('total_tokens', 0),
            'input_tokens': today_d.get('input_tokens', 0),
            'output_tokens': today_d.get('output_tokens', 0),
            'cache_read_tokens': today_d.get('cache_read_tokens', 0),
            'cache_creation_tokens': today_d.get('cache_creation_tokens', 0),
            'messages': today_d.get('messages', 0),
            'cost_usd': round(today_d.get('cost_usd', 0), 4),
        },
        'seven_day': {
            'total_tokens': sum_field('total_tokens', seven_ago),
            'messages': sum_field('messages', seven_ago),
            'cost_usd': round(sum_field('cost_usd', seven_ago), 4),
        },
        'thirty_day': {
            'total_tokens': sum_field('total_tokens', thirty_ago),
            'messages': sum_field('messages', thirty_ago),
            'cost_usd': round(sum_field('cost_usd', thirty_ago), 4),
        },
        'all_time': {
            'total_tokens': sum(d['total_tokens'] for d in daily.values()),
            'messages': sum(d['messages'] for d in daily.values()),
            'cost_usd': round(sum(d['cost_usd'] for d in daily.values()), 4),
            'sessions': total_sessions,
        },
        'daily_chart': chart_days,
        'models': model_list,
        'last_updated': datetime.now(timezone.utc).isoformat(),
    })


@app.route('/jobs')
def jobs_page():
    return render_template('jobs.html')


@app.route('/api/jobs')
def jobs_api():
    if not os.path.exists(JOBS_DB):
        return jsonify({'total': 0, 'messages': []})

    q = (request.args.get('q') or '').strip()
    try:
        limit = int(request.args.get('limit', 50))
    except (TypeError, ValueError):
        limit = 50
    try:
        offset = int(request.args.get('offset', 0))
    except (TypeError, ValueError):
        offset = 0
    limit = max(1, min(limit, 200))
    offset = max(0, offset)

    conn = sqlite3.connect(JOBS_DB)
    conn.row_factory = sqlite3.Row

    where = ''
    params = []
    if q:
        where = "WHERE text LIKE ?"
        params.append(f'%{q}%')

    total = conn.execute(f"SELECT COUNT(*) FROM messages {where}", params).fetchone()[0]
    rows = conn.execute(
        f"SELECT id, channel, posted_at, text, views, link FROM messages {where} ORDER BY id DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()

    latest = conn.execute("SELECT MAX(scraped_at) FROM messages").fetchone()[0]
    earliest_post = conn.execute("SELECT MIN(posted_at) FROM messages").fetchone()[0]
    latest_post = conn.execute("SELECT MAX(posted_at) FROM messages").fetchone()[0]

    conn.close()
    return jsonify({
        'total': total,
        'messages': [dict(r) for r in rows],
        'meta': {
            'last_scraped': latest,
            'earliest_post': earliest_post,
            'latest_post': latest_post,
        },
    })


if __name__ == '__main__':
    print('Claude Code Token Monitor running at http://0.0.0.0:7900')
    app.run(host='0.0.0.0', port=7900, debug=False)
