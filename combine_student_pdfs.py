#!/Users/sarah/pdf-tools-venv/bin/python
"""
*** MUST REPLACE #! line above with the correct path to your python venv!     ***
*** see below for further information about setup for your python environment ***

----------------------- AI USE DISCLOSURE -----------------------
This code was mostly written by Claude Sonnet 5.5

I wrote the prompts, reviewed and edited the output, tested the code, and
have verified that it works as expected on MacOS Golden Gate 27.2.1 with
python 3.15.2 and package versions listed below.

Package            Version
------------------ -------
charset-normalizer 3.5.3
pillow             13.0.0
pip                26.2.2
pypdf              7.4.2
reportlab          5.1.3
-----------------------------------------------------------------

Combine PDFs named "<Student name> | <submission filename>.pdf" into one PDF.

 * A table of contents (cover page) comes first, with one clickable line per
   student:  <name> [<N> pages] ........ <starting page>
 * Every submission page gets the student name (top left) and the submission
   filename (top right), 12-pt Arial/Helvetica.
 * PDF bookmarks (sidebar outline) are added for each student too.

If NOT using homebrew to manage python install:
    Replace #! on line 1 with #!/usr/bin/env python3 
    Setup (once):
        pip3 install pypdf reportlab
    Usage:
        python3 combine_student_pdfs.py /path/to/folder [00_all_students_combined.pdf]

If you ARE using homebrew to manage python install:
    Replace #! on line 1 with path to your correct home folder
    Setup (once):
        brew install python
        python3 -m venv ~/pdf-tools-venv
        ~/pdf-tools-venv/bin/pip install pypdf reportlab
        
    Usage: 
        ~/pdf-tools-venv/bin/python combine_student_pdfs.py /path/to/folder [00_all_students_combined.pdf]

Alternative usage for either python installation type:
    chmod +x combine_student_pdfs.py
    ./combine_student_pdfs.py /path/to/folder [00_all_students_combined.pdf]
"""
import io
import logging
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from pypdf.annotations import Link
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

logging.getLogger("pypdf").setLevel(logging.ERROR)  # hide recoverable warnings

FONT_SIZE = 12
MARGIN = 36            # header margin: left, right, top (points)

TOC_PAGE_SIZE = letter
TOC_MARGIN = 72
TOC_TITLE_SIZE = 20
TOC_LINE_HEIGHT = 20

# Prefer macOS's Arial (full Unicode, so accented/non-Latin names work);
# fall back to built-in Helvetica.
FONT_NAME = "Helvetica"
for candidate in (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/Library/Fonts/Arial.ttf",
):
    if Path(candidate).exists():
        pdfmetrics.registerFont(TTFont("HeaderFont", candidate))
        FONT_NAME = "HeaderFont"
        break


def parse_name(path: Path):
    """'Jane Doe | essay1.pdf' -> ('Jane Doe', 'essay1')"""
    stem = path.stem  # drops the final .pdf
    if "|" in stem:
        student, submission = stem.split("|", 1)
    else:
        student, submission = stem, ""
    return student.strip(), submission.strip()


def make_overlay(width, height, left_text, right_text):
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(width, height))
    c.setFont(FONT_NAME, FONT_SIZE)
    y = height - MARGIN
    c.drawString(MARGIN, y, left_text)
    c.drawRightString(width - MARGIN, y, right_text)
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]


def fit_text(text, max_width):
    """Truncate with an ellipsis if text is wider than max_width."""
    if pdfmetrics.stringWidth(text, FONT_NAME, FONT_SIZE) <= max_width:
        return text
    while text and pdfmetrics.stringWidth(text + "…", FONT_NAME, FONT_SIZE) > max_width:
        text = text[:-1]
    return text + "…"


def layout_toc(num_entries, page_height):
    """Assign each entry a (toc_page_index, y). Returns (positions, num_pages)."""
    first_top = page_height - TOC_MARGIN - 40     # leave room for the title
    other_top = page_height - TOC_MARGIN
    bottom = TOC_MARGIN
    positions, page_idx, y = [], 0, first_top
    for _ in range(num_entries):
        if y < bottom:
            page_idx += 1
            y = other_top
        positions.append((page_idx, y))
        y -= TOC_LINE_HEIGHT
    return positions, page_idx + 1


def build_toc_pages(entries, positions, num_pages):
    """entries: list of (label, start_page). Returns a list of PdfReader pages."""
    width, height = TOC_PAGE_SIZE
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=TOC_PAGE_SIZE)
    left, right = TOC_MARGIN, width - TOC_MARGIN

    for page_idx in range(num_pages):
        c.setFont(FONT_NAME, TOC_TITLE_SIZE)
        title = "Table of Contents" if page_idx == 0 else "Table of Contents (continued)"
        c.drawString(left, height - TOC_MARGIN, title)
        c.setFont(FONT_NAME, FONT_SIZE)
        for (label, start), (p, y) in zip(entries, positions):
            if p != page_idx:
                continue
            num = str(start)
            num_w = pdfmetrics.stringWidth(num, FONT_NAME, FONT_SIZE)
            label = fit_text(label, (right - left) - num_w - 40)
            label_w = pdfmetrics.stringWidth(label, FONT_NAME, FONT_SIZE)
            c.drawString(left, y, label)
            c.drawRightString(right, y, num)
            # dot leader between label and page number
            dot_w = pdfmetrics.stringWidth(". ", FONT_NAME, FONT_SIZE)
            avail = (right - num_w - 8) - (left + label_w + 8)
            if avail > dot_w:
                dots = ". " * int(avail / dot_w)
                c.drawString(left + label_w + 8, y, dots)
        c.showPage()
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)

    folder = Path(sys.argv[1]).expanduser()
    output = Path(sys.argv[2]).expanduser() if len(sys.argv) > 2 else folder / "00_all_students_combined.pdf"

    files = sorted(
        (p for p in folder.glob("*.pdf") if p.resolve() != output.resolve()),
        key=lambda p: p.name.lower(),
    )
    if not files:
        sys.exit(f"No PDFs found in {folder}")

    # Pass 1: open everything so we know page counts before building the TOC.
    docs = []
    for f in files:
        reader = PdfReader(str(f))
        if reader.is_encrypted:
            reader.decrypt("")
        student, submission = parse_name(f)
        docs.append((f, student, submission, reader))

    positions, toc_pages = layout_toc(len(docs), TOC_PAGE_SIZE[1])

    # Starting page numbers (1-based, counting the TOC pages).
    entries, starts = [], []
    next_page = toc_pages + 1
    for f, student, submission, reader in docs:
        n = len(reader.pages)
        starts.append(next_page)
        label = f"{student} [{n} {'page' if n == 1 else 'pages'}]"
        entries.append((label, next_page))
        next_page += n

    writer = PdfWriter()

    # Cover / table of contents
    for toc_page in build_toc_pages(entries, positions, toc_pages):
        writer.add_page(toc_page)

    # Submissions, stamped with headers
    for (f, student, submission, reader), start in zip(docs, starts):
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            new_page = writer.add_page(page)
            new_page.merge_page(make_overlay(w, h, student, submission))
        writer.add_outline_item(student, start - 1)   # bookmark (0-based index)
        print(f"Added {f.name} ({len(reader.pages)} pages)")

    # Clickable links on the TOC lines (added last so target pages exist)
    left, right = TOC_MARGIN, TOC_PAGE_SIZE[0] - TOC_MARGIN
    for (page_idx, y), start in zip(positions, starts):
        link = Link(
            rect=(left, y - 4, right, y + FONT_SIZE),
            target_page_index=start - 1,
        )
        writer.add_annotation(page_number=page_idx, annotation=link)

    with open(output, "wb") as fh:
        writer.write(fh)
    print(f"\nWrote {output}")


if __name__ == "__main__":
    main()
