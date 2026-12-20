"""
Evaluation script: assess extraction accuracy across fixtures.
Prints per-field accuracy and identifies mismatches.
"""

import json
from pathlib import Path
import sys
import logging

sys.path.insert(0, '.')

from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from models.announcement import Announcement
from models.document import Document

logging.basicConfig(level=logging.WARNING)


def load_fixture_pdf(filename):
    """Load a fixture PDF as a Document."""
    pdf_path = Path(f"tests/fixtures/pdfs/{filename}")
    
    if not pdf_path.exists():
        import glob
        matches = glob.glob(f"tests/fixtures/pdfs/*{filename}*")
        if matches:
            pdf_path = Path(matches[0])
        else:
            return None, None
    
    announcement = Announcement(
        announcement_id="EVAL_" + filename[:20],
        company_name="Test Company",
        stock_code="TST",
        title="Director Dealings",
        category="Disclosure of Interest",
        submission_timestamp=0,
        submission_date="2026-01-01",
        isin_code="SG0000000000",
        ref_id="REF001",
        announcement_url="http://example.com",
        category_code="1",
        subcategory_code="1",
        submitted_by="SGX"
    )
    
    doc = Document(
        attachment_id="ATT_EVAL",
        announcement_id="EVAL_" + filename[:20],
        announcement_title="Director Dealings",
        announcement_category="Disclosure of Interest",
        company_name="Test Company",
        stock_code="TST",
        filename=filename,
        local_path=str(pdf_path),
        text="",
        page_count=1,
        word_count=0,
        document_type="DIRECTOR_DEALINGS"
    )
    
    return announcement, doc


def evaluate():
    """Evaluate extraction on all fixtures."""
    
    # Load gold standard
    gold_file = Path("tests/fixtures/gold.json")
    if not gold_file.exists():
        print("❌ gold.json not found")
        return
    
    with open(gold_file) as f:
        gold_data = json.load(f)
    
    fixtures = gold_data.get('fixtures', [])
    extractor = DirectorDealingsExtractor()
    
    # Tracking
    results = []
    field_matches = {
        'director_name': 0,
        'transaction_type': 0,
        'shares': 0,
        'price': 0,
        'dealing_date': 0
    }
    field_total = {k: 0 for k in field_matches}
    
    print("=" * 120)
    print("EXTRACTION EVALUATION REPORT")
    print("=" * 120)
    print(f"\nEvaluating {len(fixtures)} fixtures...\n")
    
    for fixture in fixtures:
        filename = fixture.get('filename')
        if not filename:
            continue
        
        announcement, doc = load_fixture_pdf(filename)
        if not announcement:
            print(f"⚠️  SKIP {filename}: PDF not found")
            continue
        
        try:
            dealing = extractor.extract(announcement, doc)
            
            result = {
                'filename': filename,
                'extraction_source': dealing.extraction_source,
                'matches': {},
                'mismatches': {}
            }
            
            # Compare each field
            for field in field_matches.keys():
                gold_value = fixture.get(field)
                extracted_value = getattr(dealing, field, None)
                
                # Only check if gold has a non-"verify" value
                if gold_value and gold_value != "verify":
                    field_total[field] += 1
                    
                    if str(gold_value).lower() == str(extracted_value).lower():
                        field_matches[field] += 1
                        result['matches'][field] = extracted_value
                    else:
                        result['mismatches'][field] = {
                            'expected': gold_value,
                            'got': extracted_value
                        }
            
            results.append(result)
            
            # Print per-fixture summary
            status = "✓" if not result['mismatches'] else "✗"
            print(f"{status} {filename} [{dealing.extraction_source}]")
            if result['matches']:
                print(f"    Matches: {list(result['matches'].keys())}")
            if result['mismatches']:
                for field, mismatch in result['mismatches'].items():
                    print(f"    ✗ {field}: expected '{mismatch['expected']}', got '{mismatch['got']}'")
        
        except Exception as e:
            print(f"❌ ERROR {filename}: {e}")
    
    # Print overall accuracy
    print("\n" + "=" * 120)
    print("FIELD-LEVEL ACCURACY")
    print("=" * 120)
    
    for field in field_matches.keys():
        total = field_total[field]
        if total > 0:
            matches = field_matches[field]
            accuracy = (matches / total) * 100
            status = "✓" if accuracy == 100 else "⚠" if accuracy >= 80 else "✗"
            print(f"{status} {field:20s}: {matches:2d}/{total:2d} ({accuracy:5.1f}%)")
        else:
            print(f"  {field:20s}: No fixtures to evaluate")
    
    # Print unmatched fixtures
    print("\n" + "=" * 120)
    print("MISMATCHES")
    print("=" * 120)
    
    unmatched = [r for r in results if r['mismatches']]
    if unmatched:
        for result in unmatched:
            print(f"\n{result['filename']} ({result['extraction_source']}):")
            for field, mismatch in result['mismatches'].items():
                print(f"  {field:20s}: {mismatch['expected']:30s} → {mismatch['got']}")
    else:
        print("✓ All fixtures matched!")
    
    print("\n" + "=" * 120)


if __name__ == "__main__":
    evaluate()
