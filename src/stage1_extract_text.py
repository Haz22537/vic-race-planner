import pdfplumber
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_PDF = BASE_DIR / "data" / "input" / "insideracing_may_to_jul2026.pdf"
OUTPUT_TXT = BASE_DIR / "data" / "intermediate" / "stage1_raw_textMAY26.txt"

# Page range (human-readable, inclusive)
START_PAGE = 24
END_PAGE = 40

# Margin assumptions (percentages)
LEFT_MARGIN_PCT = 0.03
RIGHT_MARGIN_PCT = 0.03
TOP_MARGIN_PCT = 0.06
BOTTOM_MARGIN_PCT = 0.01

NUM_COLUMNS = 4

def extract_text(pdf_path: Path) -> str:
    all_pages_text = []

    with pdfplumber.open(pdf_path) as pdf:
        print(f"PDF opened. Total pages: {len(pdf.pages)}")
        print(f"Extracting pages {START_PAGE} to {END_PAGE}")
        print(
            f"Margins: L={LEFT_MARGIN_PCT*100:.0f}% "
            f"R={RIGHT_MARGIN_PCT*100:.0f}% "
            f"T={TOP_MARGIN_PCT*100:.0f}% "
            f"B={BOTTOM_MARGIN_PCT*100:.0f}%"
        )

        for page_idx in range(START_PAGE - 1, END_PAGE):
            page = pdf.pages[page_idx]
            page_width = page.width
            page_height = page.height

            x_left = page_width * LEFT_MARGIN_PCT
            x_right = page_width * (1 - RIGHT_MARGIN_PCT)
            y_top = page_height * TOP_MARGIN_PCT
            y_bottom = page_height * (1 - BOTTOM_MARGIN_PCT)

            usable_width = x_right - x_left
            col_width = usable_width / NUM_COLUMNS

            print(f"Extracting page {page_idx + 1}...")

            page_text_parts = [f"\n\n--- PAGE {page_idx + 1} ---\n"]

            for col in range(NUM_COLUMNS):
                x0 = x_left + col * col_width
                x1 = x0 + col_width

                bbox = (x0, y_top, x1, y_bottom)

                try:
                    column_text = page.within_bbox(bbox).extract_text()
                except Exception as e:
                    print(
                        f"⚠️ Column {col + 1} failed "
                        f"on page {page_idx + 1}: {e}"
                    )
                    column_text = ""

                if column_text:
                    page_text_parts.append(column_text)

            all_pages_text.append("\n".join(page_text_parts))

    return "\n".join(all_pages_text)

if __name__ == "__main__":
    OUTPUT_TXT.parent.mkdir(parents=True, exist_ok=True)

    raw_text = extract_text(INPUT_PDF)
    OUTPUT_TXT.write_text(raw_text, encoding="utf-8")

    print("Stage 1 complete.")
    print(f"Output written to: {OUTPUT_TXT}")
