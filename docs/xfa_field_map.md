# XFA Field Mapping Documentation

## Circumstances Code (Transaction Type Indicator)

### REAL Form 1/3 XFA `circumstances/selection` Values

Decoded from XFA template choice lists (exclGroup elements):

#### Form 1 Circumstances Codes (All codes 1-15 available)
| Code | Meaning | Category | Actionable | Maps To |
|------|---------|----------|-----------|---------|
| 1 | Market transaction (acquisition) | Market | ✓ Yes | MARKET_PURCHASE |
| 2 | Off-market transaction (married deals) | Off-market | ✓ Yes | OFF_MARKET_PURCHASE |
| 3 | Physical settlement of derivatives | Corporate | ✗ No | UNKNOWN |
| 4 | Rights issue | Corporate | ✗ No | RIGHTS_ISSUE |
| 5 | Placement | Corporate | ✗ No | UNKNOWN |
| 6 | Conversion/exercise of rights/options | Corporate | ✓ Yes | OPTION_EXERCISE |
| 8 | Market transaction (disposal) | Market | ✓ Yes | MARKET_SELL |
| 9 | Off-market transaction (disposal) | Off-market | ✓ Yes | OFF_MARKET_SELL |
| 10 | Acceptance of employee options/awards | Corporate | ✗ No | SHARE_AWARD |
| 11 | Vesting of share awards | Corporate | ✗ No | SHARE_AWARD |
| 12 | Exercise of employee share options | Corporate | ✓ Yes | OPTION_EXERCISE |
| 13 | Acceptance of take-over offer | Corporate | ✗ No | UNKNOWN |
| 14 | Corporate action (specify) | Corporate | ✗ No | UNKNOWN |
| 15 | Others (specify) | Unknown | ✗ No | UNKNOWN |

#### Form 3 Circumstances Codes (Subset: 1-6, 8, 9, 13-15 only - NO codes 10, 11, 12)
| Code | Meaning | Category | Actionable | Maps To |
|------|---------|----------|-----------|---------|
| 1 | Market transaction (acquisition) | Market | ✓ Yes | MARKET_PURCHASE |
| 2 | Off-market transaction (married deals) | Off-market | ✓ Yes | OFF_MARKET_PURCHASE |
| 3 | Physical settlement of derivatives | Corporate | ✗ No | UNKNOWN |
| 4 | Rights issue | Corporate | ✗ No | RIGHTS_ISSUE |
| 5 | Placement | Corporate | ✗ No | UNKNOWN |
| 6 | Conversion/exercise of rights/options | Corporate | ✓ Yes | OPTION_EXERCISE |
| 8 | Market transaction (disposal) | Market | ✓ Yes | MARKET_SELL |
| 9 | Off-market transaction (disposal) | Off-market | ✓ Yes | OFF_MARKET_SELL |
| 13 | Acceptance of take-over offer | Corporate | ✗ No | UNKNOWN |
| 14 | Corporate action (specify) | Corporate | ✗ No | UNKNOWN |
| 15 | Others (specify) | Unknown | ✗ No | UNKNOWN |

### Mapping Rules

```
1. Direct mapping:
   - Code 1 → MARKET_PURCHASE (requires holdings increase)
   - Code 2 → OFF_MARKET_PURCHASE (requires holdings increase)
   - Code 8 → MARKET_SELL (requires holdings decrease)
   - Code 9 → OFF_MARKET_SELL (requires holdings decrease)
   - Code 4 → RIGHTS_ISSUE (non-actionable)
   - Code 6 → OPTION_EXERCISE (actionable, creates signal)
   - Code 12 (Form 1 only) → OPTION_EXERCISE (actionable, creates signal)
   - Code 10, 11 (Form 1 only) → SHARE_AWARD (non-actionable)

2. Invalid combinations (direction/code mismatch):
   - Code 1 with holdings decrease → UNKNOWN
   - Code 8 with holdings increase → UNKNOWN
   - Code 2/9 with no consideration → UNKNOWN (married deals require proof)

3. Non-actionable/Unknown codes:
   - Codes 3, 5, 13, 14, 15 → UNKNOWN (never create signals)
   - Any unknown/unmapped code → UNKNOWN

4. Direction is from holdings_before vs holdings_after:
   - Increase → potential BUY/acquisition
   - Decrease → potential SELL/disposal
   - No change → NONE (not a transaction)
```

### Verified Fixture Data

**Form 1 Examples (Actionable):**
- form1_buy.pdf: code=2, direction=BUY (holdings 158,280,000 → 162,660,000, +4,380,000) → **OFF_MARKET_PURCHASE** ✓
- form1_chan.pdf: code=1, direction=BUY (holdings 0 → 100,000, +100,000) → **MARKET_PURCHASE** ✓
- 505_disposal_1.pdf: code=8, direction=SELL (holdings 500,000 → 100,000, -400,000) → **MARKET_SELL** ✓
- BHU_option_exercise.pdf: code=12, direction=BUY (holdings 47,514,942 → 48,008,942, +494,000) → **OPTION_EXERCISE** ✓
- AAL 20250828+: code=1, direction=BUY (multiple trans) → **MARKET_PURCHASE** ✓

**Form 1 Examples (Non-Actionable):**
- 1F1_rights_issue.pdf: code=4, direction=NONE (holdings 0 → null, no change detected) → **RIGHTS_ISSUE** (non-actionable) ✓
- 42C_share_award.pdf: code=10, direction=NONE (holdings 0 → null, no change detected) → **SHARE_AWARD** (non-actionable) ✓

**Form 3 Examples:**
- form3_disposal.pdf: code=15, direction=SELL (holdings 158,280,000 → 0) → **UNKNOWN** (non-actionable) ✓
- form3_bain.pdf: code=15, direction=NONE (no holdings change) → **UNKNOWN** (non-actionable) ✓

### Form 1 & Form 3 XFA Template Decoding

**Form 1 Path:** `data/SFA289/Form1/Part3/Transaction[@seq]/circumstances/selection`
**Form 3 Path:** `data/SFA289/Form3/Part2/Transaction[@seq]/circumstances/selection`

Note: Form 3 XFA template has fewer circumstance codes available (1-6, 8, 9, 13-15 only). Employee share award codes (10, 11, 12) are not applicable to Form 3 filings.

