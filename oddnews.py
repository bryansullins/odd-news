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
import csv
import io
import json
import re
import signal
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
from zoneinfo import ZoneInfo

import feedparser

from site_builder import SITE_NAME, SITE_TITLE, build_site, build_snapshot, safe_url

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "oddnews.db"
LEGACY_DB_PATH = ROOT / "posts.db"
OUTPUT_DIR = ROOT / "output"
BACKUP_DIR = ROOT / "backups"  # git-ignored; luldinator --backups / --restore use these too
SOURCES_FILE = ROOT / "sources.toml"
LOCAL_SOURCES_FILE = ROOT / "sources.local.toml"  # git-ignored: private links (e.g. the sheet URL)
USER_AGENT = "odd-news/3.0 (personal news aggregator)"
FEED_TIMEOUT = 20  # seconds to wait for a feed before giving up on it for this run
MAX_AGE_DAYS = 14  # overridden by [site] max_age_days in sources.toml
KEEP_DAYS = 60  # overridden by [site] keep_days: stories older than this are deleted
DUH_TAGS = ["Obvious"]  # overridden by [duh] tags: Fark tags that mark a story "Duh?"
DUH_PHRASES = []  # overridden by [duh] phrases: headline phrases that mark a story "Duh?"
MIN_PURGE_DAYS = 14  # --purge never deletes stories first seen less than two weeks ago


def keep_cutoff():
    """Stories published before this are deleted from the database."""
    return time.time() - max(KEEP_DAYS, MAX_AGE_DAYS) * 86400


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
);
-- read marks and decisions, sent by the site (localhost only) so --purge-read knows what's read
CREATE TABLE IF NOT EXISTS marks (
    id         TEXT PRIMARY KEY,       -- a story id, as on the site
    read       INTEGER NOT NULL,       -- 1 = read
    pick       TEXT,                   -- 'no', 'maybe', 'yes' or NULL (no decision)
    synced_at  TEXT NOT NULL,
    duh        INTEGER NOT NULL DEFAULT 0  -- 1 = flagged Duh! (with any pick, or none)
);
-- stories deleted by --purge-read: never fetched again, and copies of them stay hidden
CREATE TABLE IF NOT EXISTS purged (
    id         TEXT PRIMARY KEY,
    title_key  TEXT,                   -- dedupe keys (see dedupe_keys)
    url_key    TEXT,
    purged_at  TEXT NOT NULL
);
"""
KEPT_PICKS = ("maybe", "yes")  # --purge-read never deletes these, or Duh! ones (they make up FINAL)


# --- config -----------------------------------------------------------------

def load_sources():
    cfg = tomllib.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    if LOCAL_SOURCES_FILE.exists():
        local = tomllib.loads(LOCAL_SOURCES_FILE.read_text(encoding="utf-8"))
        for key, value in local.items():
            cfg[key] = {**cfg.get(key, {}), **value} if isinstance(value, dict) else value
    sheet = cfg.get("reddit_sheet", {})
    sources = [
        {"slug": f"r-{sub.lower()}", "name": f"r/{sub}", "url": f"https://www.reddit.com/r/{sub}/",
         "kind": "sheet", "sheet_url": sheet["url"], "timezone": sheet.get("timezone", "UTC")}
        for sub in sheet.get("subreddits", []) if sheet.get("url")
    ] + cfg.get("feeds", [])
    global MAX_AGE_DAYS, KEEP_DAYS, DUH_TAGS, DUH_PHRASES
    MAX_AGE_DAYS = cfg.get("site", {}).get("max_age_days", MAX_AGE_DAYS)
    KEEP_DAYS = cfg.get("site", {}).get("keep_days", KEEP_DAYS)
    DUH_TAGS = cfg.get("duh", {}).get("tags", DUH_TAGS)
    DUH_PHRASES = cfg.get("duh", {}).get("phrases", DUH_PHRASES)
    return sources, cfg.get("filter", {}).get("exclude", []), load_groups(cfg, sources)


def load_groups(cfg, sources):
    """The site's category tabs: [[groups]] of sources, in order. A source in no group
    gets a tab of its own, after the groups."""
    known = {s["slug"] for s in sources}
    groups, placed = [], set()
    for g in cfg.get("groups", []):
        members = [m for m in g.get("sources", []) if m in known and m not in placed]
        for m in set(g.get("sources", [])) - known:
            print(f"Group {g['name']!r}: no source with slug {m!r}; skipped", file=sys.stderr)
        if members:
            # a one-source group is just that source's page, under the group's name
            slug = members[0] if len(members) == 1 else \
                "g-" + re.sub(r"[^a-z0-9]+", "-", g["name"].lower()).strip("-")
            groups.append({"slug": slug, "name": g["name"], "sources": members})
            placed.update(members)
    groups += [{"slug": s["slug"], "name": s["name"], "sources": [s["slug"]]}
               for s in sources if s["slug"] not in placed]
    return groups


def duh_matcher(tags, phrases):
    """True for a "Duh?" candidate (This Week in Duh): a story with one of these tags
    (Fark's [Obvious]) or a headline containing one of these phrases (whole words, any case)."""
    tagset = {t.lower() for t in tags}
    pattern = re.compile(r"\b(?:" + "|".join(re.escape(p) for p in phrases) + r")\b",
                         re.IGNORECASE) if phrases else None

    def matches(item):
        return ((item.get("tag") or "").lower() in tagset
                or bool(pattern and pattern.search(item["title"].replace("\u2019", "'"))))
    return matches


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
    db = sqlite3.connect(DB_PATH, timeout=15)  # the server and the hourly job can both write
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    # databases (and backups) from before 3.11.0 have no Duh! flags
    if "duh" not in {r["name"] for r in db.execute("PRAGMA table_info(marks)")}:
        db.execute("ALTER TABLE marks ADD COLUMN duh INTEGER NOT NULL DEFAULT 0")
        db.commit()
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
    if db.execute("SELECT 1 FROM purged WHERE id=?", (item["id"],)).fetchone():
        return False  # deleted by --purge-read: don't bring it back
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
    # Download it ourselves: feedparser.parse(url) has no timeout, so one feed that never answers would hang the run.
    with urlopen(Request(source["url"], headers={"User-Agent": USER_AGENT}), timeout=FEED_TIMEOUT) as resp:
        parsed = feedparser.parse(resp.read(), response_headers={k.lower(): v for k, v in resp.headers.items()})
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


# Reddit via IFTTT: an applet adds a row to a Google Sheet for each new post, and the
# sheet is published to the web as CSV. Columns: date ("December 5, 2026 at 08:28PM",
# in the IFTTT account's time zone), author, title, link, post text, "/r/<sub>", permalink.

def fetch_sheet(source, now, cache={}):
    url = source["sheet_url"]
    if url not in cache:  # one download per run, shared by every subreddit tab
        with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=20) as resp:
            cache[url] = list(csv.reader(io.StringIO(resp.read().decode("utf-8", "replace"))))
    tz = ZoneInfo(source["timezone"])
    want = source["name"].lower()  # "r/newsofthestupid"
    for row in cache[url]:
        row = [c.strip() for c in row]
        if len(row) < 3:
            continue
        # IFTTT's column order depends on how the applet was set up, so find the
        # subreddit, permalink and article link by their content, not their position.
        subs = [c for c in row[3:] if re.fullmatch(r"/?r/\w+/?", c)]
        if not subs or subs[0].strip("/").lower() != want:
            continue
        posted, author, title = row[:3]
        urls = [c for c in row[3:] if c.startswith("http")]
        reddit = [u for u in urls if "/comments/" in u and "reddit.com" in urlparse(u).netloc]
        permalink = reddit[-1] if reddit else ""
        link = next((u for u in urls if u not in reddit), permalink)
        text = next((c for c in row[3:] if c and c not in urls and c not in subs), "")
        try:
            created = datetime.strptime(posted, "%B %d, %Y at %I:%M%p").replace(tzinfo=tz).timestamp()
        except ValueError:
            continue  # a header row or a hand-edited cell
        if created < max_age_cutoff() or not title:
            continue
        post_id = m.group(1) if (m := re.search(r"/comments/([a-z0-9]+)", permalink)) else permalink
        image = link if urlparse(link).netloc in ("i.redd.it", "i.imgur.com") else None
        yield {
            "id": f"{source['slug']}:{post_id}", "source": source["slug"], "title": title,
            "author": f"u/{author}" if author else None, "created_utc": created, "score": None,
            "num_comments": None, "url": link or permalink, "discussion_url": permalink or None,
            "summary": _strip_html(text)[:600], "image": image, "tag": None, "fetched_at": now,
        }


def gather(db, sources):
    now = datetime.now(timezone.utc).isoformat()
    for source in sources:
        try:
            fetch = fetch_sheet if source.get("kind") == "sheet" else fetch_rss
            new = sum(upsert(db, item) for item in fetch(source, now))
            db.commit()
            print(f"{source['name']}: {new} new")
        except Exception as exc:  # one broken source shouldn't stop the rest
            db.rollback()
            print(f"{source['name']}: failed ({exc})", file=sys.stderr)
    fill_images(db, [s["slug"] for s in sources if urlparse(s["url"]).netloc.endswith("fark.com")],
                "discussion_url", "Fark")
    fill_images(db, [s["slug"] for s in sources if s.get("kind") == "sheet"], "url", "Reddit")
    pruned = db.execute("DELETE FROM items WHERE created_utc < ?", (keep_cutoff(),)).rowcount
    # a purged story this old is past every feed's window, so it can't come back
    db.execute("DELETE FROM purged WHERE purged_at < ?",
               (datetime.fromtimestamp(keep_cutoff(), timezone.utc).isoformat(),))
    db.commit()
    if pruned:
        print(f"Database: deleted {pruned} stories older than {max(KEEP_DAYS, MAX_AGE_DAYS)} days")


# Fark's feed and the Reddit sheet have no story images, but the pages they link to have
# an og:image preview (Fark: its comments page; Reddit: the linked article). Fark's image links are signed and expire after about a week, so expired
# ones are looked up again. "" marks a story already checked that has no image.

def _og_image(page_url):
    req = Request(page_url, headers={"User-Agent": USER_AGENT})
    with urlopen(req, timeout=10) as resp:
        html = resp.read(400_000).decode("utf-8", "replace")
    m = (re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html)
         or re.search(r'<meta[^>]+content="([^"]+)"[^>]+property="og:image"', html))
    url = unescape(m.group(1)) if m else ""
    return "" if "/site/" in url or "farkLogo" in url else url  # Fark's own logo


def _expired(image):
    expires = parse_qs(urlparse(image).query).get("Expires", ["0"])[0]
    return expires.isdigit() and int(expires) < time.time() + 3600


def fill_images(db, slugs, page_field, label, max_per_run=300):
    if not slugs:
        return
    assert page_field in ("url", "discussion_url")
    rows = db.execute(
        f"SELECT id, {page_field} AS page, image FROM items WHERE source IN ({','.join('?' * len(slugs))})"
        f" AND created_utc >= ? AND {page_field} IS NOT NULL ORDER BY created_utc DESC",
        (*slugs, max_age_cutoff())).fetchall()
    todo = [r for r in rows if r["image"] is None or (r["image"] and _expired(r["image"]))][:max_per_run]
    if not todo:
        return

    def lookup(row):
        try:
            if "reddit.com" in urlparse(row["page"]).netloc:
                return row["id"], ""  # a text post: no article to take a picture from
            return row["id"], _og_image(row["page"])
        except Exception:
            return row["id"], None  # network hiccup: try again next refresh

    with ThreadPoolExecutor(max_workers=4) as pool:  # gentle on the sites
        results = list(pool.map(lookup, todo))
    found = 0
    for item_id, image in results:
        if image is not None:
            db.execute("UPDATE items SET image=? WHERE id=?", (image, item_id))
            found += bool(image)
    db.commit()
    print(f"{label} images: {found} found for {len(todo)} stories")


# --- output -----------------------------------------------------------------

def dedupe_keys(item):
    """The same headline or the same story link means the same story. `url` must already
    have been through safe_url. Returns (title key, url key or None)."""
    title = "t:" + re.sub(r"\W+", " ", item["title"].lower()).strip()
    if not item["url"]:
        return title, None
    link = re.sub(r"[?&](utm_[^&#]*|fbclid=[^&#]*)|#.*$", "", item["url"].lower())
    return title, "u:" + re.sub(r"^https?://(www\.)?|/$", "", link)


def visible_items(db, sources, exclude):
    names = {s["slug"]: s["name"] for s in sources}
    # per-feed "skip_titles": phrases that drop a feed's own filler (e.g. Fark's word of the day)
    # matched at the start of a word, so "Mets" doesn't hide "helmets"
    skips = {s["slug"]: re.compile(r"\b(?:" + "|".join(re.escape(w) for w in s["skip_titles"]) + ")",
                                   re.IGNORECASE)
             for s in sources if s.get("skip_titles")}
    # per-feed "need_titles": the opposite, keep only headlines with one of these phrases
    needs = {s["slug"]: re.compile(r"\b(?:" + "|".join(re.escape(w) for w in s["need_titles"]) + r")\b",
                                   re.IGNORECASE)
             for s in sources if s.get("need_titles")}
    hidden, shown, seen = 0, [], {}  # dedupe key -> the story shown for it
    is_excluded = exclude_matcher(exclude)
    # copies of stories deleted by --purge-read (e.g. the same story from another source)
    gone = {k for row in db.execute("SELECT title_key, url_key FROM purged") for k in row if k}
    rows = db.execute("SELECT * FROM items WHERE created_utc >= ? ORDER BY created_utc DESC",
                      (max_age_cutoff(),))
    for row in rows:
        item = dict(row)
        if item["source"] not in names:
            continue
        need = needs.get(item["source"])
        if need and not need.search(item["title"]):
            continue  # off-topic for this feed; not counted as hidden by the word filter
        skip = skips.get(item["source"])
        if is_excluded(item) or (skip and skip.search(item["title"])):
            hidden += 1
            continue
        item["source_name"] = names[item["source"]]
        for key in ("url", "discussion_url", "image"):  # only http(s) reaches the site/feeds
            item[key] = safe_url(item[key])
        # always deduplicate: the same headline or the same story link is shown once
        keys = {k for k in dedupe_keys(item) if k}
        if keys & gone:
            continue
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
    ET.SubElement(channel, "description").text = f"{name} via {SITE_NAME}"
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


def build(db, sources, exclude, groups, snapshot=None):
    items, hidden = visible_items(db, sources, exclude)
    is_duh = duh_matcher(DUH_TAGS, DUH_PHRASES)
    for i in items:
        i["duh"] = is_duh(i)
    OUTPUT_DIR.mkdir(exist_ok=True)
    write_feed(items, "all", SITE_TITLE, "http://localhost/")
    write_feed([i for i in items if i["duh"]], "duh", f"Duh? · {SITE_NAME}", "http://localhost/")
    for s in sources:
        write_feed([i for i in items if i["source"] == s["slug"]], s["slug"], s["name"], s["url"])
    for g in groups:
        if len(g["sources"]) > 1:  # a one-source tab already has that source's feed
            write_feed([i for i in items if i["source"] in g["sources"]], g["slug"],
                       f"{g['name']} · {SITE_NAME}", "http://localhost/")
    index = build_site(items, sources, groups, OUTPUT_DIR, hidden=hidden, exclude=exclude)
    print(f"Site: {len(items)} stories, {hidden} hidden by filter -> {index.relative_to(ROOT)}")
    if snapshot:
        path = build_snapshot(items, sources, groups, Path(snapshot).expanduser().resolve(), hidden)
        print(f"Snapshot: {path} ({path.stat().st_size // 1024} KB)")


def purge(db, days):
    """Delete stories first seen (fetched_at) more than `days` days ago. Returns the count."""
    if days < MIN_PURGE_DAYS:
        raise SystemExit(f"--purge: {days} days is too soon; the minimum is {MIN_PURGE_DAYS} days (2 weeks)")
    cutoff = datetime.fromtimestamp(time.time() - days * 86400, timezone.utc).isoformat()
    deleted = db.execute("DELETE FROM items WHERE fetched_at < ?", (cutoff,)).rowcount
    db.commit()
    print(f"Database: purged {deleted} stories first seen more than {days} days ago")
    return deleted


def read_targets(db):
    """Stories --purge-read deletes: read on the site (as last synced), any age, except
    those marked Maybe?, Yes! or Duh!, or copies of one (the same headline or link)."""
    rows = [dict(r) for r in db.execute(
        """SELECT i.*, m.pick, m.duh FROM items i JOIN marks m ON m.id = i.id WHERE m.read
           ORDER BY i.fetched_at""")]
    kept = set()
    for r in db.execute(f"""SELECT i.title, i.url FROM items i JOIN marks m ON m.id = i.id
                            WHERE m.duh OR m.pick IN ({",".join("?" * len(KEPT_PICKS))})""", KEPT_PICKS):
        kept.update(k for k in dedupe_keys({"title": r["title"], "url": safe_url(r["url"])}) if k)
    return [r for r in rows if r["pick"] not in KEPT_PICKS and not r["duh"]
            and not kept & set(dedupe_keys({**r, "url": safe_url(r["url"])}))]


def last_sync(db):
    stamp = db.execute("SELECT max(synced_at) FROM marks").fetchone()[0]
    return datetime.fromisoformat(stamp).astimezone().strftime("%a %b %d %I:%M %p") if stamp else None


def list_read(limit):
    """Print what --purge-read would delete (up to `limit` stories; 0 = all).
    Exits with status 3 when there is nothing to delete."""
    db = open_db()
    try:
        synced, rows = last_sync(db), read_targets(db)
    finally:
        db.close()
    if not synced:
        print("No read marks have reached the database yet. Open the site at http://localhost:8000/\n"
              "(not a snapshot or output/index.html) so it can send them, then try again.")
        sys.exit(3)
    print(f"Read marks last sent by the site: {synced}")
    if not rows:
        print("Nothing to purge: no read stories other than Maybe?, Yes! and Duh! ones.")
        sys.exit(3)
    no = sum(r["pick"] == "no" for r in rows)
    print(f"{len(rows)} read stories ({no} marked No!, {len(rows) - no} read without a decision),"
          " oldest first. Maybe?, Yes! and Duh! stories are kept.\n")
    for item in rows[:limit or None]:
        seen_at = datetime.fromisoformat(item["fetched_at"]).astimezone().strftime("%Y-%m-%d %H:%M")
        mark = "No!" if item["pick"] == "no" else "read"
        print(f"{seen_at}  {mark:<4}  {item['source']:<20} {item['title']}")
    if limit and len(rows) > limit:
        print(f"... and {len(rows) - limit} more (see them all with: luldinator --list-read)")


def list_all(purge_days):
    """Print every story on the site with its marks, newest first seen first, then totals and
    what each purge would delete now (`purge_days` is the age for --purge). Changes nothing."""
    if hasattr(signal, "SIGPIPE"):
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)  # end quietly when piped to head
    sources, exclude, _ = load_sources()
    db = open_db()
    try:
        items, hidden = visible_items(db, sources, exclude)
        marks = {r["id"]: r for r in db.execute("SELECT * FROM marks")}
        synced, read_rows = last_sync(db), {r["id"] for r in read_targets(db)}
        cutoff = datetime.fromtimestamp(time.time() - purge_days * 86400, timezone.utc).isoformat()
        old_rows = {r["id"] for r in db.execute("SELECT id FROM items WHERE fetched_at < ?", (cutoff,))}
        stored = db.execute("SELECT count(*) FROM items").fetchone()[0]
        too_old = db.execute("SELECT count(*) FROM items WHERE created_utc < ?", (max_age_cutoff(),)).fetchone()[0]
    finally:
        db.close()
    labels = {"no": "No!", "maybe": "Maybe?", "yes": "Yes!"}
    counts = dict.fromkeys(("-", "read", "No!", "Maybe?", "Yes!"), 0)
    duhs = 0
    for item in sorted(items, key=lambda i: i["fetched_at"], reverse=True):
        # a mark on any copy of a story counts, as on the site
        mine = [marks[i] for i in item["ids"] if i in marks]
        pick = next((m["pick"] for m in mine if m["pick"]), None)
        status = labels.get(pick) or ("read" if any(m["read"] for m in mine) else "-")
        duh = any(m["duh"] for m in mine)
        counts[status] += 1
        duhs += duh
        seen_at = datetime.fromisoformat(item["fetched_at"]).astimezone().strftime("%Y-%m-%d %H:%M")
        print(f"{seen_at}  {status + (' Duh!' if duh else ''):<11}  {item['source']:<20} {item['title']}")

    print(f"\n{len(items):,} stories on the site")
    for label, n, note in (("Undecided", counts["-"], ""),
                           ("Read only", counts["read"], "   (marked read, no decision)"),
                           ("No!", counts["No!"], ""), ("Maybe?", counts["Maybe?"], ""),
                           ("Yes!", counts["Yes!"], ""), ("Duh!", duhs, "   (also counted above)")):
        print(f"  {label + ':':<11} {n:>6,}{note}")
    print(f"Marks last sent by the site: {synced}" if synced else
          "No marks have reached the database yet: open the site at http://localhost:8000/ to send them.")
    off = stored - len(items)
    print(f"\nIn the database but not on the site: {off:,}\n  Older than {MAX_AGE_DAYS} days: {too_old:,}"
          f" · hidden by filter: {hidden:,} · copies and others: {off - too_old - hidden:,}")
    shown = {i["id"] for i in items}
    print("\nWhat a purge would delete right now:")
    for label, rows in (("Purge read (--purge-read):", read_rows),
                        (f"By age (--purge, {purge_days} days):", old_rows)):
        print(f"  {label:<27} {len(rows & shown):>5,} on the site + {len(rows - shown):,} not shown")


def purge_read(db):
    """Delete read stories (see read_targets) and remember them so they stay gone."""
    rows, now = read_targets(db), datetime.now(timezone.utc).isoformat()
    with db:
        db.executemany("INSERT OR REPLACE INTO purged VALUES (?, ?, ?, ?)",
                       [(r["id"], *dedupe_keys({**r, "url": safe_url(r["url"])}), now) for r in rows])
        db.executemany("DELETE FROM items WHERE id=?", [(r["id"],) for r in rows])
    print(f"Database: purged {len(rows)} read stories (Maybe?, Yes! and Duh! kept)")
    return len(rows)


def backup_db(db, reason):
    """Copy the database to backups/oddnews-<date>-<time>-<reason>.db, as luldinator does."""
    BACKUP_DIR.mkdir(exist_ok=True)
    path = BACKUP_DIR / f"oddnews-{datetime.now():%Y%m%d-%H%M%S}-{reason}.db"
    out = sqlite3.connect(path)
    try:
        db.backup(out)
    finally:
        out.close()
    return path


PURGE_LOCK = threading.Lock()  # one purge from the site at a time


def purge_read_from_site(dry_run):
    """The Read tab's "Purge read" button: with dry_run, just count; otherwise back up,
    purge read stories and rebuild the site."""
    with PURGE_LOCK:
        db = open_db()
        try:
            count = len(read_targets(db))
            if dry_run or not count:
                return {"count": count, "purged": 0}
            backup = backup_db(db, "purge-read")
            purged = purge_read(db)
            sources, exclude, groups = load_sources()
            build(db, sources, exclude, groups)
            return {"count": count, "purged": purged, "backup": backup.name}
        finally:
            db.close()


def save_marks(data):
    """Replace the stored read marks with the site's: {"read": [ids], "picks": {id: pick},
    "duh": [ids]}. Without "duh" (a page opened before 3.11.0), the stored flags are kept."""
    read, picks, duh = data["read"], data["picks"], data.get("duh")
    if (not isinstance(read, list) or not isinstance(picks, dict) or not isinstance(duh, (list, type(None)))
            or max(len(read), len(picks), len(duh or ())) > 50_000):
        raise ValueError("expected {read: [ids], picks: {id: pick}, duh: [ids]}")
    ok = lambda i: isinstance(i, str) and 0 < len(i) <= 2000
    read = {i for i in read if ok(i)}
    picks = {i: v for i, v in picks.items() if ok(i) and v in ("no", "maybe", "yes")}
    now = datetime.now(timezone.utc).isoformat()
    db = open_db()
    try:
        with db:
            duh = ({r["id"] for r in db.execute("SELECT id FROM marks WHERE duh")} if duh is None
                   else {i for i in duh if ok(i)})
            db.execute("DELETE FROM marks")
            db.executemany("INSERT INTO marks (id, read, pick, synced_at, duh) VALUES (?, ?, ?, ?, ?)",
                           [(i, int(i in read), picks.get(i), now, int(i in duh))
                            for i in read | picks.keys() | duh])
    finally:
        db.close()


class SiteHandler(SimpleHTTPRequestHandler):
    """Serves output/, takes the site's read marks at POST /api/marks, and purges read
    stories at POST /api/purge-read (the Read tab's button; marks are saved first)."""

    def do_POST(self):
        if self.path not in ("/api/marks", "/api/purge-read"):
            return self.send_error(404)
        # only the site itself: a local host name, a same-origin request, and JSON (which
        # another website can't send here without a CORS preflight this server never allows)
        host, origin = self.headers.get("Host", ""), self.headers.get("Origin")
        if (urlparse(f"//{host}").hostname not in ("localhost", "127.0.0.1")
                or (origin is not None and urlparse(origin).netloc != host)
                or self.headers.get_content_type() != "application/json"):
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 20_000_000:
                raise ValueError("bad length")
            data = json.loads(self.rfile.read(length))
            save_marks(data)
        except (ValueError, KeyError, TypeError) as exc:
            return self.send_error(400, str(exc))
        if self.path == "/api/marks":
            self.send_response(204)
            return self.end_headers()
        try:
            result = purge_read_from_site(dry_run=data.get("dry_run") is True)
        except Exception as exc:  # e.g. the database is locked: report it on the page
            return self.send_error(500, f"{type(exc).__name__}: {exc}")
        body = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        if self.command != "POST" or code != 204:  # one line per click would flood serve.log
            super().log_request(code, size)


def list_duh(days):
    """Print "Duh?" candidates first seen in the last `days` days, newest first (no rebuild)."""
    sources, exclude, _ = load_sources()
    names = {s["slug"]: s["name"] for s in sources}
    is_duh, is_excluded = duh_matcher(DUH_TAGS, DUH_PHRASES), exclude_matcher(exclude)
    cutoff = datetime.fromtimestamp(time.time() - days * 86400, timezone.utc).isoformat()
    db = open_db()
    try:
        rows = [dict(r) for r in db.execute(
            "SELECT * FROM items WHERE fetched_at >= ? ORDER BY fetched_at DESC", (cutoff,))]
    finally:
        db.close()
    found, seen = [], set()
    for item in rows:
        key = re.sub(r"\W+", " ", item["title"].lower()).strip()
        if item["source"] in names and key not in seen and is_duh(item) and not is_excluded(item):
            seen.add(key)
            found.append(item)
    span = "1 day" if days == 1 else f"{days} days"
    if not found:
        print(f"No Duh? candidates first seen in the last {span}.")
        return
    print(f"{len(found)} Duh? candidates first seen in the last {span}, newest first:\n")
    for item in found:
        seen_at = datetime.fromisoformat(item["fetched_at"]).astimezone().strftime("%Y-%m-%d %H:%M")
        tag = f"[{item['tag']}] " if item.get("tag") else ""
        print(f"{seen_at}  {item['source']:<20} {tag}{item['title']}")


def run_once(args):
    sources, exclude, groups = load_sources()
    db = open_db()
    try:
        if getattr(args, "purge", None) is not None:
            purge(db, args.purge)
            args.purge = None  # only once, not on every --serve refresh
        if getattr(args, "purge_read", False):
            purge_read(db)
            args.purge_read = False
        if not args.no_fetch:
            gather(db, sources)
        build(db, sources, exclude, groups, args.snapshot)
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
    parser.add_argument("--purge", type=int, metavar="DAYS",
                        help=f"first delete stories first seen more than DAYS days ago (minimum {MIN_PURGE_DAYS})")
    parser.add_argument("--purge-read", action="store_true",
                        help="first delete every read story (as last sent by the site), any age, "
                             "except Maybe?, Yes! and Duh!")
    parser.add_argument("--list-read", type=int, nargs="?", const=0, metavar="N",
                        help="only list what --purge-read would delete (at most N; default all), then exit")
    parser.add_argument("--list-all", type=int, metavar="DAYS",
                        help="only list every story on the site with its marks, then totals and what a purge "
                             "would delete (DAYS: the age to count for --purge), then exit")
    parser.add_argument("--duh", type=int, metavar="DAYS",
                        help="only list Duh? candidates first seen in the last DAYS days, then exit")
    args = parser.parse_args()

    if args.duh is not None:
        return list_duh(max(args.duh, 1))
    if args.list_all is not None:
        return list_all(max(args.list_all, MIN_PURGE_DAYS))
    if args.list_read is not None:
        return list_read(max(args.list_read, 0))
    run_once(args)
    if not args.serve:
        return

    handler = partial(SiteHandler, directory=OUTPUT_DIR)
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
