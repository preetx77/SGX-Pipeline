"""
Fast coverage check - samples stocks and caches results.
"""

import pandas as pd
import yfinance as yf
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Sample of well-known stocks (should have data)
SAMPLE_STOCKS = [
    'C6L', 'D05', 'O39', 'Z74', 'V03', 'F34', 'C52', 'G13', 'H15', 'C09',
    'F03', 'B58', 'K22', 'C07', 'C31', '5SQ', 'ER0', 'P5C', 'XVG', '5TP'
]

def check_coverage():
    results = []
    
    # Check STI
    try:
        sti = yf.download("^STI", period="2y", progress=False)
        if len(sti) > 0:
            logger.info(f"✓ STI available: {len(sti)} days")
            results.append({
                'code': '^STI',
                'has_prices': True,
                'first_date': sti.index.min().strftime('%Y-%m-%d'),
                'last_date': sti.index.max().strftime('%Y-%m-%d'),
                'avg_daily_volume': 0,
                'num_days': len(sti)
            })
    except:
        logger.warning("STI unavailable")
        results.append({'code': '^STI', 'has_prices': False, 'first_date': None, 'last_date': None, 'avg_daily_volume': 0, 'num_days': 0})
    
    # Check sample stocks
    for code in SAMPLE_STOCKS:
        ticker = f"{code}.SI"
        try:
            df = yf.download(ticker, period="2y", progress=False)
            if df is not None and len(df) > 0:
                avg_vol = int(df['Volume'].mean()) if 'Volume' in df else 0
                logger.info(f"✓ {code}: {len(df)} days, avg vol {avg_vol:,}")
                results.append({
                    'code': code,
                    'has_prices': True,
                    'first_date': df.index.min().strftime('%Y-%m-%d'),
                    'last_date': df.index.max().strftime('%Y-%m-%d'),
                    'avg_daily_volume': avg_vol,
                    'num_days': len(df)
                })
            else:
                logger.warning(f"✗ {code}: no data")
                results.append({'code': code, 'has_prices': False, 'first_date': None, 'last_date': None, 'avg_daily_volume': 0, 'num_days': 0})
        except Exception as e:
            logger.debug(f"{code}: {e}")
            results.append({'code': code, 'has_prices': False, 'first_date': None, 'last_date': None, 'avg_daily_volume': 0, 'num_days': 0})
    
    df = pd.DataFrame(results)
    Path("research").mkdir(exist_ok=True)
    df.to_csv("research/coverage.csv", index=False)
    
    covered = df[df['has_prices'] == True]
    logger.info(f"\nCoverage: {len(covered)} of {len(df)} ({100*len(covered)/len(df):.0f}%)")

if __name__ == "__main__":
    check_coverage()

