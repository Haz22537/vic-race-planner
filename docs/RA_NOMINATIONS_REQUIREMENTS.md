# Nominations data: requirements for the RA harvester

**From:** the Inside Racing race planner (`inside_racing_pipeline`)
**To:** the RA harvester (`inglis_digital/00.Backlog_recon/ra_harvester`)
**Date:** 2026-11-02

This is a brief for whoever works on the RA harvester next (person or agent). It says what the race
planner needs from the harvester as a data source, what to fix or investigate first, and some open
questions. The background is in `inside_racing_pipeline/docs/NOMINATIONS_PLAN.md`.

---

## 0. Why the race planner wants this

The race planner shows the **supply** side: which Victorian races are coming up, and where similar races
bunch together. Nominations give the **demand** side: how many *distinct* horses, at a given rating, are
targeting a given distance and class each week. A shrinking pool of suitable horses plus bunched races
suggests weaker fields, which is the opportunity we're looking for.

So the planner needs **trustworthy, de-duplicable, week-by-week nomination counts**, backwards (trend)
and forwards (upcoming races).

---

## 1. First: bring the guide up to date

`docs/ra_harvester_guide.md` is dated September and looks out of date. The folder now has
`ra_results.py`, `ra_allform_horses.py`, `ra_form_rows.py`, `ra_upcoming.py`, `ra_upcoming_runners.py`,
`scrape_ra_upcoming.ps1` and `scrape_ra_daily.ps1`, and `data/ra/` has `results_runners.csv`,
`allform_horses.csv` and `form_starts.csv`, none of which the guide mentions. Please update the guide
(or reply with a short "current state") covering:

- which parsers exist, what each outputs, and how far they've been validated
- what the `upcoming/` capture does, whether it's scheduled, and what it has collected (only 17–18 Sep
  2026 is on disk)
- the current schedule of tasks

---

## 2. What we need: the output contract

A **parsed nominations dataset** produced by the harvester and owned by it. The race planner will only
read it. CSV is fine (matching the existing `results_runners.csv` style); DuckDB/Parquet is also fine if
that's where the harvester is heading.

### 2a. `nominations.csv`: one row per horse per race per capture

| Column | Notes |
|---|---|
| `meeting_key` | RA key, e.g. `2026Jun01,VIC,bet365 Park Kilmore`; the full key, never just the venue |
| `meeting_date`, `state`, `venue_raw`, `event_type` | as in `results_runners.csv` (RACE / TRIAL / JUMPOUT / PICNIC) |
| `fetch_ts`, `archive_path` | which capture this row came from |
| `capture_stage` | **new**: `pre_close`, `post_close_pre_race`, or `post_race` (relative to nominations close and race day) |
| `race_no`, `distance_m` | |
| `race_name_raw`, `race_header_raw` | exactly as published |
| `conditions_raw` | RA's conditions text, e.g. `BenchMark 56, Handicap, Minimum Weight 54kg, No age restriction, No sex restriction` |
| `prize_total` | the `Of $…` amount |
| `row_no` | position in the published list |
| `name_raw` | horse name exactly as published, including `(NZ)` etc. |
| `sex_raw`, `age_raw` | as published |
| `trainer_raw` | |
| `hcp_rating_raw` | **as published, blanks kept as blank** (no zero-filling) |
| `last10_raw` | as published; see question Q1 |
| `parser_version` | |

**Keep all captures, not just the latest.** Several captures of the same meeting show how nominations
change over time. The race planner will pick the capture it needs (usually the latest pre-race one).

### 2b. `nominations_meetings.csv`: one row per meeting on any calendar, whether or not nominations were captured

| Column | Notes |
|---|---|
| `meeting_key`, `meeting_date`, `state`, `venue_raw`, `event_type` | |
| `nominations_status` | one of the reason codes in §4 |
| `n_captures`, `first_fetch_ts`, `last_fetch_ts` | |
| `n_races`, `n_nominations` | from the latest capture (0 if none) |
| `notes` | free text |

This is what lets the planner tell "**demand fell**" apart from "**we're missing data**". Without it,
a missing meeting looks exactly like a drop in nominations.

### 2c. Quality rules

- **Nothing silently cleaned or dropped.** Raw text is kept, and parse failures go to a log with the file and
  reason, as the existing `*_parse_log.csv` files do.
- **The same page always gives the same rows** (re-runnable, deterministic).
- **Text encoding is checked.** One ACT page (Canberra, 18 Sep) showed `VELLA�S BEST` when read as UTF-8,
  which suggests some pages aren't UTF-8 or have a curly apostrophe. Horse names must survive
  intact, because the name is how horses are de-duplicated.
- **Validation counts** in the parse log, per meeting: races parsed and horses parsed, compared with what
  the page says.

---

## 3. Capture going forward: scheduled upcoming nominations

At the moment nominations are captured **after race day**, as a side effect of working through the results
calendars. The planner also needs them **before** race day, for upcoming meetings:

- **Schedule a recurring capture of upcoming VIC meetings' Nominations tab**, e.g. daily, for meetings in
  the next ~14 days. If `ra_upcoming.py` / `scrape_ra_upcoming.ps1` already does this, schedule it and
  confirm it's running.
- Timing: VIC nominations generally close around **12:00 pm, 5–7 days before the meeting** (Inside
  Racing prints "ENTRIES close on 12:00 PM on MONDAY…" per meeting). The most useful capture is the first
  one **after nominations close** and before acceptances, when the list is complete and not yet cut back.
- It has to fit within the existing 50-request batch pattern and the bot-protection limits. VIC first;
  other states only if there's spare capacity.
- The post-race capture should carry on as now. Both feed the same `nominations.csv`, told apart by
  `capture_stage`.

---

## 4. Investigate the gaps: are they really gaps?

A prototype parse found nominations pages **with no horse list**. Before anything is called missing data,
each of these needs a reason. Counts of saved Nominations pages with and without a horse list:

| State | With horses | Empty |
|---|---:|---:|
| VIC | 356 | 34 |
| NSW | 334 | 149 |
| QLD | 402 | 16 |
| SA | 98 | 23 |
| WA | 0 | 40 (+5 upcoming) |
| TAS | 21 | 12 |
| ACT | 12 | 7 |
| NT | 34 | 1 |

And VIC race meetings captured vs racing.com's meeting list:

| 2026 | Captured | racing.com |
|---|---:|---:|
| Jun | 31 | 39 |
| Jul | 39 | 41 |
| Aug | 36 | 39 |
| Sep | 36 | 36 |
| Oct | 38 | 47 (3 picnic; last week not yet captured) |

Please classify **every** meeting into one `nominations_status` code:

| Code | Meaning |
|---|---|
| `ok` | horse list captured |
| `not_applicable_type` | meeting type that has no nominations (trials, jump-outs, maybe picnics); **confirm which types** |
| `not_published_state` | the state doesn't publish nominations on RA, or publishes them differently (WA looks like this: 0 of 45 pages have horses) |
| `not_yet_published` | captured before nominations were published |
| `expired` | captured after RA had removed the list (e.g. VIC Kilmore 1 Jun 2026, captured 30 Sep: conditions and even track/time data are there, but no horses) |
| `capture_blocked` | CAPTCHA / bot page |
| `capture_failed` | other fetch error |
| `not_captured` | on a calendar but never fetched |
| `parse_failed` | page has horses but the parser couldn't read them |
| `unknown` | none of the above; investigate |

Things to check while doing this:
- **State differences:** how each state presents nominations on RA, and *when* (publication timing, how
  long the list stays up). NSW has 149 empty pages, far more than other states.
- **How long the Nominations list stays up after race day,** per state. That decides how late a back-fill
  can still get horses.
- **Meeting types:** do trials, jump-outs and picnics ever carry nominations? (VIC jump-outs appeared in
  the "with horses" set, so check what those lists really are.)
- For VIC, a reconciliation against the racing.com meeting list: every racing.com race meeting
  should map to exactly one RA `meeting_key` with a status. The existing `rcom_to_meetings.py` mapping
  should help.

---

## 5. Data issues found in the prototype: verify or explain

From a quick parse of 193 VIC race meetings (Jun–Oct 2026, ~69,000 nomination rows, ~6,200 names):

1. **Blank ratings.** 28,856 rows have no rating: 28,106 in maiden races (expected) and **750 in non-maiden
   races** (BM56 Handicap 142, Two-Years-Old Handicap 60, BM62 49, Caulfield Cup 34…). Why? Unrated
   horses (first-starters, imports)? Or a parsing/column issue?
2. **Which rating is it?** The column is headed "Hcp Rating". Is that the RV handicap rating at the time
   of nomination? Is it updated between nominations and acceptances?
3. **Same name, different sex or age:** 356 names appear with two sexes (mostly F→M, presumably fillies
   turning 4) and many with two ages (the 1 August birthday). Please confirm these are the same horse, and
   say whether a **stable horse key** can be added. The guide suggests DOB + sire + dam from AllForm, but
   nominations pages don't carry those. Can nominated horses be linked to `allform_horses.csv` (e.g. via
   the horse link on the page, while it's still valid)?
4. **Re-used names:** could two *different* current horses share a name (e.g. one with `(NZ)`, one
   without)? We currently treat the name exactly as published as the identity.
5. **Several captures per meeting:** which capture should be trusted when they differ? The prototype took
   the latest file.
6. **Race header formats:** some headers include a time ("Race 1 - 1:00PM …") and some don't
   ("Race 2 - BENCHMARK 75 HANDICAP …"). Please confirm the parser handles both, and check any others.

---

## 6. Questions from Harry

**Q1. What is "Last 10"?** Each nominated horse has a "Last 10" value like `19x521410x`, `0774188186`
or `x48198x007`. Please explain exactly what it encodes. Our assumption: the horse's last 10 starts, most
recent on the right, digits = finishing position, `0` = 10th or worse, `x` = a spell. Please confirm,
including whether trials count, the order, and what happens for horses with fewer than 10 starts. Also
say whether it's useful for anything (e.g. recent form or activity of the pool).

**Q2. Is the guide current?** (See §1.)

**Q3. Which tabs can give us nominations reliably, per state, and when?** (See §4.)

---

## 7. What the race planner does with it (for context)

Once `nominations.csv` and `nominations_meetings.csv` exist and the gap statuses are filled in, the race
planner will:

- read them (VIC, `event_type = RACE`, statuses `ok`), using its own class/distance/rating bands
- count **unique horses** per race week by distance band × class × rating band
- show coverage per week, and won't flag trends from weeks where meetings are missing for real reasons
- compare periods (e.g. last 4 weeks vs the 4 before) and line them up against upcoming races
- publish **only anonymous aggregate counts** on the public site; horse names stay local

The parser is expected to need a couple of rounds of iteration before the numbers can be trusted. That's
fine: raw captures are kept, so re-parsing is cheap.
