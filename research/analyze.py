"""
Analyze backtest results and generate markdown report.

Reads from events.csv (output from backtest.py).
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
from scipy import stats
from collections import defaultdict
from typing import List, Dict, Tuple


def load_events() -> pd.DataFrame:
    """Load backtest events from CSV."""
    events_path = Path("research/events.csv")
    if not events_path.exists():
        print("events.csv not found. Run backtest.py first.")
        return pd.DataFrame()
    
    return pd.read_csv(events_path)


def load_coverage() -> pd.DataFrame:
    """Load coverage data."""
    coverage_path = Path("research/coverage.csv")
    if not coverage_path.exists():
        print("coverage.csv not found.")
        return pd.DataFrame()
    
    return pd.read_csv(coverage_path)


def compute_stats(returns: List[float], name: str = "") -> Dict:
    """Compute statistics for a return series."""
    if not returns or all(r is None or pd.isna(r) for r in returns):
        return {
            'n': 0,
            'mean': np.nan,
            'median': np.nan,
            'std': np.nan,
            'hit_rate': np.nan,
            't_stat': np.nan,
            't_pval': np.nan,
            'ci_lower': np.nan,
            'ci_upper': np.nan
        }
    
    returns = np.array([r for r in returns if r is not None and not np.isnan(r)])
    n = len(returns)
    
    if n < 2:
        return {
            'n': n,
            'mean': float(np.mean(returns)) if n > 0 else np.nan,
            'median': float(np.median(returns)) if n > 0 else np.nan,
            'std': np.nan,
            'hit_rate': np.nan,
            't_stat': np.nan,
            't_pval': np.nan,
            'ci_lower': np.nan,
            'ci_upper': np.nan
        }
    
    mean_ret = np.mean(returns)
    median_ret = np.median(returns)
    std_ret = np.std(returns)
    hit_rate = np.sum(returns > 0) / n if n > 0 else np.nan
    
    # T-test vs 0
    t_stat, t_pval = stats.ttest_1samp(returns, 0)
    
    # Bootstrap CI (10k samples)
    bootstrap_means = []
    for _ in range(10000):
        sample = np.random.choice(returns, size=n, replace=True)
        bootstrap_means.append(np.mean(sample))
    
    ci_lower = np.percentile(bootstrap_means, 2.5)
    ci_upper = np.percentile(bootstrap_means, 97.5)
    
    return {
        'n': n,
        'mean': float(mean_ret),
        'median': float(median_ret),
        'std': float(std_ret),
        'hit_rate': float(hit_rate),
        't_stat': float(t_stat),
        't_pval': float(t_pval),
        'ci_lower': float(ci_lower),
        'ci_upper': float(ci_upper)
    }


def format_pct(val):
    """Format as percentage."""
    if np.isnan(val):
        return "N/A"
    return f"{val*100:.2f}%"


def format_stat(val):
    """Format statistic."""
    if np.isnan(val):
        return "N/A"
    return f"{val:.4f}"


def analyze_by_signal_type(df: pd.DataFrame) -> Dict[str, Dict]:
    """Analyze returns by signal type (BUY vs SELL)."""
    results = {}
    
    for trans_type in ['MARKET_PURCHASE', 'MARKET_SELL']:
        events_filtered = df[df['transaction_type'] == trans_type]
        
        if len(events_filtered) == 0:
            continue
        
        results[trans_type] = {
            'horizon_1d': compute_stats(events_filtered['abnormal_return_1d'].tolist()),
            'horizon_5d': compute_stats(events_filtered['abnormal_return_5d'].tolist()),
            'horizon_20d': compute_stats(events_filtered['abnormal_return_20d'].tolist()),
        }
    
    return results


def analyze_by_cluster(df: pd.DataFrame) -> Dict[str, Dict]:
    """Analyze returns by clustering (single vs multi-director)."""
    # Only analyze purchases
    buys = df[df['transaction_type'] == 'MARKET_PURCHASE'].copy()
    if len(buys) == 0:
        return {}
    
    results = {}
    
    for is_multi in [False, True]:
        cluster_name = 'Multi-director (2+)' if is_multi else 'Single director'
        
        if is_multi:
            events_filtered = buys[buys['num_directors'] >= 2]
        else:
            events_filtered = buys[buys['num_directors'] == 1]
        
        if len(events_filtered) == 0:
            continue
        
        results[cluster_name] = {
            'horizon_1d': compute_stats(events_filtered['abnormal_return_1d'].tolist()),
            'horizon_5d': compute_stats(events_filtered['abnormal_return_5d'].tolist()),
            'horizon_20d': compute_stats(events_filtered['abnormal_return_20d'].tolist()),
        }
    
    return results


def analyze_by_volume(df: pd.DataFrame) -> Dict[str, Dict]:
    """Analyze returns by average daily volume bucket."""
    coverage = load_coverage()
    
    # Join with coverage to get volumes
    coverage_dict = dict(zip(coverage['code'], coverage['avg_daily_volume']))
    df['avg_volume'] = df['stock_code'].map(coverage_dict)
    
    df_with_volume = df.dropna(subset=['avg_volume'])
    if len(df_with_volume) == 0:
        return {}
    
    q33 = df_with_volume['avg_volume'].quantile(0.33)
    q67 = df_with_volume['avg_volume'].quantile(0.67)
    
    def get_bucket(vol):
        if vol < q33:
            return 'Low volume'
        elif vol < q67:
            return 'Medium volume'
        else:
            return 'High volume'
    
    df_with_volume['volume_bucket'] = df_with_volume['avg_volume'].apply(get_bucket)
    
    results = {}
    for bucket in ['Low volume', 'Medium volume', 'High volume']:
        events_filtered = df_with_volume[df_with_volume['volume_bucket'] == bucket]
        
        if len(events_filtered) == 0:
            continue
        
        results[bucket] = {
            'horizon_1d': compute_stats(events_filtered['abnormal_return_1d'].tolist()),
            'horizon_5d': compute_stats(events_filtered['abnormal_return_5d'].tolist()),
            'horizon_20d': compute_stats(events_filtered['abnormal_return_20d'].tolist()),
        }
    
    return results


if __name__ == "__main__":
    df = load_events()
    coverage = load_coverage()
    
    if df.empty or coverage.empty:
        print("No data available.")
        exit(1)
    
    # Print main results
    print("\n" + "=" * 100)
    print("MARKET PURCHASES (BULLISH SIGNALS)")
    print("=" * 100)
    
    by_signal = analyze_by_signal_type(df)
    
    if 'MARKET_PURCHASE' in by_signal:
        for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
            stats_dict = by_signal['MARKET_PURCHASE'][horizon]
            print(f"\n{days}-day abnormal return:")
            print(f"  N: {stats_dict['n']}")
            print(f"  Mean: {format_pct(stats_dict['mean'])}")
            print(f"  Median: {format_pct(stats_dict['median'])}")
            print(f"  Std Dev: {format_pct(stats_dict['std'])}")
            print(f"  Hit Rate: {format_pct(stats_dict['hit_rate'])}")
            print(f"  t-statistic: {format_stat(stats_dict['t_stat'])}")
            print(f"  p-value: {format_stat(stats_dict['t_pval'])}")
            print(f"  95% CI: [{format_pct(stats_dict['ci_lower'])}, {format_pct(stats_dict['ci_upper'])}]")
    
    print("\n" + "=" * 100)
    print("MARKET SELLS (BEARISH SIGNALS)")
    print("=" * 100)
    
    if 'MARKET_SELL' in by_signal:
        for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
            stats_dict = by_signal['MARKET_SELL'][horizon]
            print(f"\n{days}-day abnormal return:")
            print(f"  N: {stats_dict['n']}")
            print(f"  Mean: {format_pct(stats_dict['mean'])}")
            print(f"  Median: {format_pct(stats_dict['median'])}")
            print(f"  Std Dev: {format_pct(stats_dict['std'])}")
            print(f"  Hit Rate: {format_pct(stats_dict['hit_rate'])}")
            print(f"  t-statistic: {format_stat(stats_dict['t_stat'])}")
            print(f"  p-value: {format_stat(stats_dict['t_pval'])}")
            print(f"  95% CI: [{format_pct(stats_dict['ci_lower'])}, {format_pct(stats_dict['ci_upper'])}]")
    
    print("\n" + "=" * 100)
    print("MULTI-DIRECTOR ANALYSIS (PURCHASES ONLY)")
    print("=" * 100)
    
    by_cluster = analyze_by_cluster(df)
    
    for cluster_name in ['Single director', 'Multi-director (2+)']:
        if cluster_name in by_cluster:
            print(f"\n{cluster_name}:")
            for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
                stats_dict = by_cluster[cluster_name][horizon]
                print(f"  {days}-day: N={stats_dict['n']}, Mean={format_pct(stats_dict['mean'])}, t={format_stat(stats_dict['t_stat'])}, p={format_stat(stats_dict['t_pval'])}")
    
    print("\n" + "=" * 100)
    print("VOLUME BUCKET ANALYSIS")
    print("=" * 100)
    
    by_volume = analyze_by_volume(df)
    
    for bucket in ['Low volume', 'Medium volume', 'High volume']:
        if bucket in by_volume:
            print(f"\n{bucket}:")
            for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
                stats_dict = by_volume[bucket][horizon]
                print(f"  {days}-day: N={stats_dict['n']}, Mean={format_pct(stats_dict['mean'])}, t={format_stat(stats_dict['t_stat'])}, p={format_stat(stats_dict['t_pval'])}")
    
    print("\n" + "=" * 100)

