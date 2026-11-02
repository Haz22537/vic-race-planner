# Nominations trend: feasibility and plan

Status: investigated 2026-11-02. Not built yet; waiting on decisions (bottom of this page).

## Goal
Add the **demand side** to the race planner. The schedule shows how many races of a type are coming;
nominations show how many distinct horses at the relevant rating are targeting that type. Opportunities
are where races are coming up while the pool of suitable horses is shrinking.

## The data
Source: the RA harvester (separate project,
`C:\Users\Harry\OneDrive\Documents\inglis_digital\00.Backlog_recon\data\ra`). It saves Racing Australia's
**Nominations** page for every meeting as gzipped HTML, in
`raw/{state}/{date}/{venue}__{type}/Nominations__{timestamp}.html.gz`. Nothing parses these pages yet.

Each page has, per race, RA's own conditions ("BenchMark 56, Handicap, No age restriction…", distance
in metres) and one row per nominated horse: **Last 10, Horse, Sex, Age, Trainer, Hcp Rating**.

Prototype parse of VIC race meetings (latest capture per meeting):

| Month 2026 | Meetings captured | racing.com meetings | Nominations | Unique horses |
|---|---:|---:|---:|---:|
| Jun | 31 | 39 | 12,538 | 2,843 |
| Jul | 39 | 41 | 14,721 | 2,973 |
| Aug | 36 | 39 | 12,819 | 2,746 |
| Sep | 36 | 36 | 13,358 | 2,844 |
| Oct | 38 | 47* | 15,554 | 3,065 |

\*Oct includes 3 picnic meetings, and the last week isn't captured yet.

About 1,500 unique horses are nominated per week, with ~2.2 nominations each, so de-duplicating matters a lot.
Ratings are present on 58% of rows; the blanks are almost all maiden races (unrated horses).

## Data issues (decisions needed where marked)

1. **Capture lag.** The harvester works from RA's *results* calendars, so a meeting's nominations are
   captured after race day. The trend runs up to about last week. Nominations for the upcoming
   Nov–Jan races aren't available. (An `upcoming/` capture was trialled once on 17 Sep; scheduling it is a
   job for the harvester project.) The trend is therefore read as "how the pool has moved recently",
   then applied to upcoming races.
2. **Missing meetings look like falling demand.** 5–20% of meetings are missing in some months. Plan:
   show coverage (captured ÷ racing.com meetings) for every week, grey out weeks under 90%, and never
   flag an opportunity from a low-coverage week.
3. **History starts June 2026** (RA keeps pages ~120 days). Period comparisons work; year-on-year doesn't
   until mid-2027.
4. **Uniqueness = horse name.** Australian racing names are unique among active horses, and "(NZ)"-style
   suffixes are kept. Expected oddities are not duplicates: ages roll over on 1 August, fillies become mares
   at 4, colts get gelded (356 names show a sex change). Only scratching isn't visible, because
   nominations aren't acceptances.
5. **Week = race week** (Monday–Sunday of the race date), because nomination close dates vary by meeting.
6. **Rating used = rating on the nomination.** If a horse's rating changes during a period, it's counted
   once in each band it was in. Unrated (maiden) horses get their own "Unrated" band.
7. **Publishing (decision).** The site is public. The proposal is to publish **only weekly aggregates** (counts by
   week × distance band × class × rating band), not horse names, trainers or form. That's smaller and less
   sensitive, and the parsed horse-level detail stays in the local database and Excel.

## Proposed design

**Pipeline** (`irpipe/nominations.py`, run as part of `build`):
- Read the latest capture per VIC race meeting from the RA folder (path in `config.toml`), parse races
  and horses, and store them in `racing.db` (`nominations` table) and Excel.
- Aggregate to `web/data/noms_weekly.json`: for each week × distance band × class group × rating band,
  give unique horses, nominations and meetings captured, plus coverage per week.
- Unique counts across a *period* need horse sets, not weekly sums. So the JSON stores small per-horse
  integer ids (anonymous) by cell, and the page de-duplicates any period on the fly.

**Defaults** (all adjustable on the page):
- Distance bands: ≤1100, 1101–1300, 1301–1600, 1601–2000, 2001+ m
- Class groups: Maiden, BM/rating band (by number), Class 1–6, Open/Stakes
- Rating bands: Unrated, ≤54, 55–60, 61–66, 67–72, 73–78, 79–84, 85+ (lined up with the common BM levels)
- Period comparison: last 4 complete weeks vs the 4 weeks before

**Web page:**
1. **New tab, "Horse pool"**: filters (distance, class, rating band). Weekly columns show unique horses,
   with low-coverage weeks hatched. Tiles show *this period vs previous period* (count and % change).
2. **Similar races tab**: a new tile, "Horse pool for this race type: 412 (−14% vs previous 4 weeks)",
   using the reference race's distance band and the rating band that race suits (e.g. BM62 → horses
   rated ~55–64; adjustable).
3. **Opportunity flag**: a race gets an "Opportunity" badge when its horse pool fell ≥10% (with good
   coverage) and similar races are bunched (more than usual in ±14 days). It shows in Explore and in the
   finder.
4. **Opportunities list**: combinations (distance × class × rating) ranked by pool change, with how many
   matching races are coming up in the next 4 weeks.
