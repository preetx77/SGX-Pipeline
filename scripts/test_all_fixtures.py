"""Test all fixtures: show extraction results for each PDF."""

import os
from types import SimpleNamespace as NS
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator

fixtures_dir = "tests/fixtures/pdfs"
extractor = DirectorDealingsExtractor()
generator = InsiderSignalGenerator()

# Print header
print(f"{'file':<50} | {'source':<8} | {'type':<20} | {'shares':<10} | {'date':<12} | {'signal':<8} | {'direction':<10}")
print("-" * 150)

# Process each PDF
for pdf_file in sorted(os.listdir(fixtures_dir)):
    if not pdf_file.endswith('.pdf'):
        continue
    
    pdf_path = os.path.join(fixtures_dir, pdf_file)
    
    try:
        ann = NS(announcement_id='t1', company_name='TEST', stock_code='TST')
        doc = NS(text='', local_path=pdf_path, filename=pdf_file)
        
        dealings = extractor.extract_all(ann, doc)
        
        for dealing in dealings:
            signal = generator.generate(dealing)
            
            source = dealing.extraction_source or "text"
            ttype = dealing.transaction_type or "UNKNOWN"
            shares = str(dealing.shares) if dealing.shares else "None"
            date = dealing.dealing_date or "None"
            sig = str(signal.signal) if signal.signal else "False"
            direction = signal.direction or "NEUTRAL"
            
            print(f"{pdf_file:<50} | {source:<8} | {ttype:<20} | {shares:<10} | {date:<12} | {sig:<8} | {direction:<10}")
    
    except Exception as e:
        print(f"{pdf_file:<50} | ERROR: {str(e)[:60]}")

