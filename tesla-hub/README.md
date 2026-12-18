# Tesla Hub

**Live site: [zake272.github.io/tesla-hub](https://zake272.github.io/tesla-hub/)**

A one page dashboard for Tesla owners and fans. It pulls together three things I kept checking in separate tabs:

- **Market:** the current TSLA price, the last session's move, a 1 and 3 month chart with hover values, day range, 52 week range and volume
- **Latest news:** Tesla headlines from the past week, merged from several feeds and de-duplicated
- **Software update changelog:** a searchable history of Tesla software releases and what each one changed, newest first

Everything runs on free tools. No paid APIs, no API keys, no server, no framework.

---

## How the data stays fresh

GitHub Pages only serves static files, so the page can't call finance or news APIs on its own (most of them also block browser requests from other sites). Instead, a scheduled GitHub Actions workflow does the fetching and the page just reads the result.

```
GitHub Actions (cron)
   └─ scripts/fetch_data.py
        ├─ TSLA quote + 60 day history   Yahoo Finance first, then CNBC, Nasdaq and Stooq as backups
        └─ News                          Electrek, Teslarati and Google News RSS
   └─ writes feed.json and force pushes it to the tesla-data branch

Browser
   └─ app.js loads feed.json from raw.githubusercontent.com
            and data/updates.json from this folder
```

| | |
|---|---|
| Workflow | [`.github/workflows/tesla-data.yml`](../.github/workflows/tesla-data.yml) |
| Schedule | Weekdays at 10:15 AM, 1:15 PM and 4:15 PM ET (around the open, midday and the close), plus 9 AM ET on weekends for news |
| Manual run | Actions tab → **Refresh Tesla data** → **Run workflow** |
| Output | `feed.json` on the [`tesla-data`](https://github.com/Zake272/zake272.github.io/tree/tesla-data) branch |

A few design choices worth calling out:

- **Data lives on its own branch.** The workflow rewrites a single commit on `tesla-data` each run, so the main branch history stays clean and the Pages site isn't rebuilt every few hours.
- **Failures don't wipe the page.** If a source is down, the script keeps the last good stock or news data and records which feeds failed in `news_sources`.
- **Backup quote sources.** Yahoo often rate limits GitHub runners, so the script falls through to CNBC, then Nasdaq, then Stooq until one answers.
- **The fetcher only uses the Python standard library**, so the workflow has nothing to install.
- **Untrusted text is never injected as HTML.** Headlines come from outside feeds, so the page builds every element with `textContent` and `createElement`.

Stock prices are as of the last refresh and can be delayed. This is not investment advice.

---

## The changelog

The update history is a hand curated file, [`data/updates.json`](data/updates.json). Each release has a version, the date it was first seen rolling out, a short summary and its headline features, each tagged by category. Entries are written in plain language from Tesla's published release notes, and every entry links to the full notes.

The page supports:

- Full text search with highlighted matches
- Category filters (FSD, Navigation, Charging, Safety, Cameras, Grok, Media, Display, Fun, Security), combinable
- Filter by year and by major releases only
- A **New** badge on anything released in the last two weeks

### Adding a new update

Add an object to the `releases` array. Order doesn't matter, the page sorts by date.

```json
{
  "version": "2026.50.1",
  "date": "2027-01-08",
  "title": "Short headline for the release",
  "type": "major",
  "summary": "One sentence on what matters in this one.",
  "highlights": [
    { "name": "Feature name", "detail": "What it does in plain words.", "tags": ["Navigation"] }
  ],
  "source": "https://link-to-the-full-release-notes"
}
```

`type` is `major` for a new feature branch and `point` for follow up builds like FSD releases. Tags should come from the `tags` list at the top of the file so the filter chips pick them up.

---

## Project layout

```
tesla-hub/
├── index.html            page structure
├── style.css             dark theme, responsive down to phone width
├── app.js                rendering, chart, search and filters
├── data/updates.json     curated software update history
└── scripts/fetch_data.py news and stock fetcher used by the workflow
```

## Run it locally

```bash
cd tesla-hub
python3 -m http.server 8000
```

Then open `http://localhost:8000`. The page pulls live market and news data from the `tesla-data` branch, so it works locally without running the fetcher.

To run the fetcher yourself:

```bash
python3 tesla-hub/scripts/fetch_data.py feed.json
```

---

Unofficial fan project, not affiliated with Tesla, Inc.
