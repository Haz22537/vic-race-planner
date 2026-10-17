import csv
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_TXT = BASE_DIR / "data" / "intermediate" / "stage1_raw_textMAY26.txt"
OUTPUT_CSV = BASE_DIR / "data" / "intermediate" / "stage2_meetingsMAY26.csv"

SOURCE_MONTH = "MAY–JUL 2026"

VENUE_PATTERN = re.compile(r"^[A-Z][A-Z\s\-\(\)]+$")
DATE_PATTERN = re.compile(
    r"^(MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY), "
    r"\d{1,2} (JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER) \d{4}$"
)

def load_lines(path: Path):
    return [line.strip() for line in path.read_text(encoding="utf-8").splitlines()]

def find_meeting_headers(lines):
    headers = []
    for i in range(len(lines) - 1):
        if VENUE_PATTERN.match(lines[i]) and DATE_PATTERN.match(lines[i + 1]):
            headers.append((i, lines[i], lines[i + 1]))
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
