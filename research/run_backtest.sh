#!/bin/bash
# Quick-start backtest runner

set -e

echo "================================"
echo "SGX Insider Signals Backtest"
echo "================================"
echo ""

echo "Step 1: Checking data coverage..."
python research/coverage.py

echo ""
echo "Step 2: Running backtest..."
python research/backtest.py

echo ""
echo "Step 3: Analyzing results..."
python research/analyze.py

echo ""
echo "================================"
echo "Backtest complete!"
echo "Report: research/results.md"
echo "Events: research/events.json"
echo "Coverage: research/coverage.csv"
echo "================================"

