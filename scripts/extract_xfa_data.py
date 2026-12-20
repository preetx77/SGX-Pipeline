"""Extract XFA datasets (actual form values) from PDFs."""

import sys
from pathlib import Path
from pypdf import PdfReader
import re
import json

sys.path.insert(0, '.')

test_pdfs = [
    "data/raw/1A1/unknown/Form 1_James Liew_final.pdf",
    "data/raw/1AZ/unknown/20230515_AAL_Form 1_Chan_Wan_Siew.pdf",
]

for pdf_path in test_pdfs:
    full_path = Path(pdf_path)
    if not full_path.exists():
        continue
    
    print(f"\n{'='*100}")
    print(f"PDF: {full_path.name}")
    print(f"{'='*100}")
    
    try:
        reader = PdfReader(str(full_path))
        
        if "/AcroForm" in reader.trailer["/Root"]:
            acro = reader.trailer["/Root"]["/AcroForm"]
            
            if "/XFA" in acro:
                xfa = acro["/XFA"]
                
                for i in range(0, len(xfa), 2):
                    if i+1 < len(xfa):
                        stream = xfa[i+1]
                        if hasattr(stream, 'get_data'):
                            data = stream.get_data()
                            
                            try:
                                text = data.decode('utf-8', errors='ignore')
                            except:
                                text = data.decode('latin-1', errors='ignore')
                            
                            # Look for datasets section
                            if '<datasets' in text or '<data' in text:
                                # Extract just the datasets part
                                match = re.search(r'<datasets.*?</datasets>', text, re.DOTALL)
                                if match:
                                    datasets_xml = match.group(0)
                                    # Limit output
                                    if len(datasets_xml) > 3000:
                                        print(f"\n--- Datasets (Stream {i//2}) - First 3000 chars ---")
                                        print(datasets_xml[:3000])
                                        print(f"...[{len(datasets_xml)} total chars]")
                                    else:
                                        print(f"\n--- Datasets (Stream {i//2}) ---")
                                        print(datasets_xml)
                                    
                                    # Extract field names
                                    fields = set(re.findall(r'<(\w+)>', datasets_xml))
                                    print(f"\nField tags found: {sorted(fields)}")
                            
            else:
                print("No XFA data")
        else:
            print("No AcroForm")
    
    except Exception as e:
        print(f"Error: {e}")

