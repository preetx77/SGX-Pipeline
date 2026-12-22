"""
Analyze backtest results and generate markdown report.

Splits results by:
1. Signal type (MARKET_PURCHASE vs MARKET_SELL)
2. Multi-insider buys (3+ insiders within 14 days) vs single
3. Average volume bucket (low, medium, high)
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta
from scipy import stats
from collections import defaultdict
from typing import List, Dict, Tuple

logger = None


def load_events() -> List[Dict]:
    """Load backtest events."""
    events_path = Path("research/events.json")
    if not events_path.exists():
        print("events.json not found. Run backtest.py first.")
        return []
    
    with open(events_path, 'r') as f:
        return json.load(f)


def load_coverage() -> pd.DataFrame:
    """Load coverage data."""
    coverage_path = Path("research/coverage.csv")
    if not coverage_path.exists():
        print("coverage.csv not found.")
        return pd.DataFrame()
    
    return pd.read_csv(coverage_path)


def compute_stats(returns: List[float], name: str = "") -> Dict:
    """Compute statistics for a return series."""
    if not returns or all(r is None for r in returns):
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


def analyze_by_signal_type(events: List[Dict]) -> Dict[str, Dict]:
    """Analyze returns by signal type (BUY vs SELL)."""
    df = pd.DataFrame(events)
    
    results = {}
    for sig_type in ['MARKET_PURCHASE', 'MARKET_SELL']:
        events_filtered = df[df['transaction_type'] == sig_type]
        
        if len(events_filtered) == 0:
            continue
        
        results[sig_type] = {
            'horizon_1d': compute_stats(events_filtered['abnormal_return_1d'].tolist()),
            'horizon_5d': compute_stats(events_filtered['abnormal_return_5d'].tolist()),
            'horizon_20d': compute_stats(events_filtered['abnormal_return_20d'].tolist()),
        }
    
    return results


def identify_multi_insider_buys(events: List[Dict], days_window: int = 14) -> List[bool]:
    """Identify multi-insider buy clusters (3+ insiders within days_window)."""
    df = pd.DataFrame(events)
    
    # Only look at purchases
    buys = df[df['transaction_type'] == 'MARKET_PURCHASE'].copy()
    buys['date'] = pd.to_datetime(buys['announcement_date']).dt.date
    
    multi_insider = []
    
    for idx, event in df.iterrows():
        # For each event, check if there are 3+ insider transactions within the window
        event_date = pd.to_datetime(event['announcement_date']).date()
        stock = event['stock_code']
        
        # Count transactions in window (buys only)
        window_start = event_date - timedelta(days=days_window)
        window_end = event_date + timedelta(days=days_window)
        
        count = len(buys[
            (buys['stock_code'] == stock) &
            (buys['date'] >= window_start) &
            (buys['date'] <= window_end)
        ])
        
        multi_insider.append(count >= 3)
    
    return multi_insider


def analyze_by_cluster(events: List[Dict]) -> Dict[str, Dict]:
    """Analyze returns by clustering (single vs multi-insider buys)."""
    df = pd.DataFrame(events)
    
    # Only analyze purchases
    buys = df[df['transaction_type'] == 'MARKET_PURCHASE'].copy()
    if len(buys) == 0:
        return {}
    
    multi_insider = identify_multi_insider_buys(events)
    df['multi_insider'] = multi_insider
    
    results = {}
    
    for cluster_type in [True, False]:
        cluster_name = 'Multi-insider (3+)' if cluster_type else 'Single insider'
        events_filtered = df[
            (df['transaction_type'] == 'MARKET_PURCHASE') &
            (df['multi_insider'] == cluster_type)
        ]
        
        if len(events_filtered) == 0:
            continue
        
        results[cluster_name] = {
            'horizon_1d': compute_stats(events_filtered['abnormal_return_1d'].tolist()),
            'horizon_5d': compute_stats(events_filtered['abnormal_return_5d'].tolist()),
            'horizon_20d': compute_stats(events_filtered['abnormal_return_20d'].tolist()),
        }
    
    return results


def analyze_by_volume(events: List[Dict]) -> Dict[str, Dict]:
    """Analyze returns by average daily volume bucket."""
    df = pd.DataFrame(events)
    coverage = load_coverage()
    
    # Join with coverage to get volumes
    coverage_dict = dict(zip(coverage['code'], coverage['avg_daily_volume']))
    df['avg_volume'] = df['stock_code'].map(coverage_dict)
    
    # Create volume buckets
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


def generate_report(events: List[Dict], coverage: pd.DataFrame) -> str:
    """Generate markdown report."""
    
    report = []
    report.append("# Insider Trading Signal Backtest Results\n")
    report.append(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S UTC')}\n\n")
    
    # Data coverage
    report.append("## 1. Data Coverage\n\n")
    covered = coverage[coverage['has_prices'] == True]
    pct_covered = 100.0 * (len(covered) - 1) / (len(coverage) - 1)  # Exclude STI
    report.append(f"- **Stocks with price data:** {len(covered) - 1} of {len(coverage) - 1} ({pct_covered:.1f}%)\n")
    report.append(f"- **Data period:** Last 2 years from yfinance\n")
    report.append(f"- **Backtest period:** Last 12-24 months of filings\n\n")
    
    # Sample size
    report.append("## 2. Sample Size\n\n")
    df = pd.DataFrame(events)
    report.append(f"- **Total events:** {len(df)}\n")
    report.append(f"- **Market purchases:** {len(df[df['transaction_type'] == 'MARKET_PURCHASE'])}\n")
    report.append(f"- **Market sells:** {len(df[df['transaction_type'] == 'MARKET_SELL'])}\n")
    report.append(f"- **Unique stocks:** {df['stock_code'].nunique()}\n")
    report.append(f"- **Announcement period:** {df['announcement_date'].min()} to {df['announcement_date'].max()}\n\n")
    
    # Main results
    report.append("## 3. Main Results (All Events)\n\n")
    report.append("### Market Purchases (Bullish Signals)\n\n")
    
    by_signal = analyze_by_signal_type(events)
    
    if 'MARKET_PURCHASE' in by_signal:
        for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
            stats_dict = by_signal['MARKET_PURCHASE'][horizon]
            report.append(f"**{days}-day abnormal return:**\n")
            report.append(f"| Metric | Value |\n")
            report.append(f"|--------|-------|\n")
            report.append(f"| N | {stats_dict['n']} |\n")
            report.append(f"| Mean | {format_pct(stats_dict['mean'])} |\n")
            report.append(f"| Median | {format_pct(stats_dict['median'])} |\n")
            report.append(f"| Std Dev | {format_pct(stats_dict['std'])} |\n")
            report.append(f"| Hit Rate | {format_pct(stats_dict['hit_rate'])} |\n")
            report.append(f"| t-statistic | {format_stat(stats_dict['t_stat'])} |\n")
            report.append(f"| p-value | {format_stat(stats_dict['t_pval'])} |\n")
            report.append(f"| 95% CI | [{format_pct(stats_dict['ci_lower'])}, {format_pct(stats_dict['ci_upper'])}] |\n\n")
    
    report.append("### Market Sells (Bearish Signals)\n\n")
    
    if 'MARKET_SELL' in by_signal:
        for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
            stats_dict = by_signal['MARKET_SELL'][horizon]
            report.append(f"**{days}-day abnormal return:**\n")
            report.append(f"| Metric | Value |\n")
            report.append(f"|--------|-------|\n")
            report.append(f"| N | {stats_dict['n']} |\n")
            report.append(f"| Mean | {format_pct(stats_dict['mean'])} |\n")
            report.append(f"| Median | {format_pct(stats_dict['median'])} |\n")
            report.append(f"| Std Dev | {format_pct(stats_dict['std'])} |\n")
            report.append(f"| Hit Rate | {format_pct(stats_dict['hit_rate'])} |\n")
            report.append(f"| t-statistic | {format_stat(stats_dict['t_stat'])} |\n")
            report.append(f"| p-value | {format_stat(stats_dict['t_pval'])} |\n")
            report.append(f"| 95% CI | [{format_pct(stats_dict['ci_lower'])}, {format_pct(stats_dict['ci_upper'])}] |\n\n")
    
    # Multi-insider analysis
    report.append("## 4. Multi-Insider Clustering Analysis (Purchases Only)\n\n")
    
    by_cluster = analyze_by_cluster(events)
    
    for cluster_name in ['Multi-insider (3+)', 'Single insider']:
        if cluster_name in by_cluster:
            report.append(f"### {cluster_name}\n\n")
            for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
                stats_dict = by_cluster[cluster_name][horizon]
                report.append(f"**{days}-day abnormal return:** N={stats_dict['n']}, ")
                report.append(f"Mean={format_pct(stats_dict['mean'])}, ")
                report.append(f"t-stat={format_stat(stats_dict['t_stat'])}, ")
                report.append(f"p={format_stat(stats_dict['t_pval'])}\n")
            report.append("\n")
    
    # Volume analysis
    report.append("## 5. Volume Bucket Analysis\n\n")
    
    by_volume = analyze_by_volume(events)
    
    for bucket in ['Low volume', 'Medium volume', 'High volume']:
        if bucket in by_volume:
            report.append(f"### {bucket}\n\n")
            for horizon, days in [('horizon_1d', 1), ('horizon_5d', 5), ('horizon_20d', 20)]:
                stats_dict = by_volume[bucket][horizon]
                report.append(f"**{days}-day abnormal return:** N={stats_dict['n']}, ")
                report.append(f"Mean={format_pct(stats_dict['mean'])}, ")
                report.append(f"t-stat={format_stat(stats_dict['t_stat'])}, ")
                report.append(f"p={format_stat(stats_dict['t_pval'])}\n")
            report.append("\n")
    
    # Caveats
    report.append("## 6. Important Caveats\n\n")
    report.append("""
- **Small sample size:** Many subgroups have <30 events; results are not robust
- **Illiquidity:** Bid-ask spread costs not included; impact on small-cap stocks can be substantial
- **Survivorship bias:** Delisted stocks missing; sample biased toward successful companies
- **Look-ahead bias:** Partial day risk - announcement time crucial, simplified here
- **Multiple testing:** No correction for multiple comparisons across horizons/buckets
- **No causation:** Correlation observed does not imply market inefficiency; can be caused by confounds
- **Past performance:** Results are not predictive of future returns
- **Not a recommendation:** This analysis is for research only and not suitable for trading

**Statistical threshold:** Results are considered potentially meaningful if:
1. t-statistic has |t| > 2.0 (roughly p < 0.05)
2. Bootstrap 95% CI does not straddle 0
Both conditions support the finding.
    """)
    
    return "\n".join(report)


if __name__ == "__main__":
    events = load_events()
    coverage = load_coverage()
    
    if not events or coverage.empty:
        print("No data available.")
        exit(1)
    
    report = generate_report(events, coverage)
    
    # Save report
    Path("research").mkdir(exist_ok=True)
    report_path = Path("research/results.md")
    with open(report_path, 'w') as f:
        f.write(report)
    
    print(f"Report saved to {report_path}")
    print("\n" + report)

