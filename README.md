# Inside Racing Race Planner – pipeline

Turns the **Inside Racing** race program PDFs (Racing Victoria's 3-month calendar) into one
dataset of Victorian races. Use it to plan race programs for horses and to spot periods where similar
races are stacked together.

Outputs:
- `data/output/inside_racing_races.xlsx`, an Excel workbook (races, meetings, changes, venues, parse issues)
- `data/output/changes_<edition>.md`, the "what changed" report for the newest issue
- `data/racing.db`, a SQLite master store with every edition kept
- `web/data/*.json`, the data for the web page (coming next)

The plan and design decisions are in [docs/REBUILD_PLAN.md](docs/REBUILD_PLAN.md).

## Running it

```bash
pip install -r requirements.txt
python -m irpipe run      # check racing.com for a new issue, download it, rebuild, export
python -m irpipe build    # rebuild from the PDFs already in data/input (no download)
```

Every run rebuilds the whole database from all the PDFs in `data/input/`, oldest first, so the same
PDFs always give the same result. Parsed PDFs are cached in `data/work/parsed/`, so re-runs are quick.

### Settings
- `config.toml`: paths, PDFs to ignore, racing.com on/off (tracked in git)
- `config.local.toml`: the racing.com API key (**not** tracked; create it on a new machine):
  ```toml
  [racingcom]
  api_key = "..."
  ```
- `config/venues.csv`: one row per venue (keyed on racing.com `venue_code`). It's generated, and your
  edits to `venue_name`, `region`, `metro_country`, `km_from_melbourne` and `notes` are kept on later runs.

## How it works (`irpipe/`)

| Module | Job |
|---|---|
| `fetch.py` | finds the "Inside Racing Calendar" link on racing.com and downloads the PDF if it's new |
| `extract.py` | finds the race program pages, reads the 4 columns, and tags each line by font: venue / date / race header / race title / section / body. The venue colour gives Metro (red) or Country (blue) |
| `parse.py` | splits the lines into meetings and races, and parses distance, class, age, sex, prizemoney, VOBIS, flags |
| `racingcom.py` | gets racing.com meetings per month (cached), giving stable venue codes, status (Abandoned…) and transfers |
| `venues.py` | venue identity and `config/venues.csv` |
| `pipeline.py` | loads editions oldest to newest, matches races between editions, and records changes |
| `store.py` / `export.py` | SQLite, Excel, JSON and the change report |

### Matching races between editions
Race numbers are set after fields are confirmed, and race and venue names change with sponsors. So races
are matched within a meeting (date + venue code) **by their conditions**: distance, class, age, sex and
prizemoney, with name and number only as tie-breakers. Changes are graded:
- **material**: distance, class, age, sex, prizemoney, VOBIS, set weights / handicap, races or meetings
  added, removed or moved
- **check**: a value read in one edition but not the other (usually a PDF quirk)
- **cosmetic**: race number, race name, how the venue is printed

Weak matches are labelled "please check" rather than forced.

## Legacy
`src/` holds the original stage 1–5 scripts. They're kept for reference until the new pipeline has
fully replaced them.

## Design principles
- Deterministic rules, no guessing: blanks plus `parse_notes` where something can't be read
- Raw race text is kept for every race
- Debug output for each edition in `data/work/<pdf name>/lines.tsv` (every line with its role)
