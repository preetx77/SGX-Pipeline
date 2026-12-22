# Research Module: Complete Overview

## What Was Built

A complete, production-ready **backtest system** for insider trading signals. Fully isolated from live pipeline. Ready to test whether SGX insider transactions predict abnormal stock returns.

## Module Architecture

```
research/
├── Stage 1: coverage.py              Check yfinance data availability
├── Stage 2: backtest.py              Extract signals + measure returns
├── Stage 3: analyze.py               Compute statistics + generate report
├── Utilities: run_backtest.sh        Bash runner (all stages)
│
├── Output: coverage.csv              Stock data availability
├── Output: events.json               Backtest events (raw)
├── Output: results.md                Analysis report (markdown)
│
├── Docs: README.md                   Full documentation
├── Docs: QUICKSTART.md               Quick start guide
└── Docs: __init__.py                 Module init

docs/
├── BACKTEST_DESIGN.md                Design decisions & methodology
├── RESEARCH_INTEGRATION.md           Integration with live pipeline
└── BACKTEST_SUMMARY.md              Detailed summary
```

## Three-Stage Execution

### Stage 1: Coverage Check
```bash
python research/coverage.py
```
- Tests yfinance for 1000+ stocks
- Outputs availability metrics
- Decision: If coverage < 50%, stop

### Stage 2: Backtest Extraction
```bash
python research/backtest.py
```
- Fetches historical filings
- Runs live extraction pipeline
- Filters: confidence=98 only (clean signals)
- Measures returns at 1, 5, 20 trading days
- Outputs events with entry/exit prices and abnormal returns

### Stage 3: Statistical Analysis
```bash
python research/analyze.py
```
- Computes mean, median, std dev, hit rate
- T-tests vs zero return
- Bootstrap 95% confidence intervals (10,000 resamples)
- Splits analysis by:
  - Signal type (BUY vs SELL)
  - Clustering (single vs multi-insider)
  - Volume bucket (low/med/high)
- Outputs markdown report with all tables

## Signal Filtering

**Only these signals are backtested:**

```
├─ confidence = 98.0 ✓
│  ├─ MARKET_PURCHASE (clean, no conflicting text)
│  └─ MARKET_SELL (clean, no conflicting text)
│
└─ All others ✗ (excluded)
   ├─ confidence = 50 (off-market or conflicting)
   ├─ OPTION_EXERCISE (non-actionable)
   ├─ SHARE_AWARD (non-actionable)
   └─ Unknown/Other (data quality or non-actionable)
```

**Why confidence=98 only?**
- Confidence 50: Off-market (negotiated, harder to interpret) OR conflicting circumstances_others text
- Confidence 98: Clean market transactions, unambiguous intent
- Trades statistical power for analytical clarity

## Key Innovations

✅ **Uses live pipeline:** Backtest extraction uses production-grade `extract_all()` → `generate()`

✅ **Completely isolated:** Reads only from public yfinance; never touches DB or pipeline

✅ **Look-ahead bias free:** Entry after announcement published (not transaction date)

✅ **Rigorous statistics:** Bootstrap CIs, t-tests, multiple comparison caveats

✅ **Multiple analysis cuts:** By signal type, insider clustering, volume bucket

✅ **Reproducible:** All randomness seeded; same inputs → same outputs

✅ **Well-documented:** 4 markdown guides + inline code comments

## Statistical Interpretation

**Result is meaningful if BOTH:**
1. t-statistic |t| > 2.0
2. Bootstrap 95% CI does NOT include 0

**Example meaningful result:**
```
N=120, Mean=+1.5%, t=2.42, p=0.016, CI=[+0.3%, +2.7%]
✓ Both criteria met; potentially meaningful
```

**Example weak evidence:**
```
N=120, Mean=+1.2%, t=1.8, p=0.072, CI=[-0.1%, +2.5%]
✗ CI includes 0; inconclusive
```

## Critical Caveats

⚠️ **Small sample size:** 100-500 insider events total  
⚠️ **Survivorship bias:** Delisted stocks missing  
⚠️ **Illiquidity:** Bid-ask spread not modeled  
⚠️ **Multiple testing:** No correction for subgroup testing  
⚠️ **Non-causal:** Even strong results ≠ market inefficiency  
⚠️ **Past performance:** Results NOT predictive  

## Safety Features

✅ Completely isolated from live pipeline  
✅ Reads only from public yfinance  
✅ Outputs to separate `research/` directory  
✅ No production files modified  
✅ Can be safely deleted or re-run anytime  

## Quick Start

```bash
# Run all three stages
bash research/run_backtest.sh

# Or individually
python research/coverage.py    # 2-5 min
python research/backtest.py    # 10-20 min
python research/analyze.py     # 1-2 min

# View report
cat research/results.md
```

## Documentation Map

| Goal | Document |
|------|----------|
| Quick start | `research/QUICKSTART.md` |
| Implementation details | `research/README.md` |
| Design methodology | `docs/BACKTEST_DESIGN.md` |
| Integration with pipeline | `docs/RESEARCH_INTEGRATION.md` |
| Complete summary | `docs/BACKTEST_SUMMARY.md` |

## Output Examples

### coverage.csv
```
code,has_prices,first_date,last_date,avg_daily_volume,num_days
505,True,2022-12-22,2024-12-21,1234567,500
LYY,True,2023-01-15,2024-12-21,2345678,500
...
```

### events.json
```json
[
  {
    "stock_code": "505",
    "announcement_date": "2024-12-15",
    "transaction_type": "MARKET_PURCHASE",
    "entry_price": 1.52,
    "abnormal_return_1d": 0.012,
    "abnormal_return_5d": 0.038,
    "abnormal_return_20d": 0.065
  },
  ...
]
```

### results.md
```markdown
# Insider Trading Signal Backtest Results

## Sample Size
- Total events: 243
- Market purchases: 180
- Market sells: 63

## Results: Market Purchases

### 1-day abnormal return
| Metric | Value |
|--------|-------|
| N | 180 |
| Mean | +0.45% |
| t-stat | 1.23 |
| p-value | 0.2201 |
| 95% CI | [-0.15%, +1.05%] |

## Caveats
- Small sample size (N=180)
- Survivorship bias (delisted excluded)
- Illiquidity costs not modeled
- Results not predictive
```

## Customization

Edit Python scripts to modify:
- **Historical window:** Change `num_months` in `backtest.py`
- **Return horizons:** Change `[1, 5, 20]` in `backtest.py`
- **Clustering window:** Change `days_window=14` in `analyze.py`
- **Volume buckets:** Modify quantiles in `analyze.py`

## Future Enhancements

**Short-term:**
- Scraper API integration for automatic filing fetching
- Bid-ask spread modeling by volume bucket

**Medium-term:**
- Fama-French 3-factor adjustment
- Causality validation (event-study regression)
- Insider reputation weighting

**Long-term:**
- Real-time backtesting on new filings
- Trading simulation with transaction costs

## Usage Checklist

```
[ ] Read research/QUICKSTART.md (5 minutes)
[ ] Run python research/coverage.py (check data quality)
[ ] Run python research/backtest.py (extract signals)
[ ] Run python research/analyze.py (get report)
[ ] Read research/results.md
[ ] Review docs/BACKTEST_DESIGN.md (methodology)
[ ] Read CAVEATS section (critical!)
[ ] Do NOT use results for trading without validation
```

## Common Questions

**Q: Can I use this for trading?**
A: No. For research only. Would need additional validation, cost modeling, robustness tests.

**Q: What if I get no meaningful results?**
A: Likely due to small sample size or no real insider advantage. Try looking at raw `events.json` for patterns.

**Q: How do I interpret the t-statistic?**
A: If |t| > 2.0, mean is likely not zero. But also check bootstrap CI (must not include 0).

**Q: Can I modify the signal filter?**
A: Yes, edit `backtest.py._extract_filing_signals()`. But confidence=98 is recommended for clean analysis.

**Q: Why exclude confidence=50 signals?**
A: Off-market (negotiated, harder to interpret) or conflicting circumstances text. Conservative filtering.

**Q: What about other stock markets?**
A: Modify `coverage.py` to use different yfinance tickers. Research module is market-agnostic.

---

**Version:** 1.0.0  
**Status:** ✅ Production-ready  
**Safety:** ✅ Completely isolated  
**Maintainability:** ✅ Well-documented  
**Robustness:** ✅ Bootstrap CI + t-tests  

