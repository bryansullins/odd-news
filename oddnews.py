#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["feedparser>=6.0"]
# ///
"""Odd News: aggregate crazy, stupid and bizarre news.

Pulls stories from the RSS/Atom feeds listed in sources.toml, stores them deduplicated in oddnews.db, hides any that match the
exclude filter, and builds a static CSS website plus RSS feeds in output/.
"""

import argparse
import calendar
import re
import sqlite3
import sys
import threading
import time
import tomllib
import webbrowser
from datetime import datetime, timezone
from email.utils import format_datetime
from functools import partial
from html import unescape
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

import feedparser

from site_builder import build_site, build_snapshot, safe_url

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "oddnews.db"
LEGACY_DB_PATH = ROOT / "posts.db"
OUTPUT_DIR = ROOT / "output"
SOURCES_FILE = ROOT / "sources.toml"
USER_AGENT = "odd-news/3.0 (personal news aggregator)"
MAX_AGE_DAYS = 14  # overridden by [site] max_age_days in sources.toml


def max_age_cutoff():
    """Stories published before this Unix time are skipped and not shown."""
    return time.time() - MAX_AGE_DAYS * 86400

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id             TEXT PRIMARY KEY,   -- "<source slug>:<source's own id>"
    source         TEXT NOT NULL,      -- source slug, e.g. upi, fark
    title          TEXT NOT NULL,
    author         TEXT,
    created_utc    REAL NOT NULL,
    score          INTEGER,            -- NULL when the source has no score
    num_comments   INTEGER,
    url            TEXT,               -- the story itself
    discussion_url TEXT,               -- e.g. fark comments
    summary        TEXT,
    image          TEXT,               -- thumbnail URL (linked, not downloaded)
    tag            TEXT,               -- e.g. Fark's [Dumbass]
    fetched_at     TEXT NOT NULL
)
"""


# --- config -----------------------------------------------------------------

def load_sources():
    cfg = tomllib.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    sources = cfg.get("feeds", [])
    global MAX_AGE_DAYS
    MAX_AGE_DAYS = cfg.get("site", {}).get("max_age_days", MAX_AGE_DAYS)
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
               summary = coalesce(nullif(summary, ''), excluded.summary),
               image = coalesce(image, excluded.image)""",
        item,
    )
    return not exists


# --- fetchers ---------------------------------------------------------------

def _strip_html(text):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", text or "")).split())


def _first_img(html):
    m = re.search(r'<img[^>]+src="(https?://[^"]+)"', html or "")
    return unescape(m.group(1)) if m else None


def fetch_rss(source, now):
    parsed = feedparser.parse(source["url"], agent=USER_AGENT)
    if parsed.get("status", 200) >= 400 or (parsed.bozo and not parsed.entries):
        raise RuntimeError(f"HTTP {parsed.get('status')} {parsed.get('bozo_exception', '')}".strip())
    keep_tags = {t.lower() for t in source.get("tags", [])}
    host = urlparse(source["url"]).netloc
    is_fark, is_gnews = host.endswith("fark.com"), host == "news.google.com"
    for e in parsed.entries:
        title, tag, url = e.get("title", "").strip(), None, e.get("link")
        body_html = e.get("summary") or ""
        if not _strip_html(body_html) and e.get("content"):  # e.g. Metro puts it all in content
            body_html = e["content"][0].get("value", "")
        summary, num_comments = _strip_html(body_html)[:600], None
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
        if is_gnews:
            # title ends with " - Publisher"; the summary only repeats the link
            publisher = (e.get("source") or {}).get("title")
            if publisher and title.endswith(f" - {publisher}"):
                title = title[:-len(publisher) - 3]
            author, summary = publisher, ""
        if author and (m := re.search(r"\(([^)]+)\)", author)):  # "email (Name)"
            author = m.group(1)
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        created = calendar.timegm(stamp) if stamp else time.time()  # feedparser gives UTC
        if created < max_age_cutoff():
            continue
        image = None if is_fark else (  # Fark only offers a topic badge
            next((m["url"] for m in e.get("media_content", []) if "url" in m), None)
            or next((l["href"] for l in e.get("links", []) if l.get("rel") == "enclosure"), None)
            or next((m["url"] for m in e.get("media_thumbnail", []) if "url" in m), None)
            or _first_img(body_html))
        yield {
            "id": f"{source['slug']}:{e.get('id') or url}", "source": source["slug"],
            "title": title, "author": author, "created_utc": created, "score": None,
            "num_comments": num_comments, "url": url, "discussion_url": discussion,
            "summary": summary, "image": image, "tag": tag, "fetched_at": now,
        }


def gather(db, sources):
    now = datetime.now(timezone.utc).isoformat()
    for source in sources:
        try:
            new = sum(upsert(db, item) for item in fetch_rss(source, now))
            db.commit()
            print(f"{source['name']}: {new} new")
        except Exception as exc:  # one broken source shouldn't stop the rest
            db.rollback()
            print(f"{source['name']}: failed ({exc})", file=sys.stderr)
    fill_fark_images(db, [s["slug"] for s in sources if urlparse(s["url"]).netloc.endswith("fark.com")])


# Fark's feed has no story images, but each story's comments page has an og:image
# preview. Fark's image links are signed and expire after about a week, so expired
# ones are looked up again. "" marks a story already checked that has no image.

def _fark_image(page_url):
    req = Request(page_url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=10) as resp:
        html = resp.read(400_000).decode("utf-8", "replace")
    m = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
    url = unescape(m.group(1)) if m else ""
    return "" if "/site/" in url or "farkLogo" in url else url  # Fark's own logo


def _expired(image):
    expires = parse_qs(urlparse(image).query).get("Expires", ["0"])[0]
    return expires.isdigit() and int(expires) < time.time() + 3600


def fill_fark_images(db, slugs, max_per_run=300):
    if not slugs:
        return
    rows = db.execute(
        f"SELECT id, discussion_url, image FROM items WHERE source IN ({','.join('?' * len(slugs))})"
        " AND created_utc >= ? AND discussion_url IS NOT NULL ORDER BY created_utc DESC",
        (*slugs, max_age_cutoff())).fetchall()
    todo = [r for r in rows if r["image"] is None or (r["image"] and _expired(r["image"]))][:max_per_run]
    if not todo:
        return

    def lookup(row):
        try:
            return row["id"], _fark_image(row["discussion_url"])
        except Exception:
            return row["id"], None  # network hiccup: try again next refresh

    with ThreadPoolExecutor(max_workers=4) as pool:  # gentle on Fark
        results = list(pool.map(lookup, todo))
    found = 0
    for item_id, image in results:
        if image is not None:
            db.execute("UPDATE items SET image=? WHERE id=?", (image, item_id))
            found += bool(image)
    db.commit()
    print(f"Fark images: {found} found for {len(todo)} stories")


# --- output -----------------------------------------------------------------

def visible_items(db, sources, exclude):
    names = {s["slug"]: s["name"] for s in sources}
    # per-feed "skip_titles": phrases that drop a feed's own filler (e.g. Fark's word of the day)
    skips = {s["slug"]: [w.lower() for w in s.get("skip_titles", [])] for s in sources}
    hidden, shown, seen = 0, [], {}  # dedupe key -> the story shown for it
    is_excluded = exclude_matcher(exclude)
    rows = db.execute("SELECT * FROM items WHERE created_utc >= ? ORDER BY created_utc DESC",
                      (max_age_cutoff(),))
    for row in rows:
        item = dict(row)
        if item["source"] not in names:
            continue
        if is_excluded(item) or any(w in item["title"].lower() for w in skips[item["source"]]):
            hidden += 1
            continue
        item["source_name"] = names[item["source"]]
        for key in ("url", "discussion_url", "image"):  # only http(s) reaches the site/feeds
            item[key] = safe_url(item[key])
        # always deduplicate: the same headline or the same story link is shown once
        keys = {"t:" + re.sub(r"\W+", " ", item["title"].lower()).strip()}
        if item["url"]:
            link = re.sub(r"[?&](utm_[^&#]*|fbclid=[^&#]*)|#.*$", "", item["url"].lower())
            keys.add("u:" + re.sub(r"^https?://(www\.)?|/$", "", link))
        if first := next((seen[k] for k in keys if k in seen), None):
            # a copy of a story already shown: remember its id too, so a "read" mark
            # sticks whichever copy ends up being shown after later refreshes
            first["ids"].append(item["id"])
            continue
        item["ids"] = [item["id"]]
        seen.update(dict.fromkeys(keys, item))
        shown.append(item)
    return shown, hidden


def write_feed(items, slug, name, link, max_items=100):
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = name
    ET.SubElement(channel, "link").text = link
    ET.SubElement(channel, "description").text = f"{name} via Odd News Aggregator"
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


def build(db, sources, exclude, snapshot=None):
    items, hidden = visible_items(db, sources, exclude)
    OUTPUT_DIR.mkdir(exist_ok=True)
    write_feed(items, "all", "Odd News Aggregator", "http://localhost/")
    for s in sources:
        write_feed([i for i in items if i["source"] == s["slug"]], s["slug"], s["name"], s["url"])
    index = build_site(items, sources, OUTPUT_DIR, hidden=hidden, exclude=exclude)
    print(f"Site: {len(items)} stories, {hidden} hidden by filter -> {index.relative_to(ROOT)}")
    if snapshot:
        path = build_snapshot(items, sources, Path(snapshot).expanduser().resolve(), hidden)
        print(f"Snapshot: {path} ({path.stat().st_size // 1024} KB)")


def run_once(args):
    sources, exclude = load_sources()
    db = open_db()
    try:
        if not args.no_fetch:
            gather(db, sources)
        build(db, sources, exclude, args.snapshot)
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-fetch", action="store_true", help="skip fetching; rebuild site from the database")
    parser.add_argument("--snapshot", metavar="FILE",
                        help="also save the site as one self-contained HTML file to share")
    parser.add_argument("--serve", action="store_true", help="serve the site locally afterwards")
    parser.add_argument("--port", type=int, default=8000, help="port for --serve (default 8000)")
    parser.add_argument("--open", action="store_true", help="with --serve, open the site in a browser")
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
    if args.open:
        webbrowser.open(f"http://localhost:{args.port}/")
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
