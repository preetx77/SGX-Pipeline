"""
Backtest insider trading signals against historical price data.

Flow:
1. Verify coverage.csv is fresh (<24h) and from real coverage.py run
2. For each covered stock, fetch director-dealing filings (12 months)
3. Use core.classifier to identify director dealings (same as live pipeline)
4. Extract MARKET_PURCHASE/MARKET_SELL with confidence=98 only
5. Net transactions by (stock, announcement, direction)
6. Get price data and calculate returns
7. Store events - abort if any path contains 'tests/'
"""

import logging
import pandas as pd
import numpy as np
import yfinance as yf
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Tuple
from collections import defaultdict
from bs4 import BeautifulSoup

from config.watchlist_1000 import WATCHLIST
from scraper.client import SGXClient
from core.classifier import classify
from core.event_type import EventType
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator
import argparse
from types import SimpleNamespace as NS


import sys
import json

# Setup dual logging: file + console
log_file = Path("research/run.log")
log_file.parent.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(message)s",
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)


def verify_coverage_file() -> bool:
    """Verify coverage.csv exists, is recent, and from real coverage.py run."""
    csv_path = Path("research/coverage.csv")
    
    if not csv_path.exists():
        logger.error("ERROR: coverage.csv not found. Run: python -m research.coverage")
        return False
    
    # Read and check
    try:
        df = pd.read_csv(csv_path)
        
        # Check has created_at timestamp
        if 'created_at' not in df.columns:
            logger.error("ERROR: coverage.csv missing created_at timestamp (not from real run)")
            return False
        
        # Check timestamp is recent (< 24h)
        created_at = pd.to_datetime(df['created_at'].iloc[0])
        age_hours = (datetime.now() - created_at).total_seconds() / 3600
        
        if age_hours > 24:
            logger.error(f"ERROR: coverage.csv is {age_hours:.1f} hours old (>24h). Re-run coverage.py")
            return False
        
        logger.info(f"✓ coverage.csv verified: {age_hours:.1f} hours old, {len(df)} stocks")
        return True
    
    except Exception as e:
        logger.error(f"ERROR reading coverage.csv: {e}")
        return False


class BacktestEngine:
    """Run backtest on historical insider signals."""
    
    def __init__(self):
        self.extractor = DirectorDealingsExtractor()
        self.generator = InsiderSignalGenerator()
        self.sgx_client = SGXClient(throttle_delay=1.0)
        
        # Cache for price data
        self.price_cache = {}
        self.sti_cache = None
        self.sti_index = None
        
        # Stats
        self.stats = {
            'stocks_attempted': 0,
            'stocks_with_filings': 0,
            'announcements_by_category': defaultdict(int),
            'filings_downloaded': 0,
            'cache_hits': 0,
            'filings_parsed_ok': 0,
            'filings_parse_failed': 0,
            'events_kept': 0,
            'events_dropped': {}
        }
        
        # Diagnostics
        self.diagnostics = []
    
    def get_prices(self, stock_code: str, start_date: datetime, end_date: datetime) -> Optional[pd.DataFrame]:
        """Fetch historical prices for a stock."""
        ticker = f"{stock_code}.SI"
        
        cache_key = f"{ticker}_{start_date.date()}_{end_date.date()}"
        if cache_key in self.price_cache:
            return self.price_cache[cache_key]
        
        try:
            df = yf.download(ticker, start=start_date, end=end_date, progress=False)
            if df is not None and len(df) > 0:
                # Flatten MultiIndex if present, convert index to tz-naive
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                df.index = pd.to_datetime(df.index).tz_localize(None)
                self.price_cache[cache_key] = df
                return df
        except Exception as e:
            logger.debug(f"Failed to fetch prices for {ticker}: {e}")
        
        return None
    
    def get_sti_prices(self, start_date: datetime, end_date: datetime) -> pd.DataFrame:
        """Fetch STI index prices (single download for whole range)."""
        if self.sti_cache is not None:
            return self.sti_cache
        
        try:
            df = yf.download("^STI", start=start_date, end=end_date, progress=False)
            if df is not None and len(df) > 0:
                # Flatten MultiIndex if present, convert index to tz-naive
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                df.index = pd.to_datetime(df.index).tz_localize(None)
                self.sti_cache = df
                # Create trading day index for fast lookups
                self.sti_index = {date: idx for idx, date in enumerate(df.index)}
                return df
        except Exception as e:
            logger.warning(f"Failed to fetch STI: {e}")
        
        return pd.DataFrame()
    
    def get_first_close_after(self, prices_df: pd.DataFrame, 
                              announcement_date: datetime,
                              announcement_time: Optional[str]) -> Tuple[Optional[datetime], Optional[float]]:
        """Get first close AFTER announcement."""
        if prices_df.empty:
            return None, None
        
        skip_same_day = False
        if announcement_time:
            try:
                hour = int(announcement_time.split(':')[0])
                if hour >= 17:
                    skip_same_day = True
            except:
                pass
        
        entry_date = announcement_date
        if skip_same_day:
            entry_date = announcement_date + timedelta(days=1)
        
        for trading_date in prices_df.index:
            if trading_date.date() >= entry_date.date():
                price = prices_df.loc[trading_date, 'Close']
                return trading_date, price
        
        return None, None
    
    def get_returns(self, prices_df: pd.DataFrame, entry_date: datetime,
                    horizons: List[int] = [1, 5, 20]) -> Dict[int, Optional[float]]:
        """Calculate returns at given trading day horizons using index lookup."""
        if prices_df.empty or entry_date not in prices_df.index:
            return {h: None for h in horizons}
        
        entry_price = prices_df.loc[entry_date, 'Close']
        results = {}
        
        try:
            entry_idx = prices_df.index.get_loc(entry_date)
        except KeyError:
            return {h: None for h in horizons}
        
        for horizon in horizons:
            target_idx = entry_idx + horizon
            
            if target_idx >= len(prices_df):
                results[horizon] = None
                continue
            
            target_price = prices_df.iloc[target_idx]['Close']
            ret = (target_price - entry_price) / entry_price
            results[horizon] = ret
        
        return results
    
    def get_sti_returns(self, entry_date: datetime,
                        horizons: List[int]) -> Dict[int, Optional[float]]:
        """Get STI returns at given horizons using pre-built index."""
        if self.sti_cache is None or self.sti_cache.empty:
            return {h: None for h in horizons}
        
        if entry_date not in self.sti_index:
            return {h: None for h in horizons}
        
        entry_idx = self.sti_index[entry_date]
        entry_price = self.sti_cache.iloc[entry_idx]['Close']
        results = {}
        
        for horizon in horizons:
            target_idx = entry_idx + horizon
            if target_idx >= len(self.sti_cache):
                results[horizon] = None
                continue
            
            target_price = self.sti_cache.iloc[target_idx]['Close']
            ret = (target_price - entry_price) / entry_price
            results[horizon] = ret
        
        return results
    
    def fetch_filings(self, stock_code: str, start_date: datetime, 
                     end_date: datetime) -> List[Dict]:
        """
        Fetch director-dealing filings for a stock.
        
        Uses core.classifier (same as live pipeline) to identify director dealings.
        Caches PDFs to research/cache/pdfs/<code>/ so reruns don't re-download.
        """
        filings = []
        cache_dir = Path("research/cache/pdfs") / stock_code
        cache_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # Find the company name from watchlist
            company = next((c for c in WATCHLIST if c.code == stock_code), None)
            if not company:
                logger.debug(f"Stock {stock_code} not in watchlist")
                return filings
            
            company_name = company.name
            
            # Fetch announcements for this company
            for announcement in self.sgx_client.iter_company_announcements(
                company_name=company_name,
                period_start=start_date.strftime('%d/%m/%Y'),
                period_end=end_date.strftime('%d/%m/%Y'),
                page_size=100
            ):
                # Classify announcement using live pipeline classifier
                classification = classify(announcement)
                
                # Track all categories
                self.stats['announcements_by_category'][classification.event_type.value] += 1
                
                # Only process director dealings
                if classification.event_type != EventType.INSIDER:
                    continue
                
                # Try to get the PDF
                try:
                    # Check if already cached
                    pdf_filename = f"{announcement.announcement_id}.pdf"
                    pdf_path = cache_dir / pdf_filename
                    
                    is_cached = pdf_path.exists()
                    
                    if not is_cached:
                        # Download PDF: first parse HTML page to get attachment URL
                        try:
                            # Get the HTML page
                            html_response = self.sgx_client.session.get(
                                announcement.announcement_url,
                                timeout=30
                            )
                            html_response.raise_for_status()
                            
                            # Parse HTML to find PDF attachment link
                            soup = BeautifulSoup(html_response.text, 'html.parser')
                            attachment_links = soup.select("a.announcement-attachment")
                            
                            if not attachment_links:
                                logger.debug(f"No attachments found for {announcement.announcement_id}")
                                self.stats['filings_parse_failed'] += 1
                                continue
                            
                            # Get first PDF attachment
                            pdf_url = None
                            for link in attachment_links:
                                href = link.get("href", "")
                                if href.lower().endswith('.pdf'):
                                    if href.startswith("/"):
                                        pdf_url = "https://links.sgx.com" + href
                                    else:
                                        pdf_url = href
                                    break
                            
                            if not pdf_url:
                                logger.debug(f"No PDF attachment found for {announcement.announcement_id}")
                                self.stats['filings_parse_failed'] += 1
                                continue
                            
                            # Download the actual PDF
                            pdf_response = self.sgx_client.session.get(
                                pdf_url,
                                timeout=30,
                                headers={
                                    "Accept": "application/pdf,*/*",
                                    "Referer": announcement.announcement_url,
                                }
                            )
                            pdf_response.raise_for_status()
                            
                            with open(pdf_path, 'wb') as f:
                                f.write(pdf_response.content)
                            self.stats['filings_downloaded'] += 1
                            
                        except Exception as e:
                            logger.debug(f"Failed to download {announcement.announcement_id}: {e}")
                            self.stats['filings_parse_failed'] += 1
                            continue
                    else:
                        self.stats['cache_hits'] += 1
                    
                    # Validate the file
                    file_size = pdf_path.stat().st_size if pdf_path.exists() else 0
                    first_bytes = b''
                    is_pdf = False
                    
                    if file_size > 0:
                        with open(pdf_path, 'rb') as f:
                            first_bytes = f.read(5)
                            is_pdf = first_bytes.startswith(b'%PDF')
                    
                    if not is_pdf:
                        logger.warning(f"Not a PDF: {pdf_filename} - size:{file_size} first_bytes:{first_bytes[:20]}")
                        self.stats['filings_parse_failed'] += 1
                        # Keep the file for manual inspection
                        continue
                    
                    # Check for XFA forms (pypdf can't extract text from these)
                    has_xfa = False
                    try:
                        import pypdf
                        with open(pdf_path, 'rb') as f:
                            reader = pypdf.PdfReader(f)
                            # Check if XFA form
                            if '/AcroForm' in reader.trailer.get('/Root', {}):
                                acro_form = reader.trailer['/Root']['/AcroForm']
                                has_xfa = '/XFA' in acro_form
                    except:
                        pass
                    
                    self.stats['filings_parsed_ok'] += 1
                    
                    # Parse announcement date/time
                    ann_date = announcement.submission_date or datetime.now()
                    if isinstance(ann_date, str):
                        try:
                            ann_date = datetime.fromisoformat(ann_date.replace('Z', '+00:00')).replace(tzinfo=None)
                        except:
                            ann_date = datetime.now()
                    
                    ann_time = announcement.submission_timestamp or ""
                    
                    filing = {
                        'announcement_id': announcement.announcement_id,
                        'announcement_date': ann_date,
                        'announcement_time': ann_time,
                        'company_name': company_name,
                        'stock_code': stock_code,
                        'title': announcement.title,
                        'pdf_path': str(pdf_path)
                    }
                    filings.append(filing)
                    
                    # Diagnostic record
                    self.diagnostics.append({
                        'announcement_id': announcement.announcement_id,
                        'stock_code': stock_code,
                        'file_size': file_size,
                        'first_5_bytes': first_bytes.hex() if first_bytes else '',
                        'is_pdf': is_pdf,
                        'has_xfa': has_xfa,
                        'is_cached': is_cached
                    })
                
                except Exception as e:
                    logger.debug(f"Error processing {announcement.announcement_id}: {e}")
                    self.stats['filings_parse_failed'] += 1
                    continue
        
        except Exception as e:
            logger.debug(f"Error fetching filings for {stock_code}: {e}")
        
        return filings
    
    def extract_filing_events(self, filing: Dict, stock_code: str) -> List[Dict]:
        """
        Extract MARKET_PURCHASE/MARKET_SELL events from a filing.
        
        ONE event per (stock, announcement, direction), netting all transactions.
        """
        events = []
        transaction_types = []  # Track all transaction types in this filing
        
        try:
            doc = NS(text='', local_path=filing['pdf_path'], filename=Path(filing['pdf_path']).name)
            ann = NS(announcement_id=filing['announcement_id'],
                     company_name=filing['company_name'],
                     stock_code=stock_code)
            
            # Extract dealings
            dealings = self.extractor.extract_all(ann, doc)
            
            # Track transaction types for diagnostics
            for dealing in dealings:
                transaction_types.append(dealing.transaction_type if hasattr(dealing, 'transaction_type') else 'UNKNOWN')
            
            # Update diagnostics with transaction types
            for diag in self.diagnostics:
                if diag['announcement_id'] == filing['announcement_id']:
                    diag['transaction_types'] = ','.join(transaction_types) if transaction_types else 'NO_DEALINGS'
                    break
            
            # Extract dealings
            dealings = self.extractor.extract_all(ann, doc)
            
            # Group by (director, direction)
            by_direction = {'BUY': [], 'SELL': []}
            
            for dealing in dealings:
                signal = self.generator.generate(dealing)
                
                # Only include MARKET_PURCHASE/MARKET_SELL with confidence=98
                if not (signal.signal is True and 
                        signal.confidence == 98.0 and
                        signal.signal_type in ['INSIDER_BUY', 'INSIDER_SELL']):
                    self.stats['events_dropped'][signal.signal_type] = \
                        self.stats['events_dropped'].get(signal.signal_type, 0) + 1
                    continue
                
                direction = 'BUY' if signal.direction == 'BULLISH' else 'SELL'
                by_direction[direction].append({
                    'director_name': dealing.director_name,
                    'shares': dealing.shares or 0,
                    'price': dealing.price or 0,
                    'value': dealing.value or 0,
                    'signal': signal
                })
            
            # Net transactions by direction
            for direction, txns in by_direction.items():
                if not txns:
                    continue
                
                # Sum shares and value
                total_shares = sum(t['shares'] for t in txns)
                total_value = sum(t['value'] for t in txns)
                avg_price = total_value / total_shares if total_shares > 0 else 0
                
                # Use first signal as template
                sig = txns[0]['signal']
                trans_type = 'MARKET_PURCHASE' if direction == 'BUY' else 'MARKET_SELL'
                
                event = {
                    'stock_code': stock_code,
                    'announcement_id': filing['announcement_id'],
                    'announcement_date': filing['announcement_date'].isoformat(),
                    'announcement_time': filing['announcement_time'],
                    'transaction_type': trans_type,
                    'directors': [t['director_name'] for t in txns],
                    'num_directors': len(set(t['director_name'] for t in txns)),
                    'num_transactions': len(txns),
                    'total_shares': total_shares,
                    'avg_price': avg_price,
                    'total_value': total_value,
                    
                    # Will be filled in later
                    'entry_date': None,
                    'entry_price': None,
                    'return_1d': None,
                    'return_5d': None,
                    'return_20d': None,
                    'abnormal_return_1d': None,
                    'abnormal_return_5d': None,
                    'abnormal_return_20d': None
                }
                
                events.append(event)
                self.stats['events_kept'] += 1
        
        except Exception as e:
            logger.debug(f"Error extracting events from filing: {e}")
        
        return events
    
    def run_backtest(self, num_months: int = 12, end_date: datetime = None) -> List[Dict]:
        """Run backtest over historical period."""
        
        # Read coverage
        coverage_path = Path("research/coverage.csv")
        if not coverage_path.exists():
            logger.error("Coverage file not found. Run coverage.py first.")
            return []
        
        df_coverage = pd.read_csv(coverage_path)
        covered_stocks = df_coverage[df_coverage['has_prices'] == True]['code'].tolist()
        
        # Remove STI index
        if '^STI' in covered_stocks:
            covered_stocks.remove('^STI')
        

        # Default end-date = today - 35 days (allows 35+ days for forward returns)
        if end_date is None:
            end_date = datetime.now() - timedelta(days=35)
        
        start_date = end_date - timedelta(days=num_months * 30)
        logger.info(f"Window: {start_date.date()} to {end_date.date()}")
        logger.info(f"End date allows 35+ days for forward returns")

        logger.info(f"Running backtest on {len(covered_stocks)} stocks over {num_months} months")

        events = []
        # Get STI prices (single download for all events)
        logger.info("Fetching STI prices...")
        sti_prices = self.get_sti_prices(start_date, end_date + timedelta(days=50))
        
        # For each stock, fetch filings
        self.stats['stocks_attempted'] = len(covered_stocks)
        
        for i, stock_code in enumerate(covered_stocks, 1):
            if i % 50 == 0:
                logger.info(f"Progress: {i}/{len(covered_stocks)}")
            
            try:
                # Fetch recent filings for this stock
                filings = self.fetch_filings(stock_code, start_date, end_date)
                
                if filings:
                    self.stats['stocks_with_filings'] += 1
                
                # Extract signals
                for filing in filings:
                    # Safety check: abort if any path comes from tests/
                    if 'tests/' in filing['pdf_path']:
                        raise ValueError(f"INTEGRITY ERROR: Event path contains 'tests/': {filing['pdf_path']}")
                    
                    stock_events = self.extract_filing_events(filing, stock_code)
                    events.extend(stock_events)
            
            except Exception as e:
                logger.debug(f"Error processing {stock_code}: {e}")
                continue
        
        # Integrity check: abort if zero INSIDER events found
        insider_count = self.stats['announcements_by_category'].get(EventType.INSIDER.value, 0)
        if insider_count == 0:
            logger.error("INTEGRITY ERROR: Zero INSIDER events found across all stocks")
            logger.error("Check classifier logic or SGX API response")
            return []
        
        # Calculate entry prices and returns
        logger.info(f"Processing {len(events)} events...")
        processed_events = []
        failure_counts = {}
        
        for event in events:
            try:
                # Get prices for this stock
                prices = self.get_prices(
                    event['stock_code'],
                    datetime.fromisoformat(event['announcement_date']) - timedelta(days=5),
                    datetime.fromisoformat(event['announcement_date']) + timedelta(days=50)
                )
                
                if prices is None or prices.empty:
                    self.stats['events_dropped']['no_price_data'] = \
                        self.stats['events_dropped'].get('no_price_data', 0) + 1
                    continue
                
                # Get entry price
                ann_date = datetime.fromisoformat(event['announcement_date'])
                entry_date, entry_price = self.get_first_close_after(prices, ann_date, event['announcement_time'])
                
                if entry_price is None:
                    self.stats['events_dropped']['no_entry_price'] = \
                        self.stats['events_dropped'].get('no_entry_price', 0) + 1
                    continue
                
                event['entry_date'] = entry_date.isoformat() if entry_date else None
                event['entry_price'] = entry_price
                
                # Get returns
                returns = self.get_returns(prices, entry_date, [1, 5, 20])
                event['return_1d'] = returns.get(1)
                event['return_5d'] = returns.get(5)
                event['return_20d'] = returns.get(20)
                
                # Calculate abnormal returns vs STI
                # Missing stock return drops abnormal return (not becomes 0)
                if sti_prices is not None and not sti_prices.empty:
                    sti_returns = self.get_sti_returns(entry_date, [1, 5, 20])
                    
                    # Only compute abnormal if stock return exists
                    if event['return_1d'] is not None and sti_returns[1] is not None:
                        event['abnormal_return_1d'] = event['return_1d'] - sti_returns[1]
                    if event['return_5d'] is not None and sti_returns[5] is not None:
                        event['abnormal_return_5d'] = event['return_5d'] - sti_returns[5]
                    if event['return_20d'] is not None and sti_returns[20] is not None:
                        event['abnormal_return_20d'] = event['return_20d'] - sti_returns[20]
                
                processed_events.append(event)
            
            except Exception as e:
                logger.exception(f"Error processing event {event['stock_code']} {event['announcement_id']}: {e}")
                failure_key = str(type(e).__name__) + ": " + str(e)[:100]
                failure_counts[failure_key] = failure_counts.get(failure_key, 0) + 1
                continue
        
        logger.info(f"Successfully processed {len(processed_events)} events")
        
        if failure_counts:
            logger.info("\nEvent processing failure counts:")
            for failure, count in sorted(failure_counts.items(), key=lambda x: -x[1]):
                logger.info(f"  {count}x {failure}")
        return processed_events


def print_stats(engine: BacktestEngine, events: List[Dict]):
    """Print backtest statistics."""
    print("\n" + "=" * 80)
    print("BACKTEST EXECUTION SUMMARY")
    print("=" * 80)
    print(f"Stocks attempted:        {engine.stats['stocks_attempted']}")
    print(f"Stocks with filings:     {engine.stats['stocks_with_filings']}")
    print(f"Filings downloaded:      {engine.stats['filings_downloaded']}")
    print(f"Cache hits:              {engine.stats['cache_hits']}")
    print(f"Filings parsed OK:       {engine.stats['filings_parsed_ok']}")
    print(f"Filings parse failed:    {engine.stats['filings_parse_failed']}")
    
    total_filings = (engine.stats['filings_downloaded'] + 
                     engine.stats['cache_hits'])
    print(f"Total filings processed: {total_filings}")
    
    print(f"\nAnnouncements by category:")
    for category, count in sorted(engine.stats['announcements_by_category'].items()):
        print(f"  {category:30s}: {count}")
    
    # Transaction type distribution
    print(f"\nTransaction type distribution:")
    txn_types = defaultdict(int)
    for diag in engine.diagnostics:
        types = diag.get('transaction_types', 'NO_DEALINGS')
        for txn_type in types.split(','):
            if txn_type:
                txn_types[txn_type] += 1
    
    for txn_type, count in sorted(txn_types.items(), key=lambda x: -x[1]):
        print(f"  {txn_type:30s}: {count}")
    
    print(f"\nEvents kept:             {engine.stats['events_kept']}")
    print(f"\nEvents dropped by reason:")
    for reason, count in sorted(engine.stats['events_dropped'].items()):
        print(f"  {reason:30s}: {count}")
    print("=" * 80)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Run backtest on insider trading signals')
    
    default_end = (datetime.now() - timedelta(days=35)).strftime('%Y-%m-%d')
    
    parser.add_argument('--months', type=int, default=12, help='Lookback months (default: 12)')
    parser.add_argument('--end-date', type=str, default=default_end,
                       help=f'End date YYYY-MM-DD (default: {default_end})')
    args = parser.parse_args()
    
    end_date = datetime.strptime(args.end_date, '%Y-%m-%d')
    engine = BacktestEngine()
    events = engine.run_backtest(num_months=args.months, end_date=end_date)
    
    # Validation: abort if no trades extracted
    if len(events) == 0:
        logger.error("NO TRADES EXTRACTED - result invalid")
        sys.exit(1)
    
    # Save events
    Path("research").mkdir(exist_ok=True)
    csv_path = Path("research/events.csv")
    
    if events:
        df_events = pd.DataFrame(events)
        df_events.to_csv(csv_path, index=False)
        logger.info(f"Saved {len(events)} events to {csv_path}")
    
    # Save diagnostics
    if engine.diagnostics:
        df_diag = pd.DataFrame(engine.diagnostics)
        diag_path = Path("research/diagnostics.csv")
        df_diag.to_csv(diag_path, index=False)
        logger.info(f"Saved {len(engine.diagnostics)} diagnostic records to {diag_path}")
    
    print_stats(engine, events)
