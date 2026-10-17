import csv
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage3_racesMAY26.csv"
OUTPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage4_races_parsedMAY26.csv"

DISTANCE_RE = re.compile(r"(\d{3,4})\s*m")
PRIZEMONEY_RE = re.compile(r"Of\s+\$([\d,]+)")

RESTRICTION_KEYWORDS = [
    "F&M", "Fillies", "Mares", "C&G",
    "Apprentice", "Riders Only",
    "Restricted", "YO", "BM"
]

BONUS_KEYWORDS = [
    "VOBIS", "Bonus", "Platinum", "Gold", "Silver"
]

def extract_fields(row):
    lines = row["race_text"].splitlines()

    race_type_distance = lines[0] if lines else ""

    distance_m = None
    prizemoney_total = None

    for line in lines:
        if distance_m is None:
            m = DISTANCE_RE.search(line)
            if m:
                distance_m = int(m.group(1))

        if prizemoney_total is None:
            m = PRIZEMONEY_RE.search(line)
            if m:
                prizemoney_total = int(m.group(1).replace(",", ""))

    race_name = ""
    for line in lines:
        if line.lstrip().startswith(str(row["race_number"]) + "."):
            race_name = line.split(".", 1)[1].strip()
            break

    restrictions = []
    bonuses = []
    other_conditions = []

    for line in lines[1:]:
        if any(k in line for k in BONUS_KEYWORDS):
            bonuses.append(line)
        elif any(k in line for k in RESTRICTION_KEYWORDS):
            restrictions.append(line)
        else:
            other_conditions.append(line)

    # Parse status
    if distance_m and prizemoney_total:
        parse_status = "ok"
        parse_notes = ""
    elif distance_m or prizemoney_total:
        parse_status = "partial"
        parse_notes = "missing distance or prizemoney"
    else:
        parse_status = "failed"
        parse_notes = "missing distance and prizemoney"

    return {
        **row,
        "race_type_distance": race_type_distance,
        "race_name": race_name,
        "distance_m": distance_m,
        "prizemoney_total": prizemoney_total,
        "restrictions_text": " | ".join(restrictions),
        "bonuses_text": " | ".join(bonuses),
        "conditions_text": " | ".join(other_conditions),
        "parse_status": parse_status,
        "parse_notes": parse_notes,
    }

def main():
    parsed_rows = []

    with open(INPUT_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            parsed_rows.append(extract_fields(row))

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=parsed_rows[0].keys())
        writer.writeheader()
        writer.writerows(parsed_rows)

    print(f"Stage 4 complete — {len(parsed_rows)} races parsed:")
    print(OUTPUT_CSV)

if __name__ == "__main__":
    main()
