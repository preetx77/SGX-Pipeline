# XFA Field Mapping - Real SGX Form 1/3 Structure

## Verified XFA Structure (from actual PDFs)

### Form 1 (Director Dealings)

**Root path**: `/datasets/data/SFA289/Form1/`

**Director Information**:
- Director name: `Part1/nameDirector`
- Listed issuer: `Part1/listedIssuer/name`
- Notification date: `Part1/listedIssuer/dateNotification`

**Transactions** (multiple possible):
- Path: `Part3/Transaction[@transSeq="A"]` (also B, C, etc. for multiple transactions)
- Each transaction contains:
  - `dateAquisition` - Date (typo in XFA: "Aquisition" not "Acquisition")
  - `numShares` - Number of shares (format: "4,380,000" or "N.A.")
  - `amtConsideration` - Amount (format: "$569,400.00" or "N.A.")
  - `circumstances/selection` - Numeric code for transaction type
  - `typeSecurity/ord|opt|othx|...` - Security type (1 = applies)
    - `ord` = ordinary shares
    - `opt` = options
    - `othx` = other securities

**Holdings** (per security type):
- Path: `T1Ord/before|after/num/di|de|tot` (and T2Othx, T3Opt, etc.)
- `before/num/tot` - Total holdings before (all holdings)
- `after/num/tot` - Total holdings after (all holdings)
- `di` - Direct interests
- `de` - Deemed interests

### Form 3 (Substantial Shareholder Dealings)

**Root path**: `/datasets/data/SFA289/Form3/`

**Shareholder Information**:
- Shareholder name: `Part2/nameSubstantialShareholder`
- Listed issuer: `Part1/listedIssuer/name` (or similar structure)
- Notification date: `Part1/listedIssuer/dateNotification`

**Transactions** (multiple possible):
- Path: `Part2/Transaction[@transSeq="A"]` (also B, C, etc.)
- Same structure as Form 1 transactions

## Direction Calculation (REQUIRED - Never text heuristics)

**Algorithm per Transaction:**
1. Calculate: `change = sum(after total holdings) - sum(before total holdings)`
2. If `change > 0` → **BUY**
3. If `change < 0` → **SELL**
4. If `change = 0` → **NONE**

**Apply PER transaction and PER security type independently.**

## Transaction Type Codes (circumstances/selection)

Codes are extracted from XFA template packet. Meanings derived from choice list in template:

| Code | Meaning | Market Type | Notes |
|------|---------|-------------|-------|
| (TO BE EXTRACTED) | (from template) | (derived) | (clarity) |

**Status**: Extract from reader.xfa['template'] choice lists.

## Field Extraction Rules

### Shares (numShares)
- Format: "4,380,000" or "N.A."
- Strip commas: `"4,380,000"` → `4380000`
- Handle "N.A." → `None`

### Consideration (amtConsideration)
- Format: "$569,400.00" or "N.A."
- Strip `$` and commas: `"$569,400.00"` → `569400.00`
- Handle "N.A." → `None`

### Price Per Share
- **ONLY calculate** if both shares AND consideration exist and are not None
- Formula: `price = consideration / shares`
- Example: `569400.00 / 4380000 = 0.13` per share

### Holdings Before/After
- Use `before/num/tot` and `after/num/tot` for total holdings
- If only `di` (direct) available, use that
- If only `de` (deemed) available, use that
- Prefer `tot` (total) when available

### Date
- Field: `dateAquisition` (note: XFA has typo)
- Format: typically YYYY-MM-DD or similar

### Director/Shareholder Name
- Form 1: `Part1/nameDirector`
- Form 3: `Part2/nameSubstantialShareholder`

## Important Notes

- **NO bare "type" tags**: `listedIssuer/type` is NOT transaction type. Ignore it.
- **Template parsing needed**: Extract choice codes from `reader.xfa['template']`
- **Multiple transactions**: Each `Transaction[@transSeq]` is separate
- **XFA has typos**: "dateAquisition" (not Acquisition), watch for similar issues

## Status

✅ Structure verified on real PDFs
⏳ Template codes to be extracted
⏳ All 10 fixtures to be parsed

