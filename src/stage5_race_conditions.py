import csv
import re
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage4_races_parsedMAY26.csv"
OUTPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage5_race_conditionsMAY26.csv"

# -------------------
# Class patterns
# -------------------
BM_RE = re.compile(r"\bBM(\d{2})\b", re.IGNORECASE)
ZERO_CLASS_RE = re.compile(r"\b0\s*[-–]\s*(\d{2})\b")

# -------------------
# Age patterns (return exact match)
# -------------------
AGE_PATTERNS = [
    re.compile(r"\b\dYO\s*(?:,?\s*\dYO)*\s*&\s*\dYO\b", re.IGNORECASE),  # 3YO & 4YO / 3, 4 & 5YO
    re.compile(r"\b\dYO\s*(?:AND|&)\s*UP\b", re.IGNORECASE),            # 2YO & Up / 2YO and up
    re.compile(r"\b\dYO\b", re.IGNORECASE),                              # 2YO / 3YO
]

# -------------------
# Sex condition patterns (return exact match)
# -------------------
SEX_PATTERNS = [
    # Combined categories
    re.compile(r"\bFILLIES\s*&\s*MARES\b", re.IGNORECASE),
    re.compile(r"\bCOLTS\s*&\s*GELDINGS\b", re.IGNORECASE),
    re.compile(
        r"\bCOLTS\s*,\s*GELDINGS\s*(?:&|AND)\s*ENTIRES\b",
        re.IGNORECASE
    ),

    # Singles / simple groups
    re.compile(r"\bFILLIES\s*ONLY\b", re.IGNORECASE),
    re.compile(r"\bMARES\s*ONLY\b", re.IGNORECASE),
    re.compile(r"\bFILLIES\b", re.IGNORECASE),
    re.compile(r"\bMARES\b", re.IGNORECASE),
    re.compile(r"\bENTIRES\b", re.IGNORECASE),

    # Abbreviations
    re.compile(r"\bC&G\b", re.IGNORECASE),
    re.compile(r"\bC,G&E\b", re.IGNORECASE),
    re.compile(r"\bF&M\b", re.IGNORECASE),
]


# -------------------
# Derivation functions
# -------------------
def derive_race_class(row):
    text = f"{row.get('race_name','')} {row.get('race_type_distance','')}".upper()

    if "MAIDEN" in text:
        return "MDN"

    bm_match = BM_RE.search(text)
    if bm_match:
        return f"BM{bm_match.group(1)}"

    zero_match = ZERO_CLASS_RE.search(text)
    if zero_match:
        return f"0-{zero_match.group(1)}"

    if "OPEN" in text:
        return "OPEN"

    if "TROPHY" in text:
        return "TROPHY"

    return ""

def derive_age_restriction(row):
    for field in ("race_type_distance", "restrictions_text"):
        text = row.get(field, "")
        if not text:
            continue

        for pattern in AGE_PATTERNS:
            m = pattern.search(text)
            if m:
                return m.group(0).upper().strip()

    return ""

def derive_sex_condition(row):
    for field in ("race_type_distance", "restrictions_text", "race_name"):
        text = row.get(field, "")
        if not text:
            continue

        for pattern in SEX_PATTERNS:
            m = pattern.search(text)
            if m:
                return m.group(0).upper().strip()

    return ""

def derive_set_weights_flag(row):
    return "SET WEIGHTS" in row.get("race_text", "").upper()

def derive_handicap_flag(row):
    if "HANDICAP" in row.get("race_name", "").upper():
        return True

    if "HANDICAP" in row.get("conditions_text", "").upper():
        return True

    return False

def derive_vobis_silver_flag(row):
    text = f"{row.get('race_text','')} {row.get('bonuses_text','')}".upper()
    return "VOBIS SILVER" in text

def derive_vobis_gold_flag(row):
    text = f"{row.get('race_text','')} {row.get('bonuses_text','')}".upper()
    return "VOBIS GOLD" in text

def derive_vobis_platinum_flag(row):
    text = f"{row.get('race_text','')} {row.get('bonuses_text','')}".upper()
    return "VOBIS PLATINUM" in text

def derive_meeting_date_fields(row):
    raw = row.get("meeting_date", "")
    try:
        dt = datetime.strptime(raw, "%A, %d %B %Y")
        return dt.strftime("%d/%m/%Y"), dt.strftime("%A")
    except ValueError:
        return "", ""

# -------------------
# Main
# -------------------
def main():
    rows_out = []

    with open(INPUT_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row["race_class_code"] = derive_race_class(row)
            row["age_restriction"] = derive_age_restriction(row)
            row["sex_condition"] = derive_sex_condition(row)
            row["set_weights_flag"] = derive_set_weights_flag(row)
            row["handicap_flag"] = derive_handicap_flag(row)
            row["vobis_silver_flag"] = derive_vobis_silver_flag(row)
            row["vobis_gold_flag"] = derive_vobis_gold_flag(row)
            row["vobis_platinum_flag"] = derive_vobis_platinum_flag(row)
            row["meeting_date_fmt"], row["meeting_day"] = derive_meeting_date_fields(row)

            rows_out.append(row)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows_out[0].keys())
        writer.writeheader()
        writer.writerows(rows_out)

    print(f"Stage 5 complete — {len(rows_out)} races written to:")
    print(OUTPUT_CSV)

if __name__ == "__main__":
    main()
