import sys
import sqlite3

# Load current codes
with open('current_codes.txt') as f:
    current_codes = set(line.strip() for line in f)

# Connect to database
db = sqlite3.connect('database/database.db')
db.row_factory = sqlite3.Row
c = db.cursor()

# Find companies with insider disclosure that aren't in current watchlist
print("Scanning database for unmeasured companies with insider disclosures...")
print(f"Current watchlist: {len(current_codes)} companies\n")

try:
    c.execute("""
        SELECT DISTINCT stock_code, company_name, COUNT(*) as disclosure_count
        FROM announcements
        WHERE category LIKE '%disclosure%' 
        AND (category LIKE '%director%' OR category LIKE '%substantial shareholder%')
        GROUP BY stock_code, company_name
        ORDER BY disclosure_count DESC
        LIMIT 150
    """)
    
    results = c.fetchall()
    candidates = []
    
    for row in results:
        code = row[0]
        if code not in current_codes:
            candidates.append({
                'code': code,
                'name': row[1],
                'filings': row[2]
            })
    
    print(f"Found {len(candidates)} unmeasured companies with insider disclosure activity:\n")
    print("Top 50 Candidates by Insider Filing Count:")
    print("=" * 90)
    print(f"{'#':<4} {'Code':<6} {'Company Name':<45} {'Insider Filings':<10}")
    print("=" * 90)
    
    for i, cand in enumerate(candidates[:50], 1):
        print(f"{i:<4} {cand['code']:<6} {cand['name'][:44]:<45} {cand['filings']:<10}")
    
    print("=" * 90)
    print(f"\nExpansion Summary:")
    print(f"  Total unmeasured with insider activity: {len(candidates)}")
    print(f"  Top 50 shown above")
    if len(candidates) > 50:
        print(f"  Additional candidates available: {len(candidates) - 50}")
    
except Exception as e:
    print(f"Error: {e}")
    import traceback
    traceback.print_exc()

db.close()
