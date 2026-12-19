#!/Users/sarah/pdf-tools-venv/bin/python
"""
*** MUST REPLACE #! line above with the correct path to your python venv!     ***
*** see below for further information about setup for your python environment ***

Combine PDFs named "<Student name> | <submission filename>.pdf" into one PDF,
stamping the student name (top left) and submission filename (top right) on
every page in 12-pt Helvetica/Arial.

If NOT using homebrew to manage python install:
    Replace #! on line 1 with #!/usr/bin/env python3 
    Setup (once):
        pip3 install pypdf reportlab
    Usage:
        python3 combine_student_pdfs.py /path/to/folder [00_all_students_combined.pdf]

If you ARE using homebrew to manage python install:
    Replace #! on line 1 wiht path to your correct home folder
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
import sys
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONT_SIZE = 12
MARGIN = 36  # points (0.5 inch) from the left, right and top edges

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

    writer = PdfWriter()
    for f in files:
        student, submission = parse_name(f)
        reader = PdfReader(str(f))
        if reader.is_encrypted:
            reader.decrypt("")
        for page in reader.pages:
            w = float(page.mediabox.width)
            h = float(page.mediabox.height)
            new_page = writer.add_page(page)
            new_page.merge_page(make_overlay(w, h, student, submission))
        print(f"Added {f.name} ({len(reader.pages)} pages)")

    with open(output, "wb") as fh:
        writer.write(fh)
    print(f"\nWrote {output}")


if __name__ == "__main__":
    main()
