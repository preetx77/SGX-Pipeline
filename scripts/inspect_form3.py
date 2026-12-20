"""Inspect Form 3 PDF structure."""
import sys
from pathlib import Path
from pypdf import PdfReader
import xml.etree.ElementTree as ET

sys.path.insert(0, '.')

# Check Form 3 fixture
pdf_path = Path("tests/fixtures/pdfs/form3_bain.pdf")

if not pdf_path.exists():
    print(f"PDF not found: {pdf_path}")
    sys.exit(1)

reader = PdfReader(str(pdf_path))

print("=" * 100)
print(f"PDF: {pdf_path.name} (Form 3)")
print("=" * 100)

if not hasattr(reader, 'xfa') or not reader.xfa:
    print("No XFA found")
    sys.exit(1)

# Extract datasets
if 'datasets' in reader.xfa:
    datasets = reader.xfa['datasets']
    if isinstance(datasets, bytes):
        datasets_str = datasets.decode('utf-8', errors='ignore')
    else:
        datasets_str = str(datasets)
    
    print("\n" + "=" * 100)
    print("DATASETS XML (Form 3 structure)")
    print("=" * 100)
    print(datasets_str[:6000])
    
