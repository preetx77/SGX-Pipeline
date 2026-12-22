"""Test conflicting filings detection."""

from types import SimpleNamespace as NS
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator
from models.director_dealing import DirectorDealing


def test_market_sell_505_disposal_via_real_pdf():
    """Test real 505_disposal_1.pdf: MARKET_SELL through extract_all -> generate signal path.
    
    This tests the REAL path where circumstances_others is copied from XFA.
    """
    ann = NS(announcement_id='t1', company_name='ASIAMEDIC', stock_code='505')
    doc = NS(text='', local_path='tests/fixtures/pdfs/505_disposal_1.pdf', filename='505_disposal_1.pdf')
    
    # Extract via real path
    extractor = DirectorDealingsExtractor()
    dealings = extractor.extract_all(ann, doc)
    
    assert len(dealings) == 1
    dealing = dealings[0]
    
    # Verify extraction
    assert dealing.transaction_type == 'MARKET_SELL'
    assert dealing.shares == 400000
    
    # Generate signal
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    # Should be BEARISH and actionable
    assert signal.signal is True
    assert signal.direction == 'BEARISH'
    # Should have normal high confidence since no conflicting text in this filing
    assert signal.confidence == 98.0, f"Expected confidence=98 (clean MARKET_SELL), got {signal.confidence}"


def test_lvy_market_sell_via_real_pdf():
    """Test real LYY_market_sell.pdf: Clean MARKET_SELL through extract_all -> generate.
    
    Verifies that circumstances_others field is properly copied and checked.
    """
    ann = NS(announcement_id='t1', company_name='SINOCLOUD', stock_code='LYY')
    doc = NS(text='', local_path='tests/fixtures/pdfs/LYY_market_sell.pdf', filename='LYY_market_sell.pdf')
    
    extractor = DirectorDealingsExtractor()
    dealings = extractor.extract_all(ann, doc)
    
    assert len(dealings) == 1
    dealing = dealings[0]
    
    assert dealing.transaction_type == 'MARKET_SELL'
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.direction == 'BEARISH'
    assert signal.confidence == 98.0


def test_manual_dealing_with_conflicting_text():
    """Unit test for conflicting text detection (manual DirectorDealing for edge case)."""
    dealing = DirectorDealing(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST',
        director_name='John Doe',
        transaction_type='MARKET_PURCHASE',
        shares=1000,
        price=1.50,
        value=1500.0,
        trans_seq='A',
        circumstances_others="Exercise of nil-paid options"  # Contradicts code 1 (MARKET_PURCHASE)
    )
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    assert signal.signal is True
    assert signal.confidence == 50.0, f"Expected confidence=50 for conflicting text, got {signal.confidence}"
    assert "conflicting" in signal.reason.lower(), f"Expected 'conflicting' in reason: {signal.reason}"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
