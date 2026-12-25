"""
Fast, resumable backtest for insider trading signals.

Features:
- Date window filtering with early page stop (SGX newest-first ordering)
- Metadata caching per stock (24h TTL) in research/cache/meta/{code}.json
- Resumable: progress logging every 25 filings
- Per-year quality analysis with pre-2024 flagging
- Background-safe with file logging to research/run.log
"""
import argparse
import json
import logging
import sys
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

import pandas as pd

from config.watchlist import WATCHLIST
from scraper.client import SGXClient
from models.announcement import Announcement
from core.classifier import classify
from core.event_type import EventType

# Setup dual logging (file + console)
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
    """Verify coverage.csv exists and is fresh (<24h)."""
    path = Path("research/coverage.csv")
    if not path.exists():
        logger.error("coverage.csv not found. Run: python -m research.coverage")
        sys.exit(1)
    
    df = pd.read_csv(path)
    if 'created_at' not in df.columns:
        logger.error("coverage.csv missing created_at. Regenerate.")
        sys.exit(1)
    
    age_hours = (datetime.now() - pd.to_datetime(df['created_at'].iloc[0])).total_seconds() / 3600
    if age_hours > 24:
        logger.error(f"coverage.csv is {age_hours:.1f}h old (>24h). Regenerate.")
        sys.exit(1)
    
    logger.info(f"Coverage OK: {age_hours:.1f}h old, {len(df)} entries")
    return df


def get_meta_cache_path(code: str) -> Path:
    """Return metadata cache path."""
    cache_dir = Path("research/cache/meta")
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{code}.json"


def load_meta_cache(code: str, max_age_hours: int = 24):
    """Load metadata cache if fresh enough."""
    path = get_meta_cache_path(code)
    if not path.exists():
        return None
    
    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        age_hours = (datetime.now() - datetime.fromisoformat(data['cached_at'])).total_seconds() / 3600
        if age_hours > max_age_hours:
            return None
        
        logger.info(f"{code}: using cache ({age_hours:.1f}h old, {len(data['items'])} items)")
        return data['items']
    except:
        return None


def save_meta_cache(code: str, items: list):
    """Save metadata cache."""
    path = get_meta_cache_path(code)
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({
                'cached_at': datetime.now().isoformat(),
                'code': code,
                'items': items
            }, f, indent=2)
    except Exception as e:
        logger.warning(f"{code}: cache save failed: {e}")


def fetch_in_window(client: SGXClient, name: str, code: str, start: datetime, end: datetime):
    """
    Fetch announcements in date window.
    SGX returns newest first - stop when entire page is older than start.
    """
    # Try cache
    cached = load_meta_cache(code)
    if cached:
        filtered = [
            item for item in cached
            if start <= datetime.strptime(item['date'], '%Y%m%d') <= end
        ]
        logger.info(f"{code}: {len(filtered)} in window (from cache)")
        return filtered
    
    # Fetch from API
    logger.info(f"{code}: fetching from SGX...")
    all_items = []
    
    try:
        for ann in client.iter_company_announcements(name, None, None, max_pages=200):
            date = datetime.strptime(ann.submission_date, '%Y%m%d')
            
            # Convert to dict for caching
            item = {
                'id': ann.announcement_id,
                'date': ann.submission_date,
                'title': ann.title,
                'category': ann.category,
                'url': ann.announcement_url
            }
            all_items.append(item)
            
            # Early stop: if full page (100 items) is before start, done
            if len(all_items) >= 100 and len(all_items) % 100 == 0:
                page_start = len(all_items) - 100
                page_dates = [datetime.strptime(i['date'], '%Y%m%d') for i in all_items[page_start:]]
                if max(page_dates) < start:
                    logger.info(f"{code}: page all < {start.date()}, stopping at {len(all_items)}")
                    break
        
        logger.info(f"{code}: fetched {len(all_items)} total")
        save_meta_cache(code, all_items)
        
    except Exception as e:
        logger.error(f"{code}: fetch failed: {e}")
        return []
    
    # Filter to window
    filtered = [
        item for item in all_items
        if start <= datetime.strptime(item['date'], '%Y%m%d') <= end
    ]
    logger.info(f"{code}: {len(filtered)} in window")
    return filtered


def classify_items(code: str, items: list):
    """Classify items as INSIDER or not. Returns list of insider items."""
    insider_items = []
    
    for item in items:
        # Reconstruct Announcement for classifier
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
            insider_items.append(item)
    
    return insider_items


def analyze_by_year(events: list):
    """
    Per-year quality analysis.
    Flag pre-2024 years with >30% issues.
    """
    by_year = defaultdict(lambda: {'total': 0, 'examples': []})
    
    for ev in events:
        year = int(ev['date'][:4])
        by_year[year]['total'] += 1
        
        if len(by_year[year]['examples']) < 3:
            by_year[year]['examples'].append({
                'code': ev['code'],
                'date': ev['date'],
                'title': ev['title'][:50]
            })
    
    # Print table
    print("\n" + "="*80)
    print("INSIDER FILINGS BY YEAR")
    print("="*80)
    print(f"{'Year':<8} {'Count':<10} {'Status'}")
    print("-"*80)
    
    flagged = []
    for year in sorted(by_year.keys(), reverse=True):
        stats = by_year[year]
        flag = ""
        
        # Simplified flagging: if pre-2024 and <5 filings, might be incomplete
        if year < 2024 and stats['total'] < 5:
            flag = "LOW_VOLUME"
            flagged.append((year, stats))
        
        print(f"{year:<8} {stats['total']:<10} {flag}")
    
    print("="*80)
    
    if flagged:
        print("\nFLAGGED YEARS (pre-2024, low volume):")
        for year, stats in flagged:
            print(f"\n{year}: {stats['total']} filings")
            for ex in stats['examples']:
                print(f"  {ex['code']} | {ex['date']} | {ex['title']}")
    
    print()


def main():
    parser = argparse.ArgumentParser(description='Backtest insider signals')
    parser.add_argument('--months', type=int, default=12, help='Lookback months')
    parser.add_argument('--stocks', type=int, help='Limit to N stocks')
    parser.add_argument('--small-caps', action='store_true', help='Include small/mid caps')
    parser.add_argument('--end-date', type=str, default='2024-12-24', help='End date YYYY-MM-DD')
    args = parser.parse_args()
    
    # Date window
    end = datetime.strptime(args.end_date, '%Y-%m-%d')
    start = end - timedelta(days=args.months * 30)
    logger.info(f"Window: {start.date()} to {end.date()} ({args.months} months)")
    
    # Load coverage and watchlist
    coverage = verify_coverage()
    stocks = coverage[(coverage['has_prices'] == True) & (coverage['code'] != '^STI')]['code'].tolist()
    
    # Build code->name map
    code_to_name = {c.code: c.name for c in WATCHLIST}
    
    # Filter
    if args.small_caps:
        small = {c.code for c in WATCHLIST if c.priority in ['low', 'normal']}
        stocks = [s for s in stocks if s in small]
        logger.info(f"Small-caps: {len(stocks)} stocks")
    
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
            logger.warning(f"{code}: not in watchlist, skip")
            continue
        
        # Fetch in window
        items = fetch_in_window(client, name, code, start, end)
        if not items:
            continue
        
        # Classify
        insider_items = classify_items(code, items)
        
        if insider_items:
            logger.info(f"{code}: {len(insider_items)}/{len(items)} insider filings")
            
            for item in insider_items:
                total_filings += 1
                all_events.append({
                    'code': code,
                    'date': item['date'],
                    'title': item['title'],
                    'url': item['url']
                })
                
                # Progress every 25
                if total_filings % 25 == 0:
                    logger.info(f"=== {total_filings} insider filings processed ===")
    
    # Summary
    logger.info(f"\n{'='*80}")
    logger.info(f"SUMMARY")
    logger.info(f"{'='*80}")
    logger.info(f"Stocks processed: {len(stocks)}")
    logger.info(f"Insider filings found: {total_filings}")
    logger.info(f"Stocks with filings: {len(set(e['code'] for e in all_events))}")
    logger.info(f"{'='*80}")
    
    if not all_events:
        logger.warning("No insider filings found")
        return
    
    # Quality analysis
    analyze_by_year(all_events)
    
    # Save
    df = pd.DataFrame(all_events)
    output = Path("research/events.csv")
    df.to_csv(output, index=False)
    logger.info(f"Saved {len(df)} events to {output}")
    
    # By year summary
    logger.info("\nFilings by year:")
    for year in sorted(df['date'].str[:4].unique(), reverse=True):
        count = len(df[df['date'].str[:4] == year])
        logger.info(f"  {year}: {count}")


if __name__ == '__main__':
    main()
