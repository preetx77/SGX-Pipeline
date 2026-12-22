"""Test conflicting filings detection."""

from types import SimpleNamespace as NS
from services.signals.insider_signal_generator import InsiderSignalGenerator
from models.director_dealing import DirectorDealing


def test_conflicting_market_purchase_with_others_text():
    """When code=1 (MARKET_PURCHASE) but form has conflicting 'others' text, set confidence=50"""
    dealing = DirectorDealing(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST',
        director_name='John Doe',
        transaction_type='MARKET_PURCHASE',
        shares=1000,
        price=1.50,
        value=1500.0,
        trans_seq='A'
    )
    # Add conflicting text
    dealing.circumstances_others_text = "Exercise of nil-paid options"  # Contradicts code 1
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 50.0, f"Expected confidence=50 for conflicting text, got {signal.confidence}"
    assert "conflicting" in signal.reason.lower(), f"Expected 'conflicting' in reason: {signal.reason}"


def test_clean_market_sell_no_conflict():
    """Code=8 (MARKET_SELL) with no "others" text keeps normal confidence"""
    dealing = DirectorDealing(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST',
        director_name='John Doe',
        transaction_type='MARKET_SELL',
        shares=1000,
        price=1.50,
        value=1500.0,
        trans_seq='A'
    )
    # No circumstances_others_text attribute (clean)
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 98.0, f"Expected confidence=98 for clean filing, got {signal.confidence}"
    assert "conflicting" not in signal.reason.lower()


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
