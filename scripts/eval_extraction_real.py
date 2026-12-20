"""Evaluation script: accuracy per field against gold standard."""

import json
import sys
from pathlib import Path

sys.path.insert(0, '.')

from modules.xfa_extractor import XFAExtractor

def evaluate():
    """Evaluate extraction accuracy."""
    
    gold_file = Path("tests/fixtures/gold.json")
    with open(gold_file) as f:
        gold_data = json.load(f)
    
    fixtures = gold_data.get('fixtures', [])
    
    # Fields to evaluate
    fields = ['direction', 'shares', 'price_per_share', 'transaction_date', 'director_name', 'holdings_before', 'holdings_after']
    
    # Initialize tracking
    field_matches = {f: 0 for f in fields}
    field_totals = {f: 0 for f in fields}
    mismatches = []
    no_data = []
    
    print("=" * 120)
    print("XFA EXTRACTION EVALUATION")
    print("=" * 120)
    
    for fixture in fixtures:
        filename = fixture.get('filename')
        pdf_path = Path(f"tests/fixtures/pdfs/{filename}")
        
        # Check if has NO_XFA_DATA
        if fixture.get('status') == 'NO_XFA_DATA':
            print(f"\n[NO_DATA] {filename}")
            no_data.append(filename)
            continue
        
        if not pdf_path.exists():
            print(f"\n[SKIP] {filename} - file not found")
            continue
        
        print(f"\n[EVAL] {filename}")
        
        result = XFAExtractor.extract_from_pdf(str(pdf_path))
        
        if not result or not result.get('transactions'):
            print(f"  ERROR: No transactions extracted")
            continue
        
        trans = result['transactions'][0]
        
        # Test each field
        fixture_has_fields = False
        
        for field in fields:
            # Skip if fixture has no value for this field
            if field not in fixture:
                continue
            
            fixture_has_fields = True
            gold_value = fixture.get(field)
            
            # Map field names
            if field == 'transaction_date':
                extracted_value = trans.date
            elif field == 'shares':
                extracted_value = trans.num_shares
            elif field == 'price_per_share':
                extracted_value = trans.price_per_share
            elif field == 'director_name':
                extracted_value = result.get('director_name')
            elif field == 'holdings_before':
                extracted_value = trans.holdings_before
            elif field == 'holdings_after':
                extracted_value = trans.holdings_after
            elif field == 'direction':
                extracted_value = trans.direction
            else:
                continue
            
            field_totals[field] += 1
            
            # Compare (handle None, numeric precision)
            match = False
            if gold_value is None and extracted_value is None:
                match = True
            elif gold_value is not None and extracted_value is not None:
                if isinstance(gold_value, float):
                    match = abs(gold_value - extracted_value) < 0.01
                else:
                    match = str(gold_value) == str(extracted_value)
            
            if match:
                field_matches[field] += 1
                print(f"  [OK] {field:20s}: {extracted_value}")
            else:
                print(f"  [XX] {field:20s}: expected {gold_value}, got {extracted_value}")
                mismatches.append({
                    'file': filename,
                    'field': field,
                    'expected': gold_value,
                    'got': extracted_value
                })
        
        if not fixture_has_fields:
            print(f"  WARNING: No testable fields in gold data for this fixture")
    
    # Print summary
    print("\n" + "=" * 120)
    print("FIELD-LEVEL ACCURACY")
    print("=" * 120)
    
    total_fields_tested = sum(field_totals.values())
    total_fields_matched = sum(field_matches.values())
    
    if total_fields_tested == 0:
        print("ERROR: No fixtures with comparable data found")
        return 1
    
    for field in fields:
        total = field_totals[field]
        if total > 0:
            matches = field_matches[field]
            accuracy = (matches / total) * 100
            status = "PASS" if accuracy == 100 else "PARTIAL" if accuracy >= 50 else "FAIL"
            print(f"[{status:7s}] {field:20s}: {matches:2d}/{total:2d} ({accuracy:6.1f}%)")
    
    # Overall
    overall_accuracy = (total_fields_matched / total_fields_tested) * 100
    print(f"\nOverall accuracy: {total_fields_matched}/{total_fields_tested} ({overall_accuracy:.1f}%)")
    
    # Mismatches detail
    if mismatches:
        print("\n" + "=" * 120)
        print(f"MISMATCHES ({len(mismatches)} total)")
        print("=" * 120)
        for m in mismatches:
            print(f"{m['file']} - {m['field']}: {m['expected']} -> {m['got']}")
    
    # No XFA data
    if no_data:
        print("\n" + "=" * 120)
        print(f"PDFs WITH NO XFA DATA ({len(no_data)} total)")
        print("=" * 120)
        for f in no_data:
            print(f"  {f}")
    
    print("\n" + "=" * 120)
    
    # Fail if no fields tested
    if total_fields_tested == 0:
        print("FAIL: No fixtures with comparable data")
        return 1
    
    return 0

if __name__ == "__main__":
    sys.exit(evaluate())
