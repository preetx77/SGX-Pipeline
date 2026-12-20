"""Extract choice codes from XFA template."""
import sys
from pathlib import Path
from pypdf import PdfReader
import re
import xml.etree.ElementTree as ET

sys.path.insert(0, '.')

pdf_path = Path("tests/fixtures/pdfs/form1_buy.pdf")
reader = PdfReader(str(pdf_path))

if 'template' not in reader.xfa:
    print("No template found")
    sys.exit(1)

template = reader.xfa['template']
if isinstance(template, bytes):
    template_str = template.decode('utf-8', errors='ignore')
else:
    template_str = str(template)

# Search for choice lists related to "circumstances" or "selection"
print("=" * 100)
print("Searching for choice lists in template...")
print("=" * 100)

# Look for choicelist patterns
matches = re.findall(r'<choicelist[^>]*>.*?</choicelist>', template_str, re.DOTALL)
print(f"\nFound {len(matches)} choice lists")

for i, match in enumerate(matches[:5]):  # Show first 5
    print(f"\n--- Choice List {i+1} ---")
    print(match[:1000])

# Also try parsing as XML
try:
    root = ET.fromstring(template_str)
    
    # Find all choicelist elements
    ns = {'t': 'http://www.xfa.org/schema/xfa-template/2.8/'}
    
    # Try different namespace approaches
    choicelists = root.findall('.//t:choicelist', ns)
    if not choicelists:
        choicelists = root.findall('.//{http://www.xfa.org/schema/xfa-template/2.8/}choicelist')
    if not choicelists:
        choicelists = root.findall('.//{*}choicelist')
    
    print(f"\n\nFound {len(choicelists)} choicelist elements via XML parsing")
    
    for choicelist in choicelists[:5]:
        print(f"\n--- XFA choicelist ---")
        # Print the element
        print(ET.tostring(choicelist, encoding='unicode')[:800])
        
except Exception as e:
    print(f"XML parsing error: {e}")

