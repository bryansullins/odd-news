# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [2.0.1] - 2026-11-21

### Fixed
- `--serve` no longer exits when a scheduled refresh fails (e.g. a typo in `sources.toml` or a locked database); the error is logged, the last good site stays up, and the next cycle retries.
- Stories with no usable link now render as plain titles instead of crashing the site build, and feed items omit `<link>` rather than writing an empty one.

### Security
- Story, comment and thumbnail URLs are limited to `http`/`https` in both the site and the RSS feeds, so a feed can't inject `javascript:` or other script links.

## [2.0.0] - 2026-11-12

### Added
- Multi-source aggregation: RSS/Atom feeds alongside subreddits, configured in `sources.toml`.
- Mirror Weird News and Fark feeds. Fark is limited to odd-news tags (`[Weird]`, `[Dumbass]`, `[Florida]`, etc.), and its tags show as badges.
- Exclude filter (`[filter] exclude` in `sources.toml`, default `["Trump"]`): hides matching stories from the site and RSS output; the All page shows the hidden count.
- Story thumbnails, a combined `all.xml` feed, and per-source RSS feeds.
- `--refresh MIN` (default 30): when serving, re-fetch all sources periodically.

### Changed
- Project renamed from reddit-gather to Odd News (`~/repos/odd-news`); `gather.py` is now `oddnews.py`.
- Subreddits move from `subreddits.txt` to `sources.toml`; positional subreddit arguments are removed.
- Database renamed `posts.db` → `oddnews.db` with a generic `items` table; existing posts are migrated automatically.
- Reddit is skipped with a notice (instead of exiting) when no API credentials are configured.
- Site pages for subreddits are now `r-<subreddit>.html`.
- Requires Python 3.11+ (for `tomllib`).

### Removed
- `subreddits.txt` (replaced by `sources.toml`).

## [1.1.0] - 2026-11-12

### Added
- `site_builder.py`: generates a static CSS website in `output/` with an All page plus a page per subreddit, linking each subreddit's RSS feed. Supports light/dark mode.
- `--serve` and `--port` options to serve the site locally (default http://localhost:8000/).
- `--no-fetch` option to rebuild the site from `posts.db` without calling Reddit.
- r/NewsOfTheWeird and r/offbeat added to `subreddits.txt`.

### Changed
- Site omits the score and shows a plain "comments" link for posts whose score/comment count is unknown (e.g. posts imported from RSS).

## [1.0.0] - 2026-11-12

### Added
- `gather.py`: fetches new posts from subreddits via the Reddit OAuth API (PRAW), stores them deduplicated in SQLite, and writes a per-subreddit RSS feed to `output/`.
- `subreddits.txt` seeded with `NewsOfTheStupid`.
- `.env.example` documenting the required Reddit API credentials.
