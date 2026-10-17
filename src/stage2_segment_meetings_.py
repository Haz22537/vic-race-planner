import csv
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_TXT = BASE_DIR / "data" / "intermediate" / "stage1_raw_textMAY26.txt"
OUTPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage2_meetingsMAY26.csv"

SOURCE_MONTH = "MAY–JUL 2026"

# FIX 1: Added 0-9 to allow venue names containing digits (e.g. BET365 PARK KILMORE)
VENUE_PATTERN = re.compile(r"^[A-Z][A-Z0-9\s\-\(\)]+$")
DATE_PATTERN = re.compile(
    r"^(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY), "
    r"\d{1,2} (JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER) \d{4}$"
)

def load_lines(path: Path):
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]

def find_meeting_headers(lines):
    headers = []
    i = 0
    # FIX 2: Index-based while-loop to handle two-line venue names.
    # Some venues print across two lines e.g. "SOUTHSIDE PAKENHAM" / "(NIGHT)".
    # Logic: if a venue line is followed by a non-date line and then a date,
    # combine the two lines into one venue name.
    # Note: the middle line only needs to NOT be a date — it does not need to
    # match the venue pattern itself (e.g. "(NIGHT)" starts with a bracket).
    while i < len(lines):
        line = lines[i]
        if VENUE_PATTERN.match(line):
            # Normal case: venue on one line, date immediately after
            if i + 1 < len(lines) and DATE_PATTERN.match(lines[i + 1]):
                headers.append((i, line, lines[i + 1]))
                i += 2
                continue
            # Two-line venue case: venue part 1, any qualifier, then date
            if (i + 2 < len(lines)
                    and not DATE_PATTERN.match(lines[i + 1])
                    and DATE_PATTERN.match(lines[i + 2])):
                combined_venue = f"{line} {lines[i + 1]}"
                headers.append((i, combined_venue, lines[i + 2]))
                i += 3
                continue
        i += 1
    return headers

def segment_meetings(lines, headers):
    meetings = []
    for idx, (start_i, venue, date) in enumerate(headers):
        end_i = headers[idx + 1][0] if idx + 1 < len(headers) else len(lines)
        meeting_text = "\n".join(lines[start_i:end_i]).strip()
        meetings.append({
            "meeting_id": f"M{idx+1:06d}",
            "meeting_date": date,
            "meeting_venue": venue,
            "meeting_text": meeting_text,
            "source_month": SOURCE_MONTH
        })
    return meetings

def main():
    lines = load_lines(INPUT_TXT)
    headers = find_meeting_headers(lines)

    if not headers:
        raise RuntimeError("No meeting headers detected — aborting Stage 2.")

    meetings = segment_meetings(lines, headers)

    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "meeting_id",
                "meeting_date",
                "meeting_venue",
                "meeting_text",
                "source_month",
            ],
        )
        writer.writeheader()
        writer.writerows(meetings)

    print(f"Stage 2 complete — {len(meetings)} meetings written to:")
    print(OUTPUT_CSV)

if __name__ == "__main__":
    main()
