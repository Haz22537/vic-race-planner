"""Venue identity and the venues.csv table.

Venue names carry sponsors that change ("bet365 Park Kilmore", "BetDeluxe Warracknabeal"),
so a venue is identified by racing.com's venueCode. Inside Racing names are linked to a
code by matching each IR meeting to the racing.com meeting on the same date.

config/venues.csv is generated and then *preserved*: edit venue_name, region,
metro_country or km_from_melbourne by hand and those edits are kept on later runs.
"""
from __future__ import annotations

import csv
import re
from collections import Counter, defaultdict
from pathlib import Path

SPONSOR_WORDS = ["BET365 PARK", "PICKLEBET PARK", "BET365", "SPORTSBET", "LADBROKES", "BETDELUXE",
                 "SOUTHSIDE", "THE VALLEY AT"]
COLUMNS = ["venue_code", "venue_name", "ir_names", "rc_names", "rc_category",
           "region", "metro_country", "km_from_melbourne", "notes"]


def norm(name: str) -> str:
    """Comparable form of a venue name: upper case, sponsors and punctuation removed."""
    s = re.sub(r"\((NIGHT|TWILIGHT|N)\)", " ", name.upper()).replace("@", " AT ")
    s = re.sub(r"[-–]", " ", s)
    s = re.sub(r"\s+", " ", s)
    for w in SPONSOR_WORDS:
        s = re.sub(rf"\b{w}\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def display_name(rc_name: str) -> str:
    """Default clean name, e.g. 'Sportsbet-Ballarat' -> 'Ballarat'."""
    n = norm(rc_name).title()
    return n or rc_name


def _score(ir_name: str, rc_name: str) -> float:
    a, b = norm(ir_name), norm(rc_name)
    if a == b:
        return 1.0
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / max(len(ta | tb), 1)


def match_meetings(ir_meetings: list[dict], rc_meetings: list[dict]) -> dict[int, tuple[dict, float]]:
    """Pair IR meetings with racing.com meetings on the same date.

    Returns {index into ir_meetings: (rc_meeting, score)}. Score 1.0 = same venue name;
    a lower score means the names differ (often a transferred meeting) - flagged downstream.
    """
    by_date = defaultdict(list)
    for r in rc_meetings:
        by_date[r["date"]].append(r)

    result = {}
    ir_by_date = defaultdict(list)
    for i, m in enumerate(ir_meetings):
        ir_by_date[m["meeting_date"]].append(i)

    for d, ir_idx in ir_by_date.items():
        cands = [r for r in by_date.get(d, []) if not r.get("isPicnic")] + \
                [r for r in by_date.get(d, []) if r.get("isPicnic")]
        pairs = sorted(((_score(ir_meetings[i]["venue"], r["venue"]), i, j)
                        for i in ir_idx for j, r in enumerate(cands)), reverse=True)
        used_i, used_j = set(), set()
        for s, i, j in pairs:
            if s >= 0.5 and i not in used_i and j not in used_j:
                result[i] = (cands[j], s)
                used_i.add(i); used_j.add(j)
        # One IR meeting and one non-picnic racing.com meeting left over: likely a transfer
        left_i = [i for i in ir_idx if i not in used_i]
        left_j = [j for j, r in enumerate(cands) if j not in used_j and not r.get("isPicnic")]
        if len(left_i) == 1 and len(left_j) == 1:
            result[left_i[0]] = (cands[left_j[0]], 0.0)
    return result


def load_table(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8-sig") as f:
        return {r["venue_code"]: {c: r.get(c, "") for c in COLUMNS} for r in csv.DictReader(f)}


def save_table(path: Path, table: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = sorted(table.values(), key=lambda r: r["venue_name"])
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)


def _add_alias(row: dict, col: str, name: str) -> None:
    names = [n for n in row[col].split("|") if n]
    if name not in names:
        row[col] = "|".join(names + [name])


def update_table(table: dict[str, dict], rc_meetings: list[dict], ir_links: list[tuple[str, str]]) -> None:
    """Add new racing.com venues and IR spellings; never overwrite hand-edited columns."""
    cats = defaultdict(Counter)
    for r in rc_meetings:
        code = str(r["venueCode"])
        row = table.setdefault(code, {c: "" for c in COLUMNS} | {"venue_code": code,
                                                                  "venue_name": display_name(r["venue"])})
        _add_alias(row, "rc_names", r["venue"])
        cats[code][r.get("clubCategory", "")] += 1
    for code, c in cats.items():
        table[code]["rc_category"] = c.most_common(1)[0][0]
    for ir_name, code in ir_links:
        if code in table:
            _add_alias(table[code], "ir_names", ir_name)


def resolve_codes(table: dict[str, dict]) -> dict[str, str]:
    """IR venue name -> venue_code, from the aliases recorded in the table (and racing.com names)."""
    out = {}
    for code, row in table.items():
        for n in row["rc_names"].split("|") + row["ir_names"].split("|"):
            if n:
                out.setdefault(norm(n), code)
    return out
