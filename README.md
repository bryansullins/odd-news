# THE LULDINATOR: THE CRAZY NEWS AGGREGATOR

(The project and its folder are still named odd-news.)

A local website that collects crazy, stupid and bizarre news from several sources and filters out stories about topics you don't want to see. By default it hides anything that mentions Trump.

## Sources

Sources are set in `sources.toml`. All are public RSS feeds, so no accounts or API keys are needed:

| Source | Feed |
|---|---|
| Mirror Weird News | https://www.mirror.co.uk/news/weird-news/rss.xml |
| Fark | https://www.fark.com/fark.rss. Only headlines with odd-news tags such as `[Weird]`, `[Dumbass]` or `[Florida]` are kept |
| UPI Odd News | https://rss.upi.com/news/odd_news.rss |
| NY Post Weird | Google News search of nypost.com for headlines containing bizarre, weird or strange (the Post's own Weird But True feed barely updates) |
| Metro Weird | https://metro.co.uk/news/weird/feed/ |
| Daily Star Weird | https://www.dailystar.co.uk/news/weird-news/?service=rss |
| The Smoking Gun | https://www.thesmokinggun.com/rss.xml |
| Florida Man, Bizarre Police Say, News of the Weird | Google News searches (see below) |
| Strange Finds, Strangest Lists | Google News searches for TSA/airport finds and "strangest items" or lost-and-found lists |
| Improbable Research | https://improbable.com/feed/ (the Ig Nobel Prize folks) |

To add any RSS or Atom feed, add a `[[feeds]]` block with a `slug`, `name` and `url`. A feed can also have an optional `tags` list, which keeps only headlines ending in one of those `[Tags]`. A feed that fails is reported and skipped; the others still update.

### Category tabs

Sources are grouped into category tabs by `[[groups]]` in `sources.toml`, each with a `name` and a list of source `sources` slugs (Reddit's are `r-` plus the subreddit in lowercase). The tabs, in order, are Reddit (the three subreddits), Fark, UK Tabloids (Mirror, Metro, Daily Star), US News (UPI, NY Post Weird, The Smoking Gun), Florida Man & Crime (Florida Man, Bizarre Police Say) and Oddities (News of the Weird, Strange Finds, Strangest Lists, Improbable Research). A group tab mixes its sources newest-first and has its own RSS feed (`g-<name>.xml`). A source left out of every group gets a tab of its own after the groups, and a group with one source is just that source's page. Every source still has its own page: click the source badge on a story to see only that source, with a link back to its whole group. A group naming a slug that doesn't exist is reported and skipped.

### Google News searches

Any Google News search works as a feed: `https://news.google.com/rss/search?q=<terms>&hl=en-US&gl=US&ceid=US:en`. Add `when:7d` to the terms to keep results to the last week, and `site:example.com` to search one outlet. Use `intitle:word` to require a word in the headline. Avoid `-word` exclusions: Google News collapses the results to almost nothing, so filter with `skip_titles` instead. The included searches are `intitle:"florida man"` (headlines only), `bizarre "police say"`, `"news of the weird"`, TSA `"found in"` a bag or carry-on (Strange Finds), and `"strangest items"`/`"weirdest items"` or lost-and-found lists (Strangest Lists). The two low-volume list searches look back 14 days; the rest 7. For these feeds, the publisher's name is moved from the end of the title to the author spot. Searches aren't curated, so they bring in some ordinary or grim news along with the weird stuff.

Stories are always deduplicated: the same headline, or the same story link (ignoring `www.`, `http`/`https` and tracking tags like `utm_`), is shown only once, from whichever source had it first. This matters most with overlapping searches.

### Reddit via IFTTT

Reddit no longer grants API access to personal projects and is shutting down its RSS feeds, so Reddit posts arrive through IFTTT instead: an applet adds a row to a Google Sheet for each new post in r/NewsOfTheStupid, r/NewsOfTheWeird and r/offbeat, and the sheet is published to the web as CSV (File → Share → Publish to web). Each hourly refresh downloads it once.

- Each subreddit in `[reddit_sheet] subreddits` becomes a source, grouped into the Reddit tab. The sheet's first three columns must be date, author and title; after those, the subreddit (`/r/<name>`), the Reddit permalink, the article link and any post text are found by their content, so their order doesn't matter; dates are read in `[reddit_sheet] timezone` (your IFTTT account's time zone).
- The published link goes in `sources.local.toml`, which git ignores, so it stays out of the public repo:
  ```toml
  [reddit_sheet]
  url = "https://docs.google.com/spreadsheets/d/e/.../pub?output=csv"
  ```
  Without it, the Reddit tabs are skipped.
- Thumbnails come from the linked article's preview image (or the image itself for i.redd.it links). Each story links to the article, with the Reddit thread as its comments link.
- IFTTT starts a new spreadsheet when one reaches 2,000 rows, which would stop the published link updating. Only the last week is used, so clearing old rows now and then avoids that.

## Story age

Only stories published in the last 7 days are fetched and shown, read or not (`[site] max_age_days` in `sources.toml`). Older stories stay in the database, so raising the limit brings them back, until they're older than `[site] keep_days` (60): those are permanently deleted on each fetch.

## Filtering

`[filter] exclude` in `sources.toml` lists words that hide a story when they appear in its title, summary or link. It's set to Trump, Vance, RFK, Stephen Miller, Elon, Musk, Hegseth and MAGA. (Note that "Musk" also hides the rare story about musk oxen or musk perfume.)

- Matching ignores case and works on whole words. Plurals, possessives and -ism/-ist/-ian forms also match: "Trump" hides "Trump's", "pro-Trump" and "Trumpism", but not "trumpet" or "trumped-up".
- Hidden stories stay in the database, so editing the list takes effect on the next site rebuild, both ways.
- A feed can also have `need_titles`: phrases a headline must contain (any one of them, whole words, case-insensitive), with everything else from that feed left out. Florida Man uses it to keep only stories with "Florida man" in the headline, not every article that mentions one; its Google search also uses `intitle:` to fetch those in the first place.
- A feed can also have `skip_titles`: phrases that hide that feed's own filler when they appear in a headline (case-insensitive, matched at the start of a word, so "Mets" doesn't hide "helmets"). NY Post Weird uses it to drop sports, diet and recipe stories. Fark uses it to drop the daily Merriam-Webster word of the day and posts about Fark itself (the Weird News Quiz, headline bingo, "Farker" shout-outs).
- The All page shows how many stories are currently hidden.

## What it builds

All output goes to `output/`:

- An All page with every source merged newest-first, an Unread page, a page per category tab (see [Category tabs](#category-tabs)) and one per source. Categories are in a sidebar with the number of stories in each (a swipeable row at the top on narrow screens). The count also shows your reading progress: `25` means none read, `3/25` means 3 of 25 read, and a greyed-out `✓ 25` means the whole category is read. A shared `ids.js` file lists every category's stories so each page can show progress for all of them. Each story shows a source badge, tag, author, age, link, a short summary, thumbnail and comment count where the source provides them. Thumbnails are linked from the news sites, not downloaded or copied. When a feed has no separate image or summary, they're taken from the story's content. Fark's feed has no images, so each new Fark story's preview image is looked up on its Fark comments page (a few at a time, once per story; Fark's image links expire after about a week and are looked up again when they do). Google News feeds don't include images.
- RSS feeds: `all.xml` plus one per source, one per category tab and `duh.xml` for the Duh? tab. These have the filter applied too.
- The site is titled "THE LULDINATOR", with "THE CRAZY NEWS AGGREGATOR" under it (`SITE_NAME` and `SITE_TAGLINE` in `site_builder.py`); the RSS feeds use the same name. It uses The Liquored Up Low Down's look: black and white, the podcast logo (`assets/luld-logo.png`) in the header, and condensed Didone display type (Oranienbaum from Google Fonts, falling back to Bodoni/Didot offline). Thumbnails are grayscale until hovered.
- **Search:** the box at the top of each page filters that page's stories as you type, matching headlines, summaries, sources, tags, authors and sites. Each word matches the start of a word, so `man` finds "manhunt" but not "woman". The search stays in place as you switch categories, so switch to All to search everything; Esc clears it. Counts, "Mark All As Read" and "No! to the rest" apply to just the matching stories. It understands:
  - `florida man`: stories with both words (same as `florida AND man`)
  - `gator OR alligator`: either word
  - `florida NOT man` or `florida -man`: leave out stories with a word
  - `"florida man"`: the exact phrase
  - `(gator OR alligator) -florida`: brackets to group

  `AND`, `OR` and `NOT` only count in capitals, so a lowercase "not" is searched for as a word. `AND` binds tighter than `OR`, so `florida OR texas -woman` means Florida stories, plus Texas ones without "woman".
- **Unread tab:** the first of the decision steps under the search bar lists every story you haven't decided on yet, from all sources, and its count is how many are left. A story you decide on there is dimmed but stays until you leave the tab, so a misclick can be undone. When everything is decided it shows "All caught up."
- **Duh? tab:** the last tab in the sidebar collects candidates for This Week in Duh (obvious news) from every source: stories Fark tagged `[Obvious]`, plus any headline containing a phrase from `[duh] phrases` in `sources.toml`, such as "study finds", "experts warn", "you don't say", "turns out" or "not a good idea" (whole words, case-insensitive). `[duh] tags` sets which tags count. It's a rough guess for you to choose from, not a verdict: flag the ones you want with their Duh! button (below), and decide on them as on any other page. It has its own RSS feed, `duh.xml`, and works in snapshots too. Changes to the lists apply on the next site rebuild.
- **NEW! label:** unread stories that reached the site since your last visit get a green "NEW!". A visit is a browser tab session, so moving between pages keeps the labels; your first visit labels the last 24 hours. The label goes away once a story is read.
- **Read tracking:** a story is read once you decide on it (No!, Maybe? or Yes!, below). Opening its headline doesn't count, so a story stays in Unread until you've decided. Read stories are dimmed and struck through, and "Hide read" hides them. Read status is saved in your browser (localStorage) by story ID, so it survives refreshes and rebuilds for as long as a story is in the one-week window. A deduplicated story stays read whichever source's copy is shown. It's per browser and per device, and per way of opening the site: `http://localhost:8000/` and the `output/index.html` file keep separate lists, so open it the same way each time. It works in snapshots too. The site at `http://localhost:8000/` also sends its read marks and decisions to the local server, which keeps them in `oddnews.db` for `luldinator --purge-read`; snapshots and the `output/index.html` file don't. Each send replaces the last, so the browser you used last is the one that counts.
- **No!, Maybe? and Yes!:** each story has three decision buttons: a bright red "No!", a dark yellow "Maybe?" and a green "Yes!" (the NEW! color). One click decides and marks the story read; a story has at most one decision, and clicking the one that's on takes it off and marks the story unread again. Picks made before these buttons marked stories read are marked read when a page loads. The decision steps under the search bar run left to right, Unread → Maybe? → Yes! → FINAL, with Duh!, No! and Read tabs set apart at the end, Duh! for stories flagged for This Week in Duh (below), No! for finding and rescuing rejected stories and Read for purging (below); the current step is filled in its button's color. The Maybe? and Yes! tabs list the stories picked for them, and FINAL lists both together as a ranking you set: each story shows its rank (#1, #2, …), and you can drag it to a new spot or move it with its ▲/▼ buttons (which also work on a phone). New picks join at the bottom, Yes! ahead of Maybe?, and taking a pick off drops it from the ranking. Their counts are how many stories are picked. Picks and the ranking are saved in your browser like read status (per browser, per device, and for as long as a story is in the one-week window), and work in snapshots too. Stories in these tabs aren't dimmed or struck through, and stay listed even with "Hide read" on.
- **Duh!:** a blue "Duh!" button after Yes! flags any story for This Week in Duh, whether or not it's a Duh? candidate. It's separate from the decision: a story can be Duh! and also No!, Maybe? or Yes!, or undecided, and flagging it doesn't mark it read, so it stays in Unread until you decide. Clicking it again takes the flag off. The Duh! tab, set apart after FINAL in the decision steps, lists the stories you've flagged (the sidebar's Duh? tab is only the automatic candidates). In FINAL, Duh! stories come last, after the ranked ones, in alphabetical order and labeled "Duh:" instead of with a rank. Every flagged story is there, even one marked No!, and one that's also Maybe? or Yes! is listed only once, with the Duh! ones. Flags are saved in your browser like picks, and work in snapshots too.
- **Keyboard:** <kbd>N</kbd>, <kbd>M</kbd> and <kbd>Y</kbd> decide No!, Maybe? or Yes! on the current story (outlined on the left) and move to the next undecided one; <kbd>D</kbd> flags it Duh! (or takes the flag off) and stays on it; <kbd>J</kbd> and <kbd>K</kbd> move down and up. The first key press picks the first undecided story on screen. Pressing a story's own decision again takes it off. Keys do nothing while typing in the search box. Clicking a story's button makes it the current story.
- **Mark All As Read:** at the top of each page, marks every story on screen read without deciding on it, after asking to confirm, so they leave Unread. It respects the search box. Not shown on the Maybe?, Yes!, FINAL, Duh!, No! and Read tabs.
- **No! to the rest:** at the top and bottom of each page (next to "Back to top"), marks every undecided story on screen No!, after asking to confirm. It respects the search box, so it only touches the stories you can see. Not shown on the Maybe?, Yes!, FINAL, Duh!, No! and Read tabs.
- **Read tab and Purge read:** a Read tab after No! at the end of the decision steps lists every story you've read except Maybe?, Yes! and Duh! ones (those are in FINAL): stories marked No! and ones marked read without a decision. Its count is how many there are. It's the only page with a red **Purge read** button, which deletes those stories from the database for good, the same as `luldinator --purge-read`. It first sends this browser's read marks to the server and gets the exact number, which can be higher than the tab shows because read stories too old to show (but still in the database) are included. Then it asks to confirm, backs up the database to `backups/` (`-purge-read.db`; `luldinator -r` undoes it), purges and rebuilds the site, and the page reloads. Purged stories aren't fetched again. The button only appears on the site served at http://localhost:8000/, not in snapshots or the `output/index.html` file; the Desktop snapshot catches up at the next hourly refresh. The tab itself works everywhere, snapshots included.
- **Copy all Stories:** a button at the bottom of FINAL copies every FINAL story to the clipboard in rank order, each headline linking to its story: pasting into an email or doc gives a numbered list of clickable headlines, and a plain-text paste gets each headline with its link under it. Duh! stories come last, as a bulleted list under a "Duh:" heading. Google News sources link through Google's redirect, as they do on the site.
- It follows your system's light/dark mode (the logo inverts in dark mode) and works at phone widths.
- Only `http`/`https` links and images from sources are used; anything else (e.g. `javascript:`) is dropped, and a story with no usable link shows as a plain title.

Stories are stored once each in `oddnews.db` (SQLite). Fark comment counts are refreshed on each fetch.

## Setup

Install [uv](https://docs.astral.sh/uv/). The only dependency (`feedparser`) is declared inline in the script.

## Usage

```sh
./oddnews.py                       # fetch all sources and rebuild the site
./oddnews.py --serve               # also serve at http://localhost:8000/, re-fetching every 30 min
./oddnews.py --serve --refresh 10  # re-fetch every 10 minutes (0 = never)
./oddnews.py --serve --port 9000   # use a different port
./oddnews.py --serve --open         # also open the site in your browser
./oddnews.py --snapshot ~/Desktop/odd-news.html   # also save a single-file copy to share
./oddnews.py --no-fetch --serve    # rebuild from the database without fetching first
./oddnews.py --no-fetch --purge 30 # delete stories first seen over 30 days ago (minimum 14), then rebuild
./oddnews.py --list-all 21         # list every story on the site, with totals and what a purge would delete
./oddnews.py --list-read           # list what --purge-read would delete
./oddnews.py --no-fetch --purge-read   # delete read stories (except Maybe?, Yes! and Duh!), then rebuild
```

If a scheduled refresh fails while serving (for example, a typo in `sources.toml`), the error is printed, the last good site keeps being served, and the next refresh tries again.

### The `luldinator` command

`bin/luldinator` is a zsh command for running the site from anywhere. Install it once by linking it onto your PATH:

```sh
ln -s ~/repos/odd-news/bin/luldinator ~/.local/bin/luldinator
```

Run `luldinator` by itself (or with `-h` / `--help`) to see its options:

| Option | What it does |
|---|---|
| `-h`, `--help` | Shows the options. |
| `-c`, `--compile` | Fetches the latest stories, rebuilds the site and updates `~/Desktop/odd-news.html` (the same thing the hourly job does). |
| `-a`, `--all` | Lists every story on the site, most recently first seen first, with when it was first seen, how you marked it (No!, Maybe?, Yes!, read, or `-` for undecided, plus Duh! if flagged), its source and headline. Then it shows the totals for each mark, how many stories are in the database but not on the site (older than the one-week window, hidden by the filter, or copies), and how many `--purge-read` and `--purge` (at its default 21 days) would delete right now, on the site and not shown. Marks are the ones the site at http://localhost:8000/ last sent. It changes nothing. Filter it with `grep`, e.g. `luldinator -a \| grep 'No!'`. `oddnews.py --list-all DAYS` does the same, with `DAYS` as the `--purge` age to count. |
| `-n`, `--new [DAYS]` | Lists stories first seen on the Luldinator in the last `DAYS` days (default 1, today's news), newest first, with the time first seen, source and headline. |
| `-d`, `--duh [DAYS]` | Lists Duh? candidates for This Week in Duh first seen in the last `DAYS` days (default 7), newest first: the same rules as the site's Duh? tab (see [What it builds](#what-it-builds)), except that the tab goes by when a story was published and this goes by when it was first seen. `oddnews.py --duh DAYS` does the same. Stories you flagged Duh! yourself aren't listed. |
| `-l`, `--list [DAYS]` | Lists stories first seen on the Luldinator more than `DAYS` days ago (default 21, three weeks), oldest first, with the date, source and headline. It shows exactly what `--purge DAYS` would delete. |
| `-p`, `--purge [DAYS]` | Deletes stories first seen more than `DAYS` days ago (default 21, three weeks), from the database and the site, then rebuilds the site and the Desktop snapshot. It never purges stories first seen less than 14 days (two weeks) ago; for 14 to 20 days it shows a warning and asks a second time, even with `-y`. It says how many stories will go and asks before deleting; add `-y` / `--yes` to skip that first question. The database is always backed up to `backups/` first. |
| `--purge-read` | Deletes every story you've read on the site, however new or old, except ones marked Maybe?, Yes! or Duh! (so FINAL stays), then rebuilds the site and the Desktop snapshot. That covers stories marked No! and ones marked read without a decision ("Mark All As Read"). Read marks come from the site at http://localhost:8000/, which sends them as you read (see Read tracking in [What it builds](#what-it-builds)); it says when they were last sent. It lists what will go (the first 15) and always asks first, even with `-y`. The database is backed up to `backups/` first, so `luldinator -r` undoes it. Deleted stories aren't fetched again, and copies of them from other sources (the same headline or link) stay hidden. It has no short option, so it can't be mistaken for `-p`, and it doesn't count as a purge for `--auto-purge`. |
| `--list-read` | Lists everything `--purge-read` would delete, oldest first, with when each was first seen, whether it was marked No! or just read, its source and headline. |
| `--auto-purge` | Purges stories first seen more than 21 days ago without asking (with the usual backup), but only if no purge has run in the last 13 days. The every-other-week purge job runs this; see [Automatic purge every other week](#automatic-purge-every-other-week-macos). |
| `-b`, `--backups` | Lists the backups in `backups/`, newest first, with their story counts. |
| `-r`, `--restore [FILE]` | Puts back a backup (by default the newest, so `luldinator -r` undoes the last purge), after asking, then rebuilds the site and the Desktop snapshot. `FILE` can be a name from `--backups` or a path. The current database is backed up first, so a restore can be undone too. `-y` skips the question. |
| `--drive-backup` | Copies the database to Google Drive, into `My Drive/OddNewsBackups`, and keeps the newest 14 copies there, deleting older ones. It needs Google Drive for desktop running. The daily backup job runs this; see [Daily backup to Google Drive](#daily-backup-to-google-drive-macos). |
| `-o`, `--open` | Opens the site at http://localhost:8000/ in your browser, or the built `output/index.html` if the server isn't running. |
| `-s`, `--status` | Shows when the hourly job last ran and should run next, story counts, when the last purge and the last Google Drive backup were, how many read marks the site last sent and when, whether the four launchd jobs are loaded, and whether the site is up at http://localhost:8000/. |

Backups are named `oddnews-<date>-<time>-purge.db`, `-purge-read.db` or `-pre-restore.db`, are git-ignored, and are never deleted automatically. Delete old ones yourself when you no longer need them.

"First seen" is when the Luldinator first fetched a story, not when the source published it. Purged stories don't come back: a feed's stories older than the one-week window are skipped when fetching. Purging is separate from the automatic cleanup, which still deletes stories published more than `keep_days` (60) days ago.

`oddnews.py --purge DAYS` does the same deletion without asking, before fetching (add `--no-fetch` to skip fetching). `oddnews.py --purge-read` likewise deletes read stories without asking.

### Automatic hourly refresh (macOS)

A launchd job, `~/Library/LaunchAgents/com.oddnews.refresh.plist`, runs `oddnews.py --snapshot ~/Desktop/odd-news.html` every hour while the Mac is on (and once when you log in). It rebuilds `output/` and the Desktop snapshot. Output goes to `refresh.log` in this folder. Feeds only hold their latest stories (Fark's about a day's worth), so frequent runs are what fill the one-week window.

```sh
launchctl kickstart gui/$(id -u)/com.oddnews.refresh       # run it now
launchctl bootout gui/$(id -u)/com.oddnews.refresh         # turn it off
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.oddnews.refresh.plist   # turn it back on
```

### Automatic purge every other week (macOS)

A third launchd job, `~/Library/LaunchAgents/com.oddnews.purge.plist`, runs `luldinator --auto-purge` every Sunday at 3 AM (or when the Mac wakes, if it was asleep). That purges stories first seen more than 3 weeks ago, backing up the database to `backups/` first, but skips the run if any purge, manual or automatic, happened in the last 13 days. So it purges every other week, and a manual purge pushes the next automatic one back. Its output goes to `purge.log` in this folder (git-ignored), and `luldinator -s` shows when the last purge was. Undo a purge with `luldinator -r`.

```sh
launchctl kickstart gui/$(id -u)/com.oddnews.purge         # run it now (still skips if a purge was recent)
launchctl bootout gui/$(id -u)/com.oddnews.purge           # turn it off
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.oddnews.purge.plist   # turn it back on
```

### Daily backup to Google Drive (macOS)

A fourth launchd job, `~/Library/LaunchAgents/com.oddnews.backup.plist`, runs `luldinator --drive-backup` every day at 4 AM (or when the Mac wakes, if it was asleep). It copies `oddnews.db` into `My Drive/OddNewsBackups` in your Google Drive folder as `oddnews-<date>-<time>-drive.db`, and Google Drive for desktop uploads it. The copy is made with SQLite's own backup command, so it's complete even if a fetch is writing at the time. Only the newest 14 copies are kept; older ones are deleted. Its output goes to `backup.log` in this folder (git-ignored), and `luldinator -s` shows when the last one was.

The Google Drive folder is found automatically under `~/Library/CloudStorage/GoogleDrive-*/My Drive`. Set `LULDINATOR_DRIVE_DIR` to use a different backup folder. If `OddNewsBackups` doesn't exist yet, run `luldinator --drive-backup` once from the terminal: when the background job tries to create a new folder in Google Drive, macOS can refuse with "Resource deadlock avoided". Once the folder exists, the job works. To restore from one, download it if needed and run `luldinator -r <path to the .db file>`.

```sh
launchctl kickstart gui/$(id -u)/com.oddnews.backup        # run it now
launchctl bootout gui/$(id -u)/com.oddnews.backup          # turn it off
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.oddnews.backup.plist   # turn it back on
```

### Always-on server (macOS)

A second launchd job, `~/Library/LaunchAgents/com.oddnews.serve.plist`, keeps the site served at http://localhost:8000/ all the time: it starts at login and launchd restarts it if it stops. It runs `oddnews.py --no-fetch --serve --refresh 0`, so it only serves; the hourly job above does the fetching and rebuilding, and the server picks up each rebuild. It also takes the site's read marks (a `POST` to `/api/marks`) and runs the Read tab's Purge read button (`/api/purge-read`), accepting both only from the site itself on `localhost`. Its output goes to `serve.log` in this folder (git-ignored).

```sh
launchctl kickstart -k gui/$(id -u)/com.oddnews.serve      # restart it
launchctl bootout gui/$(id -u)/com.oddnews.serve           # turn it off
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.oddnews.serve.plist   # turn it back on
```

Turn it off before running `./oddnews.py --serve` yourself, or use `--port` to pick another port.

### Sharing a snapshot

`--snapshot FILE` saves the whole site as one HTML file, with the styles and logo built in. Send it to anyone: they double-click it to open it in their browser, with nothing to install, and the category sidebar, counts and read tracking still work. Thumbnails load from the news sites, so they need an internet connection. It's a frozen copy, so make a new one to share newer stories. Fonts load from Google when online and fall back to a built-in serif otherwise.

You can also open `output/index.html` directly in a browser without running the server.
