# Research Module Index

## Purpose

Standalone backtest system for insider trading signals. Tests whether SGX insider transactions predict abnormal stock returns. **Completely isolated from live pipeline** - never modifies production systems.

## Quick Navigation

### For Quick Start
→ Read `QUICKSTART.md` (5 minutes)
→ Run `bash research/run_backtest.sh`
→ View `results.md`

### For Full Understanding
→ Read `README.md` (complete module documentation)
→ Read `docs/BACKTEST_DESIGN.md` (design decisions)
→ Read `docs/RESEARCH_INTEGRATION.md` (pipeline integration)

### For Implementation
→ Read `coverage.py` (Stage 1: data check)
→ Read `backtest.py` (Stage 2: extraction)
→ Read `analyze.py` (Stage 3: statistics)

## Module Files

### Core Scripts

| File | Purpose | Time | Output |
|------|---------|------|--------|
| `coverage.py` | Check yfinance availability for 1000+ stocks | 2-5 min | `coverage.csv` |
| `backtest.py` | Extract signals and measure returns | 10-20 min | `events.json` |
| `analyze.py` | Compute statistics and generate report | 1-2 min | `results.md` |

### Output Data

| File | Format | Purpose | Audience |
|------|--------|---------|----------|
| `coverage.csv` | CSV | Stock data availability | Pre-check by analyst |
| `events.json` | JSON | Raw backtest events | Further analysis by data scientist |
| `results.md` | Markdown | Analysis report with tables | Final report for researcher |

### Documentation

| File | Purpose |
|------|---------|
| `INDEX.md` | This file (navigation guide) |
| `README.md` | Full module documentation |
| `QUICKSTART.md` | Quick start and troubleshooting |
| `../docs/BACKTEST_DESIGN.md` | Design methodology |
| `../docs/RESEARCH_INTEGRATION.md` | Integration with live pipeline |
| `../docs/BACKTEST_SUMMARY.md` | Technical summary |

### Utilities

| File | Purpose |
|------|---------|
| `run_backtest.sh` | Bash runner for all three stages |
| `__init__.py` | Module initialization |

## Workflow

```
Stage 1: Check Coverage
│
└─→ coverage.csv: 50%+ coverage?
    ├─ Yes → Continue
    └─ No  → Stop (insufficient data)

Stage 2: Run Backtest
│
├─→ Fetch filings for covered stocks (12-24 months)
├─→ Extract signals via pipeline (confidence=98 only)
├─→ Measure entry prices and returns (1, 5, 20 days)
└─→ events.json: All events with abnormal returns

Stage 3: Analyze Results
│
├─→ Split by: signal type, clustering, volume
├─→ Compute: mean, median, t-stat, bootstrap CI
└─→ results.md: Report with all tables
```

## Key Concepts

### Signal Filtering
- **Included:** MARKET_PURCHASE / MARKET_SELL with confidence=98
- **Excluded:** Confidence < 98 (off-market, conflicting), non-actionable types
- **Rationale:** Clean, unambiguous market transactions only

### Abnormal Return
- Stock return minus STI index return over same period
- Removes overall market movement
- Measured at 1, 5, 20 trading days after entry

### Meaningful Result
- **Both required:**
  1. t-statistic |t| > 2.0
  2. Bootstrap 95% CI does NOT include 0
- If only one met → weak evidence

### Entry Timing
- Event date: Announcement from SGX filing
- Entry price: First close AFTER announcement
- If announced after 5pm SGT → next trading day
- Avoids look-ahead bias

## Critical Caveats

⚠️ Always include in any report:
- Small sample size (100-500 insider events)
- Survivorship bias (delisted stocks missing)
- Illiquidity costs not modeled
- No correction for multiple testing
- Non-causal (correlation ≠ market inefficiency)
- Past performance not predictive
- Not suitable for trading without validation

## Safety Features

✅ Completely isolated (no pipeline modifications)
✅ Reads only from public yfinance
✅ Outputs to separate `research/` directory
✅ Can be safely deleted or re-run
✅ Zero impact on production systems

## Customization

Edit Python files to modify:
- **Historical window:** `num_months` in `backtest.py`
- **Return horizons:** `[1, 5, 20]` in `backtest.py`
- **Clustering window:** `days_window=14` in `analyze.py`
- **Volume buckets:** Quantiles in `analyze.py`

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Coverage file not found | Run `python research/coverage.py` first |
| No events extracted | Check filing scraper integration |
| Yfinance timeout | Retry (rate limiting); try off-peak hours |
| Empty report tables | Check events.json for N; may be too restrictive |
| CI includes 0 | Weak evidence; don't over-interpret |

## Common Questions

**Q: How long does backtest take?**
A: ~15-30 minutes total (5 min coverage + 20 min backtest + 2 min analysis)

**Q: Can I modify the signal filter?**
A: Yes, edit `backtest.py._extract_filing_signals()`. Confidence=98 recommended.

**Q: What if results show nothing?**
A: Check sample size; may have < 50 events. Try expanding filter or time window.

**Q: Can I use this for trading?**
A: No. For research only. Would need additional validation and cost modeling.

**Q: Why exclude confidence=50?**
A: Off-market (negotiated, harder to interpret) or conflicting circumstances text.

**Q: How do I interpret bootstrap CI?**
A: If CI does not cross 0, we're 95% confident mean is not zero.

## Version

**Version:** 1.0.0  
**Status:** Production-ready  
**Last updated:** 2024-12-22  
**Safety:** Fully isolated, non-invasive  

## Next Steps

1. Read `QUICKSTART.md`
2. Run `python research/coverage.py`
3. If coverage < 50%, stop
4. Otherwise run `python research/backtest.py`
5. Run `python research/analyze.py`
6. Read `results.md`
7. Review `docs/BACKTEST_DESIGN.md` for methodology
8. **Important:** Read all CAVEATS before interpreting results

---

**Navigation:** [QUICKSTART.md](QUICKSTART.md) | [README.md](README.md) | [../docs/BACKTEST_DESIGN.md](../docs/BACKTEST_DESIGN.md)

