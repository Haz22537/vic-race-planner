"""Stage 1: PDF -> tagged lines.

The race program pages are a 4-column magazine layout. We read each column
top to bottom and tag every line with a *role* based on its font, so later
stages don't have to guess structure from text alone.

Roles (checked against the JAN26, FEB26, MAY26 and OCT26 issues):
    venue        Gotham(X)Narrow-Bold ~9.3pt, coloured (red = Metro, blue = Country)
    date         Gotham(X)Narrow-Bold ~8.0pt, coloured
    race_header  GothamNarrow-Bold 6.5pt       e.g. "3YO & Up BM66 1200m"
    race_title   GothamNarrow-Bold 7.0pt       e.g. "5. BM66 HANDICAP" (+ wrapped lines)
    section      GothamXNarrow-Bold 6.0-7.0pt  e.g. ENTRIES, BALLOTING CONDITIONS
    body         everything else

Older issues use CMYK colours and the GothamNarrow venue font; newer ones use
RGB and GothamXNarrow. Colours are classified by hue so both work.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, asdict
from pathlib import Path

import pdfplumber

# Page geometry (fractions of page size) - unchanged from the original Stage 1
# No bottom margin: the last line of a column can sit lower than the footer's top.
# The footer itself ("INSIDE RACING I MAY EDITION 2026  27") is dropped by its XLight font.
LEFT, RIGHT, TOP, BOTTOM = 0.03, 0.03, 0.06, 0.0
NUM_COLUMNS = 4

DISTANCE_RE = re.compile(r"\d{3,4}\s?m\b")
DISTANCE_WORD_RE = re.compile(r"(\d{3,4})?m")   # "1200m", or "1200" + "m" in older issues
RACE_NO_RE = re.compile(r"^\d{1,2}\.\s")


@dataclass
class Line:
    page: int
    column: int
    seq: int          # reading order across the whole document
    role: str
    text: str
    font: str
    size: float
    colour: str       # "metro", "country" or "" (dark text)


def _colour_name(colour) -> str:
    """Venue-header colour from the page key: red = metro, blue = country, else ""."""
    c = tuple(colour or ())
    if len(c) == 4:                      # CMYK -> RGB
        cy, m, y, k = c
        c = ((1 - cy) * (1 - k), (1 - m) * (1 - k), (1 - y) * (1 - k))
    if len(c) != 3:
        return ""
    r, g, b = c
    if r > 0.8 and g < 0.4 and b < 0.4:
        return "metro"
    if b > 0.6 and r < 0.4:
        return "country"
    return ""


def _role(font: str, size: float, colour: str, text: str) -> str:
    bold = font.endswith("-Bold")
    xnarrow = "XNarrow" in font
    if colour and bold and size >= 9.0:
        return "venue"
    if colour and bold and 7.5 <= size < 9.0:
        return "date"
    if bold and not xnarrow and abs(size - 6.5) < 0.2 and DISTANCE_RE.search(text):
        return "race_header"
    if bold and not xnarrow and abs(size - 7.0) < 0.2:
        return "race_title"
    if bold and xnarrow and 5.8 <= size <= 7.2 and text.isupper():
        return "section"
    return "body"


def _column_lines(page, col: int):
    W, H = page.width, page.height
    x_left, x_right = W * LEFT, W * (1 - RIGHT)
    width = (x_right - x_left) / NUM_COLUMNS
    bbox = (x_left + col * width, H * TOP, x_left + (col + 1) * width, H * (1 - BOTTOM))
    for ln in page.within_bbox(bbox).extract_text_lines(return_chars=True):
        chars = [c for c in ln["chars"] if c["text"].strip()]
        if not chars:
            continue
        # The dominant font of the line decides its role
        font, size, rgb = Counter(
            (c["fontname"].split("+")[-1], round(c["size"], 1),
             tuple(round(v, 2) for v in (c["non_stroking_color"] or ())))
            for c in chars
        ).most_common(1)[0][0]
        if "XLight" in font:
            continue  # page footer
        yield ln["text"].strip(), font, size, _colour_name(rgb)


def is_race_program_page(page) -> bool:
    """A race program page carries the 'RACE PROGRAMS' banner and venue headers."""
    top = page.within_bbox((0, 0, page.width, page.height * TOP)).extract_text() or ""
    if "RACE PROGRAMS" not in top.upper() and "KEY METROPOLITAN" not in top.upper():
        return False
    # The section title page also has the banner but no race headers
    words = page.extract_words(extra_attrs=["fontname", "size"])
    headers = sum(1 for w in words
                  if w["fontname"].endswith("Narrow-Bold") and "XNarrow" not in w["fontname"]
                  and abs(w["size"] - 6.5) < 0.2 and DISTANCE_WORD_RE.fullmatch(w["text"]))
    return headers >= 2


def extract_lines(pdf_path: Path) -> tuple[list[Line], list[int]]:
    """Return tagged lines from every race program page, plus the page numbers used."""
    lines: list[Line] = []
    pages_used: list[int] = []
    seq = 0
    with pdfplumber.open(pdf_path) as pdf:
        for idx, page in enumerate(pdf.pages):
            if not is_race_program_page(page):
                continue
            pages_used.append(idx + 1)
            for col in range(NUM_COLUMNS):
                for text, font, size, colour in _column_lines(page, col):
                    lines.append(Line(idx + 1, col + 1, seq, _role(font, size, colour, text),
                                      text, font, size, colour))
                    seq += 1
    return lines, pages_used


def write_lines(lines: list[Line], path: Path) -> None:
    """Human-readable debug output: one tab-separated line per PDF line."""
    import csv
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(Line.__dataclass_fields__), delimiter="\t")
        w.writeheader()
        w.writerows(asdict(l) for l in lines)
