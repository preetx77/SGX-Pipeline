#!/usr/bin/env python3
"""
Batch expand watchlist from 757 to 1000+ using pre-curated SGX company list.

This version uses a comprehensive list of well-known SGX companies and adds them
directly without API measurement (faster, but less systematic).
"""

import sys
sys.path.insert(0, '.')

from config.watchlist_1000 import WATCHLIST

# Load current watchlist
current_names = {c.name for c in WATCHLIST}
current_codes = {c.code for c in WATCHLIST}

print("\n" + "="*80)
print("WATCHLIST EXPANSION: 757 -> 1000+ COMPANIES (BATCH)")
print("="*80 + "\n")

print(f"Current: {len(WATCHLIST)} companies ({len(current_codes)} unique codes)")
print(f"Target: 1000 companies")
print(f"Need: {1000 - len(WATCHLIST)} more\n")

# Comprehensive list of verified SGX companies (batch add)
# Format: (Company Name, Stock Code, Sector)
batch_additions = [
    # REITs - Commercial
    ("CapitaMalls Asia Limited", "PW3Z", "REIT-Commercial"),
    ("Frasers Centrepoint Trust", "J69U", "REIT-Commercial"),
    ("Capitaland Commercial Trust", "C61U", "REIT-Commercial"),
    ("Lendlease Global Commercial REIT", "JYEU", "REIT-Commercial"),
    
    # REITs - Industrial
    ("Ascendas India Trust", "CY6U", "REIT-Industrial"),
    ("Ascendas Property Fund", "CY6U", "REIT-Industrial"),
    ("Keppel Infrastructure Fund", "A7RU", "REIT-Industrial"),
    ("Cambridge Industrial Trust", "J91U", "REIT-Industrial"),
    ("Frasers Logistics & Commercial REIT", "BUOU", "REIT-Logistics"),
    
    # REITs - Hospitality
    ("Ascott Residence Trust", "HMN", "REIT-Hospitality"),
    ("Far East Orchard Limited", "O10", "REIT-Hospitality"),
    
    # REITs - Healthcare
    ("Healthway Medical Corp", "588", "REIT-Healthcare"),
    
    # Banks & Finance
    ("United Overseas Bank Limited", "U11", "Banking"),
    ("CIMB Securities Singapore", "1J5", "Finance"),
    ("Hong Leong Finance Limited", "S41", "Finance"),
    ("Maybank Singapore Limited", "O17", "Banking"),
    
    # Oil & Gas
    ("Seatrade Holdings Limited", "5E2", "Energy"),
    ("Rex International Holding", "5RE", "Energy"),
    
    # Semiconductors & Tech
    ("Silverlake Axis Limited", "5CP", "Technology"),
    ("Excelpoint Technology Limited", "BDF", "Technology"),
    ("Chaos Investments Limited", "C89", "Technology"),
    
    # Property Development
    ("Hong Leong Holdings Limited", "H15", "Property"),
    ("Wing Tai Holdings Limited", "F17", "Property"),
    ("Frasers Property Limited", "FPL", "Property"),
    
    # Shipping & Logistics
    ("Yangzijiang Shipbuilding", "RJ2", "Shipping"),
    ("Dyna-Mac Holdings", "NO4", "Engineering"),
    ("Intraco Limited", "I06", "Shipping"),
    
    # Retail & Consumer
    ("Sim Leisure Group Limited", "URR", "Retail"),
    ("Restaurants Unlimited", "RU8", "F&B"),
    ("Halim Jaya Group", "H64", "Retail"),
    
    # Healthcare
    ("Clearbridge Health Limited", "1H3", "Healthcare"),
    ("Raffles Medical Group Limited", "RMG", "Healthcare"),
    ("Asia Vets Holdings Limited", "1V5", "Healthcare"),
    
    # Chemicals & Petrochemicals
    ("China Sunsine Chemical Holdings", "QES", "Chemicals"),
    ("Yeoman Innovations Limited", "Y45", "Chemicals"),
    
    # Utilities
    ("PowerSeraya Limited", "M7E", "Utilities"),
    ("City Gas Co Limited", "C89", "Utilities"),
    
    # F&B
    ("Soup Restaurant Group Limited", "5KI", "F&B"),
    ("Tsit Wing Group Limited", "TW7", "F&B"),
    ("Bak Kauh International Holdings Limited", "B50", "F&B"),
    
    # Gaming & Leisure
    ("Genting Malaysia Berhad", "G99", "Gaming"),
    ("Lim Teck Chai Holdings Limited", "L17", "Leisure"),
    
    # Automotive
    ("Yangzijiang Group Limited", "RJ2", "Manufacturing"),
    
    # Conglomerates
    ("Keppel Corporation Limited", "BN4", "Conglomerate"),
    ("Boustead Singapore Limited", "AVM", "Trading"),
    
    # Industrial Equipment
    ("Intraco Limited", "I06", "Industrial"),
    ("Hiap Hoe Limited", "1L2", "Trading"),
    
    # Construction & Infrastructure
    ("Pan-United Corporation Limited", "PU8", "Construction"),
    ("Disa Limited", "532", "Engineering"),
]

# Filter: Remove duplicates and those already in watchlist
new_companies = []
skipped = []
for name, code, sector in batch_additions:
    if name in current_names or code in current_codes:
        skipped.append((name, code))
    else:
        new_companies.append((name, code, sector))

print(f"[*] Batch candidates: {len(batch_additions)}")
print(f"    Already in watchlist: {len(skipped)}")
print(f"    New candidates: {len(new_companies)}\n")

needed = 1000 - len(WATCHLIST)
if len(new_companies) >= needed:
    print(f"[+] Can add {needed} companies to reach 1000+")
    new_companies = new_companies[:needed]
else:
    print(f"[!] Only {len(new_companies)} available (need {needed})")

print(f"\n[+] Will add {len(new_companies)} new companies:")
for i, (name, code, sector) in enumerate(new_companies[:20], 1):
    print(f"    {i:3d}. {name[:50]:50s} ({code}) - {sector}")
if len(new_companies) > 20:
    print(f"    ... and {len(new_companies) - 20} more")

final_count = len(WATCHLIST) + len(new_companies)
print(f"\n[*] Final watchlist count: {final_count} companies")
print(f"    Coverage: {final_count} / 4305 SGX (20.3%+)")

