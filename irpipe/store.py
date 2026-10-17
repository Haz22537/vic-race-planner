"""Write the build result to SQLite (data/racing.db).

Tables:
    editions          one row per Inside Racing issue
    meeting_versions  every meeting in every edition
    race_versions     every race in every edition (race_uid is stable across editions)
    meetings_current  latest version of each meeting ("newest edition wins")
    races_current     latest version of each race, joined to its meeting
    changes           differences between consecutive editions
    parse_issues      anything the parser couldn't read cleanly
    venues            venue table (also in config/venues.csv)
    rc_meetings       racing.com meetings used for the cross-check
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

MEETING_COLS = ["meeting_key", "meeting_date", "venue_code", "venue_name", "venue_raw", "session",
                "ir_category", "rc_category", "rc_status", "rc_day_night", "rc_venue", "rc_flag",
                "entries_close", "acceptances", "edition_id", "page", "notes", "rc_meet_code"]
RACE_COLS = ["race_uid", "meeting_key", "race_number", "race_name", "header_raw", "distance_m",
             "age_label", "age_min", "age_max", "sex_code", "sex_label", "class_code", "class_type",
             "rating_max", "prizemoney", "vobis_silver", "vobis_gold", "vobis_platinum", "set_weights",
             "handicap", "apprentice_only", "race_kind", "match_quality", "match_score", "edition_id",
             "page", "parse_notes", "race_text"]


def races_frame(result: dict, current: bool = True) -> pd.DataFrame:
    """Races joined to their meeting - the main table for Excel and the web page."""
    races = pd.DataFrame(result["current_races" if current else "race_versions"])[RACE_COLS]
    meets = pd.DataFrame(result["current_meetings" if current else "meeting_versions"])[MEETING_COLS]
    m = meets.drop(columns=["page", "notes"]).rename(columns={"edition_id": "meeting_edition_id"})
    if current:
        df = races.merge(m.drop(columns=["meeting_edition_id"]), on="meeting_key", how="left")
    else:
        df = races.merge(m, left_on=["meeting_key", "edition_id"],
                         right_on=["meeting_key", "meeting_edition_id"], how="left").drop(columns=["meeting_edition_id"])
    df["meeting_date"] = pd.to_datetime(df["meeting_date"])
    df["day"] = df["meeting_date"].dt.strftime("%a")
    df["year"] = df["meeting_date"].dt.year
    df["iso_week"] = df["meeting_date"].dt.isocalendar().week.astype(int)
    front = ["meeting_date", "day", "venue_name", "race_number", "race_name", "distance_m", "class_code",
             "age_label", "sex_code", "prizemoney", "session", "ir_category", "rc_category", "rc_status", "rc_flag"]
    df = df[front + [c for c in df.columns if c not in front]]
    return df.sort_values(["meeting_date", "venue_name", "race_number"]).reset_index(drop=True)


def write_db(result: dict, db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    con = sqlite3.connect(tmp)
    try:
        pd.DataFrame(result["editions"]).to_sql("editions", con, index=False)
        pd.DataFrame(result["meeting_versions"])[MEETING_COLS].to_sql("meeting_versions", con, index=False)
        pd.DataFrame(result["race_versions"])[RACE_COLS].to_sql("race_versions", con, index=False)
        pd.DataFrame(result["current_meetings"])[MEETING_COLS].to_sql("meetings_current", con, index=False)
        races_frame(result).to_sql("races_current", con, index=False)
        pd.DataFrame(result["changes"], columns=["edition_id", "prev_edition_id", "level", "meeting_key",
                                                 "race_uid", "change", "severity", "field", "old_value",
                                                 "new_value", "detail"]).to_sql("changes", con, index=False)
        pd.DataFrame(result["issues"], columns=["edition_id", "level", "page", "text", "issue"]).to_sql(
            "parse_issues", con, index=False)
        pd.DataFrame(result["venues"]).to_sql("venues", con, index=False)
        if result["rc_meetings"]:
            pd.DataFrame(result["rc_meetings"]).to_sql("rc_meetings", con, index=False)
        con.commit()
    finally:
        con.close()
    tmp.replace(db_path)
