"""Discover actual XFA field names from real PDFs."""

import sys
from pathlib import Path
from pypdf import PdfReader
import xml.etree.ElementTree as ET

sys.path.insert(0, '.')

# Select 10 diverse PDFs
test_pdfs = [
    "data/raw/1A1/unknown/Form 1_James Liew_final.pdf",
    "data/raw/1AZ/unknown/20230515_AAL_Form 1_Chan_Wan_Siew.pdf",
    "data/raw/1AZ/unknown/20250430 - Form 3 - Bain Equity Sdn. Bhd..pdf",
    "data/raw/5TP/unknown/_Form 1  _Sandra.pdf",
    "data/raw/5UF/unknown/_SL_FORM3_FINAL.pdf",
    "data/raw/1D4/unknown/_Form 1 - 2026-11-29.pdf",
    "data/raw/42H/unknown/_Form 1 - Poh Soon Ching - Final (2).pdf",
    "data/raw/JCO/unknown/_Form 1 - 2026-05-21.pdf",
    "data/raw/H02/unknown/_Form 1 Alicia Yip - Final.pdf",
    "data/raw/C13/unknown/_SL_FORM1_FINAL.pdf",
]

print("=" * 100)
print("XFA FIELD DISCOVERY")
print("=" * 100)

discovered_fields = {}

for pdf_path in test_pdfs:
    full_path = Path(pdf_path)
    if not full_path.exists():
        print(f"\n❌ {pdf_path} - NOT FOUND")
        continue
    
    print(f"\n📄 Processing: {full_path.name}")
    
    try:
        reader = PdfReader(str(full_path))
        
        # Check for XFA data
        if "/AcroForm" in reader.trailer["/Root"]:
            acro = reader.trailer["/Root"]["/AcroForm"]
            
            if "/XFA" in acro:
                print(f"   ✓ XFA data found")
                
                xfa = acro["/XFA"]
                
                # XFA is typically an array of [name1, stream1, name2, stream2, ...]
                for i in range(0, len(xfa), 2):
                    if i+1 < len(xfa):
                        stream = xfa[i+1]
                        if hasattr(stream, 'get_data'):
                            data = stream.get_data()
                            
                            # Try to parse as XML
                            try:
                                root = ET.fromstring(data)
                                
                                # Extract field names from the XML
                                fields = {}
                                for elem in root.iter():
                                    if 'name' in elem.attrib:
                                        fields[elem.tag] = elem.attrib.get('name', '')
                                
                                discovered_fields[full_path.name] = fields
                                
                                # Show sample fields
                                print(f"   XFA elements found: {len(root)} nodes")
                                for tag in list(set([e.tag for e in root.iter()]))[:5]:
                                    print(f"     - {tag}")
                                
                            except Exception as e:
                                print(f"   ! Could not parse XML: {e}")
            else:
                print(f"   ✗ No XFA data in AcroForm")
        else:
            print(f"   ✗ No AcroForm in PDF")
    
    except Exception as e:
        print(f"   ❌ Error: {e}")

print("\n" + "=" * 100)
print(f"Summary: Found XFA in {len(discovered_fields)} out of {len(test_pdfs)} PDFs")
print("=" * 100)

