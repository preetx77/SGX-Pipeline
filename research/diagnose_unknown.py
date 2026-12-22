"""
Diagnose all UNKNOWN transaction type filings.
"""

import pandas as pd
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, '.')
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor

# Read diagnostics to find UNKNOWN filings
df_diag = pd.read_csv('research/diagnostics.csv')
unknown_filings = []

for idx, row in df_diag.iterrows():
    types = row['transaction_types']
    if pd.isna(types) or not types:
        continue
    if 'UNKNOWN' in types:
        unknown_filings.append({
            'stock_code': row['stock_code'],
            'announcement_id': row['announcement_id'],
            'has_xfa': row['has_xfa']
        })

print(f"Found {len(unknown_filings)} filings with UNKNOWN transactions")

# Extract all dealings and diagnose
extractor = DirectorDealingsExtractor()
records = []

for filing in unknown_filings:
    pdf_path = f"research/cache/pdfs/{filing['stock_code']}/{filing['announcement_id']}.pdf"
    
    if not Path(pdf_path).exists():
        continue
    
    doc = NS(text='', local_path=pdf_path, filename=f"{filing['announcement_id']}.pdf")
    ann = NS(
        announcement_id=filing['announcement_id'],
        company_name='',
        stock_code=filing['stock_code']
    )
    
    try:
        dealings = extractor.extract_all(ann, doc)
        
        for dealing in dealings:
            # Only process UNKNOWN transaction types
            if dealing.transaction_type != 'UNKNOWN':
                continue
            
            # Determine unknown reason
            reason = 'OTHER'
            explanation = ''
            
            # Extract fields from DirectorDealing
            circumstances_code = ''  # Not available in model
            circumstances_others = (dealing.circumstances_others or '')[:60]
            num_shares_raw = str(dealing.shares) if dealing.shares else ''
            amt_consideration_raw = str(dealing.value) if dealing.value else ''
            
            holdings_before_tot = ''
            holdings_after_tot = ''
            holdings_before_di = str(dealing.direct_interest_before) if dealing.direct_interest_before else ''
            holdings_after_di = str(dealing.direct_interest_after) if dealing.direct_interest_after else ''
            holdings_before_de = str(dealing.deemed_interest_before) if dealing.deemed_interest_before else ''
            holdings_after_de = str(dealing.deemed_interest_after) if dealing.deemed_interest_after else ''
            
            form_type = 'unknown'
            trans_seq = dealing.trans_seq or ''
            security_types = ''
            
            # Compute direction from holdings change
            direction = 'NONE'
            if holdings_before_di and holdings_after_di:
                try:
                    before = int(holdings_before_di)
                    after = int(holdings_after_di)
                    if after > before:
                        direction = 'BULLISH'
                    elif after < before:
                        direction = 'BEARISH'
                except:
                    pass
            
            # Determine reason
            # Check for share award keywords
            circumstances_lower = circumstances_others.lower()
            if any(kw in circumstances_lower for kw in ['share plan', 'restricted share', 'share award', 'rsu', 'grant', 'vesting']):
                reason = 'NON_TRADE_CODE'
                explanation = 'Share award/RSU in circumstances'
            
            # NO_HOLDINGS_CHANGE
            elif (holdings_before_di and holdings_after_di and 
                  holdings_before_di == holdings_after_di):
                reason = 'NO_HOLDINGS_CHANGE'
            
            # HOLDINGS_MISSING (only deemed interest, no direct)
            elif (not holdings_before_di and not holdings_after_di and
                  (holdings_before_de or holdings_after_de)):
                reason = 'HOLDINGS_MISSING'
                explanation = 'Only deemed interest populated'
            
            # NO_TRANSACTION_DATA
            elif not num_shares_raw:
                reason = 'NO_TRANSACTION_DATA'
            
            # NOT_XFA_TEXT_FALLBACK
            elif dealing.extraction_source != 'xfa':
                reason = 'NOT_XFA_TEXT_FALLBACK'
            
            # CODE_DIRECTION_MISMATCH (has shares but direction is NONE)
            elif direction == 'NONE' and num_shares_raw:
                reason = 'CODE_DIRECTION_MISMATCH'
                explanation = 'Has shares but no direction'
            
            records.append({
                'file': f"{filing['stock_code']}/{filing['announcement_id']}.pdf",
                'announcement_id': filing['announcement_id'],
                'form_type': form_type,
                'has_xfa': filing['has_xfa'],
                'trans_seq': trans_seq,
                'circumstances_code': circumstances_code,
                'circumstances_others': circumstances_others,
                'numShares_raw': num_shares_raw,
                'amtConsideration_raw': amt_consideration_raw,
                'holdings_before_tot': holdings_before_tot,
                'holdings_after_tot': holdings_after_tot,
                'holdings_before_di': holdings_before_di,
                'holdings_after_di': holdings_after_di,
                'holdings_before_de': holdings_before_de,
                'holdings_after_de': holdings_after_de,
                'security_types_present': security_types,
                'direction': direction,
                'transaction_type': dealing.transaction_type,
                'unknown_reason': reason,
                'explanation': explanation
            })
    
    except Exception as e:
        records.append({
            'file': f"{filing['stock_code']}/{filing['announcement_id']}.pdf",
            'announcement_id': filing['announcement_id'],
            'form_type': '',
            'has_xfa': filing['has_xfa'],
            'trans_seq': '',
            'circumstances_code': '',
            'circumstances_others': '',
            'numShares_raw': '',
            'amtConsideration_raw': '',
            'holdings_before_tot': '',
            'holdings_after_tot': '',
            'holdings_before_di': '',
            'holdings_after_di': '',
            'holdings_before_de': '',
            'holdings_after_de': '',
            'security_types_present': '',
            'direction': '',
            'transaction_type': 'UNKNOWN',
            'unknown_reason': 'PARSE_ERROR',
            'explanation': str(e)[:60]
        })

# Save report
df = pd.DataFrame(records)
df.to_csv('research/unknown_report.csv', index=False)
print(f"\nSaved {len(records)} UNKNOWN dealings to research/unknown_report.csv")

# Print bucket counts
print("\nUNKNOWN Reason Distribution:")
print("=" * 60)
reason_counts = df['unknown_reason'].value_counts()
for reason, count in reason_counts.items():
    pct = 100 * count / len(df)
    print(f"{reason:30s}: {count:3d} ({pct:5.1f}%)")

print("\n" + "=" * 60)
print("Examples for each bucket (first 2):")
print("=" * 60)

for reason in reason_counts.index:
    examples = df[df['unknown_reason'] == reason].head(2)
    print(f"\n{reason}:")
    for idx, row in examples.iterrows():
        print(f"  File: {row['file']}")
        print(f"    Form: {row['form_type']}, Code: {row['circumstances_code']}, Direction: {row['direction']}")
        print(f"    NumShares: {row['numShares_raw']}, Holdings tot: {row['holdings_before_tot']} -> {row['holdings_after_tot']}")
        print(f"    Holdings di: {row['holdings_before_di']} -> {row['holdings_after_di']}")
        print(f"    Holdings de: {row['holdings_before_de']} -> {row['holdings_after_de']}")
        if row['explanation']:
            print(f"    Note: {row['explanation']}")
