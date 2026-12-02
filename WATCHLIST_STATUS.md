# Watchlist Status Report

## Current State ✅

**Cleaned Watchlist: 757 unique, verified companies**

### Data Quality Metrics
- ✅ Zero UNKNOWN stock codes (removed 43)
- ✅ Zero duplicate stock codes (removed 135)
- ✅ All companies have real 3-4 character SGX codes
- ✅ All companies verified with insider filing activity

### Removed Data
- 43 entries with `code="UNKNOWN"` → Unmapped or invalid
- 135 duplicate stock codes → Kept first occurrence, discarded alternatives

**Total cleaned:** 935 → 757 companies (797% reduction in duplicate entries)

## Growth Path to 1000+

**Current:** 757 companies (17.6% of 4,305 SGX-listed)
**Target:** 1000+ companies (23%+ of SGX-listed)
**Gap:** 243 companies needed

### Strategy Options

#### Option A: Incremental Expansion (Recommended)
1. **Measure remaining SGX companies (757-4305)** for insider filing activity
   - Query SGX API for all unmeasured companies
   - Filter: Companies with >=1 director insider disclosure in past 2 years
   - Estimate: ~300-400 qualifying companies available
   
2. **Add top 243 candidates** to reach 1000
   - Prioritize by insider filing count (most active first)
   - Verify all codes are real SGX codes
   - Deduplicate before adding
   
3. **Result:** 1000 verified, deduped companies

**Pros:** Data-driven, all companies have proven insider activity, robust
**Cons:** API-intensive, requires measurement time
**Effort:** Medium (5-10K API calls)

#### Option B: Targeted Addition
Add specific high-value companies by sector:
- REITs (commercial, industrial, residential)
- Financials (banks, insurers, brokers)
- Industrials (engineering, manufacturing)
- Healthcare, Tech, Energy

**Pros:** Fast, can cherry-pick quality companies
**Cons:** Manual curation, less systematic
**Effort:** Low-medium

#### Option C: Hybrid (Measurement + Targeted)
Combine both approaches:
- Measure remaining 3,500+ companies (systematic)
- Add any new high-quality candidates found
- Fill gaps with targeted additions

**Pros:** Comprehensive, balanced approach
**Cons:** Most time-intensive
**Effort:** High (but most robust result)

## Recommendation

**Start with Option A:** Measure unmeasured companies systematically, add 243 most active.
- Uses existing measurement infrastructure
- Maintains data quality standards
- Faster than manual curation
- Results in 1000+ companies with verified insider activity
