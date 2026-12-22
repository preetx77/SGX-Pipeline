"""
Data coverage check for backtest.

For every stock code in watchlist, test whether daily price data exists via yfinance.
Write coverage.csv with: code, has_prices, first_date, last_date, avg_daily_volume
NEVER writes placeholder values - only records actual yfinance responses.
"""

import logging
import pandas as pd
import yfinance as yf
from pathlib import Path
from config.watchlist_1000 import WATCHLIST
from datetime import datetime

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)


def check_price_coverage():
    """Check yfinance coverage for all watchlist stocks."""
    
    results = []
    total = len(WATCHLIST)
    
    # Check STI index
    logger.info("Checking STI index...")
    try:
        sti = yf.download("^STI", period="2y", progress=False)
        if sti is not None and len(sti) > 0:
            # Flatten MultiIndex if present
            if isinstance(sti.columns, pd.MultiIndex):
                sti.columns = sti.columns.get_level_values(0)
            
            logger.info(f"✓ STI: {len(sti)} trading days")
            results.append({
                'code': '^STI',
                'has_prices': True,
                'first_date': sti.index.min().strftime('%Y-%m-%d'),
                'last_date': sti.index.max().strftime('%Y-%m-%d'),
                'avg_daily_volume': 0,
                'num_days': len(sti)
            })
        else:
            logger.warning("✗ STI: No data returned")
            results.append({
                'code': '^STI',
                'has_prices': False,
                'first_date': None,
                'last_date': None,
                'avg_daily_volume': None,
                'num_days': 0
            })
    except Exception as e:
        logger.warning(f"✗ STI: {e}")
        results.append({
            'code': '^STI',
            'has_prices': False,
            'first_date': None,
            'last_date': None,
            'avg_daily_volume': None,
            'num_days': 0
        })
    
    # Check each stock
    for i, company in enumerate(WATCHLIST, 1):
        if i % 100 == 0:
            logger.info(f"Progress: {i}/{total}")
        
        ticker = f"{company.code}.SI"
        try:
            df = yf.download(ticker, period="2y", progress=False)
            
            if df is not None and len(df) > 0:
                # Flatten MultiIndex if present
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns.get_level_values(0)
                
                # Calculate actual volume if available
                if 'Volume' in df.columns:
                    avg_vol = int(df['Volume'].mean())
                else:
                    avg_vol = None
                
                results.append({
                    'code': company.code,
                    'has_prices': True,
                    'first_date': df.index.min().strftime('%Y-%m-%d'),
                    'last_date': df.index.max().strftime('%Y-%m-%d'),
                    'avg_daily_volume': avg_vol,
                    'num_days': len(df)
                })
                if i <= 10 or i % 100 == 0:  # Log first 10 and every 100th
                    logger.info(f"✓ {company.code}: {len(df)} days, vol={avg_vol}")
            else:
                logger.info(f"✗ {company.code}: No data")
                results.append({
                    'code': company.code,
                    'has_prices': False,
                    'first_date': None,
                    'last_date': None,
                    'avg_daily_volume': None,
                    'num_days': 0
                })
        except Exception as e:
            logger.info(f"✗ {company.code}: {str(e)[:60]}")
            results.append({
                'code': company.code,
                'has_prices': False,
                'first_date': None,
                'last_date': None,
                'avg_daily_volume': None,
                'num_days': 0
            })
    
    # Save results with metadata
    df_coverage = pd.DataFrame(results)
    df_coverage['created_at'] = datetime.now().isoformat()
    
    Path("research").mkdir(exist_ok=True)
    csv_path = Path("research/coverage.csv")
    df_coverage.to_csv(csv_path, index=False)
    
    # Report
    covered = df_coverage[df_coverage['has_prices'] == True]
    pct_covered = 100.0 * (len(covered) - 1) / len(WATCHLIST)  # Exclude STI
    
    logger.info("\n" + "=" * 80)
    logger.info("COVERAGE REPORT")
    logger.info("=" * 80)
    logger.info(f"Total stocks checked: {len(WATCHLIST)}")
    logger.info(f"Stocks with price data: {len(covered) - 1}")
    logger.info(f"Coverage: {pct_covered:.1f}%")
    logger.info(f"Results saved: {csv_path}")
    logger.info(f"Created at: {datetime.now()}")
    logger.info("=" * 80)
    
    if pct_covered < 10:
        logger.error(f"Coverage is too poor ({pct_covered:.1f}%). Cannot run backtest.")
        return False
    
    return True


if __name__ == "__main__":
    success = check_price_coverage()
    exit(0 if success else 1)

