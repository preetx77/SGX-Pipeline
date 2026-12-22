"""
Data coverage check for backtest.

For every stock code in watchlist, test whether daily price data exists via yfinance.
Write coverage.csv with: code, has_prices, first_date, last_date, avg_daily_volume
"""

import logging
import pandas as pd
import yfinance as yf
from pathlib import Path
from config.watchlist_1000 import WATCHLIST
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def check_price_coverage():
    """Check yfinance coverage for all watchlist stocks."""
    
    results = []
    total = len(WATCHLIST)
    
    # Also check STI index
    logger.info("Checking STI index...")
    try:
        sti = yf.download("^STI", period="2y", progress=False)
        if len(sti) > 0:
            logger.info(f"✓ STI index available: {len(sti)} trading days")
            results.append({
                'code': '^STI',
                'has_prices': True,
                'first_date': sti.index.min().strftime('%Y-%m-%d'),
                'last_date': sti.index.max().strftime('%Y-%m-%d'),
                'avg_daily_volume': 0,  # Index, no volume
                'num_days': len(sti)
            })
    except Exception as e:
        logger.warning(f"✗ STI index fetch failed: {e}")
        results.append({
            'code': '^STI',
            'has_prices': False,
            'first_date': None,
            'last_date': None,
            'avg_daily_volume': 0,
            'num_days': 0
        })
    
    # Check each stock
    for i, company in enumerate(WATCHLIST, 1):
        if i % 100 == 0:
            logger.info(f"Progress: {i}/{total}")
        
        ticker = f"{company.code}.SI"
        try:
            # Try to fetch last 2 years of data
            df = yf.download(ticker, period="2y", progress=False)
            
            if df is not None and len(df) > 0:
                avg_volume = df['Volume'].mean() if 'Volume' in df else 0
                results.append({
                    'code': company.code,
                    'has_prices': True,
                    'first_date': df.index.min().strftime('%Y-%m-%d'),
                    'last_date': df.index.max().strftime('%Y-%m-%d'),
                    'avg_daily_volume': int(avg_volume),
                    'num_days': len(df)
                })
            else:
                results.append({
                    'code': company.code,
                    'has_prices': False,
                    'first_date': None,
                    'last_date': None,
                    'avg_daily_volume': 0,
                    'num_days': 0
                })
        except Exception as e:
            logger.debug(f"Failed to fetch {ticker}: {e}")
            results.append({
                'code': company.code,
                'has_prices': False,
                'first_date': None,
                'last_date': None,
                'avg_daily_volume': 0,
                'num_days': 0
            })
    
    # Save results
    df_coverage = pd.DataFrame(results)
    
    # Create research directory if needed
    Path("research").mkdir(exist_ok=True)
    csv_path = Path("research/coverage.csv")
    df_coverage.to_csv(csv_path, index=False)
    
    # Report
    covered = df_coverage[df_coverage['has_prices'] == True]
    pct_covered = 100.0 * len(covered) / (len(df_coverage) - 1)  # Exclude STI
    
    logger.info("\n" + "=" * 80)
    logger.info("COVERAGE REPORT")
    logger.info("=" * 80)
    logger.info(f"Total stocks checked: {len(WATCHLIST)}")
    logger.info(f"Stocks with price data: {len(covered) - 1}")  # Exclude STI
    logger.info(f"Coverage: {pct_covered:.1f}%")
    logger.info(f"Results saved: {csv_path}")
    logger.info("=" * 80)
    
    if pct_covered < 50:
        logger.error(f"Coverage is poor ({pct_covered:.1f}%). Stopping backtest.")
        return False
    
    return True


if __name__ == "__main__":
    success = check_price_coverage()
    exit(0 if success else 1)

