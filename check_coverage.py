import sqlite3

# Load current codes
with open('current_codes.txt') as f:
    current_codes = set(line.strip() for line in f)

# Connect to database
db = sqlite3.connect('database/database.db')
db.row_factory = sqlite3.Row
c = db.cursor()

print("=" * 100)
print("WATCHLIST COVERAGE ANALYSIS")
print("=" * 100)

# Total unique companies in DB
c.execute("SELECT COUNT(DISTINCT stock_code) FROM announcements WHERE stock_code IS NOT NULL AND stock_code != ''")
total_in_db = c.fetchone()[0]
print(f"\nCompanies in database (from announcements): {total_in_db}")
print(f"Companies in watchlist: {len(current_codes)}")

# Get all unique codes in DB
c.execute("SELECT DISTINCT stock_code FROM announcements WHERE stock_code IS NOT NULL AND stock_code != '' ORDER BY stock_code")
db_codes = set(row[0] for row in c.fetchall())

# Companies in DB but not in watchlist
unmeasured = db_codes - current_codes
in_watchlist = db_codes & current_codes

print(f"Companies in DB AND watchlist: {len(in_watchlist)}")
print(f"Companies in DB but NOT in watchlist: {len(unmeasured)}")

if unmeasured:
    print(f"\nCompanies in database but NOT in current watchlist (sample of 30):")
    print("=" * 100)
    print(f"{'Code':<6} {'Company Name':<50} {'Total Announcements':<20}")
    print("=" * 100)
    
    for code in sorted(list(unmeasured)[:30]):
        if code:  # Skip None
            c.execute("""
                SELECT company_name, COUNT(*) as count FROM announcements 
                WHERE stock_code = ? 
                GROUP BY stock_code
            """, (code,))
            row = c.fetchone()
            if row:
                print(f"{code:<6} {str(row[0])[:49]:<50} {row[1]:<20}")

# Check insider-specific companies
c.execute("""
    SELECT DISTINCT stock_code, company_name 
    FROM announcements
    WHERE stock_code IS NOT NULL AND stock_code != ''
    AND category LIKE '%disclosure%' 
    AND (category LIKE '%director%' OR category LIKE '%substantial%')
    ORDER BY stock_code
""")

insider_companies = set(row[0] for row in c.fetchall())
unmeasured_insider = insider_companies - current_codes
in_watchlist_insider = insider_companies & current_codes

print(f"\n" + "=" * 100)
print(f"INSIDER DISCLOSURE COVERAGE")
print(f"=" * 100)
print(f"Companies with insider disclosures in DB: {len(insider_companies)}")
print(f"Already in watchlist: {len(in_watchlist_insider)}")
print(f"NOT in watchlist: {len(unmeasured_insider)}")

if unmeasured_insider:
    print(f"\nTop 20 unmeasured companies with insider activity (by filing count):")
    print("=" * 100)
    print(f"{'Code':<6} {'Company Name':<50} {'Insider Filings':<20}")
    print("=" * 100)
    
    # Get counts for each
    insider_with_counts = []
    for code in unmeasured_insider:
        c.execute("""
            SELECT company_name, COUNT(*) as count FROM announcements 
            WHERE stock_code = ? AND category LIKE '%disclosure%'
            GROUP BY stock_code
        """, (code,))
        row = c.fetchone()
        if row:
            insider_with_counts.append((code, row[0], row[1]))
    
    # Sort by count descending
    for code, name, count in sorted(insider_with_counts, key=lambda x: x[2], reverse=True)[:20]:
        print(f"{code:<6} {str(name)[:49]:<50} {count:<20}")

db.close()
