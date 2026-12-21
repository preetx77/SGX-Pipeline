"""Test off-market signal generation."""

from types import SimpleNamespace as NS
from services.signals.insider_signal_generator import InsiderSignalGenerator
from models.director_dealing import DirectorDealing


def test_offmarket_purchase_has_lower_confidence():
    """Off-market purchase should have confidence=50 and 'negotiated' label"""
    dealing = DirectorDealing(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST',
        director_name='John Doe',
        transaction_type='OFF_MARKET_PURCHASE',
        shares=1000,
        price=1.50,
        value=1500.0,
        trans_seq='A'
    )
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 50.0, f"Expected confidence=50, got {signal.confidence}"
    assert "negotiated" in signal.reason.lower(), f"Expected 'negotiated' in reason, got: {signal.reason}"
    assert signal.direction == "BULLISH"
    assert signal.signal_type == "INSIDER_BUY"


def test_offmarket_sell_has_lower_confidence():
    """Off-market sell should have confidence=50 and 'negotiated' label"""
    dealing = DirectorDealing(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST',
        director_name='John Doe',
        transaction_type='OFF_MARKET_SELL',
        shares=1000,
        price=1.50,
        value=1500.0,
        trans_seq='A'
    )
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 50.0, f"Expected confidence=50, got {signal.confidence}"
    assert "negotiated" in signal.reason.lower(), f"Expected 'negotiated' in reason, got: {signal.reason}"
    assert signal.direction == "BEARISH"
    assert signal.signal_type == "INSIDER_SELL"


def test_market_purchase_has_normal_confidence():
    """Market purchase should keep normal high confidence"""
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
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 98.0, f"Expected confidence=98, got {signal.confidence}"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
