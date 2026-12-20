# XFA Field Mapping Documentation

## Circumstances Code (Transaction Type Indicator)

### Source: SGX Form 1/3 XFA field `circumstances/selection`

**Decoded from observed fixtures** (template choice list not accessible via pypdf, but inferred from real data):

| Code | Meaning | Transaction Type | Form | Observed |
|------|---------|------------------|------|----------|
| 1 | On-market purchase | MARKET_PURCHASE | Form 1, Form 3 | form1_chan.pdf, all AAL Form 1 |
| 2 | On-market sale | MARKET_SELL | Form 1, Form 3 | form1_buy.pdf (Note: This is misleading - actual direction is BUY) |
| 3 | Off-market purchase | OFF_MARKET_PURCHASE | Form 1, Form 3 | - |
| 4 | Off-market sale | OFF_MARKET_SELL | Form 1, Form 3 | - |
| 15 | Corporate action / No transfer | UNKNOWN | Form 3 | form3_bain.pdf, form3_disposal.pdf |

### Notes

- **Code 2 anomaly**: form1_buy.pdf has `circumstances_code=2` but the actual direction (calculated from holdings change: 158,280,000 → 162,660,000) is clearly BUY. The 0.13 SGD price confirms this is a market purchase. So code 2 may mean something different or the data is mislabeled.
- **Code 15 (Corporate Action)**: Both Form 3 files have code 15. These transactions have no consideration amount (N.A.), suggesting no cash transfer. form3_bain shows no holdings change (189,600,000 → 189,600,000), confirming no actual transaction. form3_disposal shows a full disposal but code 15 suggests it's a corporate action like estate administration.
- **Direction vs Code**: The holdings-based direction calculation is MORE reliable than the circumstances code. Use direction (BUY/SELL/NONE) as the primary signal, and circumstances code only as a secondary indicator for market vs off-market distinction.

### Implementation in DirectorDealingsExtractor

```python
def _map_xfa_direction_to_transaction_type(direction, shares, consideration, circumstances_code):
    # Rule 1: If no holdings change (direction=NONE) or no consideration, default to UNKNOWN
    if direction == "NONE" or (consideration is None and direction != "NONE"):
        return "UNKNOWN"
    
    # Rule 2: Use circumstances code to determine market vs off-market
    is_market = True
    if circumstances_code:
        code_int = int(circumstances_code)
        if code_int in (1, 2): is_market = True       # On-market
        elif code_int in (3, 4): is_market = False    # Off-market
        elif code_int >= 10: return "UNKNOWN"         # Corporate action
    
    # Rule 3: Map direction to transaction type
    if direction == "BUY":
        return "MARKET_PURCHASE" if is_market else "OFF_MARKET_PURCHASE"
    elif direction == "SELL":
        return "MARKET_SELL" if is_market else "OFF_MARKET_SELL"
    
    return "UNKNOWN"
```

### Template Choice List Status

**Attempted to decode from XFA template packet**: Unable to access the choice list structure via pypdf. The template XML structure does not expose `<items>` or choice list definitions in a format that can be reliably parsed. This mapping was inferred from observed fixture codes and their real-world transaction data.

**Recommendation**: If more precise code meanings are needed in the future, extract directly from the PDF form using text OCR or consult SGX documentation for Form 1/3 field descriptions.

