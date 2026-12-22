"""Test off-market signal generation."""

from types import SimpleNamespace as NS
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator
from models.director_dealing import DirectorDealing


def test_offmarket_purchase_via_real_pdf():
    """Test real form1_buy.pdf: OFF_MARKET_PURCHASE with lower confidence.
    
    Verifies the real extraction path where circumstances code 2 maps to OFF_MARKET_PURCHASE.
    """
    ann = NS(announcement_id='t1', company_name='WONG FONG', stock_code='W03')
    doc = NS(text='', local_path='tests/fixtures/pdfs/form1_buy.pdf', filename='form1_buy.pdf')
    
    extractor = DirectorDealingsExtractor()
    dealings = extractor.extract_all(ann, doc)
    
    assert len(dealings) == 1
    dealing = dealings[0]
    
    assert dealing.transaction_type == 'OFF_MARKET_PURCHASE'
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 50.0, f"Expected confidence=50 for off-market, got {signal.confidence}"
    assert "negotiated" in signal.reason.lower()
    assert signal.direction == "BULLISH"


def test_offmarket_purchase_has_lower_confidence():
    """Unit test: Off-market purchase should have confidence=50 and 'negotiated' label"""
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
    """Unit test: Off-market sell should have confidence=50 and 'negotiated' label"""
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
    """Unit test: Market purchase should keep normal high confidence"""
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
