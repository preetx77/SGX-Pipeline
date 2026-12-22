"""
Simplified backtest that uses local PDF fixtures instead of scraper.
Tests the pipeline end-to-end with existing files.
"""

import logging
import pandas as pd
import numpy as np
import yfinance as yf
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional

from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator
from types import SimpleNamespace as NS

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class SimpleBacktest:
    def __init__(self):
        self.extractor = DirectorDealingsExtractor()
        self.generator = InsiderSignalGenerator()
        self.price_cache = {}
        self.sti_cache = None
        self.sti_index = None
        self.stats = {
            'stocks_attempted': 0,
            'stocks_with_filings': 0,
            'filings_parsed': 0,
            'events_kept': 0,
            'events_dropped': {}
        }
    
    def get_prices(self, stock_code: str, start_date: datetime, end_date: datetime) -> Optional[pd.DataFrame]:
        ticker = f"{stock_code}.SI"
        cache_key = f"{ticker}_{start_date.date()}_{end_date.date()}"
        
        if cache_key in self.price_cache:
            return self.price_cache[cache_key]
        
        try:
            df = yf.download(ticker, start=start_date, end=end_date, progress=False)
            if df is not None and len(df) > 0:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns = df.columns.get_level_values(0)
                df.index = pd.to_datetime(df.index).tz_localize(None)
                self.price_cache[cache_key] = df
                return df
        except Exception as e:
            logger.debug(f"Failed to fetch prices for {ticker}: {e}")
        
        return None
    
    def get_sti_prices(self, start_date: datetime, end_date: datetime) -> pd.DataFrame:
        if self.sti_cache is not None:
            return self.sti_cache
        
        try:
            df = yf.download("^STI", start=start_date, end=end_date, progress=False)
            if df is not None and len(df) > 0:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = df.columns = df.columns.get_level_values(0)
                df.index = pd.to_datetime(df.index).tz_localize(None)
                self.sti_cache = df
                self.sti_index = {date: idx for idx, date in enumerate(df.index)}
                return df
        except Exception as e:
            logger.warning(f"Failed to fetch STI: {e}")
        
        return pd.DataFrame()
    
    def get_first_close_after(self, prices_df: pd.DataFrame, 
                              announcement_date: datetime,
                              announcement_time: Optional[str]):
        if prices_df.empty:
            return None, None
        
        skip_same_day = False
        if announcement_time and ':' in str(announcement_time):
            try:
                hour = int(str(announcement_time).split(':')[0])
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
    
    def get_returns(self, prices_df: pd.DataFrame, entry_date: datetime, horizons: List[int] = [1, 5, 20]):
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
    
    def get_sti_returns(self, entry_date: datetime, horizons: List[int]):
        if self.sti_cache is None or self.sti_cache.empty or entry_date not in self.sti_index:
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
    
    def run_on_fixtures(self):
        """Test on local PDF fixtures."""
        fixtures = [
            ('505', 'ASIAMEDIC', 'tests/fixtures/pdfs/505_disposal_1.pdf', datetime(2024, 12, 15)),
            ('LYY', 'SINOCLOUD', 'tests/fixtures/pdfs/LYY_market_sell.pdf', datetime(2024, 12, 10)),
        ]
        
        events = []
        end_date = datetime.now()
        start_date = end_date - timedelta(days=12*30)
        
        # Get STI prices
        logger.info("Fetching STI prices...")
        self.get_sti_prices(start_date, end_date + timedelta(days=50))
        
        logger.info(f"Testing {len(fixtures)} fixture PDFs...")
        self.stats['stocks_attempted'] = len(set(f[0] for f in fixtures))
        
        for stock_code, company_name, pdf_path, ann_date in fixtures:
            if not Path(pdf_path).exists():
                logger.warning(f"File not found: {pdf_path}")
                continue
            
            self.stats['stocks_with_filings'] += 1
            self.stats['filings_parsed'] += 1
            
            try:
                doc = NS(text='', local_path=pdf_path, filename=Path(pdf_path).name)
                ann = NS(announcement_id=f"TEST_{stock_code}", company_name=company_name, stock_code=stock_code)
                
                dealings = self.extractor.extract_all(ann, doc)
                
                by_direction = {'BUY': [], 'SELL': []}
                for dealing in dealings:
                    signal = self.generator.generate(dealing)
                    
                    if not (signal.signal is True and signal.confidence == 98.0 and signal.signal_type in ['INSIDER_BUY', 'INSIDER_SELL']):
                        self.stats['events_dropped'][signal.signal_type] = self.stats['events_dropped'].get(signal.signal_type, 0) + 1
                        continue
                    
                    direction = 'BUY' if signal.direction == 'BULLISH' else 'SELL'
                    by_direction[direction].append({'shares': dealing.shares or 0, 'price': dealing.price or 0, 'value': dealing.value or 0, 'signal': signal})
                
                for direction, txns in by_direction.items():
                    if not txns:
                        continue
                    
                    total_shares = sum(t['shares'] for t in txns)
                    total_value = sum(t['value'] for t in txns)
                    avg_price = total_value / total_shares if total_shares > 0 else 0
                    
                    trans_type = 'MARKET_PURCHASE' if direction == 'BUY' else 'MARKET_SELL'
                    
                    event = {
                        'stock_code': stock_code,
                        'announcement_id': f"TEST_{stock_code}",
                        'announcement_date': ann_date.isoformat(),
                        'announcement_time': '',
                        'transaction_type': trans_type,
                        'num_directors': len(txns),
                        'num_transactions': len(txns),
                        'total_shares': total_shares,
                        'avg_price': avg_price,
                        'total_value': total_value,
                        'entry_date': None,
                        'entry_price': None,
                        'return_1d': None,
                        'return_5d': None,
                        'return_20d': None,
                        'abnormal_return_1d': None,
                        'abnormal_return_5d': None,
                        'abnormal_return_20d': None
                    }
                    
                    # Get prices and returns
                    prices = self.get_prices(stock_code, ann_date - timedelta(days=5), ann_date + timedelta(days=50))
                    if prices is not None and not prices.empty:
                        entry_date, entry_price = self.get_first_close_after(prices, ann_date, '')
                        if entry_price is not None:
                            event['entry_date'] = entry_date.isoformat()
                            event['entry_price'] = entry_price
                            
                            returns = self.get_returns(prices, entry_date, [1, 5, 20])
                            event['return_1d'] = returns.get(1)
                            event['return_5d'] = returns.get(5)
                            event['return_20d'] = returns.get(20)
                            
                            if self.sti_cache is not None:
                                sti_returns = self.get_sti_returns(entry_date, [1, 5, 20])
                                if event['return_1d'] is not None and sti_returns[1] is not None:
                                    event['abnormal_return_1d'] = event['return_1d'] - sti_returns[1]
                                if event['return_5d'] is not None and sti_returns[5] is not None:
                                    event['abnormal_return_5d'] = event['return_5d'] - sti_returns[5]
                                if event['return_20d'] is not None and sti_returns[20] is not None:
                                    event['abnormal_return_20d'] = event['return_20d'] - sti_returns[20]
                            
                            events.append(event)
                            self.stats['events_kept'] += 1
            
            except Exception as e:
                logger.error(f"Error: {e}", exc_info=True)
        
        return events


if __name__ == "__main__":
    engine = SimpleBacktest()
    events = engine.run_on_fixtures()
    
    if events:
        df = pd.DataFrame(events)
        Path("research").mkdir(exist_ok=True)
        df.to_csv("research/events.csv", index=False)
        logger.info(f"Saved {len(events)} events to research/events.csv")
    
    print("\n" + "=" * 80)
    print("BACKTEST EXECUTION SUMMARY (Fixture Test)")
    print("=" * 80)
    print(f"Stocks attempted:        {engine.stats['stocks_attempted']}")
    print(f"Stocks with filings:     {engine.stats['stocks_with_filings']}")
    print(f"Filings parsed:          {engine.stats['filings_parsed']}")
    print(f"Events kept:             {engine.stats['events_kept']}")
    print(f"Events dropped by reason:")
    for reason, count in sorted(engine.stats['events_dropped'].items()):
        print(f"  {reason:30s}: {count}")
    print("=" * 80)

