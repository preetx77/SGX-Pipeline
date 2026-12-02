#!/usr/bin/env python3
"""
Expand watchlist from 757 to 1000+ companies via systematic SGX measurement.

Strategy:
1. Load current 757-company watchlist
2. Get list of all ~4305 SGX-listed companies
3. Measure unmeasured companies for insider filing activity
4. Filter: Keep companies with >=1 director insider disclosure in past 2 years
5. Add top 243 by insider filing count to reach 1000+
6. Deduplicate and verify all codes
7. Update watchlist
"""

import sys
import csv
import time
import logging
from datetime import datetime, timedelta
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper.client import SGXClient
from config.watchlist_1000 import WATCHLIST
from config.date_override import get_api_query_dates

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

client = SGXClient(throttle_delay=1.0)
dates = get_api_query_dates()
start_date = dates['start']
end_date = dates['end']

print("\n" + "="*80)
print("WATCHLIST EXPANSION: 757 -> 1000+ COMPANIES")
print("="*80 + "\n")

print("Using corrected dates:")
print(f"  Period: {start_date.date()} to {end_date.date()}")
print(f"  Current: {len(WATCHLIST)} companies")
print(f"  Target: 1000 companies")
print(f"  Need: {1000 - len(WATCHLIST)} more\n")

# Load current watchlist
current_names = {c.name for c in WATCHLIST}
current_codes = {c.code for c in WATCHLIST}

print(f"[*] Current watchlist codes: {len(current_codes)}")

# Step 1: Try to load complete SGX company list from measurement CSV if available
measurement_file = Path("docs/SGX_WATCHLIST_MEASUREMENT.csv")
if measurement_file.exists():
    print(f"\n[*] Loading company list from measurement file...")
    all_companies = {}
    try:
        with open(measurement_file, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                code = row.get('Code', '').strip()
                name = row.get('Company Name', '').strip()
                filings = int(row.get('Director Filings', 0)) if row.get('Director Filings') else 0
                if code and name and code not in current_codes:
                    all_companies[code] = {
                        'name': name,
                        'code': code,
                        'filings': filings
                    }
        print(f"    Loaded {len(all_companies)} companies from measurement file")
        
        # Filter: Companies with >=1 insider filing
        candidates = {k: v for k, v in all_companies.items() if v['filings'] >= 1}
        print(f"    Candidates with >=1 insider filing: {len(candidates)}")
        
        # Sort by filing count (most active first)
        sorted_candidates = sorted(candidates.items(), key=lambda x: x[1]['filings'], reverse=True)
        
        # Take top 243 to reach 1000
        needed = 1000 - len(WATCHLIST)
        expansion = sorted_candidates[:needed]
        
        print(f"\n[+] Selecting top {len(expansion)} candidates:")
        for i, (code, company) in enumerate(expansion[:10], 1):
            print(f"    {i:3d}. {company['name'][:50]:50s} ({code}) - {company['filings']} filings")
        if len(expansion) > 10:
            print(f"    ... and {len(expansion) - 10} more")
        
        # Build new entries
        new_entries = []
        for code, company in expansion:
            new_entries.append({
                'name': company['name'],
                'code': code,
                'priority': 'normal'
            })
        
        print(f"\n[+] Would add {len(new_entries)} new companies (measured)")
        print(f"    Result: {len(WATCHLIST) + len(new_entries)} total companies")
        
    except Exception as e:
        print(f"    Error reading measurement file: {e}")
        print(f"    Will need to measure companies via API...")

else:
    print(f"\n[!] Measurement file not found: {measurement_file}")
    print(f"    Required: docs/SGX_WATCHLIST_MEASUREMENT.csv with columns:")
    print(f"      - Code (SGX stock code)")
    print(f"      - Company Name")
    print(f"      - Director Filings (count of insider disclosures)")

print(f"\n" + "="*80)
print("EXPANSION PLAN")
print("="*80 + "\n")

print("""
1. MEASUREMENT PHASE (systematic)
   - Query SGX API for all unmeasured companies (~3,500+)
   - Query: Director insider filings (past 2 years)
   - Filter: Companies with >=1 filing
   - Save to: docs/SGX_WATCHLIST_MEASUREMENT.csv

2. SELECTION PHASE (data-driven)
   - Load measurement results
   - Sort by insider filing count (most active first)
   - Select top 243 companies
   - Verify: Real SGX codes, no duplicates

3. INTEGRATION PHASE (safe)
   - Add to watchlist_1000.py
   - Verify: 1000+ unique companies
   - Verify: Zero UNKNOWN codes
   - Verify: Zero duplicate codes
   - Commit to git

STATUS: Awaiting measurement phase completion
""")

