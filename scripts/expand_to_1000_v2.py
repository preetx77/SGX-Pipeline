#!/usr/bin/env python3
"""
Expand watchlist from 757 to 1000+ companies via systematic measurement.

Measures well-known SGX companies and adds top candidates to reach 1000+.
"""

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, '.')

from scraper.client import SGXClient
from config.date_override import get_api_query_dates
from config.watchlist_1000 import WATCHLIST

client = SGXClient(throttle_delay=1.0)
dates = get_api_query_dates(lookback_days=1825)
period_start = dates['period_start']
period_end = dates['period_end']
start_date = dates['start']
end_date = dates['end']

print("\n" + "="*80)
print("WATCHLIST EXPANSION: 757 -> 1000+ COMPANIES")
print("="*80 + "\n")

print(f"Using corrected dates:")
print(f"  Period: {start_date.date()} to {end_date.date()}")
print(f"  Current: {len(WATCHLIST)} companies")
print(f"  Target: 1000 companies")
print(f"  Need: {1000 - len(WATCHLIST)} more\n")

# Load current watchlist
current_names = {c.name for c in WATCHLIST}
current_codes = {c.code for c in WATCHLIST}

print(f"[*] Current watchlist: {len(current_codes)} unique codes\n")

# Comprehensive list of well-known SGX companies to measure
# This includes REITs, financials, industrials, tech, healthcare, etc.
expansion_candidates = [
    # Banks & Finance
    "United Overseas Bank Limited",
    "CIMB Group Holdings Berhad",
    "DBS Bank Limited",
    "Hong Leong Finance Limited",
    "Keppel Corp Limited",
    
    # REITs (Commercial)
    "CapitaMalls Asia Limited",
    "Frasers Centrepoint Trust",
    "Keppel DC REIT",
    "Keppel REIT",
    
    # REITs (Industrial)
    "Ascendas Reit",
    "Mapletree Industrial Trust",
    "Mapletree Logistics Trust",
    
    # Energy
    "City Gas Co Limited",
    "China Shenghuo Greenergy Limited",
    
    # Healthcare
    "Raffl Healths Trading Pte Ltd",
    "Clearbridge Health Limited",
    
    # Tech
    "CSI Controls Berhad",
    "Silverlake Axis Limited",
    
    # Consumer
    "Restaurants Unlimited Inc",
    "Tsit Wing Group Limited",
    
    # Utilities
    "PowerSeraya Limited",
    "SP AusNet",
    
    # Shipping & Logistics
    "Yangzijiang Shipbuilding Group",
    "China Aviation Supplies Holding Company Limited",
    
    # Property Development
    "Frasers Property Limited",
    "GuocoLand Limited",
    "Hong Leong Holdings Limited",
    
    # Manufacturing
    "Pan-United Corporation Limited",
    "Intraco Limited",
]

# Measure candidates
measured = {
    'pass': [],
    'fail': [],
    'skip': [],
}

print(f"Measuring {len(expansion_candidates)} expansion candidates...\n")

for i, name in enumerate(expansion_candidates, 1):
    # Skip if already in watchlist
    if name in current_names:
        measured['skip'].append(name)
        print(f"[{i:2d}] {name[:50]:50s} SKIP (in watchlist)")
        continue
    
    print(f"[{i:2d}] {name[:50]:50s}", end='', flush=True)
    
    try:
        # Measure
        all_announcements = []
        for ann in client.iter_company_announcements(name, period_start, period_end, page_size=100):
            all_announcements.append(ann)
        
        # Count filings
        director_count = sum(1 for a in all_announcements 
                            if 'FORM 1' in (a.get('title', '') or '').upper())
        
        # Get code
        code = None
        if all_announcements and all_announcements[0].get('stock_code'):
            candidate_code = all_announcements[0].get('stock_code')
            if candidate_code and len(candidate_code) <= 4 and candidate_code not in current_codes:
                code = candidate_code
        
        result = {
            'name': name,
            'code': code or 'UNKNOWN',
            'announcements': len(all_announcements),
            'director_filings': director_count,
            'status': 'PASS' if director_count > 0 else 'FAIL',
        }
        
        if result['status'] == 'PASS':
            measured['pass'].append(result)
            print(f" PASS ({director_count} filings, {code})")
        else:
            measured['fail'].append(result)
            print(f" FAIL ({len(all_announcements)} announcements)")
        
    except Exception as e:
        measured['fail'].append({'name': name, 'error': str(e)})
        print(f" ERROR: {type(e).__name__}")

# Summary
print("\n" + "="*80)
print("\n[=] EXPANSION MEASUREMENT SUMMARY")
print(f"    PASS candidates: {len(measured['pass'])}")
print(f"    FAIL candidates: {len(measured['fail'])}")
print(f"    Already in watchlist: {len(measured['skip'])}")

needed = 1000 - len(WATCHLIST)
available = len(measured['pass'])

print(f"\n[*] EXPANSION PLAN")
print(f"    Need: {needed} more companies")
print(f"    Available PASS: {available}")

if available >= needed:
    print(f"    Status: CAN REACH 1000+ WITH {available - needed} TO SPARE")
    
    # Select top candidates
    top_candidates = sorted(measured['pass'], 
                           key=lambda x: x['director_filings'], 
                           reverse=True)[:needed]
    
    print(f"\n[+] TOP {len(top_candidates)} CANDIDATES FOR EXPANSION:")
    for cand in top_candidates[:20]:
        print(f"    {cand['name'][:50]:50s} ({cand['director_filings']} filings, {cand['code']})")
    if len(top_candidates) > 20:
        print(f"    ... and {len(top_candidates) - 20} more")
    
    print(f"\n[*] Would result in: {len(WATCHLIST) + len(top_candidates)} total companies")
else:
    print(f"    Status: Shortfall of {needed - available} companies")
    print(f"    Need to measure more candidates")

print("\n" + "="*80)

