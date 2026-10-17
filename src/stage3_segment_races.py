import csv
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage2_meetingsMAY26.csv"
OUTPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage3_racesMAY26.csv"

RACE_START_PATTERN = re.compile(r"^(\d{1,2})\.\s+")

def segment_races_from_meeting(meeting):
    lines = meeting["meeting_text"].splitlines()

    # Find all lines that look like race-number lines
    race_indices = [
        i for i, line in enumerate(lines)
        if RACE_START_PATTERN.match(line)
    ]

    races = []
    seen_race_numbers = set()  # ← KEY FIX

    for idx, race_idx in enumerate(race_indices):
        race_number = int(RACE_START_PATTERN.match(lines[race_idx]).group(1))

        # Skip duplicate race numbers within the same meeting
        # (this safely discards ballot dot-points like "1. Horses...")
        if race_number in seen_race_numbers:
            continue

        seen_race_numbers.add(race_number)

        # Race starts one line ABOVE the race-number line if possible
        start_idx = race_idx - 1 if race_idx > 0 else race_idx

        # Race ends at the next race-number line (exclusive), or end of meeting
        next_race_idx = (
            race_indices[idx + 1]
            if idx + 1 < len(race_indices)
            else len(lines)
        )

        end_idx = next_race_idx - 1 if next_race_idx > 0 else next_race_idx

        race_text = "\n".join(lines[start_idx:end_idx]).strip()

        races.append({
            "meeting_id": meeting["meeting_id"],
            "meeting_date": meeting["meeting_date"],
            "meeting_venue": meeting["meeting_venue"],
            "race_number": race_number,
            "race_text": race_text,
            "source_month": meeting["source_month"],
        })

    return races

def main():
    all_races = []

    with open(INPUT_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for meeting in reader:
            all_races.extend(segment_races_from_meeting(meeting))

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "meeting_id",
                "meeting_date",
                "meeting_venue",
                "race_number",
                "race_text",
                "source_month",
            ],
        )
        writer.writeheader()
        writer.writerows(all_races)

    print(f"Stage 3 complete — {len(all_races)} races written to:")
    print(OUTPUT_CSV)

if __name__ == "__main__":
    main()
