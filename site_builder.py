"""Render stored stories as a static CSS website in output/."""

import base64
import json
import shutil
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlparse

LOGO = Path(__file__).resolve().parent / "assets" / "luld-logo.png"

STYLE = """\
/* The Liquored Up Low Down: black and white, condensed Didone display type */
:root {
  --bg: #ffffff; --surface: #ffffff; --text: #000000; --muted: #555555;
  --border: #d4d4d4; --strong: #000000; --on-strong: #ffffff;
  --display: "Oranienbaum", "Bodoni 72", Didot, "Times New Roman", serif;
  color-scheme: light dark;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #000000; --surface: #0d0d0d; --text: #ffffff; --muted: #a8a8a8;
    --border: #333333; --strong: #ffffff; --on-strong: #000000;
  }
  .logo { filter: invert(1); }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
header { border-bottom: 3px double var(--strong); }
.wrap { max-width: 1100px; margin: 0 auto; padding: 0 16px; }
.layout {
  max-width: 1100px; margin: 0 auto; padding: 20px 16px 48px;
  display: grid; grid-template-columns: 240px minmax(0, 1fr); gap: 28px; align-items: start;
}
.brand { display: flex; align-items: center; gap: 14px; padding: 14px 0 10px; }
.logo { width: 64px; height: 64px; object-fit: contain; flex: none; }
.brand h1 {
  margin: 0; font: 400 2.4rem/1 var(--display); text-transform: uppercase; letter-spacing: .02em;
}
.brand .tagline { display: block; font: 400 .95rem/1.2 var(--display); text-transform: uppercase;
  letter-spacing: .08em; color: var(--muted); }
.brand small { margin-left: auto; color: var(--muted); font-size: .8rem; text-align: right; }
/* categories: a sidebar on wide screens, a swipeable row on narrow ones */
nav {
  position: sticky; top: 16px; display: flex; flex-direction: column; gap: 4px;
  max-height: calc(100vh - 32px); overflow-y: auto;
}
nav a {
  display: flex; justify-content: space-between; align-items: baseline; gap: 12px;
  white-space: nowrap; padding: 3px 10px; border-radius: 2px;
  font: 400 1.05rem/1.4 var(--display); text-transform: uppercase; letter-spacing: .04em;
  color: var(--text); text-decoration: none; border: 1px solid var(--strong);
}
nav a:hover { background: var(--border); }
nav a.active { background: var(--strong); color: var(--on-strong); }
nav a.done:not(.active) { color: var(--muted); border-color: var(--border); }
nav a.done .count::before { content: "\\2713  "; }
nav .count { font: 600 .8rem/1 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
  font-variant-numeric: tabular-nums; letter-spacing: 0; }
.info {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px;
  font-size: .85rem; color: var(--muted); margin: 0 0 14px;
}
.info a { color: var(--text); }
.info .tools { margin-left: auto; display: flex; gap: 6px; }
button.tool, .readbtn {
  font: 400 .8rem/1.6 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; cursor: pointer;
  background: none; color: var(--text); border: 1px solid var(--strong); border-radius: 2px;
  padding: 0 9px;
}
button.tool:hover, .readbtn:hover { background: var(--border); }
button.tool[aria-pressed="true"] { background: var(--strong); color: var(--on-strong); }
.post {
  display: flex; gap: 14px; background: var(--surface); border: 1px solid var(--border);
  border-radius: 2px; padding: 14px 16px; margin-bottom: 10px; transition: border-color .15s;
}
.post:hover { border-color: var(--strong); }
.post[hidden] { display: none; }
/* green NEW! on unread stories that arrived since the last visit */
:root { --new: #0a7d32; }
@media (prefers-color-scheme: dark) { :root { --new: #3ddc6a; } }
.newbadge { display: none; color: var(--new); font-weight: 800; letter-spacing: .04em; }
.post.new .newbadge { display: inline; }
.content { flex: 1; min-width: 0; }
.thumb {
  flex: none; width: 112px; height: 84px; border-radius: 2px; object-fit: cover;
  background: var(--border); filter: grayscale(1); transition: filter .2s;
}
.post:hover .thumb { filter: none; }
.meta { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; font-size: .8rem; color: var(--muted); }
.badge {
  padding: 0 7px; border-radius: 2px; text-decoration: none;
  font: 400 .9rem/1.5 var(--display); text-transform: uppercase; letter-spacing: .05em;
}
.source { background: var(--strong); color: var(--on-strong); }
.tag { border: 1px solid var(--strong); color: var(--text); }
.post h2 {
  margin: 6px 0 4px; font: 700 1.15rem/1.3 Georgia, "Times New Roman", serif;
  overflow-wrap: anywhere;
}
.post h2 a { color: inherit; text-decoration: none; }
.post h2 a:hover { text-decoration: underline; }
.domain { font-size: .8rem; color: var(--muted); }
.domain a { color: inherit; }
.body { margin: 6px 0 0; font-size: .9rem; color: var(--muted); overflow-wrap: anywhere; }
.stats { margin-top: 8px; display: flex; align-items: center; gap: 14px; font-size: .8rem; color: var(--muted); }
.readbtn { margin-left: auto; color: var(--muted); border-color: var(--border); }
.post.read .readbtn { background: var(--strong); color: var(--on-strong); border-color: var(--strong); }
.post.read .content > :not(.stats), .post.read .thumb { opacity: .4; }
.post.read h2 a { text-decoration: line-through; text-decoration-thickness: 1px; }
body.hide-read .post.read { display: none; }
.stats a { color: inherit; text-decoration: none; }
.stats a:hover { color: var(--text); text-decoration: underline; }
.empty { color: var(--muted); text-align: center; padding: 48px 0; }
.bottom { display: flex; justify-content: center; gap: 8px; padding: 12px 0 4px; }
.bottom button.tool { font-size: .9rem; padding: 4px 16px; }
@media (max-width: 860px) {
  .layout { grid-template-columns: minmax(0, 1fr); gap: 0; padding-top: 0; }
  /* one swipeable row, pinned to the top; the fade shows there are more */
  nav {
    top: 0; z-index: 1; flex-direction: row; overflow-x: auto; max-height: none;
    background: var(--bg); padding: 10px 0; margin-bottom: 8px; scrollbar-width: none;
    -webkit-mask-image: linear-gradient(to right, #000 85%, transparent);
    mask-image: linear-gradient(to right, #000 85%, transparent);
  }
  nav::-webkit-scrollbar { display: none; }
}
@media (max-width: 520px) {
  .thumb { width: 72px; height: 72px; }
  .logo { width: 48px; height: 48px; }
  .brand h1 { font-size: 1.5rem; }
  .brand small { display: none; }
}
"""


# Read tracking, kept in the browser's localStorage (works on the site and in a snapshot).
READ_JS = """
const READ_KEY = "oddnews-read", HIDE_KEY = "oddnews-hide-read";
const store = {
  get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
};
const read = new Set(store.get(READ_KEY, []));
const save = () => store.set(READ_KEY, [...read].slice(-20000));
const shown = () => [...document.querySelectorAll(".post")].filter(p => !p.hidden);

// NEW!: stories that reached the site since the previous visit. A visit is a browser
// tab session, so moving between pages keeps the labels; a first visit uses 24 hours.
const VISIT_KEY = "oddnews-last-visit";
let since = 0;
try { since = Number(sessionStorage.getItem(VISIT_KEY)) || 0; } catch {}
if (!since) {
  const now = Math.floor(Date.now() / 1000);
  since = store.get(VISIT_KEY, now - 86400);
  try { sessionStorage.setItem(VISIT_KEY, since); } catch {}
  store.set(VISIT_KEY, now);
}
const ids = p => JSON.parse(p.dataset.ids);
const isRead = p => ids(p).some(i => read.has(i));
const mark = (p, on) => ids(p).forEach(i => on ? read.add(i) : read.delete(i));
function paint() {
  document.querySelectorAll(".post").forEach(p => {
    const r = isRead(p), b = p.querySelector(".readbtn");
    p.classList.toggle("read", r);
    p.classList.toggle("new", !r && Number(p.dataset.fetched) > since);
    b.textContent = r ? "\u2713 Read" : "Mark read";
    b.setAttribute("aria-pressed", r);
  });
  const cats = window.ODD_IDS || {};  // category -> each story's ids
  document.querySelectorAll("nav a[data-slug]").forEach(a => {
    const slug = a.dataset.slug;
    const groups = slug === "index" ? Object.values(cats).flat() : (cats[slug] || []);
    const total = groups.length, n = groups.filter(g => g.some(i => read.has(i))).length;
    const done = total > 0 && n === total;
    a.classList.toggle("done", done);
    // "25" = none read, "3/25" = 3 of 25 read, "\u2713 25" = all read
    a.querySelector(".count").textContent = n && !done ? `${n}/${total}` : total;
    a.title = done ? "All read" : n ? `${n} of ${total} read` : `${total} stories`;
  });
  const cnt = document.getElementById("count");
  if (cnt) cnt.textContent = shown().length;
  const rc = document.getElementById("readcount");
  if (rc) rc.textContent = shown().filter(isRead).length;
}
function setHide(on) {
  document.body.classList.toggle("hide-read", on);
  const b = document.getElementById("hideread");
  if (b) b.setAttribute("aria-pressed", on);
  store.set(HIDE_KEY, on);
}
function onClick(e) {
  const btn = e.target.closest(".readbtn");
  if (btn) {
    const p = btn.closest(".post");
    mark(p, !isRead(p));
    save(); paint(); return;
  }
  const link = e.target.closest(".post h2 a");  // opening a story checks it off
  if (link) { mark(link.closest(".post"), true); save(); setTimeout(paint, 400); return; }
  if (e.target.id === "hideread") setHide(!document.body.classList.contains("hide-read"));
  if (e.target.closest(".markall")) { shown().forEach(p => mark(p, true)); save(); paint(); }
}
document.addEventListener("click", onClick);
document.addEventListener("auxclick", onClick);
setHide(store.get(HIDE_KEY, false));
paint();
"""


# Snapshot tabs: show only the chosen source's stories (#slug), or all (#index).
SNAPSHOT_JS = """
function show() {
  const pick = location.hash.slice(1) || "index";
  document.querySelectorAll(".post").forEach(p => {
    p.hidden = !(pick === "index" || p.dataset.source === pick);
  });
  document.querySelectorAll("nav a").forEach(a =>
    a.classList.toggle("active", a.getAttribute("href") === "#" + pick));
  paint();
  window.scrollTo(0, 0);
}
addEventListener("hashchange", show);
show();
"""


def safe_url(url):
    """Return url only if it's http(s); feeds could otherwise inject javascript: links."""
    if url and urlparse(url.strip()).scheme.lower() in ("http", "https"):
        return url.strip()
    return None


def _ago(ts, now):
    secs = int(now - ts)
    for unit, size in (("d", 86400), ("h", 3600), ("m", 60)):
        if secs >= size:
            return f"{secs // size}{unit} ago"
    return "just now"


def _link(href, text, cls=None):
    attr = f' class="{cls}"' if cls else ""
    return f'<a{attr} href="{escape(href)}" target="_blank" rel="noopener">{text}</a>'


def _fetched(it):
    """When the story first reached the database (Unix seconds), for the NEW! label."""
    try:
        return int(datetime.fromisoformat(it["fetched_at"]).timestamp())
    except (KeyError, TypeError, ValueError):
        return int(it["created_utc"])


def _post_html(it, now, snapshot=False):
    stamp = datetime.fromtimestamp(it["created_utc"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    url, discussion = it["url"], it["discussion_url"]
    host = urlparse(url).netloc if url else ""
    external = url and url != discussion
    main_link = url or discussion

    src_href = f'#{it["source"]}' if snapshot else f'{it["source"]}.html'
    meta = [f'<a class="badge source" href="{escape(src_href)}">{escape(it["source_name"])}</a>']
    if it["tag"]:
        meta.append(f'<span class="badge tag">{escape(it["tag"])}</span>')
    if it["author"]:
        meta.append(f'<span>{escape(it["author"])}</span>')
    meta.append(f'<time title="{stamp}">{_ago(it["created_utc"], now)}</time>')
    meta.append('<span class="newbadge">NEW!</span>')

    title = _link(main_link, escape(it["title"])) if main_link else escape(it["title"])
    parts = [f'<article class="post" data-source="{escape(it["source"])}" data-ids="{escape(json.dumps(it.get("ids", [it["id"]])))}" data-fetched="{_fetched(it)}"><div class="content"><div class="meta">{"".join(meta)}</div>',
             f"<h2>{title}</h2>"]
    if external and "fark.com" not in host and host != "news.google.com":
        parts.append(f'<div class="domain">{_link(url, escape(host.removeprefix("www.")))}</div>')
    if it["summary"]:
        s = it["summary"]
        snippet = s if len(s) <= 280 else s[:280].rsplit(" ", 1)[0] + "…"
        parts.append(f'<p class="body">{escape(snippet)}</p>')

    # score/comments are unknown for some sources (e.g. RSS feeds)
    stats = []
    if it["score"] is not None:
        stats.append(f"<span>▲ {it['score']}</span>")
    if discussion:
        label = f"{it['num_comments']} comments" if it["num_comments"] is not None else "comments"
        stats.append(_link(discussion, f"💬 {label}"))
    stats.append('<button class="readbtn" type="button" aria-pressed="false">Mark read</button>')
    parts.append(f'<div class="stats">{"".join(stats)}</div>')
    parts.append("</div>")
    if it["image"]:  # hotlinked from the news site, never copied
        parts.append(f'<img class="thumb" src="{escape(it["image"])}" alt="" loading="lazy" '
                     f'referrerpolicy="no-referrer" onerror="this.remove()">')
    parts.append("</article>")
    return "".join(parts)


def _page(title, active, sources, counts, posts_html, info_html, generated, snapshot=False,
          ids_js=""):
    tabs = [("index", "All")] + [(s["slug"], s["name"]) for s in sources]
    nav = "".join(
        f'<a href="{"#" if snapshot else ""}{escape(slug)}{"" if snapshot else ".html"}"'
        f' data-slug="{escape(slug)}"{" class=active" if slug == active else ""}>'
        f'<span>{escape(label)}</span><span class="count">{counts.get(slug, 0)}</span></a>'
        for slug, label in tabs
    )
    if snapshot:  # one self-contained file: inline CSS and logo, tabs filter in place
        logo = "data:image/png;base64," + base64.b64encode(LOGO.read_bytes()).decode()
        css = f"<style>{STYLE}</style>"
        script = f"<script>{ids_js}</script><script>{READ_JS}{SNAPSHOT_JS}</script>"
    else:
        logo, css = LOGO.name, '<link rel="stylesheet" href="style.css">'
        script = f'<script src="ids.js?v={ids_js}"></script><script>{READ_JS}</script>'

    body = posts_html or '<p class="empty">No stories yet. Run <code>./oddnews.py</code>.</p>'
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Oranienbaum&display=swap">
<link rel="icon" href="{logo}">{css}</head>
<body><header><div class="wrap">
<div class="brand"><img class="logo" src="{logo}" alt="The Liquored Up Low Down">
<div><h1>Odd News Aggregator</h1><span class="tagline">The Liquored Up Low Down</span></div>
<small>Updated {generated}</small></div></div></header>
<div class="layout"><nav>{nav}</nav>
<main>{info_html}{body}{BOTTOM if posts_html else ""}</main></div>{script}</body></html>
"""


def _counts(items, sources):
    counts = {"index": len(items)}
    for i in items:
        counts[i["source"]] = counts.get(i["source"], 0) + 1
    return counts


def _ids_js(items):
    """window.ODD_IDS: each category's stories, as lists of ids (a story plus its duplicates)."""
    cats = {}
    for i in items:
        cats.setdefault(i["source"], []).append(i.get("ids", [i["id"]]))
    return "window.ODD_IDS = " + json.dumps(cats, separators=(",", ":")).replace("</", "<\\/") + ";"


# bottom of every page: mark everything just scrolled through, without scrolling back up
BOTTOM = ('<div class="bottom"><button class="tool markall" type="button">Mark all read</button>'
          '<button class="tool" type="button" onclick="window.scrollTo(0, 0)">Back to top</button></div>')

TOOLS = ('<span><span id="readcount">0</span> read</span><span class="tools">'
         '<button class="tool" id="hideread" type="button" aria-pressed="false">Hide read</button>'
         '<button class="tool markall" type="button">Mark all read</button></span>')


def _generated():
    t = datetime.now()  # %-d / %-I aren't available on Windows
    return f"{t:%b} {t.day}, {t.hour % 12 or 12}:{t:%M %p}"


def build_snapshot(items, sources, path: Path, hidden=0):
    """Write the whole site as one self-contained HTML file to send to someone."""
    now = datetime.now(timezone.utc).timestamp()
    html = "".join(_post_html(i, now, snapshot=True) for i in items)
    note = f" · {hidden} hidden by filter" if hidden else ""
    info = (f'<div class="info"><span><span id="count">{len(items)}</span> stories · '
            f'snapshot, does not update{note}</span> · {TOOLS}</div>')
    page = _page("Odd News Aggregator", "index", sources, _counts(items, sources), html, info, _generated(),
                 snapshot=True, ids_js=_ids_js(items))
    path.write_text(page, encoding="utf-8")
    return path


def build_site(items, sources, out_dir: Path, hidden=0, exclude=()):
    out_dir.mkdir(exist_ok=True)
    (out_dir / "style.css").write_text(STYLE, encoding="utf-8")
    shutil.copyfile(LOGO, out_dir / LOGO.name)
    now = datetime.now(timezone.utc).timestamp()
    generated = _generated()
    counts = _counts(items, sources)
    (out_dir / "ids.js").write_text(_ids_js(items), encoding="utf-8")
    version = int(now)  # cache-buster so browsers pick up the new ids.js after each refresh
    filter_note = (f" · {hidden} hidden for mentioning {escape(', '.join(exclude))}"
                   if hidden else "")

    pages = [("index", "Odd News Aggregator", items)] + [
        (s["slug"], f"{s['name']} · Odd News Aggregator", [i for i in items if i["source"] == s["slug"]])
        for s in sources
    ]
    for slug, title, page_items in pages:
        html = "".join(_post_html(i, now) for i in page_items)
        feed = "all" if slug == "index" else slug
        info = (f'<div class="info"><span><span id="count">{len(page_items)}</span> stories · '
                f'<a href="{escape(feed)}.xml">RSS</a>'
                f'{filter_note if slug == "index" else ""}</span> · {TOOLS}</div>')
        page = _page(title, slug, sources, counts, html, info, generated, ids_js=version)
        (out_dir / f"{slug}.html").write_text(page, encoding="utf-8")
    return out_dir / "index.html"
