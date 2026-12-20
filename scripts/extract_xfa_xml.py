"""Extract raw XFA XML from PDFs to analyze actual field names."""

import sys
from pathlib import Path
from pypdf import PdfReader
import re

sys.path.insert(0, '.')

test_pdfs = [
    "data/raw/1A1/unknown/Form 1_James Liew_final.pdf",
    "data/raw/1AZ/unknown/20230515_AAL_Form 1_Chan_Wan_Siew.pdf",
    "data/raw/1AZ/unknown/20250430 - Form 3 - Bain Equity Sdn. Bhd..pdf",
]

for pdf_path in test_pdfs:
    full_path = Path(pdf_path)
    if not full_path.exists():
        print(f"❌ {pdf_path} not found\n")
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
                            
                            # Decode as UTF-8 or Latin-1
                            try:
                                text = data.decode('utf-8', errors='ignore')
                            except:
                                text = data.decode('latin-1', errors='ignore')
                            
                            # Look for form field patterns
                            if 'name=' in text or '<name>' in text or 'Director' in text or 'Transaction' in text:
                                print(f"\n--- Stream {i//2} ---")
                                print(text[:2000])  # First 2000 chars
                                print("...\n")
            else:
                print("No XFA data")
        else:
            print("No AcroForm")
    
    except Exception as e:
        print(f"Error: {e}")

