"""Test real XFA extraction."""
import sys
import json
sys.path.insert(0, '.')

from modules.xfa_extractor import XFAExtractor

pdf_path = "tests/fixtures/pdfs/form1_buy.pdf"

result = XFAExtractor.extract_from_pdf(pdf_path)

if result:
    print("=" * 100)
    print("EXTRACTED FROM REAL PDF")
    print("=" * 100)
    print(json.dumps(result, indent=2, default=str))
else:
    print("No XFA data found")

