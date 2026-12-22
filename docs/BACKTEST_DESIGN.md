# Insider Signal Backtest Design

## Overview

The backtest module (`research/`) is a **standalone, non-invasive** analysis of historical insider trading signals against market returns. It does not modify the live pipeline, database, or any production code.

**Goal:** Determine if insider trading signals (particularly MARKET_PURCHASE and MARKET_SELL with high confidence) predict abnormal stock returns.

## Architecture

### Three-Stage Pipeline

#### Stage 1: Coverage Check (`research/coverage.py`)

**Input:** Watchlist of 1000+ SGX stocks

**Process:**
1. For each stock, attempt to fetch last 2 years of daily prices via yfinance
2. Add `.SI` suffix for Singapore Exchange codes
3. Also test ^STI index

**Output:** `research/coverage.csv`
- `code`: Stock code
- `has_prices`: Boolean
- `first_date`, `last_date`: Data range
- `avg_daily_volume`: Mean volume (for bucketing later)
- `num_days`: Trading days available

**Decision Rule:** If coverage < 50%, stop. Data too sparse for meaningful backtest.

#### Stage 2: Backtest (`research/backtest.py`)

**Input:** 
- Covered stocks from Stage 1
- Last 12-24 months of director-dealing filings (from SGX scraper)

**Process for each filing:**
1. Run extraction pipeline: `extract_all()` → `generate()`
2. Keep only signals with:
   - `signal=True` (actionable)
   - `confidence=98.0` (high confidence, clean transactions)
   - `signal_type in ['INSIDER_BUY', 'INSIDER_SELL']`
3. Discard: confidence=50 (conflicting text, off-market), all non-actionable types

**Entry timing (avoid look-ahead bias):**
- Announcement date: exact timestamp from SGX filing
- If announcement after 5pm SGT (market close), use next trading day's close
- Otherwise use same day's close (if available)

**Return measurement (trading days, not calendar days):**
- Measure at: 1, 5, 20 trading days after entry
- Stock return: (price_at_horizon - entry_price) / entry_price
- STI return: Same calculation on ^STI index
- Abnormal return: stock_return - STI_return

**Output:** `research/events.json`
- One JSON object per event
- Fields: stock_code, announcement_id, announcement_date, transaction_type, shares, price, entry_date, entry_price, returns, abnormal_returns

#### Stage 3: Analysis (`research/analyze.py`)

**Input:** events.json + coverage.csv

**Process:**

1. **Aggregate statistics** (all events):
   - By signal type: MARKET_PURCHASE vs MARKET_SELL
   - For each: mean, median, std dev, hit rate, t-stat, p-value, bootstrap CI

2. **Multi-insider clustering:**
   - Define "event" as a director-dealing announcement
   - Cluster buys: for each buy, count other purchases within ±14 days, same stock
   - Split: multi-insider (3+ in window) vs single
   - Report: mean abnormal return, t-stat, CI for each group

3. **Volume bucketing:**
   - Tertile split of average daily volume (from coverage.csv)
   - Buckets: low, medium, high
   - Report: mean abnormal return, t-stat, CI for each bucket

**Statistical reporting:**
- N: event count
- Mean: arithmetic mean abnormal return
- Median: median abnormal return
- Std Dev: standard deviation
- Hit rate: % of events with positive return
- t-statistic: test H0: mean abnormal return = 0
- p-value: two-tailed p-value
- Bootstrap CI: 95% confidence interval (10,000 resamples)

**Output:** `research/results.md` (markdown report)

## Signal Selection

### Why confidence=98 only?

The backtest uses a **highly conservative filter**:
- Confidence 98: MARKET_PURCHASE / MARKET_SELL with no conflicting circumstances_others text
- Excludes confidence 50: OFF-MARKET transactions, conflicting filings

**Rationale:**
- Cleaner signal = easier to study market reaction
- Avoids confounding ambiguous filings (possible option exercises misclassified, etc.)
- Trades off power for precision

### Transaction types in backtest

Included:
- MARKET_PURCHASE (confidence 98)
- MARKET_SELL (confidence 98)

Excluded:
- OFF_MARKET_PURCHASE/SELL (confidence 50 by design - negotiated, harder to interpret)
- OPTION_EXERCISE (non-actionable)
- SHARE_AWARD, RIGHTS_ISSUE, BONUS (non-actionable)
- UNKNOWN (data quality issue)

## Key Design Decisions

### 1. Announcement Date vs Transaction Date

**Chosen:** Announcement date (filing timestamp from SGX)

**Rationale:**
- Market reacts to public disclosure, not private transaction
- Prevents look-ahead bias (only use public information)
- Transaction date may occur before announcement; using it would be cheating

### 2. Entry Price: First Close After Announcement

**Chosen:** Next trading day's close (if announced after 5pm), same day's close otherwise

**Rationale:**
- Assumes investor acts on news release
- Avoids intraday timing ambiguity
- Simple, implementable on real execution
- Partial day risk: if announced mid-day, may miss same-day entry; accepted as realistic

### 3. Return Horizon: Trading Days Not Calendar Days

**Chosen:** Trading days (1, 5, 20)

**Rationale:**
- Market shocks only occur on trading days
- Consistent with academic literature
- Easier to implement on actual market data

### 4. Abnormal Return Calculation

**Chosen:** Market-adjusted return (stock return - STI return)

**Rationale:**
- Simple, standard approach
- Removes overall market movement
- Captures "did insiders pick relative winners/losers"
- No need for multi-factor model risk adjustment (simplicity)

### 5. Bootstrap Confidence Intervals

**Chosen:** 10,000 resamples, percentile method

**Rationale:**
- More robust than t-based CI for small samples
- Makes no distributional assumptions
- Standard in event studies

## Interpretation

### When is a result "meaningful"?

**BOTH conditions required:**
1. |t-statistic| > 2.0 (roughly p < 0.05 for N ~= 30+)
2. Bootstrap 95% CI does NOT include 0

**If only condition 1:**
- May be false positive from small sample noise
- CI includes 0 → cannot rule out effect is null

**If only condition 2:**
- CI wide but excludes 0 → borderline
- Check t-stat; if p > 0.10, treat as weak evidence

**Example interpretation:**
- Mean abnormal return: +2.5%, t=2.3, p=0.028, CI=[0.1%, 4.9%]
- Result: Both conditions met → potentially meaningful

## Caveats

### 1. Sample Size Limitations
- Insider transactions are rare; expect ~100-500 events total
- Subgroups (multi-insider vs single) much smaller
- Results not robust to even small changes in filter

### 2. Survivorship Bias
- Backtest only includes non-delisted, still-listed stocks
- Delisted stocks missing (may have survived longer with insider selling)
- Sample biased toward successful companies

### 3. Illiquidity Costs
- Bid-ask spread not modeled
- Impact on small-cap stocks substantial (can exceed mean abnormal return)
- Entry/exit at "market close" is idealization; real execution would miss spread

### 4. Look-Ahead Bias (Partial)
- Announcement time simplified (morning vs evening)
- May miss intraday timing details
- Conservative: assumes next trading day for conservative estimate

### 5. Multiple Testing
- Testing many subgroups (by type, cluster, volume)
- No correction for multiple comparisons
- Expected false positives: ~5% of tests at p < 0.05

### 6. Non-Causal
- Statistical significance ≠ market inefficiency
- Could reflect confounds: sector rotation, market cycles, etc.
- Cannot prove trading rule would work in future

### 7. Past Performance
- Historical results do not predict future returns
- Backtest is for research/understanding only
- Not suitable for trading without additional validation

## Output Interpretation

### coverage.csv
- Use to verify data quality before backtest
- Stocks with sparse data (few trading days) less reliable

### events.json
- Raw material for further analysis
- Can be loaded into pandas for custom queries
- Includes all fields needed for attribution analysis

### results.md
- Executive summary with tables
- Presents statistics without interpretation (reader decides)
- Includes caveats section (required reading)

## Limitations of Current Implementation

### 1. Filing Data Integration Incomplete
- Backtest currently stubs out `_fetch_filings()` 
- Real implementation needs scraper API integration
- Need to map filing documents to PDFs for extraction

### 2. No Multi-Transaction Clustering
- Currently treats each transaction independently
- Future: cluster transactions by director/date window for stronger signal

### 3. Simple Entry Logic
- Does not handle corporate actions (splits, mergers)
- Does not handle delisting mid-horizon
- No adjustment for bid-ask spread

### 4. No Subset Rebalancing
- Returns calculated on existing positions only
- No simulation of portfolio weighting, rebalancing

## Future Extensions

1. **Causality check:** Placebo tests (randomized dates), event-study regression
2. **Cost modeling:** Add bid-ask spread by volume bucket
3. **Multi-factor adjustment:** Fama-French 3-factor or similar
4. **Insider reputation:** Weight by insider's past trading success
5. **Cross-validation:** Train on 12 months, test on holdout 3-6 months
6. **Real filings integration:** Automate PDF download and extraction

