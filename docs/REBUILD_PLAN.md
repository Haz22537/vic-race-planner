# Rebuild Plan — Inside Racing Race Planner

Status: draft, 2026-10-17. Not yet started.

## Purpose
Help trainers and owners plan race programs for horses. Users explore upcoming Victorian races by
distance, conditions and track, and spot periods where similar races are stacked together (the
fields get spread thinner, so those races may be weaker). Year-on-year comparison shows whether
the stacking repeats each season.

## Deliverables
1. **Web page** for trainers and owners: filter and explore races, with a "similar races" finder where
   the user sets the tolerance on each dimension.
2. **Excel workbook**: the same data (current races, history, change log).

## Decisions so far
- Victoria only, using Inside Racing as the source. Other states are future scope.
- Each issue covers about 3 months, and issues overlap. **The newest issue wins.**
- **Every edition is kept.** When a race's details change between issues, the change is recorded
  and surfaced as a notification.
- **Past races are kept as history** for year-on-year comparison.
- All derivations (class, age, sex, flags) live in Python. Nothing depends on Power BI.
- The race program pages are found automatically (the layout is consistent).
- Cluster flag: **deferred.** It will be roughly "more than the usual number of races with condition X
  within 14 days". The data model must support it.
- A region table will come later: venue → region, metro/country, distance from Melbourne.

## Architecture

```
fetch  → find the issue link on racing.com homepage, download the PDF into data/input/ (skip if already held)
meetings → pull racing.com meetings for the issue's months (venueCode, status, day/night)
extract → auto-detect race-program pages, column-aware text (existing Stage 1 logic)
parse  → meetings → races → fields (existing Stage 2–4 logic, cleaned up)
derive → class, age, sex, set weights, handicap, VOBIS, date fields (existing Stage 5)
load   → write edition into SQLite master store; diff against previous edition
export → Excel workbook + JSON for the web page + change report
```

### Findings from the October 2026 issue (IR-OCT26-FA2.pdf, 60 pages)
- **Discovery:** the racing.com homepage is rendered on the server, and a plain GET includes the link
  labelled "Inside Racing Calendar" (`dxp-cdn.racing.com/api/public/content/IR-<MON><YY>-FA-<id>.pdf`).
  The id can't be predicted, but it can be found by scraping the homepage, so fetching can be automated.
- **Page detection:** every race program page has the header `RACE PROGRAMS KEY Metropolitan Country`
  (pp 28–49 in October; the section title is on p27).
- **Fonts give the structure:** the venue header is GothamXNarrow-Bold at 9.3pt, the race line is
  GothamNarrow-Bold at 7pt, and the body is Book. This is more robust than the old ALL-CAPS regex.
- **Metro/Country comes free:** the venue header's colour matches the page key, red (1.0, 0.18, 0.10) for
  Metropolitan and blue (0.17, 0.61, 0.84) for Country.
- **Format drift:** distances are now `1400m` where the May issue had `1400 m`; venue names can be
  hyphenated (`SPORTSBET-WANGARATTA`); age can be `4YO & UP` or `4YO+`.
- The 4 equal columns still hold (x ≈ 23 / 164 / 305 / 446).

One command per issue, e.g. `python -m irpipe run --url <pdf-url>`. The intermediate files are still
written for debugging, as the original design intended.

### Master store (SQLite, `data/racing.db`)
- `editions`: one row per issue (code e.g. `IR-OCT26`, file, coverage dates, load date)
- `race_versions`: one row per race per edition (all parsed and derived fields, plus the raw text)
- `races_current`: view of the latest version of each race
- `changes`: field-level differences between consecutive editions (added / removed / changed)
- `venues`: venue → region, metro/country, km from Melbourne (filled in later)

### Race identity across editions
Race numbers are set after fields are confirmed, and race names change as sponsors are confirmed late.
Venue names also carry sponsor prefixes (`LADBROKES GEELONG`, `BET365 MILDURA`, `SPORTSBET SANDOWN HILLSIDE`).
So **neither race number nor race name can be part of a race's identity.**

- **Meeting key** = meeting date + racing.com `venueCode`. Inside Racing venue names are resolved to it
  through the alias list in the `venues` table, e.g. `SPORTSBET SANDOWN HILLSIDE` → Sandown Hillside.
  Unknown names are reported so they can be added.
- **Race match within a meeting:** pair races between the old and new edition by their conditions
  fingerprint (age + class + distance + sex). If the fingerprints are ambiguous (e.g. two BM58 1200m
  races), break the tie on prizemoney, then on race order. Races left over count as added or removed.
- Each matched race gets a stable synthetic `race_uid`, which carries forward across editions.
- **Change severity:**
  - *material*: distance, class/rating band, age, sex, prizemoney, VOBIS, set weights/handicap, race
    added or removed, meeting date or venue moved or abandoned
  - *cosmetic*: race number, race name/sponsor, venue sponsor prefix
- The "what changed" report is produced on every run, with material changes first and cosmetic changes
  collapsed underneath.
- Matches the tool isn't confident about are flagged for review rather than silently forced.

### Web page
A static page (no server) that reads the exported JSON:
- filters: date range, venue/region, metro/country, distance range, class, age, sex, prizemoney, VOBIS
- similar-races finder: pick a race or describe one, then set a tolerance per dimension
  (distance ±m, class band, age/sex match, region, days window) → list and calendar view
- change notifications for the latest edition
- year-on-year view: the same window in each season

### Supporting source: racing.com GraphQL meetings (`GetMeetingByMonth`)
From `racing-calendar-scraper/scripts/racingcom_getmeeting.py`. Tested 2026-10-17: it returned 200, with
48 VIC race meetings for Nov 2026. It has **no race conditions**, so Inside Racing stays the primary source.
It feeds a `meetings_rc` table and is used for:
- **Canonical venues:** `venueCode` stays stable when a sponsor changes
  (e.g. 416 = `Warracknabeal` / `BetDeluxe Warracknabeal`). The `venues` table is keyed on venueCode,
  with the Inside Racing and racing.com spellings stored as aliases.
- **Meeting cross-check:** meetings racing.com lists that the parser missed, or the reverse, go
  into the run report.
- **Status:** `Abandoned`, `Nominations`, `Weights`, `Results`, etc. Abandoned meetings get flagged on the page.
- **Extra attributes:** day/night, picnic, trial/jump-out (excluded), clubCategory (a second
  Metro/Country check against the Inside Racing colour).
- **Meeting-level history:** past months are available (data back to Aug 2025), so year-on-year
  meeting counts per venue work even before race-condition backfill.

Handling: the API key moves out of the script into an untracked local config file (`config.local.toml`
or `.env`). If the call fails, the run carries on without it and logs a warning. Terms of use are still
unreviewed (as the scraper notes say). That's the user's call; the step can be switched off.

Not yet explored: `GetEntryDetailByYearMonth` (in `racing_entrydetail_test.py`) and the racing.com
race pages (`/form/<date>/<venue>/race/<n>`), which could be backfill sources for past race conditions.

## Hosting
GitHub Pages or similar, to keep it cheap. No login for now. The page is static and the data is exported JSON.

## Repository layout
- `racing-calendar-scraper/` is its own git repo, with a GitHub remote and a hardcoded API key. It stays
  separate and is git-ignored here. The one query we need is rewritten inside the new package.
- New code goes in `irpipe/` (a Python package). The old `src/` scripts are kept until the rebuild matches or beats them,
  then removed.

## Sequencing
1. Get the current edition (OCT26) parsed end to end into the database, then into Excel and the web page.
2. Diff the editions and produce the change report (testable using the 2026 back issues already held).
3. Region/venue table, then the cluster flag.
4. Backfill past editions (they're patchy, so this comes last).

## Known issues to fix in the rebuild
- Paths, page range and month tag are hardcoded in each script
- Stage 3 drops the last line of each meeting
- Stage 4 keyword bucketing is too loose (`YO`, `Gold`)
- No parse error log
- Prizemoney split across lines (`Of` / `$65,000`)
