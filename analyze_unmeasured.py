import sqlite3

# Load current codes
with open('current_codes.txt') as f:
    current_codes = set(line.strip() for line in f)

# Connect to database
db = sqlite3.connect('database/database.db')
db.row_factory = sqlite3.Row
c = db.cursor()

print("=" * 100)
print("DETAILED ANALYSIS: 262 UNMEASURED COMPANIES")
print("=" * 100)

# Get all unique codes in DB
c.execute("SELECT DISTINCT stock_code FROM announcements WHERE stock_code IS NOT NULL AND stock_code != '' ORDER BY stock_code")
db_codes = set(row[0] for row in c.fetchall())
unmeasured = db_codes - current_codes

# Categorize unmeasured companies
print(f"\nTotal unmeasured: {len(unmeasured)}")

# Check for insider filings in ALL categories
c.execute("""
    SELECT DISTINCT stock_code, company_name, category
    FROM announcements
    WHERE stock_code IS NOT NULL AND stock_code != ''
    ORDER BY stock_code
""")

all_announcements = c.fetchall()

# Build mapping
unmeasured_by_type = {
    'insider': [],
    'bonds': [],
    'etf': [],
    'multiple': [],
    'other': []
}

for row in all_announcements:
    code = row[0]
    name = str(row[1]) if row[1] else 'UNKNOWN'
    category = str(row[2]) if row[2] else 'Unknown'
    
    if code not in unmeasured:
        continue
    
    # Categorize
    if 'disclosure' in category.lower() and ('director' in category.lower() or 'shareholder' in category.lower()):
        unmeasured_by_type['insider'].append(code)
    elif 'bond' in name.lower() or 'bond' in code.lower() or 'etf' in name.lower().lower():
        unmeasured_by_type['bonds'].append(code)
    elif 'etf' in name.lower() or 'fund' in name.lower():
        unmeasured_by_type['etf'].append(code)
    elif 'multiple' in name.lower():
        unmeasured_by_type['multiple'].append(code)
    else:
        unmeasured_by_type['other'].append(code)

# Print summary
print(f"\nUnmeasured companies categorized:")
print(f"  - Companies with insider disclosures: {len(set(unmeasured_by_type['insider']))}")
print(f"  - Bonds/debt securities: {len(set(unmeasured_by_type['bonds']))}")
print(f"  - ETFs/Funds: {len(set(unmeasured_by_type['etf']))}")
print(f"  - Multiple/unknown: {len(set(unmeasured_by_type['multiple']))}")
print(f"  - Other companies: {len(set(unmeasured_by_type['other']))}")

# Show insider companies if any
insider_codes = set(unmeasured_by_type['insider'])
if insider_codes:
    print(f"\n" + "=" * 100)
    print(f"UNMEASURED COMPANIES WITH INSIDER DISCLOSURE ACTIVITY")
    print("=" * 100)
    for code in sorted(insider_codes)[:20]:
        c.execute("""
            SELECT company_name, 
                   COUNT(CASE WHEN category LIKE '%disclosure%' THEN 1 END) as insider_count
            FROM announcements 
            WHERE stock_code = ?
            GROUP BY stock_code
        """, (code,))
        row = c.fetchone()
        if row:
            print(f"  {code:<6} | {str(row[0])[:50]:<50} | {row[1]} insider filings")

# Show other legitimate companies
other_codes = set(unmeasured_by_type['other'])
print(f"\n" + "=" * 100)
print(f"UNMEASURED 'OTHER' COMPANIES (Likely legitimate companies to add)")
print("=" * 100)
print(f"Total: {len(other_codes)}")

if other_codes:
    print(f"\nSample of 30 'other' companies:")
    for code in sorted(list(other_codes))[:30]:
        c.execute("""
            SELECT company_name, COUNT(*) as count
            FROM announcements 
            WHERE stock_code = ?
            GROUP BY stock_code
        """, (code,))
        row = c.fetchone()
        if row:
            print(f"  {code:<6} | {str(row[0])[:50]:<50} | {row[1]} announcements")

db.close()
