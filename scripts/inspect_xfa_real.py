"""Inspect real XFA structure from actual PDF."""
import sys
from pathlib import Path
from pypdf import PdfReader
import xml.etree.ElementTree as ET

sys.path.insert(0, '.')

# Check first fixture
pdf_path = Path("tests/fixtures/pdfs/form1_buy.pdf")

if not pdf_path.exists():
    print(f"PDF not found: {pdf_path}")
    sys.exit(1)

reader = PdfReader(str(pdf_path))

print("=" * 100)
print(f"PDF: {pdf_path.name}")
print("=" * 100)

if not hasattr(reader, 'xfa') or not reader.xfa:
    print("No XFA found")
    sys.exit(1)

# Print available keys
print(f"\nXFA keys: {list(reader.xfa.keys())}")

# Try to extract datasets
if 'datasets' in reader.xfa:
    datasets = reader.xfa['datasets']
    if isinstance(datasets, bytes):
        datasets_str = datasets.decode('utf-8', errors='ignore')
    else:
        datasets_str = str(datasets)
    
    print("\n" + "=" * 100)
    print("DATASETS XML (first 5000 chars)")
    print("=" * 100)
    print(datasets_str[:5000])
    
    # Parse and explore structure
    try:
        root = ET.fromstring(datasets_str)
        print("\n" + "=" * 100)
        print("STRUCTURE EXPLORATION")
        print("=" * 100)
        
        # Find all unique tag paths
        paths = set()
        for elem in root.iter():
            # Build path
            path_parts = []
            current = elem
            while current is not None:
                tag = current.tag.split('}')[-1] if '}' in current.tag else current.tag
                path_parts.insert(0, tag)
                # Stop at reasonable depth
                if len(path_parts) > 8:
                    break
                current = None
            path = "/" + "/".join(path_parts[-6:]) if len(path_parts) > 1 else "/" + path_parts[0]
            if path not in paths:
                paths.add(path)
        
        # Show Form1 and Form3 paths
        form1_paths = sorted([p for p in paths if 'Form1' in p or 'SFA289' in p])
        form3_paths = sorted([p for p in paths if 'Form3' in p])
        
        print(f"\nForm1-related paths ({len(form1_paths)}):")
        for p in form1_paths[:20]:
            print(f"  {p}")
        
        if form3_paths:
            print(f"\nForm3-related paths ({len(form3_paths)}):")
            for p in form3_paths[:20]:
                print(f"  {p}")
    except Exception as e:
        print(f"Error parsing: {e}")

# Try to extract template
if 'template' in reader.xfa:
    template = reader.xfa['template']
    if isinstance(template, bytes):
        template_str = template.decode('utf-8', errors='ignore')
    else:
        template_str = str(template)
    
    print("\n" + "=" * 100)
    print("TEMPLATE XML (first 3000 chars - for choice/selection codes)")
    print("=" * 100)
    print(template_str[:3000])
    
    # Look for choice lists
    if '<choicelist' in template_str.lower() or '<choice' in template_str.lower():
        print("\n✓ Found choice/selection lists in template")

