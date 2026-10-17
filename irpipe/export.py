"""Outputs: Excel workbook, JSON for the web page, and the "what changed" report."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo

from .store import races_frame

WEB_RACE_COLS = ["race_uid", "meeting_key", "meeting_date", "venue_name", "venue_code", "venue_raw", "session",
                 "ir_category", "rc_category", "rc_status", "rc_flag", "race_number", "race_name",
                 "distance_m", "age_label", "age_min", "age_max", "sex_code", "class_code", "class_type",
                 "rating_max", "prizemoney", "vobis_silver", "vobis_gold", "vobis_platinum", "set_weights",
                 "handicap", "apprentice_only", "race_kind", "entries_close", "acceptances", "edition_id",
                 "race_text"]


def _changes_frame(result: dict, races: pd.DataFrame) -> pd.DataFrame:
    ch = pd.DataFrame(result["changes"], columns=["edition_id", "prev_edition_id", "level", "meeting_key",
                                                  "race_uid", "change", "severity", "field", "old_value",
                                                  "new_value", "detail"])
    if ch.empty:
        return ch
    ch[["meeting_date", "venue_code"]] = ch["meeting_key"].str.split("|", n=1, expand=True)
    names = {v["venue_code"]: v["venue_name"] for v in result["venues"]}
    ch["venue_name"] = ch["venue_code"].str.rstrip("+").map(names).fillna(ch["venue_code"])
    rn = races.set_index("race_uid")[["race_number", "race_name"]]
    ch = ch.join(rn, on="race_uid")
    order = ["edition_id", "severity", "meeting_date", "venue_name", "race_number", "race_name", "change",
             "field", "old_value", "new_value", "detail", "level", "meeting_key", "race_uid", "prev_edition_id"]
    return ch[order].sort_values(["edition_id", "severity", "meeting_date", "venue_name", "race_number"])


def _format_sheet(ws, df: pd.DataFrame, name: str) -> None:
    if df.empty:
        return
    ref = f"A1:{get_column_letter(df.shape[1])}{df.shape[0] + 1}"
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True)
    ws.add_table(t)
    ws.freeze_panes = "B2"
    for i, col in enumerate(df.columns, start=1):
        sample = df[col].head(200).map(lambda v: "" if pd.isna(v) else str(v))
        width = min(max([len(str(col))] + [len(s) for s in sample]) + 2, 45)
        ws.column_dimensions[get_column_letter(i)].width = width


def write_excel(result: dict, path: Path) -> pd.DataFrame:
    races = races_frame(result)
    meetings = pd.DataFrame(result["current_meetings"]).sort_values(["meeting_date", "venue_name"])
    changes = _changes_frame(result, races)
    latest = result["editions"][-1]["edition_id"]
    sheets = {
        "Races": races.drop(columns=["race_text"]).assign(meeting_date=races["meeting_date"].dt.date),
        "Changes_latest": changes[changes["edition_id"] == latest] if not changes.empty else changes,
        "Changes_all": changes,
        "Meetings": meetings,
        "Editions": pd.DataFrame(result["editions"]),
        "Venues": pd.DataFrame(result["venues"]),
        "Parse_issues": pd.concat([
            pd.DataFrame(result["issues"], columns=["edition_id", "level", "page", "text", "issue"]),
            races.loc[races["parse_notes"] != "", ["edition_id", "page", "header_raw", "parse_notes"]]
                 .rename(columns={"header_raw": "text", "parse_notes": "issue"}).assign(level="race"),
        ]),
        "Race_text": races[["race_uid", "meeting_date", "venue_name", "race_number", "race_text"]]
                     .assign(meeting_date=races["meeting_date"].dt.date),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            _format_sheet(xw.sheets[name], df, name)
    return changes


def write_web_data(result: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    races = races_frame(result)
    races["meeting_date"] = races["meeting_date"].dt.strftime("%Y-%m-%d")
    recs = races[WEB_RACE_COLS].astype(object).where(races[WEB_RACE_COLS].notna(), None).to_dict("records")
    (out_dir / "races.json").write_text(json.dumps(recs, separators=(",", ":")), encoding="utf-8")
    changes = _changes_frame(result, races_frame(result))
    if not changes.empty:
        changes = changes.astype(object).where(changes.notna(), None)
    (out_dir / "changes.json").write_text(
        json.dumps(changes.to_dict("records") if not changes.empty else [], separators=(",", ":")), encoding="utf-8")
    (out_dir / "venues.json").write_text(json.dumps(result["venues"], indent=1), encoding="utf-8")
    meta = {"built_at": result["built_at"], "editions": result["editions"],
            "latest_edition": result["editions"][-1]["edition_id"], "race_count": len(recs)}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")


def change_report(result: dict, changes: pd.DataFrame, path: Path) -> str:
    """Markdown 'what changed' for the newest edition. Returns the text (also printed)."""
    latest = result["editions"][-1]
    eid = latest["edition_id"]
    lines = [f"# What changed - {eid}", "",
             f"Source: {latest['source_file']} (covers {latest['coverage_start']} to {latest['coverage_end']}, "
             f"{latest['meetings']} meetings, {latest['races']} races). Built {result['built_at']}.", ""]
    ch = changes[changes["edition_id"] == eid] if not changes.empty else changes
    prev = [e for e in result["editions"] if e["edition_id"] != eid]
    if not prev:
        lines.append("First edition loaded - nothing to compare against yet.")
    elif ch.empty:
        overlap = any(e["coverage_end"] >= latest["coverage_start"] for e in prev)
        lines.append("No changes found." if overlap else
                     f"No overlap with earlier editions (previous coverage ends "
                     f"{max(e['coverage_end'] for e in prev)}), so there is nothing to compare.")
    else:
        for sev in ("material", "check", "cosmetic"):
            part = ch[ch["severity"] == sev]
            lines += ["", f"## {sev.title()} changes ({len(part)})", ""]
            for _, r in part.iterrows():
                race = f" R{int(r['race_number'])}" if pd.notna(r["race_number"]) else ""
                what = (f"{r['field']}: {r['old_value']} -> {r['new_value']}" if r["field"] else r["change"])
                extra = f" - {r['detail']}" if r["detail"] else ""
                lines.append(f"- {r['meeting_date']} {r['venue_name']}{race}: {what}{extra}")

    races = pd.DataFrame(result["current_meetings"])
    flagged = races[races["rc_flag"] != ""]
    flagged = flagged[flagged["edition_id"] == eid]
    if len(flagged):
        lines += ["", f"## racing.com cross-check ({len(flagged)})", ""]
        for _, m in flagged.sort_values("meeting_date").iterrows():
            lines.append(f"- {m['meeting_date']} {m['venue_raw']}: {m['rc_flag']}")
    text = "\n".join(lines) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text
