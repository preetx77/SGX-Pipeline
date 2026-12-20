"""Extract from all 10 fixtures and build gold.json."""
import sys
import json
from pathlib import Path
import glob

sys.path.insert(0, '.')

from modules.xfa_extractor import XFAExtractor

pdf_dir = Path("tests/fixtures/pdfs")
pdf_files = sorted(glob.glob(str(pdf_dir / "*.pdf")))

print("=" * 120)
print("EXTRACTING FROM {} PDFs".format(len(pdf_files)))
print("=" * 120)

fixtures = []

for pdf_file in pdf_files:
    filename = Path(pdf_file).name
    print("\n{}:".format(filename))
    
    result = XFAExtractor.extract_from_pdf(pdf_file)
    
    if not result:
        print("  [NO XFA DATA]")
        continue
    
    print("  [FORM] {}".format(result.get('form_type')))
    name = result.get('director_name') or result.get('shareholder_name')
    print("  [NAME] {}".format(name))
    print("  [TXNS] {}".format(len(result.get('transactions', []))))
    
    # Build fixture entry
    fixture = {
        "filename": filename,
        "form_type": result.get('form_type'),
        "director_or_shareholder_name": name,
        "issuer_name": result.get('issuer_name'),
        "notification_date": result.get('notification_date'),
        "transactions": []
    }
    
    # Add first transaction
    if result.get('transactions'):
        trans = result['transactions'][0]
        trans_dict = {
            'trans_seq': trans.trans_seq,
            'date': trans.date,
            'num_shares': trans.num_shares,
            'amt_consideration': trans.amt_consideration,
            'price_per_share': trans.price_per_share,
            'direction': trans.direction,
            'security_type': trans.security_type,
            'holdings_before': trans.holdings_before,
            'holdings_after': trans.holdings_after,
            'circumstances_code': trans.circumstances_code
        }
        fixture['transactions'].append(trans_dict)
        
        print("    TXN A: date={} dir={} shares={} price={} hb={} ha={}".format(
            trans.date, trans.direction, trans.num_shares, trans.price_per_share,
            trans.holdings_before, trans.holdings_after))
    
    fixtures.append(fixture)

# Print summary
print("\n" + "=" * 120)
print("GOLD JSON ({} fixtures)".format(len(fixtures)))
print("=" * 120)

gold = {
    "fixtures": fixtures,
    "extraction_method": "XFA first",
    "note": "Values extracted from real PDF XFA datasets"
}

print(json.dumps(gold, indent=2))

