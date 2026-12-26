"""
Fast, resumable backtest for insider trading signals.

Features:
- Date window filtering with early page stop (SGX newest-first)
- Metadata caching per stock (24h TTL)
- Resumable with progress logging
- Per-year quality and category analysis
- Dynamic end-date (today - 35 days) for forward returns
"""
import argparse
import json
import logging
import sys
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

import pandas as pd

from config.watchlist import WATCHLIST
from scraper.client import SGXClient
from models.announcement import Announcement
from core.classifier import classify
from core.event_type import EventType

# Setup dual logging
log_file = Path("research/run.log")
log_file.parent.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


def verify_coverage():
    """Verify coverage.csv exists and is fresh."""
    path = Path("research/coverage.csv")
    if not path.exists():
        logger.error("coverage.csv not found. Run: python -m research.coverage")
        sys.exit(1)
    
    df = pd.read_csv(path)
    age_hours = (datetime.now() - pd.to_datetime(df['created_at'].iloc[0])).total_seconds() / 3600
    if age_hours > 24:
        logger.error(f"coverage.csv is {age_hours:.1f}h old (>24h). Regenerate.")
        sys.exit(1)
    
    logger.info(f"Coverage OK: {age_hours:.1f}h old")
    return df


def get_meta_cache_path(code: str) -> Path:
    """Return metadata cache path."""
    cache_dir = Path("research/cache/meta")
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{code}.json"


def load_meta_cache(code: str):
    """Load metadata cache if fresh (<24h)."""
    path = get_meta_cache_path(code)
    if not path.exists():
        return None
    
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        age_hours = (datetime.now() - datetime.fromisoformat(data['cached_at'])).total_seconds() / 3600
        if age_hours > 24:
            return None
        
        return data['items']
    except:
        return None


def save_meta_cache(code: str, items: list):
    """Save metadata cache."""
    path = get_meta_cache_path(code)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'cached_at': datetime.now().isoformat(), 'code': code, 'items': items}, f, indent=2)
    except:
        pass


def fetch_in_window(client: SGXClient, name: str, code: str, start: datetime, end: datetime):
    """Fetch announcements in date window (cached if available)."""
    cached = load_meta_cache(code)
    if cached:
        filtered = [i for i in cached if start <= datetime.strptime(i['date'], '%Y%m%d') <= end]
        logger.info(f"{code}: {len(filtered)} in window (cached)")
        return filtered
    
    logger.info(f"{code}: fetching from SGX...")
    all_items = []
    
    try:
        for ann in client.iter_company_announcements(name, None, None, max_pages=200):
            date = datetime.strptime(ann.submission_date, '%Y%m%d')
            
            all_items.append({
                'id': ann.announcement_id,
                'date': ann.submission_date,
                'title': ann.title,
                'category': ann.category,
                'url': ann.announcement_url
            })
            
            # Early stop when page is before start_date
            if len(all_items) >= 100 and len(all_items) % 100 == 0:
                page_dates = [datetime.strptime(i['date'], '%Y%m%d') for i in all_items[-100:]]
                if max(page_dates) < start:
                    logger.info(f"{code}: stopping at {len(all_items)} (page before {start.date()})")
                    break
        
        logger.info(f"{code}: fetched {len(all_items)} total")
        save_meta_cache(code, all_items)
        
    except Exception as e:
        logger.error(f"{code}: fetch failed: {e}")
        return []
    
    filtered = [i for i in all_items if start <= datetime.strptime(i['date'], '%Y%m%d') <= end]
    logger.info(f"{code}: {len(filtered)} in window")
    return filtered


def classify_items(code: str, items: list):
    """Classify items and return insider filings with metadata."""
    insider_items = []
    
    for item in items:
        ann = Announcement(
            announcement_id=item['id'],
            ref_id='',
            company_name='',
            stock_code=code,
            isin_code='',
            title=item['title'],
            category=item['category'],
            category_code='',
            subcategory_code='',
            announcement_url=item['url'],
            submission_timestamp=0,
            submission_date=item['date'],
            submitted_by=''
        )
        
        classification = classify(ann)
        if classification.event_type == EventType.INSIDER:
            insider_items.append({
                'code': code,
                'date': item['date'],
                'title': item['title'],
                'category': item['category'],
                'url': item['url']
            })
    
    return insider_items


def analyze_by_year(events: list):
    """Analyze quality and categories by year."""
    by_year = defaultdict(lambda: {'total': 0, 'categories': defaultdict(int), 'examples': []})
    
    for ev in events:
        year = int(ev['date'][:4])
        category = ev['category']
        
        by_year[year]['total'] += 1
        by_year[year]['categories'][category] += 1
        
        if len(by_year[year]['examples']) < 3:
            by_year[year]['examples'].append({
                'code': ev['code'],
                'date': ev['date'],
                'category': category,
                'title': ev['title'][:60]
            })
    
    # Print table
    print("\n" + "="*100)
    print("INSIDER FILINGS BY YEAR AND CATEGORY")
    print("="*100)
    print(f"{'Year':<8} {'Total':<10} {'Top Categories':<80}")
    print("-"*100)
    
    for year in sorted(by_year.keys(), reverse=True):
        stats = by_year[year]
        cats = ', '.join([f"{c}({n})" for c, n in sorted(stats['categories'].items(), key=lambda x: -x[1])[:5]])
        print(f"{year:<8} {stats['total']:<10} {cats:<80}")
    
    print("="*100)
    print("\nEXAMPLES (first 3 per year):\n")
    for year in sorted(by_year.keys(), reverse=True):
        print(f"{year}:")
        for ex in by_year[year]['examples']:
            print(f"  {ex['code']} | {ex['date']} | {ex['category']:<50} | {ex['title']}")
        print()


def main():
    parser = argparse.ArgumentParser(description='Backtest insider signals')
    
    # Default end-date: today - 35 days (allows 35d forward returns)
    default_end = (datetime.now() - timedelta(days=35)).strftime('%Y-%m-%d')
    
    parser.add_argument('--months', type=int, default=12, help='Lookback months')
    parser.add_argument('--stocks', type=int, help='Limit to N stocks')
    parser.add_argument('--small-caps', action='store_true', help='Small/mid caps')
    parser.add_argument('--end-date', type=str, default=default_end, 
                       help=f'End date (default: today-35d = {default_end})')
    args = parser.parse_args()
    
    # Window
    end = datetime.strptime(args.end_date, '%Y-%m-%d')
    start = end - timedelta(days=args.months * 30)
    logger.info(f"Window: {start.date()} to {end.date()} ({args.months} months)")
    logger.info(f"Default end-date allows 35+ days for forward returns\n")
    
    # Coverage
    coverage = verify_coverage()
    stocks = coverage[(coverage['has_prices'] == True) & (coverage['code'] != '^STI')]['code'].tolist()
    
    # Maps
    code_to_name = {c.code: c.name for c in WATCHLIST}
    
    # Filters
    if args.small_caps:
        small = {c.code for c in WATCHLIST if c.priority in ['low', 'normal']}
        stocks = [s for s in stocks if s in small]
    
    if args.stocks:
        stocks = stocks[:args.stocks]
    
    logger.info(f"Processing {len(stocks)} stocks\n")
    
    # Process
    client = SGXClient()
    all_events = []
    total_filings = 0
    
    for i, code in enumerate(stocks, 1):
        logger.info(f"[{i}/{len(stocks)}] {code}")
        
        name = code_to_name.get(code)
        if not name:
            continue
        
        items = fetch_in_window(client, name, code, start, end)
        if not items:
            continue
        
        insider_items = classify_items(code, items)
        
        if insider_items:
            logger.info(f"{code}: {len(insider_items)}/{len(items)} insider")
            
            for item in insider_items:
                total_filings += 1
                all_events.append(item)
                
                if total_filings % 25 == 0:
                    logger.info(f"=== {total_filings} insider filings ===")
    
    # Summary
    logger.info(f"\n{'='*80}")
    logger.info(f"Stocks: {len(stocks)} | Filings: {total_filings} | Stocks with filings: {len(set(e['code'] for e in all_events))}")
    logger.info(f"{'='*80}\n")
    
    if not all_events:
        logger.warning("No insider filings found")
        return
    
    analyze_by_year(all_events)
    
    # Save
    df = pd.DataFrame(all_events)
    output = Path("research/events.csv")
    df.to_csv(output, index=False)
    logger.info(f"Saved {len(df)} to {output}")


if __name__ == '__main__':
    main()
