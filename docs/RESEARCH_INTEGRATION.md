# Research Module Integration Guide

## Overview

The `research/` module provides a complete, standalone backtest of insider trading signals. It is **independent from the live pipeline** and can be run at any time without affecting production systems.

## Module Structure

### Core Components

| File | Purpose | Input | Output |
|------|---------|-------|--------|
| `research/coverage.py` | Verify yfinance data availability | Watchlist | `coverage.csv` |
| `research/backtest.py` | Extract signals and measure returns | Filings + prices | `events.json` |
| `research/analyze.py` | Compute statistics and generate report | `events.json` + `coverage.csv` | `results.md` |

### Documentation

| File | Purpose |
|------|---------|
| `research/README.md` | Detailed module documentation |
| `research/QUICKSTART.md` | Quick start and troubleshooting |
| `docs/BACKTEST_DESIGN.md` | Design decisions and methodology |

## Workflow

### 1. Run Coverage Check

```bash
python research/coverage.py
```

**Output:** `research/coverage.csv`
- Lists stock codes
- Shows yfinance availability
- Provides volume data for bucketing

**Decision:** If < 50% coverage, stop (insufficient data quality)

### 2. Run Backtest

```bash
python research/backtest.py
```

**What it does:**
1. Loads covered stocks from `coverage.csv`
2. Fetches historical filings (requires scraper integration)
3. Runs extraction pipeline: `extract_all()` → `generate()`
4. Filters: keep only confidence=98 (clean signals)
5. For each signal:
   - Calculate entry price (first close after announcement)
   - Measure returns at 1, 5, 20 trading days
   - Calculate abnormal return vs STI

**Output:** `research/events.json`
- JSON array of events
- Each event has: stock, announcement date, entry price, returns, abnormal returns

### 3. Analyze Results

```bash
python research/analyze.py
```

**What it does:**
1. Loads events and coverage
2. Computes statistics:
   - By signal type (BUY vs SELL)
   - By clustering (single vs multi-insider)
   - By volume bucket (low/med/high)
3. For each group: mean, median, std, hit rate, t-stat, p-value, bootstrap CI
4. Generates markdown report

**Output:** `research/results.md`
- Human-readable analysis
- Tables with all statistics
- Caveats and interpretation guide

## Integration Points with Live Pipeline

### Extraction Pipeline

The backtest uses the **live extraction pipeline** directly:

```python
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator

extractor = DirectorDealingsExtractor()
generator = InsiderSignalGenerator()

# Run on filing
dealings = extractor.extract_all(ann, doc)
for dealing in dealings:
    signal = generator.generate(dealing)
```

**Key design:** Uses **production-grade signal generation**, not backtest-specific code.

This means:
- Backtest results reflect actual pipeline behavior
- If pipeline is updated, backtest automatically uses new logic
- No divergence between backtest and production

### Data Sources

| Data | Source | Notes |
|------|--------|-------|
| Stock codes | `config/watchlist_1000.py` | Live watchlist |
| Price data | yfinance | Public, not project data |
| Filings | SGX scraper | Requires scraper API integration |
| Signals | Live pipeline | Real extraction + generation |

**Isolation:** Backtest reads only from public yfinance; never touches live database.

## Signal Filtering

The backtest applies **strict filtering** to ensure clean analysis:

```
All signals
   ├─ confidence = 98 ✓ (keep)
   │  ├─ MARKET_PURCHASE ✓
   │  └─ MARKET_SELL ✓
   │
   └─ confidence < 98 ✗ (exclude)
      ├─ confidence = 50 (off-market, conflicting)
      ├─ OPTION_EXERCISE (non-actionable)
      ├─ SHARE_AWARD (non-actionable)
      └─ UNKNOWN (data quality)
```

**Rationale:**
- Confidence=98: Clean market transactions, no ambiguity
- Confidence=50: Either off-market (negotiated, harder to interpret) or conflicting circumstances_others (possible misclassification)
- Non-actionable: Corporate actions, not insider choice

This conservative approach trades **statistical power for analytical clarity**.

## Statistical Interpretation

### When Results Are Meaningful

**Criterion (both required):**
1. |t-statistic| > 2.0
2. Bootstrap 95% CI does NOT include 0

### Example Results

**Scenario A (Meaningful):**
```
N=120, Mean=+1.5%, t=2.4, p=0.019, CI=[+0.2%, +2.8%]
→ Both criteria met; potentially meaningful
```

**Scenario B (Weak evidence):**
```
N=120, Mean=+1.2%, t=1.8, p=0.072, CI=[-0.1%, +2.5%]
→ CI includes 0; inconclusive (p > 0.05)
```

**Scenario C (False positive risk):**
```
N=20, Mean=+2.0%, t=2.1, p=0.048, CI=[-0.5%, +4.5%]
→ Small N with wide CI; not reliable (CI crosses 0)
```

## Caveats (Must Include in Any Report)

When presenting backtest results, always include:

1. **Sample size:** "We analyzed X insider events over Y-month period"
2. **Survivorship bias:** "Results exclude delisted stocks"
3. **Illiquidity:** "Bid-ask spread costs not modeled; material for small-cap stocks"
4. **Multiple testing:** "No correction for multiple comparisons across horizons/volume buckets"
5. **Causation:** "Statistical significance does not prove market inefficiency"
6. **Past performance:** "Results are not predictive; for research only"

## Common Pitfalls

### ❌ Over-interpreting Small Groups
```
N=5 events, Mean=+5%, CI=[-2%, +12%]
→ Way too small; don't report as finding
```

### ❌ Cherry-Picking Best Result
```
Tested 20 subgroups, 1 has p < 0.05
→ Expected by chance (5% false positive rate); need multiple testing correction
```

### ❌ Assuming Causation
```
"Insider buys predict +2% return → trade this signal"
→ May reflect sector rotation, market cycle, or confound; not trading rule
```

### ❌ Ignoring Illiquidity
```
Backtest shows +1.5% abnormal return for illiquid small-cap
→ Real bid-ask spread may be 2-3%; result economically zero
```

## Future Enhancements

### Short-term
1. **Scraper integration:** Automate filing fetching
2. **Volume adjustment:** Add bid-ask spread by volume bucket
3. **Fama-French adjustment:** 3-factor return modeling

### Medium-term
1. **Causality validation:** Event-study regression, placebo tests
2. **Insider reputation:** Weight by insider's past trading success
3. **Cross-validation:** Train-test split for robustness

### Long-term
1. **Real-time backtesting:** Continuously update on new filings
2. **Trading simulation:** With transaction costs and slippage
3. **Multi-strategy combination:** Combine with technical, fundamental signals

## Running the Backtest

### Quick Run (All Stages)
```bash
bash research/run_backtest.sh
```

### Individual Stages
```bash
python research/coverage.py    # 2-5 minutes
python research/backtest.py    # 10-20 minutes (depends on filing volume)
python research/analyze.py     # 1-2 minutes
```

### Customize
Edit Python files directly to adjust:
- Historical window (default 12 months)
- Return horizons (default 1, 5, 20 days)
- Clustering window (default 14 days)
- Volume buckets (default tertiles)

## Troubleshooting

### No events extracted
- Check filing scraper (`backtest.py._fetch_filings()`)
- May need scraper API integration
- Run with `logging.basicConfig(level=logging.DEBUG)` to see errors

### Yfinance data not available
- Some stocks may have sparse data
- Check `coverage.csv` for data availability
- Try running during off-peak hours (rate limiting)

### Empty report tables
- May have N < 2 in a subgroup
- Check `events.json` for event count
- Adjust analysis.py filters if needed

## Questions?

- **Implementation:** See `research/README.md`
- **Methodology:** See `docs/BACKTEST_DESIGN.md`
- **Quick reference:** See `research/QUICKSTART.md`

