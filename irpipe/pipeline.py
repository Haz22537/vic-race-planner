"""Build the master store from every Inside Racing edition held.

The whole database is rebuilt from the PDFs on each run, oldest edition first.
That keeps it simple and repeatable: the same PDFs always give the same database,
including the same race_uids and the same change history.

For each edition, in order:
  1. parse it (cached by file hash, so unchanged PDFs aren't re-read)
  2. link meetings to racing.com meetings -> venue_code, status, transfers
  3. compare with the current state for the dates it covers:
       meetings added / removed, races matched by conditions (not number or name)
  4. the edition becomes the current state for those dates ("newest wins")
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import asdict
from datetime import date, datetime
from pathlib import Path

from . import racingcom, venues
from .extract import extract_lines, write_lines
from .parse import parse_race_fields, segment

PARSER_VERSION = 4  # bump to invalidate parse caches after parser changes

# Fields compared between editions. Material = affects planning; cosmetic = names/numbers.
MATERIAL_RACE_FIELDS = ["distance_m", "class_code", "age_label", "sex_code", "prizemoney",
                        "vobis_silver", "vobis_gold", "vobis_platinum", "set_weights", "handicap",
                        "apprentice_only", "race_kind"]
COSMETIC_RACE_FIELDS = ["race_number", "race_name"]
MATERIAL_MEETING_FIELDS = ["session"]
COSMETIC_MEETING_FIELDS = ["venue_raw", "ir_category"]


# ----------------------------------------------------------------------------- parse
def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_edition(pdf: Path, work_dir: Path, log=print) -> dict:
    sha = _sha256(pdf)
    cache = work_dir / "parsed" / f"{sha[:16]}_v{PARSER_VERSION}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))

    log(f"  parsing {pdf.name} ...")
    lines, pages = extract_lines(pdf)
    meetings, races, issues = segment(lines)
    race_rows = [parse_race_fields(r) | {"meeting_seq": r.meeting_seq} for r in races]
    meeting_rows = []
    for m in meetings:
        d = asdict(m)
        d["notes"] = "\n".join(m.notes)
        meeting_rows.append(d)
    dates = [m["meeting_date"] for m in meeting_rows if m["meeting_date"]]
    ed = {
        "source_file": pdf.name, "sha256": sha, "pages": pages,
        "coverage_start": min(dates), "coverage_end": max(dates),
        "meetings": meeting_rows, "races": race_rows, "issues": issues,
    }
    out_dir = work_dir / pdf.stem
    write_lines(lines, out_dir / "lines.tsv")   # debug: every line with its role
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(ed), encoding="utf-8")
    return ed


def edition_code(coverage_start: str) -> str:
    d = date.fromisoformat(coverage_start)
    return f"IR-{d.strftime('%b').upper()}{d.strftime('%y')}"


# ----------------------------------------------------------------------------- matching
def _race_score(a: dict, b: dict) -> float:
    """How alike two races are, ignoring the race number and name except as tie-breakers."""
    s = 0.0
    if a["distance_m"] == b["distance_m"]:
        s += 4
    elif a["distance_m"] and b["distance_m"] and abs(a["distance_m"] - b["distance_m"]) <= 100:
        s += 1
    if a["class_code"] == b["class_code"]:
        s += 3
    elif a["class_type"] == b["class_type"]:
        s += 1
    s += a["age_label"] == b["age_label"]
    s += a["sex_code"] == b["sex_code"]
    s += 0.5 * (a["prizemoney"] == b["prizemoney"])
    s += 0.3 * (a["race_name"] == b["race_name"])
    s += 0.2 * (a["race_number"] == b["race_number"])
    return s


STRONG, WEAK = 7.0, 4.0   # >= STRONG: same race; WEAK..STRONG: probably, flagged for review


def match_races(old: list[dict], new: list[dict]):
    """Greedy best-first pairing within one meeting. Returns (pairs, unmatched_old, unmatched_new)."""
    scored = sorted(((_race_score(o, n), i, j) for i, o in enumerate(old) for j, n in enumerate(new)),
                    reverse=True)
    used_o, used_n, pairs = set(), set(), []
    for s, i, j in scored:
        if s >= WEAK and i not in used_o and j not in used_n:
            pairs.append((old[i], new[j], s))
            used_o.add(i); used_n.add(j)
    return (pairs, [o for i, o in enumerate(old) if i not in used_o],
            [n for j, n in enumerate(new) if j not in used_n])


# ----------------------------------------------------------------------------- build
def _fmt(v):
    return "" if v is None else str(v)


def build(cfg: dict, log=print) -> dict:
    paths = cfg["paths"]
    exclude = set(cfg.get("pipeline", {}).get("exclude", []))
    pdfs = sorted(p for p in Path(paths["input_dir"]).glob("*.pdf") if p.name not in exclude)
    if not pdfs:
        raise RuntimeError(f"No PDFs in {paths['input_dir']}")

    log(f"Editions: {len(pdfs)} PDF(s)")
    eds = [parse_edition(p, Path(paths["work_dir"]), log) for p in pdfs]
    # Same file twice under different names -> keep one
    seen, uniq = set(), []
    for e in eds:
        if e["sha256"] not in seen:
            seen.add(e["sha256"]); uniq.append(e)
    eds = sorted(uniq, key=lambda e: (e["coverage_start"], (Path(paths["input_dir"]) / e["source_file"]).stat().st_mtime))

    # Edition ids: IR-OCT26, and IR-OCT26-r2 if a revised copy of the same issue appears
    counts = defaultdict(int)
    for e in eds:
        code = edition_code(e["coverage_start"])
        counts[code] += 1
        e["edition_code"] = code
        e["edition_id"] = code if counts[code] == 1 else f"{code}-r{counts[code]}"
        log(f"  {e['edition_id']}: {e['source_file']}  {e['coverage_start']}..{e['coverage_end']}  "
            f"{len(e['meetings'])} meetings, {len(e['races'])} races")

    # racing.com meetings + venue table
    start = date.fromisoformat(min(e["coverage_start"] for e in eds))
    end = date.fromisoformat(max(e["coverage_end"] for e in eds))
    rc = racingcom.vic_meetings(cfg, start, end, log)
    log(f"racing.com: {len(rc)} VIC meetings {start}..{end}" if rc else "racing.com: not used")
    table = venues.load_table(paths["venues"])

    links = []
    for e in eds:
        e["_rc"] = venues.match_meetings(e["meetings"], rc)
        links += [(e["meetings"][i]["venue"], str(r["venueCode"])) for i, (r, s) in e["_rc"].items() if s == 1.0]
    venues.update_table(table, rc, links)
    code_of = venues.resolve_codes(table)
    venues.save_table(paths["venues"], table)

    # Walk editions oldest -> newest
    state: dict[str, dict] = {}        # meeting_key -> {"meeting": {...}, "races": [...]}
    changes, all_meetings, all_races, issues = [], [], [], []
    uid_counter = 0
    covered: list[tuple[str, str]] = []  # coverage windows of editions already loaded

    for e in eds:
        eid = e["edition_id"]
        for iss in e["issues"]:
            issues.append({"edition_id": eid, **iss})

        # Build this edition's meetings with keys
        meetings = {}
        races_by_seq = defaultdict(list)
        for r in e["races"]:
            races_by_seq[r["meeting_seq"]].append(r)
        for i, m in enumerate(e["meetings"]):
            rcm, score = e["_rc"].get(i, (None, None))
            code = code_of.get(venues.norm(m["venue"]), "IR:" + venues.norm(m["venue"]))
            row = dict(m, edition_id=eid, venue_code=code,
                       venue_name=table.get(code, {}).get("venue_name") or venues.norm(m["venue"]).title(),
                       rc_meet_code=rcm["id"] if rcm else "", rc_venue=rcm["venue"] if rcm else "",
                       rc_category=rcm.get("clubCategory", "") if rcm else "",
                       rc_status=rcm.get("status", "") if rcm else "",
                       rc_day_night=rcm.get("dayNight", "") if rcm else "",
                       rc_flag="")
            if rc and not rcm:
                row["rc_flag"] = "not found on racing.com"
            elif rcm and score < 1.0:
                row["rc_flag"] = f"racing.com lists this meeting at {rcm['venue']}"
            if row["rc_status"] == "Abandoned":
                row["rc_flag"] = "ABANDONED (racing.com)"
            key = f"{m['meeting_date']}|{code}"
            while key in meetings:          # two meetings, same venue, same day
                key += "+"
            row["meeting_key"] = key
            meetings[key] = {"meeting": row, "races": races_by_seq[m["meeting_seq"]]}

        def in_prior(d):
            return any(s <= d <= t for s, t in covered)

        baseline = not covered
        prev_id = None if baseline else eds[eds.index(e) - 1]["edition_id"]

        def change(level, key, uid, kind, severity, field="", old="", new="", detail=""):
            if not baseline:
                changes.append({"edition_id": eid, "prev_edition_id": prev_id, "level": level,
                                "meeting_key": key, "race_uid": uid, "change": kind, "severity": severity,
                                "field": field, "old_value": _fmt(old), "new_value": _fmt(new),
                                "detail": detail})

        # Meetings that were current for this window but are missing now
        lo, hi = e["coverage_start"], e["coverage_end"]
        missing = {k: state.pop(k) for k in [k for k, v in state.items()
                                              if lo <= v["meeting"]["meeting_date"] <= hi and k not in meetings]}

        # A missing meeting may reappear as a new meeting that has moved:
        #   - same date, different venue (e.g. Sandown Hillside -> Lakeside), if its races match up
        #   - same venue, different date within 21 days, if the new date was already covered before
        #     (a date beyond the previous issue's coverage is just new coverage, not a move)
        def race_overlap(a, b):
            pairs, _, _ = match_races(a["races"], b["races"])
            strong = sum(1 for *_, s in pairs if s >= STRONG)
            return strong / max(len(a["races"]), len(b["races"]), 1)

        moved_from = {}
        for key, cur in meetings.items():
            if key in state or not missing:
                continue
            m = cur["meeting"]
            d = date.fromisoformat(m["meeting_date"])
            cands = []
            for k, v in missing.items():
                om = v["meeting"]
                gap = abs((date.fromisoformat(om["meeting_date"]) - d).days)
                if om["meeting_date"] == m["meeting_date"] and om["venue_code"] != m["venue_code"]:
                    ov = race_overlap(v, cur)
                    if ov >= 0.5:
                        cands.append((1 - ov, k))
                elif om["venue_code"] == m["venue_code"] and 0 < gap <= 21 and in_prior(m["meeting_date"]):
                    cands.append((1 + gap, k))
            if cands:
                moved_from[key] = missing.pop(min(cands)[1])

        for key, old in missing.items():
            m = old["meeting"]
            change("meeting", key, "", "meeting removed", "material",
                   detail=f"{m['venue_raw']} {m['meeting_date']} ({len(old['races'])} races)")

        for key, cur in meetings.items():
            m = cur["meeting"]
            prev = state.get(key)
            if key in moved_from:
                prev = moved_from[key]
                pm = prev["meeting"]
                if pm["meeting_date"] != m["meeting_date"]:
                    change("meeting", key, "", "meeting moved", "material", "meeting_date",
                           pm["meeting_date"], m["meeting_date"], detail=m["venue_raw"])
                else:
                    change("meeting", key, "", "meeting moved", "material", "venue",
                           pm["venue_raw"], m["venue_raw"], detail=m["meeting_date"])
            if prev is None:
                for r in cur["races"]:
                    uid_counter += 1
                    r["race_uid"] = f"R{uid_counter:06d}"
                    r["match_score"], r["match_quality"] = None, "new"
                if in_prior(m["meeting_date"]):
                    change("meeting", key, "", "meeting added", "material",
                           detail=f"{m['venue_raw']} {m['meeting_date']} ({len(cur['races'])} races)")
            else:
                pm = prev["meeting"]
                for f in MATERIAL_MEETING_FIELDS + COSMETIC_MEETING_FIELDS:
                    if pm.get(f) != m.get(f):
                        change("meeting", key, "", "meeting changed",
                               "material" if f in MATERIAL_MEETING_FIELDS else "cosmetic", f, pm.get(f), m.get(f))
                pairs, gone, added = match_races(prev["races"], cur["races"])
                for o, n, s in pairs:
                    n["race_uid"] = o["race_uid"]
                    n["match_score"] = s
                    n["match_quality"] = "strong" if s >= STRONG else "weak"
                    for f in MATERIAL_RACE_FIELDS + COSMETIC_RACE_FIELDS:
                        if o.get(f) != n.get(f):
                            if f in COSMETIC_RACE_FIELDS:
                                sev = "cosmetic"
                            elif o.get(f) in (None, "") or n.get(f) in (None, ""):
                                sev = "check"   # value only read in one edition - likely a parse gap
                            else:
                                sev = "material"
                            change("race", key, n["race_uid"], "race changed", sev, f, o.get(f), n.get(f),
                                   detail="weak match - please check" if s < STRONG else "")
                for o in gone:
                    change("race", key, o["race_uid"], "race removed", "material",
                           detail=f"R{o['race_number']} {o['header_raw']} {o['race_name']}")
                for n in added:
                    uid_counter += 1
                    n["race_uid"] = f"R{uid_counter:06d}"
                    n["match_score"], n["match_quality"] = None, "new"
                    change("race", key, n["race_uid"], "race added", "material",
                           detail=f"R{n['race_number']} {n['header_raw']} {n['race_name']}")
            state[key] = cur
            all_meetings.append(m)
            for r in cur["races"]:
                all_races.append(dict(r, edition_id=eid, meeting_key=key))

        covered.append((lo, hi))

    current_meetings = [v["meeting"] for v in state.values()]
    current_races = []
    for key, v in state.items():
        for r in v["races"]:
            current_races.append(dict(r, edition_id=v["meeting"]["edition_id"], meeting_key=key))

    for e in eds:
        e.pop("_rc", None)
    return {
        "editions": [{k: e[k] for k in ("edition_id", "edition_code", "source_file", "sha256",
                                         "coverage_start", "coverage_end")}
                     | {"pages": f"{e['pages'][0]}-{e['pages'][-1]}", "meetings": len(e["meetings"]),
                        "races": len(e["races"])} for e in eds],
        "meeting_versions": all_meetings,
        "race_versions": all_races,
        "current_meetings": current_meetings,
        "current_races": current_races,
        "changes": changes,
        "issues": issues,
        "venues": list(table.values()),
        "rc_meetings": rc,
        "built_at": datetime.now().isoformat(timespec="seconds"),
    }
