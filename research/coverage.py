"""
Data coverage check for backtest.

For every stock code in watchlist, test whether daily price data exists via yfinance.
Write coverage.csv with: code, has_prices, first_date, last_date, avg_daily_volume
NEVER writes placeholder values - only records actual yfinance responses.

Usage:
  python -m research.coverage              # Full watchlist (1000+ stocks)
  python -m research.coverage --fast       # Fast mode (5 sample stocks)
  python -m research.coverage --small-caps --limit 150   # 150 small/mid caps
"""

import argparse
import logging
import pandas as pd
import yfinance as yf
from pathlib import Path
from config.watchlist_1000 import WATCHLIST
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# Fast mode sample (should all have data)
FAST_SAMPLE = ['C6L', 'D05', 'O39', 'Z74', 'V03']


def check_sti():
    """Check STI index availability."""
    try:
        sti = yf.download("^STI", period="2y", progress=False)
        if sti is not None and len(sti) > 0:
            # Flatten MultiIndex if present
            if isinstance(sti.columns, pd.MultiIndex):
                sti.columns = sti.columns.get_level_values(0)
            
            logger.info(f"✓ STI: {len(sti)} trading days")
            return {
                'code': '^STI',
                'has_prices': True,
                'first_date': sti.index.min().strftime('%Y-%m-%d'),
                'last_date': sti.index.max().strftime('%Y-%m-%d'),
                'avg_daily_volume': 0,
                'num_days': len(sti)
            }
        else:
            logger.warning("✗ STI: No data returned")
            return {
                'code': '^STI',
                'has_prices': False,
                'first_date': None,
                'last_date': None,
                'avg_daily_volume': 0,
                'num_days': 0
            }
    except Exception as e:
        logger.warning(f"✗ STI: {e}")
        return {
            'code': '^STI',
            'has_prices': False,
            'first_date': None,
            'last_date': None,
            'avg_daily_volume': 0,
            'num_days': 0
        }


def check_stock(code, verbose=True):
    """Check a single stock's price data availability."""
    ticker = f"{code}.SI"
    try:
        df = yf.download(ticker, period="2y", progress=False)
        
        if df is not None and len(df) > 0:
            # Flatten MultiIndex if present
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            
            # Calculate actual volume if available
            avg_vol = int(df['Volume'].mean()) if 'Volume' in df.columns else 0
            
            if verbose:
                logger.info(f"✓ {code}: {len(df)} days, vol={avg_vol}")
            
            return {
                'code': code,
                'has_prices': True,
                'first_date': df.index.min().strftime('%Y-%m-%d'),
                'last_date': df.index.max().strftime('%Y-%m-%d'),
                'avg_daily_volume': avg_vol,
                'num_days': len(df)
            }
        else:
            if verbose:
                logger.info(f"✗ {code}: No data")
            return {
                'code': code,
                'has_prices': False,
                'first_date': None,
                'last_date': None,
                'avg_daily_volume': 0,
                'num_days': 0
            }
    except Exception as e:
        if verbose:
            logger.info(f"✗ {code}: {e}")
        return {
            'code': code,
            'has_prices': False,
            'first_date': None,
            'last_date': None,
            'avg_daily_volume': 0,
            'num_days': 0
        }


def check_coverage(fast=False, small_caps=False, limit=None):
    """
    Check yfinance coverage for stocks.
    
    Args:
        fast: Use 5-stock sample for quick testing
        small_caps: Prioritize low/normal priority stocks (excludes blue chips)
        limit: Maximum number of stocks to check (after filtering)
    """
    results = []
    created_at = datetime.now().isoformat()
    
    # Always check STI first
    sti_result = check_sti()
    sti_result['created_at'] = created_at
    results.append(sti_result)
    
    # Determine stock list
    if fast:
        stocks = FAST_SAMPLE
        logger.info(f"Fast mode: checking {len(stocks)} sample stocks")
    elif small_caps:
        stocks = [c.code for c in WATCHLIST if c.priority in ['low', 'normal']]
        if limit:
            stocks = stocks[:limit]
        logger.info(f"Small-caps mode: checking {len(stocks)} stocks")
    else:
        stocks = [c.code for c in WATCHLIST]
        if limit:
            stocks = stocks[:limit]
        logger.info(f"Full mode: checking {len(stocks)} stocks from watchlist")
    
    # Check each stock
    total = len(stocks)
    for i, code in enumerate(stocks, 1):
        if not fast and i % 100 == 0:
            logger.info(f"Progress: {i}/{total}")
        
        result = check_stock(code, verbose=fast)
        result['created_at'] = created_at
        results.append(result)
    
    # Write results
    df = pd.DataFrame(results)
    Path("research").mkdir(exist_ok=True)
    df.to_csv("research/coverage.csv", index=False)
    
    # Summary
    covered = df[df['has_prices'] == True]
    logger.info(f"\nCoverage: {len(covered)} of {len(df)} ({100*len(covered)/len(df):.0f}%)")
    logger.info(f"Created at: {created_at}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Check yfinance price data coverage')
    parser.add_argument('--fast', action='store_true',
                       help='Fast mode: check only 5 sample stocks')
    parser.add_argument('--small-caps', action='store_true',
                       help='Prioritize small/mid cap stocks (low/normal priority)')
    parser.add_argument('--limit', type=int, default=None,
                       help='Maximum number of stocks to check')
    
    args = parser.parse_args()
    
    check_coverage(fast=args.fast, small_caps=args.small_caps, limit=args.limit)
