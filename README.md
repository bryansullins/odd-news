# Odd News

A local website that collects crazy, stupid and bizarre news from several sources and filters out stories about topics you don't want to see. By default it hides anything that mentions Trump.

## Sources

Sources are set in `sources.toml`:

| Source | How it's fetched |
|---|---|
| r/NewsOfTheStupid, r/NewsOfTheWeird, r/offbeat | Reddit's official API (needs credentials, see Setup) |
| [Mirror Weird News](https://www.mirror.co.uk/news/weird-news/rss.xml) | RSS |
| [Fark](https://www.fark.com/fark.rss) | RSS. Only headlines with odd-news tags such as `[Weird]`, `[Dumbass]` or `[Florida]` are kept |

To add a subreddit, put it in `[reddit] subreddits`. To add any RSS or Atom feed, add a `[[feeds]]` block with a `slug`, `name` and `url`. A feed can also have an optional `tags` list, which keeps only headlines ending in one of those `[Tags]`.

## Filtering

`[filter] exclude` in `sources.toml` lists words that hide a story when they appear in its title, summary or link. It's set to `["Trump"]`.

- Matching ignores case and works on whole words. Plurals, possessives and -ism/-ist/-ian forms also match: "Trump" hides "Trump's", "pro-Trump" and "Trumpism", but not "trumpet" or "trumped-up".
- Hidden stories stay in the database, so editing the list takes effect on the next site rebuild, both ways.
- The All page shows how many stories are currently hidden.

## What it builds

All output goes to `output/`:

- An All page with every source merged newest-first, plus one page per source. Each story shows a source badge, tag, author, age, link, summary, thumbnail and score/comment count where the source provides them.
- RSS feeds: `all.xml` plus one per source. These have the filter applied too.
- The site follows your system's light/dark mode and works at phone widths.
- Only `http`/`https` links and images from sources are used; anything else (e.g. `javascript:`) is dropped, and a story with no usable link shows as a plain title.

Stories are stored once each in `oddnews.db` (SQLite). Reddit scores and comment counts are refreshed on each fetch.

## Setup

1. Install [uv](https://docs.astral.sh/uv/). Dependencies (`praw`, `python-dotenv`, `feedparser`) are declared inline in the script.
2. For Reddit, create an app at https://www.reddit.com/prefs/apps: choose **script** and set the redirect URI to `http://localhost:8080`. Then run `cp .env.example .env` and fill in the client ID, the secret and your username. Without this, Reddit is skipped and the other sources still work.

## Usage

```sh
./oddnews.py                       # fetch all sources and rebuild the site
./oddnews.py --serve               # also serve at http://localhost:8000/, re-fetching every 30 min
./oddnews.py --serve --refresh 10  # re-fetch every 10 minutes (0 = never)
./oddnews.py --serve --port 9000   # use a different port
./oddnews.py --no-fetch --serve    # rebuild from the database without fetching first
./oddnews.py --limit 500           # posts per subreddit (Reddit caps listings at ~1000)
```

If a scheduled refresh fails while serving (for example, a typo in `sources.toml`), the error is printed, the last good site keeps being served, and the next refresh tries again.

You can also open `output/index.html` directly in a browser without running the server.

Reddit's free API tier allows about 100 requests per minute and is for non-commercial use only.
