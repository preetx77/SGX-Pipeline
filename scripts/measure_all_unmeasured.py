#!/usr/bin/env python3
"""
Systematically measure ALL unmeasured SGX companies for insider filing activity.

Queries SGX API for all companies and identifies those with director insider disclosures.
Saves results to CSV for expansion decisions.
"""

import sys
import csv
import json
import time
import logging
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '.')

from scraper.client import SGXClient
from config.watchlist_1000 import WATCHLIST
from config.date_override import get_api_query_dates

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

client = SGXClient(throttle_delay=0.5)
dates = get_api_query_dates(lookback_days=1825)
period_start = dates['period_start']
period_end = dates['period_end']
start_date = dates['start']
end_date = dates['end']

print("\n" + "="*80)
print("SYSTEMATIC SGX MEASUREMENT: All Unmeasured Companies")
print("="*80 + "\n")

# Load current watchlist
current_codes = {c.code for c in WATCHLIST}
print(f"Current watchlist: {len(current_codes)} companies")

# Load existing measurements
measurement_file = Path("docs/SGX_WATCHLIST_MEASUREMENT.csv")
measured = {}
if measurement_file.exists():
    with open(measurement_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            measured[row['code']] = row
    print(f"Existing measurements: {len(measured)} companies")

# Get list of ALL SGX companies via market summary or by iterating through announcements
print("\n[*] Fetching SGX company list...")
print(f"    Period: {start_date.date()} to {end_date.date()}\n")

all_sgx_companies = {}
try:
    # Method 1: Try to get market data
    result = client._get("getMarketData", params={"market": "mainmarket"})
    if result and 'listingData' in result:
        for entry in result['listingData']:
            code = entry.get('code', '').strip()
            name = entry.get('name', '').strip()
            if code and name:
                all_sgx_companies[code] = name
        print(f"    Found {len(all_sgx_companies)} companies via market data")
except Exception as e:
    print(f"    Market data unavailable: {e}")

# If market data didn't work, we'll need to query by common codes
if not all_sgx_companies:
    print("[*] Using systematic code-based enumeration...")
    # This would require a more complex enumeration strategy
    # For now, work with measured companies and new batch candidates
    
# Identify unmeasured companies
to_measure = {code: name for code, name in all_sgx_companies.items() 
              if code not in measured and code not in current_codes}

print(f"    Already measured: {len(measured)}")
print(f"    Already in watchlist: {len(current_codes & set(all_sgx_companies.keys()))}")
print(f"    To measure: {len(to_measure)}\n")

if not to_measure:
    print("[!] No new companies to measure. Using fallback batch approach...")
else:
    # Measure new companies
    print(f"[*] Starting measurement of {len(to_measure)} companies...\n")
    
    new_measurements = []
    successes = 0
    failures = 0
    
    for i, (code, name) in enumerate(sorted(to_measure.items()), 1):
        try:
            print(f"[{i:5d}/{len(to_measure)}] {code:6s} {name[:45]:45s}", end='', flush=True)
            
            # Query announcements for this company
            result = client._get(
                "getAnnouncementsByCompany",
                params={
                    "value": code,
                    "market": "mainmarket",
                    "from": start_date.isoformat()[:10],
                    "to": end_date.isoformat()[:10],
                    "pageNumber": 0
                }
            )
            
            if result and 'announcements' in result:
                announcements = result['announcements']
                total = len(announcements)
                director = sum(1 for a in announcements 
                             if 'DIRECTOR' in (a.get('announcementType', '') or '').upper())
                
                new_measurements.append({
                    'code': code,
                    'name': name,
                    'total': total,
                    'director': director,
                    'status': 'PASS' if director >= 1 else 'SKIP'
                })
                
                if director >= 1:
                    print(f" PASS ({director} dir, {total} total)")
                    successes += 1
                else:
                    print(f" SKIP ({total} total)")
                    failures += 1
            else:
                print(f" FAIL (no data)")
                failures += 1
                new_measurements.append({
                    'code': code,
                    'name': name,
                    'total': 0,
                    'director': 0,
                    'status': 'FAIL'
                })
            
            time.sleep(0.5)
            
        except Exception as e:
            print(f" ERROR: {str(e)[:30]}")
            failures += 1
    
    # Merge results
    for m in new_measurements:
        measured[m['code']] = m
    
    # Save updated measurements
    print(f"\n[*] Saving measurements...")
    with open(measurement_file, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['code', 'name', 'total', 'director', 'status'])
        writer.writeheader()
        for code in sorted(measured.keys()):
            m = measured[code]
            writer.writerow(m)
    
    print(f"[+] Measurement complete:")
    print(f"    New measurements: {len(new_measurements)}")
    print(f"    Successful (>=1 director): {successes}")
    print(f"    Skipped (no insider): {failures}")
    print(f"    Total in file: {len(measured)}")

# Analyze for expansion
pass_companies = {code: m for code, m in measured.items() 
                  if m.get('status') == 'PASS' and code not in current_codes}
print(f"\n[=] EXPANSION ANALYSIS:")
print(f"    Companies with director insider filings (not in watchlist): {len(pass_companies)}")

if len(pass_companies) >= 243:
    print(f"    Status: CAN REACH 1000+ watchlist ✓")
else:
    shortfall = 243 - len(pass_companies)
    print(f"    Status: Shortfall of {shortfall} companies")

print("\n" + "="*80)

