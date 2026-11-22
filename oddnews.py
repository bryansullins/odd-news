#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["praw>=7.7", "python-dotenv>=1.0", "feedparser>=6.0"]
# ///
"""Odd News: aggregate crazy, stupid and bizarre news.

Pulls stories from subreddits (Reddit's official API) and RSS feeds listed in
sources.toml, stores them deduplicated in oddnews.db, hides any that match the
exclude filter, and builds a static CSS website plus RSS feeds in output/.
"""

import argparse
import calendar
import os
import re
import sqlite3
import sys
import threading
import time
import tomllib
from datetime import datetime, timezone
from email.utils import format_datetime
from functools import partial
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from xml.etree import ElementTree as ET

import feedparser
import praw
from dotenv import load_dotenv

from site_builder import build_site, safe_url

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "oddnews.db"
LEGACY_DB_PATH = ROOT / "posts.db"
OUTPUT_DIR = ROOT / "output"
SOURCES_FILE = ROOT / "sources.toml"
USER_AGENT = "odd-news/2.0 (personal news aggregator)"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id             TEXT PRIMARY KEY,   -- "<source slug>:<source's own id>"
    source         TEXT NOT NULL,      -- source slug, e.g. r-offbeat, fark
    title          TEXT NOT NULL,
    author         TEXT,
    created_utc    REAL NOT NULL,
    score          INTEGER,            -- NULL when the source has no score
    num_comments   INTEGER,
    url            TEXT,               -- the story itself
    discussion_url TEXT,               -- reddit thread / fark comments
    summary        TEXT,
    image          TEXT,
    tag            TEXT,               -- e.g. Fark's [Dumbass]
    fetched_at     TEXT NOT NULL
)
"""


# --- config -----------------------------------------------------------------

def load_sources():
    cfg = tomllib.loads(SOURCES_FILE.read_text())
    sources = [
        {"slug": f"r-{s.lower()}", "name": f"r/{s}", "kind": "reddit", "subreddit": s}
        for s in cfg.get("reddit", {}).get("subreddits", [])
    ]
    sources += [{**f, "kind": "rss"} for f in cfg.get("feeds", [])]
    return sources, cfg.get("filter", {}).get("exclude", [])


def exclude_matcher(words):
    """Whole-word, case-insensitive match that also catches plurals, possessives
    and -ism/-ist/-ian forms ("Trumpism"), but not unrelated words ("trumpet")."""
    if not words:
        return lambda item: False
    pattern = re.compile(
        r"\b(?:" + "|".join(re.escape(w) for w in words) + r")(?:'?s|ism|ists?|ians?)?\b",
        re.IGNORECASE)

    def matches(item):
        text = " ".join(item[k] or "" for k in ("title", "summary", "url", "discussion_url", "tag"))
        # URL slugs use underscores, which regex treats as word characters
        return bool(pattern.search(text.replace("_", " ")))
    return matches


# --- storage ----------------------------------------------------------------

def open_db():
    if LEGACY_DB_PATH.exists() and not DB_PATH.exists():
        LEGACY_DB_PATH.rename(DB_PATH)
    db = sqlite3.connect(DB_PATH)
    db.row_factory = sqlite3.Row
    db.execute(SCHEMA)
    # migrate the 1.x reddit-only table
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='posts'").fetchone():
        db.execute("""
            INSERT OR IGNORE INTO items
            SELECT 'r-' || lower(subreddit) || ':' || id, 'r-' || lower(subreddit), title, author,
                   created_utc, score, num_comments, url, permalink, selftext, NULL, NULL, fetched_at
            FROM posts""")
        db.execute("DROP TABLE posts")
        db.commit()
    return db


def upsert(db, item):
    """Insert a new item, or refresh the counters of a known one. Returns True if new."""
    exists = db.execute("SELECT 1 FROM items WHERE id=?", (item["id"],)).fetchone()
    db.execute(
        """INSERT INTO items VALUES (:id, :source, :title, :author, :created_utc, :score,
                  :num_comments, :url, :discussion_url, :summary, :image, :tag, :fetched_at)
           ON CONFLICT(id) DO UPDATE SET
               score = coalesce(excluded.score, score),
               num_comments = coalesce(excluded.num_comments, num_comments),
               image = coalesce(image, excluded.image)""",
        item,
    )
    return not exists


# --- fetchers ---------------------------------------------------------------

def reddit_client():
    load_dotenv(ROOT / ".env")
    keys = ("REDDIT_CLIENT_ID", "REDDIT_CLIENT_SECRET", "REDDIT_USER_AGENT")
    if not all(os.getenv(k) for k in keys):
        return None
    return praw.Reddit(client_id=os.environ["REDDIT_CLIENT_ID"],
                       client_secret=os.environ["REDDIT_CLIENT_SECRET"],
                       user_agent=os.environ["REDDIT_USER_AGENT"])


def fetch_reddit(reddit, source, limit, now):
    for s in reddit.subreddit(source["subreddit"]).new(limit=limit):
        permalink = f"https://www.reddit.com{s.permalink}"
        yield {
            "id": f"{source['slug']}:{s.id}", "source": source["slug"], "title": s.title,
            "author": str(s.author) if s.author else None, "created_utc": s.created_utc,
            "score": s.score, "num_comments": s.num_comments, "url": s.url,
            "discussion_url": permalink, "summary": s.selftext,
            "image": s.thumbnail if s.thumbnail.startswith("http") else None,
            "tag": None, "fetched_at": now,
        }


def _strip_html(text):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def fetch_rss(source, now):
    parsed = feedparser.parse(source["url"], agent=USER_AGENT)
    if parsed.get("status", 200) >= 400 or (parsed.bozo and not parsed.entries):
        raise RuntimeError(f"HTTP {parsed.get('status')} {parsed.get('bozo_exception', '')}".strip())
    keep_tags = {t.lower() for t in source.get("tags", [])}
    is_fark = urlparse(source["url"]).netloc.endswith("fark.com")
    for e in parsed.entries:
        title, tag, url = e.get("title", "").strip(), None, e.get("link")
        summary, num_comments = _strip_html(e.get("summary")) or "", None
        discussion = None
        if m := re.search(r"\s*\[([^\]]+)\]\s*$", title):
            title, tag = title[:m.start()], m.group(1)
        if keep_tags and (tag or "").lower() not in keep_tags:
            continue
        if is_fark:
            # summary is just "[link] [N comments]"; link goes to Fark's comments page
            raw = e.get("summary", "")
            discussion = e.get("id") or url
            if go := re.search(r'href="(https://www\.fark\.com/go/\d+)"', raw):
                url = go.group(1)
            if c := re.search(r"\[(\d+) comments?\]", raw):
                num_comments = int(c.group(1))
            summary = ""
        author = e.get("author")
        if author and (m := re.search(r"\(([^)]+)\)", author)):  # "email (Name)"
            author = m.group(1)
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        created = calendar.timegm(stamp) if stamp else time.time()  # feedparser gives UTC
        image = next((m["url"] for m in e.get("media_content", []) if "url" in m), None) \
            or next((l["href"] for l in e.get("links", []) if l.get("rel") == "enclosure"), None)
        if is_fark:
            image = None  # only a topic badge
        yield {
            "id": f"{source['slug']}:{e.get('id') or url}", "source": source["slug"],
            "title": title, "author": author, "created_utc": created, "score": None,
            "num_comments": num_comments, "url": url, "discussion_url": discussion,
            "summary": summary, "image": image, "tag": tag, "fetched_at": now,
        }


def gather(db, sources, limit):
    now = datetime.now(timezone.utc).isoformat()
    reddit = None
    if any(s["kind"] == "reddit" for s in sources):
        reddit = reddit_client()
        if reddit is None:
            print("Reddit: skipped (no credentials in .env, see .env.example)")
    for source in sources:
        if source["kind"] == "reddit" and reddit is None:
            continue
        try:
            items = (fetch_reddit(reddit, source, limit, now) if source["kind"] == "reddit"
                     else fetch_rss(source, now))
            new = sum(upsert(db, item) for item in items)
            db.commit()
            print(f"{source['name']}: {new} new")
        except Exception as exc:  # one broken source shouldn't stop the rest
            db.rollback()
            print(f"{source['name']}: failed ({exc})", file=sys.stderr)


# --- output -----------------------------------------------------------------

def visible_items(db, sources, exclude):
    names = {s["slug"]: s["name"] for s in sources}
    hidden, shown = 0, []
    is_excluded = exclude_matcher(exclude)
    for row in db.execute("SELECT * FROM items ORDER BY created_utc DESC"):
        item = dict(row)
        if item["source"] not in names:
            continue
        if is_excluded(item):
            hidden += 1
            continue
        item["source_name"] = names[item["source"]]
        for key in ("url", "discussion_url", "image"):  # only http(s) reaches the site/feeds
            item[key] = safe_url(item[key])
        shown.append(item)
    return shown, hidden


def write_feed(items, slug, name, link, max_items=100):
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = name
    ET.SubElement(channel, "link").text = link
    ET.SubElement(channel, "description").text = f"{name} via Odd News"
    for it in items[:max_items]:
        node = ET.SubElement(channel, "item")
        ET.SubElement(node, "title").text = it["title"]
        if link_url := it["url"] or it["discussion_url"]:
            ET.SubElement(node, "link").text = link_url
        ET.SubElement(node, "guid", isPermaLink="false").text = it["id"]
        ET.SubElement(node, "pubDate").text = format_datetime(
            datetime.fromtimestamp(it["created_utc"], timezone.utc))
        ET.SubElement(node, "category").text = it["source_name"]
        if it["summary"]:
            ET.SubElement(node, "description").text = it["summary"]
    ET.ElementTree(rss).write(OUTPUT_DIR / f"{slug}.xml", encoding="utf-8", xml_declaration=True)


def build(db, sources, exclude):
    items, hidden = visible_items(db, sources, exclude)
    OUTPUT_DIR.mkdir(exist_ok=True)
    write_feed(items, "all", "Odd News", "http://localhost/")
    for s in sources:
        link = (f"https://www.reddit.com/r/{s['subreddit']}/" if s["kind"] == "reddit" else s["url"])
        write_feed([i for i in items if i["source"] == s["slug"]], s["slug"], s["name"], link)
    index = build_site(items, sources, OUTPUT_DIR, hidden=hidden, exclude=exclude)
    print(f"Site: {len(items)} stories, {hidden} hidden by filter -> {index.relative_to(ROOT)}")


def run_once(args):
    sources, exclude = load_sources()
    db = open_db()
    try:
        if not args.no_fetch:
            gather(db, sources, args.limit)
        build(db, sources, exclude)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--limit", type=int, default=100, help="posts per subreddit (max ~1000)")
    parser.add_argument("--no-fetch", action="store_true", help="skip fetching; rebuild site from the database")
    parser.add_argument("--serve", action="store_true", help="serve the site locally afterwards")
    parser.add_argument("--port", type=int, default=8000, help="port for --serve (default 8000)")
    parser.add_argument("--refresh", type=int, default=30, metavar="MIN",
                        help="with --serve, re-fetch every MIN minutes (0 = never; default 30)")
    args = parser.parse_args()

    run_once(args)
    if not args.serve:
        return

    handler = partial(SimpleHTTPRequestHandler, directory=OUTPUT_DIR)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"Serving at http://localhost:{args.port}/ (Ctrl+C to stop)")
    try:
        while True:
            if args.refresh <= 0:
                threading.Event().wait()
            time.sleep(args.refresh * 60)
            args.no_fetch = False
            print(datetime.now().strftime("[%H:%M] refreshing"))
            try:
                run_once(args)
            except Exception as exc:  # keep serving the last good site; retry next cycle
                print(f"Refresh failed ({type(exc).__name__}: {exc}); "
                      f"will retry in {args.refresh} min", file=sys.stderr)
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
