"""Stage 2: tagged lines -> meetings and races with parsed fields.

Structure comes from the line roles set in extract.py:
    venue (1-2 lines) + date        -> starts a meeting
    race_header                     -> starts a race ("3YO & Up BM66 1200m")
    section (ENTRIES, PENALTIES...) -> ends the current race; text goes to meeting notes

Field parsing is conservative: anything we can't read cleanly is left blank and
the raw text is always kept, with a parse_notes column saying what was missing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from .extract import Line

DATE_RE = re.compile(
    r"^(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY),\s+(\d{1,2})\s+([A-Z]+)\s+(\d{4})$"
)
SESSION_RE = re.compile(r"\((NIGHT|TWILIGHT)\)")
RACE_NO_RE = re.compile(r"^(\d{1,2})\.\s+(.*)")

# Race header pieces, e.g. "3YO & Up F&M BM62 1200m", "4YO & UP M (G3) 1400m",
# "Mdn Hdle 3200 m", "BM62 C,G & E Hcp 1100 m". Each piece is searched for and
# removed; anything left over is reported in parse_notes rather than guessed at.
DIST_RE = re.compile(r"(\d{3,4})\s?m\b", re.IGNORECASE)
AGE_RE = re.compile(r"[\d,\s&]*\dYO(?:\s*&\s*UP|\+)?", re.IGNORECASE)
SEX_RES = [  # longest first
    ("C,G&E", re.compile(r"\bC\s*,\s*G\s*&\s*E\b|\bColts,?\s*Geldings\s*(?:&|and)\s*Entires\b", re.I)),
    ("F&M", re.compile(r"\bF\s*&\s*M\b|\bFillies\s*(?:&|and)\s*Mares\b", re.I)),
    ("C&G", re.compile(r"\bC\s*&\s*G\b|\bColts\s*(?:&|and)\s*Geldings\b", re.I)),
    ("F", re.compile(r"(?<![&,])\bF\b(?!\s*&)|\bFillies\b", re.I)),
    ("M", re.compile(r"(?<![&,])\bM\b(?!\s*&)|\bMares\b", re.I)),
]
GROUP_RE = re.compile(r"\((G1|G2|G3|LR|RL|L)\)", re.IGNORECASE)
CLASS_RE = re.compile(
    r"\b(Mdn|B?BM\s?\d{2,3}|0\s*-\s*\d{2,3}|Cl\s?\d|Open|Opn|Trpy\d*|Rst\s?\d+|NMW)\b", re.IGNORECASE)
KIND_RE = re.compile(r"\b(Hdle|Hurdle|Stple|Steeple(?:chase)?)\b", re.IGNORECASE)
HCP_RE = re.compile(r"\b(Hcp|Handicap)\b", re.IGNORECASE)
PRIZE_RE = re.compile(r"\bOf\s+\$([\d,]+)")
VOBIS_RE = re.compile(r"VOBIS\s+(Silver|Gold|Platinum)\s*:\s*\$([\d,]+)", re.IGNORECASE)

GROUP_LABEL = {"G1": "Group 1", "G2": "Group 2", "G3": "Group 3", "LR": "Listed", "L": "Listed",
               "RL": "Restricted Listed"}
SEX_LABEL = {"F&M": "Fillies & Mares", "F": "Fillies", "M": "Mares", "C&G": "Colts & Geldings",
             "C,G&E": "Colts, Geldings & Entires", "C": "Colts", "G": "Geldings"}


@dataclass
class Meeting:
    meeting_seq: int
    venue_raw: str
    venue: str               # venue without (NIGHT)/(TWILIGHT)
    session: str             # Day / Night / Twilight
    meeting_date: str        # ISO yyyy-mm-dd
    ir_category: str         # metro / country (from header colour)
    page: int
    entries_close: str = ""
    acceptances: str = ""
    notes: list[str] = field(default_factory=list)


@dataclass
class Race:
    meeting_seq: int
    race_number: int | None
    header_raw: str
    title: str
    lines: list[str] = field(default_factory=list)   # raw race text, in order
    page: int = 0


def _iso_date(text: str) -> str:
    m = DATE_RE.match(text.strip().upper())
    if not m:
        return ""
    return datetime.strptime(f"{m[2]} {m[3]} {m[4]}", "%d %B %Y").date().isoformat()


def segment(lines: list[Line]) -> tuple[list[Meeting], list[Race], list[dict]]:
    """Walk the tagged lines once, building meetings and races. Returns (meetings, races, issues)."""
    meetings: list[Meeting] = []
    races: list[Race] = []
    issues: list[dict] = []

    meeting: Meeting | None = None
    race: Race | None = None
    venue_parts: list[Line] = []
    section = ""          # current meeting-level section (ENTRIES, ACCEPTANCES, ...)

    for i, ln in enumerate(lines):
        if ln.role == "venue":
            venue_parts.append(ln)
            continue

        if ln.role == "date" and venue_parts:
            raw = " ".join(p.text for p in venue_parts)
            date_text = ln.text
            # Occasionally the session sits on the date line: "(NIGHT) THURSDAY, 16 APRIL 2026"
            lead = SESSION_RE.match(date_text)
            if lead:
                raw += f" {lead[0]}"
                date_text = date_text[lead.end():].strip()
            sess = SESSION_RE.search(raw)
            meeting = Meeting(
                meeting_seq=len(meetings) + 1,
                venue_raw=raw,
                venue=SESSION_RE.sub("", raw).strip(),
                session=sess[1].title() if sess else "Day",
                meeting_date=_iso_date(date_text),
                ir_category=venue_parts[0].colour,
                page=venue_parts[0].page,
            )
            if not meeting.meeting_date:
                issues.append({"level": "meeting", "page": ln.page, "text": ln.text,
                               "issue": "date not recognised"})
            meetings.append(meeting)
            venue_parts, race, section = [], None, ""
            continue

        if venue_parts:
            # Venue line(s) not followed by a date - record and carry on
            issues.append({"level": "meeting", "page": venue_parts[0].page,
                           "text": " ".join(p.text for p in venue_parts),
                           "issue": "venue header without a date line"})
            venue_parts = []

        if meeting is None:
            continue  # text before the first meeting (page banners etc.)

        if ln.role == "race_header":
            race = Race(meeting.meeting_seq, None, ln.text, "", [ln.text], ln.page)
            races.append(race)
            section = ""
            continue

        if ln.role == "section":
            race = None
            section = ln.text.upper()
            continue

        if race is not None:
            m = RACE_NO_RE.match(ln.text) if ln.role == "race_title" else None
            if m and race.race_number is None:
                race.race_number = int(m[1])
                race.title = m[2].strip()
            elif (ln.role == "race_title" and race.title and len(race.lines) == 2 + race.title.count("\n")
                  and ln.text.isupper() and not ln.text.startswith(("(", "VOBIS"))):
                # Wrapped title, e.g. "1. VOBIS SILVER 3YO FILLIES MAIDEN" / "PLATE"
                race.title += "\n" + ln.text
            race.lines.append(ln.text)
            continue

        # Meeting-level text (entries, acceptances, penalties, balloting conditions)
        if section == "ENTRIES":
            meeting.entries_close = (meeting.entries_close + " " + ln.text).strip()
        elif section == "ACCEPTANCES":
            meeting.acceptances = (meeting.acceptances + " " + ln.text).strip()
        else:
            meeting.notes.append(f"{section}: {ln.text}" if section else ln.text)

    for r in races:
        r.title = r.title.replace("\n", " ")
    return meetings, races, issues


def _money(s: str) -> int:
    return int(s.replace(",", ""))


def _age_bounds(age: str) -> tuple[int | None, int | None]:
    nums = [int(n) for n in re.findall(r"\d", age)]
    if not nums:
        return None, None
    if re.search(r"&\s*UP|\+", age, re.IGNORECASE):
        return min(nums), None
    return min(nums), max(nums)


def parse_race_fields(race: Race) -> dict:
    """Pull structured fields from one race. Never guesses: blanks + notes instead."""
    text = " ".join(race.lines)
    upper_title = race.title.upper()
    notes = []

    rest = race.header_raw.strip()

    def take(rx):
        nonlocal rest
        m = rx.search(rest)
        if m:
            rest = (rest[:m.start()] + " " + rest[m.end():]).strip()
        return m

    m = take(DIST_RE)
    distance = int(m[1]) if m else None
    m = take(GROUP_RE)
    group = m[1].upper() if m else ""
    m = take(KIND_RE)
    kind_token = m[1].upper() if m else ""
    m = take(CLASS_RE)
    cls = re.sub(r"\s+", "", m[1]) if m else ""
    if cls.upper().startswith("BBM"):          # seen once as a typo: "BBM62"
        cls = cls[1:]
    m = take(AGE_RE)
    age = m[0].strip() if m else ""
    sex = ""
    for code, rx in SEX_RES:
        if take(rx):
            sex = code
            break
    header_hcp = bool(take(HCP_RE))
    if re.sub(r"[\s,&]", "", rest):
        notes.append(f"header text not parsed: '{rest.strip()}'")

    age_min, age_max = _age_bounds(age)

    # Class: a single code that's easy to filter on
    rating_max = None
    if group:
        class_code = group if group != "L" else "LR"
        class_type = GROUP_LABEL[group]
    elif cls.upper() == "MDN":
        class_code, class_type = "MDN", "Maiden"
    elif cls.upper().startswith("BM"):
        class_code, class_type = cls.upper(), "Benchmark"
        rating_max = int(cls[2:])
    elif cls.startswith("0-"):
        class_code, class_type = cls, "Rating band"
        rating_max = int(cls[2:])
    elif cls.upper().startswith("CL"):
        class_code, class_type = cls.upper(), "Class"
    elif cls.upper() in ("OPEN", "OPN"):
        class_code, class_type = "OPEN", "Open"
    elif cls.upper() == "NMW":
        class_code, class_type = "NMW", "No Metro Wins"
    elif cls.upper().startswith("TRPY"):
        class_code, class_type = cls.upper(), "Trophy"
    elif cls.upper().startswith("RST"):
        class_code, class_type = cls.upper(), "Restricted"
    elif "MAIDEN" in upper_title:
        # Header sometimes omits "Mdn" ("4YO & Up 1200 m" / "MAIDEN PLATE")
        class_code, class_type = "MDN", "Maiden"
    else:
        # No class in the header (e.g. "3YO 1400 m" = 3YO Handicap): no class restriction
        class_code, class_type = "OPEN", "Open"

    prize = PRIZE_RE.search(text)
    if not prize:
        notes.append("prizemoney not found")
    vobis = {k.lower(): _money(v) for k, v in VOBIS_RE.findall(text)}

    if kind_token.startswith("H") or "HURDLE" in upper_title:
        race_kind = "Hurdle"
    elif kind_token.startswith("S") or "STEEPLE" in upper_title:
        race_kind = "Steeple"
    else:
        race_kind = "Flat"

    if race.race_number is None:
        notes.append("race number not found")

    return {
        "race_number": race.race_number,
        "race_name": race.title,
        "header_raw": race.header_raw,
        "distance_m": distance,
        "age_label": age.upper().replace("&  UP", "& UP"),
        "age_min": age_min,
        "age_max": age_max,
        "sex_code": sex,
        "sex_label": SEX_LABEL.get(sex, "Open" if not sex else sex),
        "class_code": class_code,
        "class_type": class_type,
        "rating_max": rating_max,
        "prizemoney": _money(prize[1]) if prize else None,
        "vobis_silver": vobis.get("silver"),
        "vobis_gold": vobis.get("gold"),
        "vobis_platinum": vobis.get("platinum"),
        "set_weights": "SET WEIGHTS" in text.upper(),
        "handicap": header_hcp or "HANDICAP" in upper_title or " HCP" in f" {upper_title}",
        "apprentice_only": bool(re.search(r"APPRENTICE(S)?\s*(RIDERS\s*)?ONLY", text.upper())),
        "race_kind": race_kind,
        "race_text": "\n".join(race.lines),
        "page": race.page,
        "parse_notes": "; ".join(notes),
    }
