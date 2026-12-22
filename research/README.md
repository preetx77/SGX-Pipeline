# Research: Backtest Module

A standalone backtest of insider trading signals against historical market data. Does not touch the live pipeline.

## Structure

```
research/
├── coverage.py          # Data coverage check (yfinance availability)
├── backtest.py          # Main backtest engine
├── analyze.py           # Analysis and markdown report generation
├── coverage.csv         # Output: price data availability by stock
├── events.json          # Output: extracted backtest events
└── results.md           # Output: analysis report (markdown)
```

## Workflow

### Step 1: Check Coverage

```bash
python research/coverage.py
```

Checks yfinance data availability for all 1000+ stocks in watchlist:
- Tests each stock code with `.SI` suffix (Singapore Exchange)
- Also tests ^STI index
- Outputs `research/coverage.csv` with:
  - `code`: Stock code
  - `has_prices`: Boolean - data available?
  - `first_date`, `last_date`: Data range
  - `avg_daily_volume`: Average volume
  - `num_days`: Trading days available

**Decision rule:** If coverage < 50%, backtest stops (insufficient data).

### Step 2: Run Backtest

```bash
python research/backtest.py
```

Fetches historical director-dealing filings and runs extraction:
1. For each covered stock, fetch filings from last 12-24 months
2. Run `extract_all()` → `generate()` pipeline on each filing
3. Keep only **MARKET_PURCHASE / MARKET_SELL with confidence=98** (clean signals)
4. For each signal:
   - Get entry price: first close AFTER announcement
   - If announcement after 5pm SGT, use next trading day
   - Calculate stock returns at 1, 5, 20 trading days
   - Calculate STI returns over same period
   - Compute abnormal return = stock return - STI return
5. Store all events in `research/events.json`

### Step 3: Analyze Results

```bash
python research/analyze.py
```

Computes statistics and generates `research/results.md`:

**Main results (all events):**
- By signal type: MARKET_PURCHASE vs MARKET_SELL
- By clustering: Single insider vs multi-insider (3+ within 14 days)
- By volume bucket: Low / Medium / High average daily volume

**For each group, report:**
- N: Number of events
- Mean abnormal return
- Median abnormal return
- Hit rate (% of positive returns)
- t-statistic (test vs 0 return)
- p-value
- Bootstrap 95% confidence interval

## Interpretation

**Meaningful finding requires BOTH:**
1. t-statistic |t| > 2.0 (roughly p < 0.05)
2. Bootstrap 95% CI does not straddle 0

If only t-stat is significant but CI includes 0, or vice versa → not reliable.

## Key Limitations

1. **Sample size:** Limited number of publicly disclosed insider transactions
2. **Survivorship bias:** Only covers non-delisted stocks
3. **Illiquidity:** Bid-ask spread costs not included; material for small-cap stocks
4. **Look-ahead bias (partial):** Simplified announcement time handling
5. **No accounting for confounds:** Market-wide effects, sector rotation, etc.
6. **Multiple testing:** No correction for comparing many subgroups
7. **Non-causal:** Even strong statistical results do not prove market inefficiency

## Output Files

| File | Purpose |
|------|---------|
| `coverage.csv` | Yfinance data availability by stock |
| `events.json` | Extracted backtest events (raw) |
| `results.md` | Analysis report (markdown, human-readable) |

## Configuration

Edit these to customize:
- `research/coverage.py`: Change period or yfinance parameters
- `research/backtest.py`: Modify `num_months`, entry logic, return horizons
- `research/analyze.py`: Change clustering window (default 14 days), volume buckets

## Notes

- **Never writes to live database:** All data stored in `research/` directory
- **Can be run offline:** Caches price data to avoid re-fetching
- **Requires watchlist:** Uses `config/watchlist_1000.py`
- **Requires extractor/generator:** Uses real `extract_all()` → `generate()` pipeline

