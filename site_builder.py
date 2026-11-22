"""Render stored stories as a static CSS website in output/."""

from datetime import datetime, timezone
from html import escape
from pathlib import Path
from urllib.parse import urlparse

STYLE = """\
:root {
  --bg: #f6f5f1; --surface: #ffffff; --text: #1d1d1b; --muted: #6b6a64;
  --border: #e3e1da; --accent: #d93a00; --accent-soft: #fde9e1;
  --tag: #5b4bd6; --tag-soft: #ece9fc;
  color-scheme: light dark;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #141413; --surface: #1e1e1c; --text: #ecebe6; --muted: #9c9a92;
    --border: #2f2e2b; --accent: #ff6a3d; --accent-soft: #3a2219;
    --tag: #a99cff; --tag-soft: #26223f;
  }
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font: 16px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
}
header {
  position: sticky; top: 0; z-index: 1; background: var(--bg);
  border-bottom: 1px solid var(--border);
}
.wrap { max-width: 800px; margin: 0 auto; padding: 0 16px; }
.brand { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; padding: 18px 0 10px; }
.brand h1 { margin: 0; font-size: 1.35rem; letter-spacing: -0.01em; }
.brand small { color: var(--muted); font-size: .8rem; text-align: right; }
nav { display: flex; gap: 6px; overflow-x: auto; padding-bottom: 12px; scrollbar-width: none; }
nav a {
  white-space: nowrap; padding: 5px 12px; border-radius: 999px; font-size: .9rem;
  color: var(--muted); text-decoration: none; border: 1px solid var(--border);
}
nav a:hover { color: var(--text); }
nav a.active { background: var(--accent); border-color: var(--accent); color: #fff; }
main.wrap { padding-top: 20px; padding-bottom: 48px; }
.info { font-size: .85rem; color: var(--muted); margin: 0 0 14px; }
.info a { color: var(--accent); }
.post {
  display: flex; gap: 14px; background: var(--surface); border: 1px solid var(--border);
  border-radius: 10px; padding: 14px 16px; margin-bottom: 10px; transition: border-color .15s;
}
.post:hover { border-color: var(--muted); }
.content { flex: 1; min-width: 0; }
.thumb {
  flex: none; width: 112px; height: 84px; border-radius: 6px; object-fit: cover;
  background: var(--border);
}
.meta { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 10px; font-size: .8rem; color: var(--muted); }
.badge { font-weight: 600; padding: 0 7px; border-radius: 4px; text-decoration: none; }
.source { background: var(--accent-soft); color: var(--accent); }
.tag { background: var(--tag-soft); color: var(--tag); }
.post h2 { margin: 6px 0 4px; font-size: 1.05rem; line-height: 1.35; overflow-wrap: anywhere; }
.post h2 a { color: inherit; text-decoration: none; }
.post h2 a:hover { text-decoration: underline; }
.domain { font-size: .8rem; color: var(--muted); }
.domain a { color: inherit; }
.body { margin: 6px 0 0; font-size: .9rem; color: var(--muted); overflow-wrap: anywhere; }
.stats { margin-top: 8px; display: flex; gap: 14px; font-size: .8rem; color: var(--muted); }
.stats a { color: inherit; text-decoration: none; }
.stats a:hover { color: var(--accent); }
.empty { color: var(--muted); text-align: center; padding: 48px 0; }
@media (max-width: 520px) {
  .thumb { width: 72px; height: 72px; }
  .brand small { display: none; }
}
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


def _post_html(it, now):
    stamp = datetime.fromtimestamp(it["created_utc"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    url, discussion = it["url"], it["discussion_url"]
    host = urlparse(url).netloc if url else ""
    external = url and url != discussion and "reddit.com" not in host and "redd.it" not in host
    main_link = url or discussion

    meta = [f'<a class="badge source" href="{escape(it["source"])}.html">{escape(it["source_name"])}</a>']
    if it["tag"]:
        meta.append(f'<span class="badge tag">{escape(it["tag"])}</span>')
    if it["author"]:
        meta.append(f'<span>{"u/" if it["source"].startswith("r-") else ""}{escape(it["author"])}</span>')
    meta.append(f'<time title="{stamp}">{_ago(it["created_utc"], now)}</time>')

    title = _link(main_link, escape(it["title"])) if main_link else escape(it["title"])
    parts = [f'<article class="post"><div class="content"><div class="meta">{"".join(meta)}</div>',
             f"<h2>{title}</h2>"]
    if external and "fark.com" not in host:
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
    if stats:
        parts.append(f'<div class="stats">{"".join(stats)}</div>')
    parts.append("</div>")
    if it["image"]:
        parts.append(f'<img class="thumb" src="{escape(it["image"])}" alt="" loading="lazy" '
                     f'referrerpolicy="no-referrer" onerror="this.remove()">')
    parts.append("</article>")
    return "".join(parts)


def _page(title, active, sources, posts_html, info_html, generated):
    tabs = [("index", "All")] + [(s["slug"], s["name"]) for s in sources]
    nav = "".join(
        f'<a href="{escape(slug)}.html"{" class=active" if slug == active else ""}>{escape(label)}</a>'
        for slug, label in tabs
    )
    body = posts_html or '<p class="empty">No stories yet. Run <code>./oddnews.py</code>.</p>'
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title><link rel="stylesheet" href="style.css"></head>
<body><header><div class="wrap">
<div class="brand"><h1>Odd News</h1><small>Updated {generated}</small></div>
<nav>{nav}</nav></div></header>
<main class="wrap">{info_html}{body}</main></body></html>
"""


def build_site(items, sources, out_dir: Path, hidden=0, exclude=(), max_items=300):
    out_dir.mkdir(exist_ok=True)
    (out_dir / "style.css").write_text(STYLE)
    now = datetime.now(timezone.utc).timestamp()
    generated = datetime.now().strftime("%b %-d, %-I:%M %p")
    filter_note = (f" · {hidden} hidden for mentioning {escape(', '.join(exclude))}"
                   if hidden else "")

    pages = [("index", "Odd News", items)] + [
        (s["slug"], f"{s['name']} · Odd News", [i for i in items if i["source"] == s["slug"]])
        for s in sources
    ]
    for slug, title, page_items in pages:
        html = "".join(_post_html(i, now) for i in page_items[:max_items])
        feed = "all" if slug == "index" else slug
        info = (f'<p class="info">{len(page_items)} stories · '
                f'<a href="{escape(feed)}.xml">RSS</a>{filter_note if slug == "index" else ""}</p>')
        (out_dir / f"{slug}.html").write_text(_page(title, slug, sources, html, info, generated))
    return out_dir / "index.html"
