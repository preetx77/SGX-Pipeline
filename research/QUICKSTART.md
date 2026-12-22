# Quick Start: Insider Signal Backtest

## TL;DR

```bash
# Check if price data is available for watchlist stocks
python research/coverage.py

# Run backtest on historical insider signals (outputs events.json)
python research/backtest.py

# Analyze results and generate markdown report
python research/analyze.py

# View report
cat research/results.md
```

Output files:
- `research/coverage.csv` - Yfinance availability by stock
- `research/events.json` - Backtest events (raw)
- `research/results.md` - Analysis report (markdown)

## What Does It Do?

1. **Checks data availability** (yfinance) for 1000+ SGX stocks
2. **Fetches historical filings** for director transactions over 12-24 months
3. **Extracts clean signals** only: MARKET_PURCHASE/MARKET_SELL with confidence=98
4. **Measures returns** at 1, 5, 20 trading days after entry
5. **Calculates abnormal returns** (stock return minus STI index return)
6. **Reports statistics** with bootstrap confidence intervals

## Key Features

✓ **Non-invasive:** Runs standalone, never touches live database or pipeline

✓ **Conservative filtering:** Only includes confidence=98 (clean) signals

✓ **Look-ahead bias free:** Entry after announcement published, not transaction date

✓ **Statistical rigor:** Bootstrap CIs, t-tests, multiple comparison caveats

✓ **Multiple analysis cuts:** By signal type, insider clustering, volume bucket

## Important Warnings

⚠️ **Small sample size:** May have only 100-500 insider events total

⚠️ **Survivorship bias:** Only non-delisted stocks included

⚠️ **Illiquidity costs:** Bid-ask spread not modeled; especially important for small-cap

⚠️ **Multiple testing:** No correction for testing many subgroups

⚠️ **Past performance:** Results are NOT predictive; for research only

⚠️ **No causation:** Even strong statistical results ≠ market inefficiency

## Meaningful Result?

Result is potentially meaningful if **BOTH**:
1. t-statistic |t| > 2.0 (roughly p < 0.05)
2. Bootstrap 95% CI does NOT include 0

If only one condition met → treat as weak/uncertain evidence.

## File Locations

```
research/
├── __init__.py               # Module init
├── README.md                 # Full documentation
├── QUICKSTART.md            # This file
├── run_backtest.sh          # Bash runner
├── coverage.py              # Stage 1: Check yfinance
├── backtest.py              # Stage 2: Extract signals
├── analyze.py               # Stage 3: Report generation
│
├── coverage.csv             # Output: Stock data availability
├── events.json              # Output: Backtest events
└── results.md               # Output: Analysis report
```

## Customization

Edit Python scripts to modify:

**coverage.py:**
- Change `period="2y"` to fetch different time range
- Modify stock list iteration

**backtest.py:**
- Change `num_months=12` for different historical window
- Modify return horizons: `[1, 5, 20]`
- Change entry logic (after line "skip_same_day")

**analyze.py:**
- Change `days_window=14` for different clustering window
- Modify volume bucket tertiles (after `q33 = ...`)

## Troubleshooting

**Q: "Coverage file not found"**
```bash
python research/coverage.py  # Run stage 1 first
```

**Q: "No events extracted"**
- Check if filing scraper is working (see `backtest.py._fetch_filings()`)
- May be stubbed out; needs integration with scraper API

**Q: "yfinance timeout / no data"**
- Try again (rate limit on yfinance)
- Some stocks may not have 2 years of data

**Q: Empty report tables**
- Check sample size in `events.json`
- Filter may be too restrictive (confidence=98 only)

## Example Output

Report will contain:

```markdown
# Insider Trading Signal Backtest Results

## 1. Data Coverage
- Stocks with price data: 850 of 1000 (85.0%)
- ...

## 2. Sample Size
- Total events: 243
- Market purchases: 180
- Market sells: 63
- ...

## 3. Main Results

### Market Purchases (Bullish Signals)
**1-day abnormal return:**
| Metric | Value |
|--------|-------|
| N | 180 |
| Mean | +0.45% |
| Median | +0.12% |
| Hit Rate | 54.4% |
| t-statistic | 1.23 |
| p-value | 0.2201 |
| 95% CI | [-0.15%, +1.05%] |
...
```

## Reading the Report

**Key metrics in order:**
1. **N** - How many events? (more = more reliable)
2. **Mean** - Average abnormal return (economically meaningful?)
3. **Hit rate** - % of positive events (better than 50/50?)
4. **t-statistic** - How far from 0? (is mean reliable?)
5. **95% CI** - Confidence interval (does it straddle 0?)

**Decision tree:**
- If CI straddles 0 → not meaningful (high uncertainty)
- If CI > 0 and t-stat > 2 → potentially meaningful (more insiders)
- If t-stat < 2 but CI > 0 → weak evidence
- If mean wrong sign (buy signal → negative return) → signal may be contrarian

## Next Steps

1. Run all three stages
2. Review `research/results.md` for findings
3. Check sample size (if N < 30, results unreliable)
4. Look for subgroups with consistent pattern + CI not crossing 0
5. Document any interesting findings with caveats
6. If considering trading rule: validate on holdout data before deploying

