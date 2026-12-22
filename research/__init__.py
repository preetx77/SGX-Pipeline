"""
Research module: Standalone backtest of insider signals.

Does not touch live pipeline. Run in sequence:
1. python research/coverage.py    # Check data availability
2. python research/backtest.py    # Run backtest on historical signals
3. python research/analyze.py     # Generate analysis report
"""

__version__ = "1.0.0"
__all__ = ['coverage', 'backtest', 'analyze']

