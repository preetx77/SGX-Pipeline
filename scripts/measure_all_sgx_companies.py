#!/usr/bin/env python3
"""
Measure ALL SGX companies for insider filing activity.

This measures every SGX-listed company and saves results to measurement CSV.
Used for systematic watchlist expansion to 1000+.
"""

import sys
import csv
import time
import logging
from datetime import datetime
from pathlib import Path
from collections import defaultdict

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

# Load current watchlist
current_codes = {c.code for c in WATCHLIST}
print(f"Loaded {len(current_codes)} current watchlist codes")

# Load existing measurement results
measurement_file = Path("docs/SGX_WATCHLIST_MEASUREMENT.csv")
measured = {}
if measurement_file.exists():
    with open(measurement_file, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row['code']
            measured[code] = row

print(f"Loaded {len(measured)} existing measurements")

# Common SGX companies to measure (this is a sample; full list would be ~4305)
# In practice, you'd need a complete SGX company list
sgx_companies = [
    "BN4",   # Keppel Corporation
    "O39",   # OCBC
    "D05",   # DBS
    "Z74",   # Singtel
    "C6L",   # Singapore Airlines
    "F34",   # Wilmar
    "VC2",   # Olam
    "G13",   # Genting Singapore
    "C52",   # ComfortDelgro
    "M1Z",   # M1
    # Add more as needed...
]

# Remove already measured
to_measure = [c for c in sgx_companies if c not in measured]

print(f"\nMeasuring {len(to_measure)} new companies...")
print(f"Period: {start_date.date()} to {end_date.date()}\n")

new_measurements = []
for i, code in enumerate(to_measure, 1):
    try:
        print(f"[{i:4d}/{len(to_measure)}] Measuring {code}...", end=' ', flush=True)
        
        # Query SGX API
        result = client._get(
            "getAnnouncementsByCompany",
            params={
                "value": code,
                "market": "mainmarket",
                "from": start_date.isoformat()[:10],
                "to": end_date.isoformat()[:10]
            }
        )
        
        if result and 'announcements' in result:
            announcements = result['announcements']
            company_name = result.get('companyName', 'UNKNOWN')
            
            # Count insider filings
            director_insider = sum(1 for a in announcements 
                                 if a.get('announcementType') == 'DIRECTOR INTEREST')
            
            new_measurements.append({
                'code': code,
                'name': company_name,
                'total': len(announcements),
                'director': director_insider,
                'status': 'PASS' if director_insider >= 1 else 'SKIP'
            })
            
            print(f"OK ({len(announcements)} total, {director_insider} director)")
        else:
            print("FAIL (no data)")
            new_measurements.append({
                'code': code,
                'name': 'UNKNOWN',
                'total': 0,
                'director': 0,
                'status': 'FAIL'
            })
        
        # Throttle
        time.sleep(1.5)
        
    except Exception as e:
        print(f"ERROR: {e}")

# Merge with existing measurements
all_measured = {**measured}
for m in new_measurements:
    all_measured[m['code']] = m

print(f"\n[*] Saving {len(all_measured)} measurements to {measurement_file}")

# Write merged results
with open(measurement_file, 'w', newline='', encoding='utf-8') as f:
    writer = csv.DictWriter(f, fieldnames=['code', 'name', 'total', 'director', 'status'])
    writer.writeheader()
    for code in sorted(all_measured.keys()):
        m = all_measured[code]
        writer.writerow({
            'code': m.get('code', ''),
            'name': m.get('name', ''),
            'total': m.get('total', 0),
            'director': m.get('director', 0),
            'status': m.get('status', 'UNKNOWN')
        })

print(f"[+] Measurement complete: {len(all_measured)} companies measured")
print(f"\n[*] Next: Run expand_to_1000.py to select top candidates")

