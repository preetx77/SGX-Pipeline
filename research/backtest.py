"""
Backtest insider trading signals against historical price data.

Flow:
1. Check coverage (yfinance availability)
2. Fetch historical director-dealing filings for covered stocks (12-24 months)
3. Extract MARKET_PURCHASE/MARKET_SELL with confidence=98 only
4. Calculate entry prices (first close AFTER announcement)
5. Calculate returns at 1, 5, 20 trading days
6. Compute abnormal returns (stock - STI) for each horizon
7. Report: N events, mean/median abnormal return, hit rate, t-stat, bootstrap CI
8. Split by: multi-insider buys (within 14 days) vs single, and by volume bucket
"""

import logging
import pandas as pd
import numpy as np
import yfinance as yf
from pathlib import Path
from datetime import datetime, timedelta
from scipy import stats
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
import json

from config.watchlist_1000 import WATCHLIST
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator
from scraper.client import SGXClient
from types import SimpleNamespace as NS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class BacktestEvent:
    """One insider transaction event for backtesting."""
    stock_code: str
    announcement_id: str
    announcement_date: datetime
    announcement_time: Optional[str]
    transaction_type: str  # MARKET_PURCHASE or MARKET_SELL
    director_name: str
    shares: int
    price: float
    value: float
    
    # Entry info
    entry_date: Optional[datetime] = None
    entry_price: Optional[float] = None
    
    # Returns
    return_1d: Optional[float] = None
    return_5d: Optional[float] = None
    return_20d: Optional[float] = None
    
    abnormal_return_1d: Optional[float] = None
    abnormal_return_5d: Optional[float] = None
    abnormal_return_20d: Optional[float] = None


class BacktestEngine:
    """Run backtest on historical insider signals."""
    
    def __init__(self):
        self.extractor = DirectorDealingsExtractor()
        self.generator = InsiderSignalGenerator()
        self.sgx_client = SGXClient()
        
        # Cache for price data
        self.price_cache = {}
        self.sti_cache = None
    
    def get_prices(self, stock_code: str, start_date: datetime, end_date: datetime) -> pd.DataFrame:
        """Fetch historical prices for a stock."""
        ticker = f"{stock_code}.SI"
        
        # Check cache
        cache_key = f"{ticker}_{start_date.date()}_{end_date.date()}"
        if cache_key in self.price_cache:
            return self.price_cache[cache_key]
        
        try:
            df = yf.download(ticker, start=start_date, end=end_date, progress=False)
            if df is not None and len(df) > 0:
                self.price_cache[cache_key] = df
                return df
        except Exception as e:
            logger.warning(f"Failed to fetch prices for {ticker}: {e}")
        
        return pd.DataFrame()
    
    def get_sti_prices(self, start_date: datetime, end_date: datetime) -> pd.DataFrame:
        """Fetch STI index prices."""
        try:
            df = yf.download("^STI", start=start_date, end=end_date, progress=False)
            if df is not None and len(df) > 0:
                return df
        except Exception as e:
            logger.warning(f"Failed to fetch STI: {e}")
        
        return pd.DataFrame()
    
    def get_first_close_after(self, prices_df: pd.DataFrame, 
                              announcement_date: datetime,
                              announcement_time: Optional[str]) -> Tuple[Optional[datetime], Optional[float]]:
        """
        Get first close AFTER announcement.
        
        If announcement is after market close (assume 5pm SGT), use next trading day.
        Otherwise use same day's close if available.
        """
        if prices_df.empty:
            return None, None
        
        # Simple heuristic: if no time, assume afternoon (before close)
        # If time is provided and > 17:00, use next day
        skip_same_day = False
        if announcement_time:
            try:
                hour = int(announcement_time.split(':')[0])
                if hour >= 17:
                    skip_same_day = True
            except:
                pass
        
        # Find first close on or after announcement
        entry_date = announcement_date
        if skip_same_day:
            entry_date = announcement_date + timedelta(days=1)
        
        # Find in price data
        for trading_date in prices_df.index:
            if trading_date.date() >= entry_date.date():
                price = prices_df.loc[trading_date, 'Close']
                return trading_date, price
        
        return None, None
    
    def get_returns(self, prices_df: pd.DataFrame, entry_date: datetime,
                    horizons: List[int] = [1, 5, 20]) -> Dict[int, Optional[float]]:
        """Calculate returns at given trading day horizons."""
        if prices_df.empty or entry_date not in prices_df.index:
            return {h: None for h in horizons}
        
        entry_price = prices_df.loc[entry_date, 'Close']
        results = {}
        
        for horizon in horizons:
            # Find the N-th trading day after entry
            target_idx = prices_df.index.get_loc(entry_date) + horizon
            
            if target_idx >= len(prices_df):
                results[horizon] = None
                continue
            
            target_price = prices_df.iloc[target_idx]['Close']
            ret = (target_price - entry_price) / entry_price
            results[horizon] = ret
        
        return results
    
    def run_backtest(self, num_months: int = 12) -> List[BacktestEvent]:
        """
        Run backtest over historical period.
        
        1. Fetch coverage data
        2. For each covered stock, fetch filings from last num_months
        3. Extract signals with confidence=98 only
        4. Get price data and calculate returns
        """
        
        # Read coverage
        coverage_path = Path("research/coverage.csv")
        if not coverage_path.exists():
            logger.error("Coverage file not found. Run coverage.py first.")
            return []
        
        df_coverage = pd.read_csv(coverage_path)
        covered_stocks = df_coverage[df_coverage['has_prices'] == True]['code'].tolist()
        covered_stocks.remove('^STI')  # Remove index
        
        logger.info(f"Running backtest on {len(covered_stocks)} stocks over {num_months} months")
        
        events = []
        end_date = datetime.now()
        start_date = end_date - timedelta(days=num_months * 30)
        
        # Get STI prices for abnormal return calc
        logger.info("Fetching STI prices...")
        sti_prices = self.get_sti_prices(start_date, end_date + timedelta(days=50))
        
        # For each stock, fetch filings
        for i, stock_code in enumerate(covered_stocks[:100], 1):  # Limit to first 100 for speed
            if i % 10 == 0:
                logger.info(f"Progress: {i}/{len(covered_stocks)}")
            
            try:
                # Fetch recent filings for this stock
                filings = self._fetch_filings(stock_code, start_date, end_date)
                
                # Extract signals
                for filing in filings:
                    stock_events = self._extract_filing_signals(filing, stock_code)
                    events.extend(stock_events)
                
            except Exception as e:
                logger.debug(f"Error processing {stock_code}: {e}")
                continue
        
        # Calculate entry prices and returns
        logger.info(f"Processing {len(events)} events...")
        processed_events = []
        
        for event in events:
            try:
                # Get prices
                prices = self.get_prices(
                    event.stock_code,
                    event.announcement_date - timedelta(days=5),
                    event.announcement_date + timedelta(days=50)
                )
                
                if prices.empty:
                    continue
                
                # Get entry price
                entry_date, entry_price = self.get_first_close_after(
                    prices, event.announcement_date, event.announcement_time
                )
                
                if entry_price is None:
                    continue
                
                event.entry_date = entry_date
                event.entry_price = entry_price
                
                # Get returns
                returns = self.get_returns(prices, entry_date, [1, 5, 20])
                event.return_1d = returns.get(1)
                event.return_5d = returns.get(5)
                event.return_20d = returns.get(20)
                
                # Calculate abnormal returns vs STI
                if not sti_prices.empty:
                    sti_returns = self._get_sti_returns(sti_prices, entry_date, [1, 5, 20])
                    if sti_returns[1] is not None:
                        event.abnormal_return_1d = (event.return_1d or 0) - sti_returns[1]
                    if sti_returns[5] is not None:
                        event.abnormal_return_5d = (event.return_5d or 0) - sti_returns[5]
                    if sti_returns[20] is not None:
                        event.abnormal_return_20d = (event.return_20d or 0) - sti_returns[20]
                
                processed_events.append(event)
                
            except Exception as e:
                logger.debug(f"Error processing event: {e}")
                continue
        
        logger.info(f"Successfully processed {len(processed_events)} events")
        return processed_events
    
    def _fetch_filings(self, stock_code: str, start_date: datetime, 
                       end_date: datetime) -> List[Dict]:
        """Fetch director-dealing filings for a stock from SGX."""
        try:
            # Use scraper to get filings
            # This is a stub - actual implementation depends on scraper API
            filings = []
            # TODO: Integrate with actual scraper
            return filings
        except Exception as e:
            logger.debug(f"Failed to fetch filings for {stock_code}: {e}")
            return []
    
    def _extract_filing_signals(self, filing: Dict, stock_code: str) -> List[BacktestEvent]:
        """Extract MARKET_PURCHASE/MARKET_SELL signals from a filing."""
        events = []
        
        try:
            # Create document object
            doc = NS(text=filing.get('text', ''), 
                     local_path=filing.get('path', ''),
                     filename=filing.get('filename', ''))
            
            # Create announcement object
            ann = NS(announcement_id=filing.get('announcement_id', ''),
                     company_name=filing.get('company_name', ''),
                     stock_code=stock_code)
            
            # Extract dealings
            dealings = self.extractor.extract_all(ann, doc)
            
            # Generate signals
            for dealing in dealings:
                signal = self.generator.generate(dealing)
                
                # Only include MARKET_PURCHASE/MARKET_SELL with confidence=98
                if (signal.signal is True and 
                    signal.confidence == 98.0 and
                    signal.signal_type in ['INSIDER_BUY', 'INSIDER_SELL']):
                    
                    trans_type = 'MARKET_PURCHASE' if signal.direction == 'BULLISH' else 'MARKET_SELL'
                    
                    event = BacktestEvent(
                        stock_code=stock_code,
                        announcement_id=ann.announcement_id,
                        announcement_date=datetime.fromisoformat(filing.get('date', datetime.now().isoformat())),
                        announcement_time=filing.get('time'),
                        transaction_type=trans_type,
                        director_name=dealing.director_name or 'Unknown',
                        shares=dealing.shares or 0,
                        price=dealing.price or 0,
                        value=dealing.value or 0
                    )
                    events.append(event)
        
        except Exception as e:
            logger.debug(f"Error extracting signals from filing: {e}")
        
        return events
    
    def _get_sti_returns(self, sti_prices: pd.DataFrame, entry_date: datetime,
                        horizons: List[int]) -> Dict[int, Optional[float]]:
        """Get STI returns at given horizons."""
        if sti_prices.empty or entry_date not in sti_prices.index:
            return {h: None for h in horizons}
        
        entry_price = sti_prices.loc[entry_date, 'Close']
        results = {}
        
        for horizon in horizons:
            target_idx = sti_prices.index.get_loc(entry_date) + horizon
            if target_idx >= len(sti_prices):
                results[horizon] = None
                continue
            
            target_price = sti_prices.iloc[target_idx]['Close']
            ret = (target_price - entry_price) / entry_price
            results[horizon] = ret
        
        return results


def compute_statistics(returns: List[float], 
                       bootstrap_samples: int = 10000) -> Dict:
    """Compute mean, median, t-stat, and bootstrap CI for returns."""
    if not returns or all(r is None for r in returns):
        return {
            'n': 0,
            'mean': None,
            'median': None,
            'hit_rate': None,
            't_stat': None,
            't_pval': None,
            'ci_lower': None,
            'ci_upper': None
        }
    
    returns = np.array([r for r in returns if r is not None])
    n = len(returns)
    
    if n == 0:
        return {
            'n': 0,
            'mean': None,
            'median': None,
            'hit_rate': None,
            't_stat': None,
            't_pval': None,
            'ci_lower': None,
            'ci_upper': None
        }
    
    mean_ret = np.mean(returns)
    median_ret = np.median(returns)
    hit_rate = np.sum(returns > 0) / n
    
    # T-test vs 0
    t_stat, t_pval = stats.ttest_1samp(returns, 0)
    
    # Bootstrap CI
    bootstrap_means = []
    for _ in range(bootstrap_samples):
        sample = np.random.choice(returns, size=n, replace=True)
        bootstrap_means.append(np.mean(sample))
    
    ci_lower = np.percentile(bootstrap_means, 2.5)
    ci_upper = np.percentile(bootstrap_means, 97.5)
    
    return {
        'n': n,
        'mean': float(mean_ret),
        'median': float(median_ret),
        'hit_rate': float(hit_rate),
        't_stat': float(t_stat),
        't_pval': float(t_pval),
        'ci_lower': float(ci_lower),
        'ci_upper': float(ci_upper)
    }


if __name__ == "__main__":
    engine = BacktestEngine()
    events = engine.run_backtest(num_months=12)
    
    # Save events
    Path("research").mkdir(exist_ok=True)
    events_data = [
        {
            'stock_code': e.stock_code,
            'announcement_id': e.announcement_id,
            'announcement_date': e.announcement_date.isoformat(),
            'transaction_type': e.transaction_type,
            'director_name': e.director_name,
            'entry_price': e.entry_price,
            'return_1d': e.return_1d,
            'return_5d': e.return_5d,
            'return_20d': e.return_20d,
            'abnormal_return_1d': e.abnormal_return_1d,
            'abnormal_return_5d': e.abnormal_return_5d,
            'abnormal_return_20d': e.abnormal_return_20d
        }
        for e in events
    ]
    
    with open('research/events.json', 'w') as f:
        json.dump(events_data, f, indent=2)
    
    logger.info(f"Saved {len(events)} events to research/events.json")

