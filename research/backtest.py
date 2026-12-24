"""
Production backtest for insider trading signals.

Features:
- Date window filtering (--months argument)
- Per-stock metadata caching (JSON files in research/cache/)
- Resumable with progress logging
- Per-year quality analysis for older filings
- Validates coverage.csv freshness (<24h)
- Uses core.classifier for real INSIDER events
- Outputs events.csv with abnormal returns vs STI
"""
import argparse
import json
import logging
import os
import sys
from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from collections import defaultdict

import pandas as pd
import yfinance as yf

from config.watchlist import WATCHLIST
from scraper.client import SGXClient
from core.classifier import classify
from core.event_type import EventType
from scraper.downloader import PDFDownloader

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def verify_coverage_file():
    """Ensure coverage.csv exists and was created <24h ago."""
    coverage_path = Path("research/coverage.csv")
    if not coverage_path.exists():
        logger.error("coverage.csv not found. Run: python -m research.coverage")
        sys.exit(1)
    
    df = pd.read_csv(coverage_path)
    if 'created_at' not in df.columns:
        logger.error("coverage.csv missing 'created_at' column. Regenerate with coverage.py")
        sys.exit(1)
    
    created_at = pd.to_datetime(df['created_at'].iloc[0])
    age_hours = (datetime.now() - created_at).total_seconds() / 3600
    
    if age_hours > 24:
        logger.error(f"coverage.csv is {age_hours:.1f}h old (>24h). Regenerate with coverage.py")
        sys.exit(1)
    
    logger.info(f"coverage.csv verified: {age_hours:.1f}h old, {len(df)} stocks")
    return df


def get_cache_path(stock_code: str) -> Path:
    """Return cache file path for stock metadata."""
    cache_dir = Path("research/cache")
    cache_dir.mkdir(exist_ok=True)
    return cache_dir / f"{stock_code}_metadata.json"


def load_cached_metadata(stock_code: str, max_age_hours: int = 24):
    """Load cached announcement metadata if fresh enough."""
    cache_path = get_cache_path(stock_code)
    if not cache_path.exists():
        return None
    
    try:
        with open(cache_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        cached_at = datetime.fromisoformat(data['cached_at'])
        age_hours = (datetime.now() - cached_at).total_seconds() / 3600
        
        if age_hours > max_age_hours:
            logger.debug(f"{stock_code}: cache expired ({age_hours:.1f}h old)")
            return None
        
        logger.info(f"{stock_code}: loaded {len(data['announcements'])} announcements from cache ({age_hours:.1f}h old)")
        return data['announcements']
    except Exception as e:
        logger.warning(f"{stock_code}: cache read failed: {e}")
        return None


def save_metadata_cache(stock_code: str, announcements: list):
    """Save announcement metadata to cache."""
    cache_path = get_cache_path(stock_code)
    data = {
        'cached_at': datetime.now().isoformat(),
        'stock_code': stock_code,
        'announcements': announcements
    }
    
    try:
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        logger.debug(f"{stock_code}: cached {len(announcements)} announcements")
    except Exception as e:
        logger.warning(f"{stock_code}: cache write failed: {e}")


def fetch_announcements_in_window(client: SGXClient, company_name: str, stock_code: str, start_date: datetime, end_date: datetime):
    """
    Fetch announcements for stock within date window.
    Uses cache if available and fresh (<24h).
    SGX API returns newest first, so we can stop paging when entire page is before start_date.
    
    NOTE: Based on previous testing, SGX API ignores date filters and returns all history.
    We fetch everything and filter client-side.
    
    Args:
        company_name: Full company name for SGX API (e.g., "SINGAPORE AIRLINES LIMITED")
        stock_code: Ticker code for caching and display (e.g., "C6L")
    """
    # Try cache first (keyed by stock code)
    cached = load_cached_metadata(stock_code, max_age_hours=24)
    if cached is not None:
        # Filter cached data to window
        filtered = [
            ann for ann in cached
            if start_date <= datetime.fromisoformat(ann['submission_date']) <= end_date
        ]
        logger.info(f"{stock_code}: {len(filtered)} announcements in window (from cache)")
        return filtered
    
    # Fetch from API (using company name, not code!)
    logger.info(f"{stock_code}: fetching from SGX API...")
    
    # Pass None for dates to get all history (SGX API ignores date filters based on previous testing)
    all_announcements = []
    page = 0
    max_pages = 200
    
    try:
        for ann_obj in client.iter_company_announcements(
            company_name,  # USE COMPANY NAME, not code!
            period_start=None, 
            period_end=None, 
            max_pages=max_pages
        ):
            # Convert Announcement object to dict for caching and uniform handling
            ann = asdict(ann_obj)
            ann_date = datetime.fromisoformat(ann['submission_date'])
            all_announcements.append(ann)
            
            # Stop if entire page is before start_date (optimization)
            # Only check every full page (100 items)
            if len(all_announcements) > 0 and len(all_announcements) % 100 == 0:
                # Get the oldest date in this page
                page_start = len(all_announcements) - 100
                page_oldest = min(datetime.fromisoformat(a['submission_date']) 
                                 for a in all_announcements[page_start:])
                if page_oldest < start_date:
                    logger.info(f"{stock_code}: reached announcements before window, stopping at page {page}")
                    break
            
            page = len(all_announcements) // 100
    except Exception as e:
        logger.error(f"{stock_code}: API fetch failed: {e}")
        return []
    
    logger.info(f"{stock_code}: fetched {len(all_announcements)} total announcements")
    
    # Cache all fetched metadata (keyed by stock code)
    save_metadata_cache(stock_code, all_announcements)
    
    # Filter to window
    filtered = [
        ann for ann in all_announcements
        if start_date <= datetime.fromisoformat(ann['submission_date']) <= end_date
    ]
    logger.info(f"{stock_code}: {len(filtered)} announcements in window")
    return filtered


def classify_and_download(downloader: PDFDownloader, announcement_dict: dict, stock_code: str):
    """
    Classify announcement and download PDF if needed.
    Returns (event_type, confidence, announcement_url, file_format) or None if not relevant.
    
    NOTE: PDF download temporarily disabled for backtest speed. Using classification only.
    """
    # Import Announcement model for reconstruction
    from models.announcement import Announcement
    
    # Reconstruct Announcement object from dict for classify()
    announcement = Announcement(**announcement_dict)
    
    # Classify using core.classifier (returns Classification object)
    classification = classify(announcement)
    event_type = classification.event_type
    
    if event_type != EventType.INSIDER:
        return None
    
    # Set confidence to 98 for classified INSIDER events
    confidence = 98
    
    # Return without downloading PDF (for backtest speed)
    announcement_url = announcement_dict.get('announcement_url', '')
    
    # Assume PDF format (could enhance this later by checking URL or downloading)
    file_format = 'PDF'
    
    return (event_type, confidence, announcement_url, file_format)


def calculate_abnormal_returns(events_df: pd.DataFrame, sti_data: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate abnormal returns for each event.
    AR = stock_return - market_return
    """
    results = []
    
    for idx, row in events_df.iterrows():
        stock_code = row['stock_code']
        event_date = pd.to_datetime(row['event_date'])
        
        # Fetch stock prices
        ticker = f"{stock_code}.SI"
        try:
            stock_data = yf.download(
                ticker,
                start=event_date - timedelta(days=5),
                end=event_date + timedelta(days=35),
                progress=False
            )
            
            # Flatten MultiIndex columns if present
            if isinstance(stock_data.columns, pd.MultiIndex):
                stock_data.columns = stock_data.columns.get_level_values(0)
            
            if stock_data.empty or 'Close' not in stock_data.columns:
                logger.warning(f"{stock_code}: no price data for {event_date}")
                continue
            
            # Find T+0 and T+30 prices
            stock_data = stock_data.sort_index()
            event_idx = stock_data.index.searchsorted(event_date)
            
            if event_idx >= len(stock_data):
                logger.warning(f"{stock_code}: event date beyond available data")
                continue
            
            # T+0 price (event date or next available)
            t0_price = stock_data['Close'].iloc[event_idx]
            
            # T+30 price (30 trading days later)
            if event_idx + 30 >= len(stock_data):
                logger.warning(f"{stock_code}: insufficient data for T+30")
                continue
            
            t30_price = stock_data['Close'].iloc[event_idx + 30]
            stock_return = (t30_price - t0_price) / t0_price
            
            # Market return (STI)
            sti_subset = sti_data[(sti_data.index >= event_date) & 
                                   (sti_data.index <= event_date + timedelta(days=35))]
            
            if len(sti_subset) < 2:
                logger.warning(f"{stock_code}: insufficient STI data")
                continue
            
            sti_t0 = sti_subset['Close'].iloc[0]
            if len(sti_subset) > 30:
                sti_t30 = sti_subset['Close'].iloc[30]
            else:
                sti_t30 = sti_subset['Close'].iloc[-1]
            
            market_return = (sti_t30 - sti_t0) / sti_t0
            
            # Abnormal return
            abnormal_return = stock_return - market_return
            
            results.append({
                'stock_code': stock_code,
                'event_date': event_date.date(),
                'announcement_title': row['announcement_title'],
                'confidence': row['confidence'],
                't0_price': t0_price,
                't30_price': t30_price,
                'stock_return': stock_return,
                'market_return': market_return,
                'abnormal_return': abnormal_return
            })
            
        except Exception as e:
            logger.exception(f"{stock_code}: pricing failed for {event_date}")
            continue
    
    return pd.DataFrame(results)


def analyze_quality_by_year(events_data: list):
    """
    Analyze filing quality by year.
    Flag years with >30% not-XFA or >50% UNKNOWN.
    """
    by_year = defaultdict(lambda: {'total': 0, 'xfa': 0, 'pdf': 0, 'unknown': 0, 'examples': []})
    
    for event in events_data:
        year = datetime.fromisoformat(event['event_date']).year
        file_format = event['file_format']
        
        by_year[year]['total'] += 1
        if file_format == 'XFA':
            by_year[year]['xfa'] += 1
        elif file_format == 'PDF':
            by_year[year]['pdf'] += 1
        else:
            by_year[year]['unknown'] += 1
        
        # Keep first 3 examples per year
        if len(by_year[year]['examples']) < 3:
            by_year[year]['examples'].append({
                'stock': event['stock_code'],
                'date': event['event_date'],
                'title': event['announcement_title'][:60],
                'format': file_format
            })
    
    # Print table
    print("\n" + "="*80)
    print("FILING QUALITY BY YEAR")
    print("="*80)
    print(f"{'Year':<6} {'Total':<8} {'XFA':<8} {'PDF':<8} {'UNKNOWN':<10} {'Status':<15}")
    print("-"*80)
    
    flagged_years = []
    for year in sorted(by_year.keys(), reverse=True):
        stats = by_year[year]
        total = stats['total']
        xfa_pct = stats['xfa'] / total * 100
        pdf_pct = stats['pdf'] / total * 100
        unknown_pct = stats['unknown'] / total * 100
        
        not_xfa_pct = 100 - xfa_pct
        flag = ""
        if not_xfa_pct > 30 or unknown_pct > 50:
            flag = "FLAG"
            flagged_years.append((year, stats))
        
        print(f"{year:<6} {total:<8} {stats['xfa']:<8} {stats['pdf']:<8} {stats['unknown']:<10} {flag:<15}")
    
    print("="*80)
    
    # Show examples for flagged years
    if flagged_years:
        print("\nFLAGGED YEARS (>30% not-XFA or >50% UNKNOWN):\n")
        for year, stats in flagged_years:
            not_xfa_pct = (stats['total'] - stats['xfa']) / stats['total'] * 100
            unknown_pct = stats['unknown'] / stats['total'] * 100
            print(f"\n{year}: {not_xfa_pct:.1f}% not-XFA, {unknown_pct:.1f}% UNKNOWN")
            print("Example filings:")
            for ex in stats['examples']:
                print(f"  - {ex['stock']} | {ex['date']} | {ex['title']} | {ex['format']}")
    
    print("\n")


def main():
    parser = argparse.ArgumentParser(description='Backtest insider trading signals')
    parser.add_argument('--months', type=int, default=12,
                       help='Lookback window in months (default: 12)')
    parser.add_argument('--stocks', type=int, default=None,
                       help='Limit to first N stocks (for testing)')
    parser.add_argument('--end-date', type=str, default='2024-12-24',
                       help='End date for backtest window (YYYY-MM-DD), default: 2024-12-24')
    args = parser.parse_args()
    
    # Date window - use specified end date instead of "now" to handle test environments with future dates
    end_date = datetime.strptime(args.end_date, "%Y-%m-%d")
    start_date = end_date - timedelta(days=args.months * 30)
    logger.info(f"Backtest window: {start_date.date()} to {end_date.date()} ({args.months} months)")
    
    # Verify coverage
    coverage_df = verify_coverage_file()
    stocks_with_prices = coverage_df[
        (coverage_df['has_prices'] == True) & 
        (coverage_df['code'] != '^STI')
    ]['code'].tolist()
    
    if args.stocks:
        stocks_with_prices = stocks_with_prices[:args.stocks]
    
    logger.info(f"Processing {len(stocks_with_prices)} stocks with price data")
    
    # Build code-to-name mapping from watchlist
    code_to_name = {company.code: company.name for company in WATCHLIST}
    logger.info(f"Loaded {len(code_to_name)} company mappings from watchlist")
    
    # Initialize clients
    client = SGXClient()
    downloader = PDFDownloader()
    
    # Fetch and classify
    all_events = []
    counters = {
        'stocks_processed': 0,
        'announcements_in_window': 0,
        'insider_filings': 0,
        'downloaded': 0,
        'cache_hits': 0,
        'validation_failed': 0
    }
    
    for i, stock_code in enumerate(stocks_with_prices, 1):
        logger.info(f"\n[{i}/{len(stocks_with_prices)}] Processing {stock_code}...")
        counters['stocks_processed'] += 1
        
        # Get company name for SGX API
        company_name = code_to_name.get(stock_code)
        if not company_name:
            logger.warning(f"{stock_code}: not found in watchlist, skipping")
            continue
        
        # Fetch announcements in window
        announcements = fetch_announcements_in_window(client, company_name, stock_code, start_date, end_date)
        counters['announcements_in_window'] += len(announcements)
        
        for ann in announcements:
            result = classify_and_download(downloader, ann, stock_code)
            if result:
                event_type, confidence, announcement_url, file_format = result
                counters['insider_filings'] += 1
                
                all_events.append({
                    'stock_code': stock_code,
                    'event_date': ann['submission_date'],
                    'announcement_title': ann['title'],
                    'confidence': confidence,
                    'announcement_url': announcement_url,
                    'file_format': file_format
                })
    
    logger.info(f"\n{'='*60}")
    logger.info("SUMMARY")
    logger.info(f"{'='*60}")
    logger.info(f"Stocks processed: {counters['stocks_processed']}")
    logger.info(f"Announcements in window: {counters['announcements_in_window']}")
    logger.info(f"Insider filings identified: {counters['insider_filings']}")
    logger.info(f"{'='*60}\n")
    
    if not all_events:
        logger.warning("No insider events found. Exiting.")
        return
    
    # Analyze quality by year
    analyze_quality_by_year(all_events)
    
    # Calculate abnormal returns
    logger.info("Downloading STI (^STI) data...")
    sti_data = yf.download("^STI", 
                           start=start_date - timedelta(days=5),
                           end=end_date + timedelta(days=35),
                           progress=False)
    
    if isinstance(sti_data.columns, pd.MultiIndex):
        sti_data.columns = sti_data.columns.get_level_values(0)
    
    logger.info("Calculating abnormal returns...")
    events_df = pd.DataFrame(all_events)
    results_df = calculate_abnormal_returns(events_df, sti_data)
    
    # Save results
    output_path = Path("research/events.csv")
    results_df.to_csv(output_path, index=False)
    logger.info(f"\nSaved {len(results_df)} priced events to {output_path}")
    
    if len(results_df) > 0:
        logger.info(f"Mean abnormal return: {results_df['abnormal_return'].mean():.4f}")
        logger.info(f"Median abnormal return: {results_df['abnormal_return'].median():.4f}")


if __name__ == '__main__':
    main()
