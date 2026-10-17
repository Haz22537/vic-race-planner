# Inside Racing Calendar – PDF to CSV Pipeline

## Overview
This project converts **Inside Racing** PDF race programs into clean, structured **CSV datasets** suitable for **Excel, Power Query, Power BI, and BI-style analysis**.

The pipeline is deliberately **staged and conservative**:
- Each stage solves one problem only
- Raw text is preserved as long as possible
- No guessing or over-engineering
- Designed for repeatable monthly use

Current status: **Stages 1–4 complete and stable**.

---

## Tooling & Environment
- **Language:** Python
- **Editor:** VS Code
- **Output format:** CSV (Excel-first workflow)
- **Downstream tools:** Excel, Power Query, Power BI
- **Operating principle:** staged parsing, deterministic rules

---

## Pipeline Architecture

### Stage 1 – Raw Text Extraction
**Input:** Inside Racing PDF  
**Output:** `stage1_raw_text.txt`

- Extracts linear text from PDF
- Headers and footers removed via margin cropping
- No parsing or assumptions
- This file is the canonical raw source

---

### Stage 2 – Meeting Segmentation
**Input:** `stage1_raw_text.txt`  
**Output:** `stage2_meetings.csv`

**Schema**
- `meeting_id` (synthetic, M000001+)
- `meeting_date`
- `meeting_venue`
- `meeting_text`
- `source_month`

**Rule**
A meeting starts when:
1. A venue line appears in ALL CAPS
2. The following line is a date (e.g. `SATURDAY, 17 JANUARY 2026`)

Meeting IDs are sequential and synthetic.

---

### Stage 3 – Race Segmentation (FINAL)
**Input:** `stage2_meetings.csv`  
**Output:** `stage3_races.csv`

**Schema**
- `meeting_id`
- `meeting_date`
- `meeting_venue`
- `race_number`
- `race_text`
- `source_month`

**Key Rules**
- The true race header (type + distance) is **one line above** the race-number line
- Race-number lines match: `^\d{1,2}\. `
- Each race starts one line above its race number
- Duplicate race numbers within a meeting are discarded
  - This safely removes ballot dot points (e.g. `1. Horses that...`)

This stage is intentionally structural only.

---

### Stage 4 – Field Extraction
**Input:** `stage3_races.csv`  
**Output:** `stage4_races_parsed.csv`

**Extracted Fields**
- `race_type_distance`
- `race_name`
- `distance_m`
- `prizemoney_total`
- `restrictions_text`
- `bonuses_text`
- `conditions_text`
- `parse_status`
- `parse_notes`

**Parsing Philosophy**
- Conservative extraction only
- Leave blanks where ambiguous
- Preserve raw text for auditability
- Excel / Power Query handles normalization

---

## Known Edge Cases
- Some prizemoney strings may split across lines (`Of` / `$65,000`)
- Rare and acceptable given downstream usage
- Balloting sections may contain numbered dot points (handled in Stage 3)

---

## File Outputs Summary

| Stage | File |
|------|------|
| 1 | stage1_raw_text.txt |
| 2 | stage2_meetings.csv |
| 3 | stage3_races.csv |
| 4 | stage4_races_parsed.csv |

---

## Recommended Next Steps
- Load Stage 4 output into Excel / Power Query
- Create derived columns and flags there
- Optionally add a small QA summary script
- Parameterise for monthly automation once stable

---

## Design Principles (Do Not Lose)
- Staged parsing beats clever parsing
- Preserve raw text
- Structural correctness first
- No semantic guessing
- Fix issues at the earliest responsible stage

---

## Status
✅ Production-stable for JAN–MAR 2026  
✅ Suitable for monthly reuse  
✅ Ready for reporting and analysis