# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.12.0] - 2026-12-16

### Added
- `luldinator -a`/`--all` and `oddnews.py --list-all DAYS`: list every story on the site with its mark (No!, Maybe?, Yes!, Duh!, read or undecided), then totals, what's in the database but not on the site, and how many stories `--purge-read` and `--purge` would delete right now. They change nothing.

## [3.11.0] - 2026-12-16

### Added
- A blue "Duh!" button on every story (and the <kbd>D</kbd> key) flags it for This Week in Duh, whether or not it's an automatic Duh? candidate. The flag is separate from No!/Maybe?/Yes! and doesn't mark the story read. It works in snapshots too.
- Duh! tab, set apart after FINAL in the decision steps: the stories you've flagged. The sidebar's Duh? tab is still the automatic candidates.
- The site sends its Duh! flags to the local server with its read marks, stored in a new `duh` column of the `marks` table (added to existing databases automatically).

### Changed
- FINAL lists every Duh! story last, in alphabetical order, labeled "Duh:" instead of ranked. That includes flagged stories with no decision or marked No!.
- "Copy all Stories" puts Duh! stories at the end under a "Duh:" heading.
- `--purge-read`, `--list-read`, the Read tab and its "Purge read" button leave Duh! stories (and copies of them) alone, as they do Maybe? and Yes! ones.
- On phone-width screens, the decision steps and the row under each story wrap instead of running off the side.

## [3.10.0] - 2026-12-15

### Added
- Read tab, set apart after No! at the end of the decision steps: every read story except Maybe? and Yes! ones, i.e. what `--purge-read` deletes. It works in snapshots too.
- A red "Purge read" button, only on the Read tab of the served site: it sends this browser's read marks, gets the exact count from the server (including read stories too old to show), asks to confirm, then backs up the database (`-purge-read.db`), purges, rebuilds the site and reloads. It's handled by a new `POST /api/purge-read` on the local server, with the same localhost/same-origin/JSON checks as `/api/marks`.

## [3.9.0] - 2026-12-15

### Added
- `luldinator --purge-read`: deletes every read story, however new or old, except ones marked Maybe? or Yes!, so FINAL stays. It lists what will go, always asks (even with `--yes`), and backs up the database to `backups/` first (`-purge-read.db`), so `luldinator --restore` undoes it. It has no short option, so it can't be mistaken for `-p`. `oddnews.py --purge-read` does the same without asking.
- `luldinator --list-read` and `oddnews.py --list-read [N]`: list what `--purge-read` would delete.
- The served site sends its read marks and decisions to the local server, which stores them in a new `marks` table in `oddnews.db`. They're sent after each change and on every page load. Snapshots and `output/index.html` don't send them. The server only accepts them from the site itself (a `localhost` host, same origin, JSON).
- Stories deleted by `--purge-read` are recorded in a new `purged` table: they aren't fetched again, and copies of them from other sources (the same headline or link) stay hidden. Entries older than `keep_days` are dropped.
- `luldinator --status` shows how many read marks the site last sent, and when.

## [3.8.0] - 2026-12-12

### Added
- Daily backup to Google Drive: a launchd job (`com.oddnews.backup`) runs the new `luldinator --drive-backup` every day at 4 AM. It copies the database to `My Drive/OddNewsBackups` and keeps the newest 14 copies. Output goes to `backup.log` (git-ignored).
- `luldinator --status` shows when the last Google Drive backup was and whether the backup job is loaded.

## [3.7.1] - 2026-12-12

### Changed
- "Maybe!" is now "Maybe?", on its button, tab, page title, keyboard help and empty-tab message.

### Fixed
- A feed that accepts the connection but never answers (currently The Smoking Gun) no longer hangs the whole run. RSS feeds are now downloaded with a 20-second timeout (`FEED_TIMEOUT`); a feed that times out is reported as failed and the other sources still run.

## [3.7.0] - 2026-12-12

### Added
- Automatic purge every other week: a launchd job (`com.oddnews.purge`) runs the new `luldinator --auto-purge` every Sunday at 3 AM. It purges stories first seen more than 3 weeks ago, with a backup, unless a purge already ran in the last 13 days. Output goes to `purge.log` (git-ignored).
- `luldinator --status` shows the last purge and whether the purge job is loaded.

## [3.6.0] - 2026-12-12

### Added
- `luldinator -n`/`--new [DAYS]`: lists stories first seen in the last DAYS days (default 1, today's news), newest first.
- "Duh?" tab at the end of the sidebar: candidates for This Week in Duh, from every source. It collects stories Fark tagged `[Obvious]` and headlines containing phrases such as "study finds", "experts warn" or "you don't say", set by a new `[duh]` section in `sources.toml` (`tags` and `phrases`). It has its own RSS feed (`duh.xml`) and works in snapshots.
- `luldinator -d`/`--duh [DAYS]` and `oddnews.py --duh DAYS`: list Duh? candidates first seen in the last DAYS days (default 7), newest first.

### Changed
- `luldinator --purge` takes DAYS optionally and defaults to 21 (three weeks).
- The purge minimum is now 14 days (two weeks), in both `luldinator` and `oddnews.py --purge`. Purging 14 to 20 days shows a warning and asks a second time, even with `--yes`.
- `luldinator` says "1 day" rather than "1 days".

## [3.5.0] - 2026-12-12

### Added
- `luldinator` zsh command (`bin/luldinator`, linked into `~/.local/bin`). With no arguments it shows its help. Options: `-h`/`--help`, `-c`/`--compile` (fetch, rebuild the site and update `~/Desktop/odd-news.html`), `-p`/`--purge DAYS` (delete stories first seen more than DAYS days ago, minimum 21, asking first unless `-y`/`--yes` is given) and `-s`/`--status` (last and next run, story counts, launchd jobs, whether the site is up).
- `luldinator -l`/`--list [DAYS]`: lists stories first seen more than DAYS days ago (default 21), oldest first.
- `luldinator --purge` backs up the database to `backups/` (git-ignored) before deleting anything.
- `luldinator -b`/`--backups` lists backups; `luldinator -r`/`--restore [FILE]` restores one (default: the newest) after confirming, backing up the current database first, then rebuilds the site.
- `luldinator -o`/`--open` opens the site in the browser (or the built files if the server is down).
- `oddnews.py --purge DAYS`: deletes stories first seen (fetched) more than DAYS days ago before building. Refuses fewer than 21 days.

## [3.4.0] - 2026-12-10

### Added
- "No!" decision button (bright red), alongside Maybe! and Yes!.
- No! tab, set apart at the end of the decision steps, listing stories marked No!.
- Keyboard decisions: N, M and Y decide No!, Maybe! or Yes! on the current (outlined) story and move to the next undecided one; J and K move down and up.
- "No! to the rest" marks every undecided story on screen No!, after a confirmation.
- "Copy all Stories" at the bottom of FINAL: copies every FINAL story to the clipboard as headline links, in rank order.

### Changed
- Opening a story's headline no longer marks it read: only a decision does, so stories stay in Unread until decided.
- Deciding on a story (No!, Maybe! or Yes!) marks it read in the same click; taking the decision off marks it unread again. Stories picked before this are marked read when a page loads.
- "Maybe" is now "Maybe!", on its button, step and tab.
- "Mark all read" at the top of each page is now "Mark All As Read", next to "No! to the rest". It asks to confirm, and is hidden on the Maybe!, Yes!, FINAL and No! tabs.
- Stories in the Maybe!, Yes! and FINAL tabs aren't dimmed or struck through for being read.

### Removed
- The "Mark read" button on each story: No! takes its place.
- "Mark all read" at the bottom of each page: "No! to the rest" takes its place.

## [3.3.0] - 2026-12-10

### Added
- "Maybe" (dark yellow) and "Yes!" (green, the NEW! color) buttons on every story, with Maybe and Yes! tabs listing the stories picked for each.
- FINAL tab: every Maybe and Yes! story together, ranked by you. Drag a story or use its ▲/▼ buttons to move it; each shows its rank, and the ranking is saved in the browser. New picks join at the bottom, Yes! ahead of Maybe.

### Changed
- The "Mark read" button is bright red.
- The site is retitled "THE LULDINATOR: THE CRAZY NEWS AGGREGATOR": "THE LULDINATOR" in the header with "THE CRAZY NEWS AGGREGATOR" under it, in browser tab titles and in the RSS feeds.
- Unread moved out of the sidebar into a row of decision steps under the search bar, Unread → Maybe → Yes! → FINAL, left to right on every page.

## [3.2.2] - 2026-12-10

### Fixed
- Reddit posts from the IFTTT sheet were skipped after the applet was rebuilt with a different column order: only rows in the old layout showed up. The subreddit, permalink and article link are now found by their content, so any column order after date, author and title works.

## [3.2.1] - 2026-12-08

### Changed
- README documents an always-on server: a launchd job (`com.oddnews.serve`) that keeps the site served at http://localhost:8000/ and restarts it if it stops. Its `serve.log` is git-ignored.

## [3.2.0] - 2026-12-08

### Added
- Search box on every page: filters the current category as you type, with `AND`, `OR`, `NOT`, `-word`, `"exact phrase"` and `( )` grouping. The search carries over between categories, and counts and "Mark all read" apply to just the matches.
- Unread tab: every story you haven't read yet, from all sources, with a live count of how many are left. Stories read there stay (dimmed) until you leave the tab.
- Category tabs: the sidebar groups the sources into Reddit, Fark, UK Tabloids, US News, Florida Man & Crime and Oddities (`[[groups]]` in `sources.toml`), down from one tab per source. Each group tab has its own RSS feed; each source keeps its own page, reached from its stories' source badges.
- `need_titles` feed option: keeps only that feed's headlines containing one of the given phrases.

### Changed
- Florida Man only shows stories with "Florida man" in the headline (`need_titles`), and its Google News search looks for the phrase in headlines (`intitle:`) instead of anywhere in an article.
- The site shows the last 7 days of stories instead of 14 (`[site] max_age_days`). Older stories stay in the database, so raising it brings them back.

### Removed
- Sky News Strange and NPR sources.

## [3.1.1] - 2026-12-06

### Changed
- NY Post source is now a Google News search of nypost.com for headlines containing bizarre, weird or strange ("NY Post Weird"), replacing the Weird But True feed, which had posted once in two weeks. Sports, diet and recipe filler is dropped with `skip_titles`.
- `skip_titles` phrases match at the start of a word, so a short phrase like "Mets" no longer hides "helmets".

## [3.1.0] - 2026-12-06

### Added
- Reddit is back as a source, through IFTTT: posts that an IFTTT applet writes to a Google Sheet (published as CSV) appear in r/NewsOfTheStupid, r/NewsOfTheWeird and r/offbeat tabs, with thumbnails from the linked articles. Configured in `[reddit_sheet]`; the sheet link lives in the git-ignored `sources.local.toml`.
- Green "NEW!" label on unread stories that arrived since your last visit (a browser tab session; the first visit labels the last 24 hours).

### Changed
- The preview-image lookup that filled in Fark thumbnails now also fills in Reddit ones, from the linked article.
- The database permanently deletes stories older than `[site] keep_days` (default 60) on each fetch.
- Page story counts update live as stories are read or hidden.

## [3.0.0] - 2026-12-06

### Added
- New feeds: UPI Odd News, NY Post Weird But True, Metro Weird, Daily Star Weird, The Smoking Gun, Sky News Strange and NPR.
- Google News search feeds: "Florida Man", "Bizarre, Police Say" and "News of the Weird". Publisher names are moved from the title to the author spot.
- Strange lists sources: "Strange Finds" (TSA and airport finds) and "Strangest Lists" (strangest-items and lost-and-found lists) Google News searches, and the Improbable Research (Ig Nobel) feed.
- Category sidebar with the number of stories in each category (a swipeable row at the top on narrow screens).
- "Mark all read" and "Back to top" buttons at the bottom of every page.
- Sidebar reading progress: each category shows how many of its stories are read (`3/25`), and fully read categories get a ✓ and are greyed out.
- Read tracking: "Mark read" on each story (opening a headline also checks it off), "Hide read" and "Mark all read", saved in the browser by story ID so marks survive refreshes; a deduplicated story stays read whichever copy is shown. Works in snapshots too.
- Hourly automatic refresh on macOS via a launchd job (`com.oddnews.refresh`), which also refreshes the Desktop snapshot; logs to `refresh.log` (git-ignored).
- `--snapshot FILE`: also save the site as one self-contained HTML file (inline styles and logo, linked thumbnails, working source tabs) to send to someone who won't run the script.
- `--open`: with `--serve`, open the site in the default browser.
- Stories are always deduplicated: the same headline or the same story link from more than one source is shown only once.
- Per-feed `skip_titles` in `sources.toml`: headline phrases that hide a feed's own filler. Fark skips the Merriam-Webster word of the day and posts about Fark itself (Weird News Quiz, headline bingo, Farker shout-outs).
- `[site] max_age_days` in `sources.toml` (default 14): only stories from the last two weeks are fetched and shown.
- Fark thumbnails: each Fark story's preview image is looked up on its comments page, and looked up again when Fark's signed image link expires.
- Thumbnails and summaries are taken from a story's content (or `media:thumbnail`) when a feed has no separate image or summary.

### Changed
- Exclude filter now also hides Vance, RFK, Stephen Miller, Elon, Musk, Hegseth and MAGA, alongside Trump.
- The site is titled "Odd News Aggregator" (header, page titles and the combined RSS feed).
- The All page and category pages show every story in the two-week window (previously capped at 300).
- New theme matching The Liquored Up Low Down podcast: black and white, its logo in the header and as the favicon, condensed Didone display type, grayscale thumbnails until hovered.
- Files are read and written as UTF-8 and the "Updated" time is formatted without Unix-only codes, so the site also builds on Windows.
- Stored summaries are filled in on a later fetch if they were empty the first time.

### Removed
- Reddit support: the r/NewsOfTheStupid, r/NewsOfTheWeird and r/offbeat sources, the `[reddit]` section of `sources.toml`, the `--limit` option, `.env.example`, and the `praw` and `python-dotenv` dependencies. Reddit no longer grants API access to personal projects and is shutting down its RSS feeds.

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
