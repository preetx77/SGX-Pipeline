# XFA Field Mapping for SGX Director Dealings Forms

## Overview
This document maps the actual XFA field names found in SGX Form 1 (Director Dealings) and Form 3 (Substantial Shareholder Dealings) PDFs to our extraction model.

## Form 1 (Director Dealings) - XFA Fields

### Person Information
- **Director Name**: XML tags to discover: `name`, `directorName`, `nameOfDirector`
  - Status: PENDING DISCOVERY from real PDFs

### Transaction Details
- **Transaction Type** (Acquisition vs Disposal): 
  - XML tags: `acquisitionOrDisposal`, `transactionType`
  - Values: "Acquisition" (BUY) | "Disposal" (SELL)
  - Status: PENDING DISCOVERY

- **Transaction Date**:
  - XML tags: `dateTransaction`, `date`, `transactionDate`
  - Format: YYYY-MM-DD (verify from actual PDFs)
  - Status: PENDING DISCOVERY

### Shares Information
- **Number of Shares**:
  - For acquisitions: `numberSharesAcquired`
  - For disposals: `numberSharesDisposed`
  - Generic: `numberShares`
  - Status: PENDING DISCOVERY

### Price Information
- **Price Per Share**:
  - XML tags: `pricePerShare`, `price`
  - Status: PENDING DISCOVERY

- **Consideration**:
  - XML tags: `consideration`, `totalConsideration`
  - Status: PENDING DISCOVERY

### Market Type
- **On-Market vs Off-Market**:
  - XML tags: `marketType`, `marketTypeOnMarket`, `offMarket`
  - Values: ON_MARKET (checked box 1) | OFF_MARKET (checked box 2)
  - Status: PENDING DISCOVERY - **NOTE**: Off-market deals may appear as checkbox states not visible in plain text extraction

### Holdings
- **Holdings Before**:
  - XML tags: `holdingsNumberOfShares`, `numberSharesBefore`
  - Status: PENDING DISCOVERY

- **Holdings After**:
  - XML tags: `afterNumberOfShares`, `numberSharesAfter`
  - Status: PENDING DISCOVERY

## Form 3 (Substantial Shareholder) - XFA Fields

### Entity Information
- **Shareholder Name**:
  - XML tags: `nameShareholder`, `shareholderName`, `name`
  - Status: PENDING DISCOVERY

### Transaction Details
Similar to Form 1, with shareholder context:
- Transaction Type (Acquisition/Disposal)
- Transaction Date
- Number of Shares
- Market Type (ON_MARKET / OFF_MARKET)

## Discovery Status

**PDFs Examined**: 10 real fixtures
**Fields Located**: PENDING - requires XFA XML extraction from fixtures

### Next Steps
1. Extract XFA XML from each test PDF
2. Identify actual `<field>` names in datasets section
3. Map to extraction model fields
4. Verify on-market/off-market checkbox detection capability

## Implementation Notes

### XFA vs Text Extraction
- **XFA First** (Preferred): Extract from XFA datasets using field names
- **Fallback to Text**: Use regex/heuristics if XFA not found

### Off-Market Detection
- **Current Issue**: Off-market deals appear as unchecked checkboxes in plain text
- **XFA Solution**: Should have explicit field for market type
- **Verification Needed**: Confirm XFA field names capture this correctly

