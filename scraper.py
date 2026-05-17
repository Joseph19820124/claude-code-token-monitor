"""Telegram public channel scraper using t.me/s/ web preview."""
import os
import re
import sqlite3
import time
import sys
from html import unescape
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CHANNEL = os.getenv('TG_CHANNEL', 'Remote_job_foya')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv('JOBS_DB_PATH', os.path.join(BASE_DIR, 'jobs.db'))
UA = os.getenv('SCRAPER_UA', 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36')


def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY,
            channel TEXT NOT NULL,
            posted_at TEXT NOT NULL,
            text TEXT,
            html TEXT,
            views TEXT,
            link TEXT,
            scraped_at TEXT DEFAULT (datetime('now'))
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_posted_at ON messages(posted_at)")
    conn.commit()
    return conn


def fetch_page(before=None):
    url = f'https://t.me/s/{CHANNEL}'
    if before:
        url += f'?before={before}'
    req = Request(url, headers={'User-Agent': UA})
    with urlopen(req, timeout=30) as resp:
        return resp.read().decode('utf-8')


_MSG_RE = re.compile(
    r'<div class="tgme_widget_message [^"]*"[^>]*?data-post="([^/]+)/(\d+)"[^>]*>(.*?)(?=<div class="tgme_widget_message |<section class="tgme_channel_history)',
    re.DOTALL,
)
_TIME_RE = re.compile(r'<time[^>]*datetime="([^"]+)"')
_TEXT_RE = re.compile(
    r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>\s*(?:<div class="tgme_widget_message_(?:footer|reply|inline_keyboard|user|bubble_video_player|grouped|sticker|poll|service|preview))',
    re.DOTALL,
)
_TEXT_FALLBACK_RE = re.compile(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.DOTALL)
_VIEWS_RE = re.compile(r'<span class="tgme_widget_message_views">([^<]+)</span>')
_TAG_RE = re.compile(r'<[^>]+>')


def strip_html(s: str) -> str:
    s = s.replace('<br>', '\n').replace('<br/>', '\n').replace('<br />', '\n')
    s = _TAG_RE.sub('', s)
    return unescape(s).strip()


def parse(html: str):
    messages = []
    for m in _MSG_RE.finditer(html):
        channel, mid, body = m.group(1), int(m.group(2)), m.group(3)
        t = _TIME_RE.search(body)
        if not t:
            continue
        text_match = _TEXT_RE.search(body) or _TEXT_FALLBACK_RE.search(body)
        raw_html = text_match.group(1) if text_match else ''
        text = strip_html(raw_html)
        views = (_VIEWS_RE.search(body).group(1) if _VIEWS_RE.search(body) else '').strip()
        messages.append({
            'id': mid,
            'channel': channel,
            'posted_at': t.group(1),
            'text': text,
            'html': raw_html,
            'views': views,
            'link': f'https://t.me/{channel}/{mid}',
        })
    return messages


def save(conn, messages):
    new = 0
    for m in messages:
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO messages (id, channel, posted_at, text, html, views, link) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (m['id'], m['channel'], m['posted_at'], m['text'], m['html'], m['views'], m['link']),
            )
            if cur.rowcount == 1:
                new += 1
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    return new


def scrape_all():
    conn = init_db()
    before = None
    total_new = 0
    pages = 0
    seen_ids = set()

    while True:
        try:
            html = fetch_page(before)
        except Exception as e:
            print(f'  抓取失败: {e}', flush=True)
            time.sleep(3)
            continue

        msgs = parse(html)
        if not msgs:
            print('  没有更多消息了')
            break

        min_id = min(m['id'] for m in msgs)
        page_ids = {m['id'] for m in msgs}

        # 防死循环：如果这页所有 ID 都见过
        if page_ids.issubset(seen_ids):
            print('  全部消息已抓完')
            break
        seen_ids.update(page_ids)

        new_this_page = save(conn, msgs)
        total_new += new_this_page
        pages += 1

        first_dt = min(m['posted_at'] for m in msgs)
        print(f'  page {pages}: ids {min_id}-{max(m["id"] for m in msgs)}, 新增 {new_this_page} 条, 最早 {first_dt[:10]}', flush=True)

        if min_id <= 1:
            print('  到达最早消息')
            break

        before = min_id
        time.sleep(0.5)

    conn.close()
    print(f'完成: 共抓取 {pages} 页, 新增 {total_new} 条消息')
    return total_new


if __name__ == '__main__':
    print(f'开始爬取 t.me/s/{CHANNEL}...', flush=True)
    scrape_all()
