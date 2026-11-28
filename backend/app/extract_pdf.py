from pathlib import Path
from pypdf import PdfReader
import sys


def main():
    if len(sys.argv) < 3:
        print("Usage: python -m app.extract_pdf <pdf-file> <output-txt>")
        raise SystemExit(1)

    pdf_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])

    reader = PdfReader(pdf_path)

    pages = []

    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        pages.append(f"\n\n===== PAGE {i} =====\n\n{text}")

    output_path.write_text(
        "".join(pages),
        encoding="utf-8"
    )

    print(f"Extracted {len(reader.pages)} pages.")
    print(f"Saved to: {output_path}")


if __name__ == "__main__":
    main()