"""Integration test for XFA extraction through signal generation."""

import pytest
from types import SimpleNamespace as NS

from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator


class TestExtractionIntegration:
    """Test that XFA extraction flows through to signal generation correctly."""
    
    def test_form1_buy_extraction_to_signal(self):
        """Test form1_buy.pdf extraction produces correct DirectorDealing and Signal.
        
        This tests the complete flow:
        1. XFAExtractor.extract_from_pdf reads PDF XFA data
        2. DirectorDealingsExtractor._extract_from_xfa processes transactions
        3. InsiderSignalGenerator.generate creates signal
        
        Note: form1_buy.pdf has circumstances_code=2 (OFF-MARKET), not code=1 (MARKET)
        """
        # Setup
        ann = NS(announcement_id='t1', company_name='WONG FONG', stock_code='W03')
        doc = NS(text='', local_path='tests/fixtures/pdfs/form1_buy.pdf', filename='form1_buy.pdf')
        
        # Extract
        extractor = DirectorDealingsExtractor()
        dealing = extractor.extract(ann, doc)
        
        # Verify DirectorDealing fields
        assert dealing.director_name == 'LIEW AH KUIE', f"Expected 'LIEW AH KUIE', got {dealing.director_name}"
        assert dealing.transaction_type == 'OFF_MARKET_PURCHASE', f"Expected 'OFF_MARKET_PURCHASE', got {dealing.transaction_type}"
        assert dealing.shares == 4380000, f"Expected 4380000 shares, got {dealing.shares}"
        assert dealing.dealing_date == '2023-05-31', f"Expected '2023-05-31', got {dealing.dealing_date}"
        assert dealing.direct_interest_before == 158280000, f"Expected 158280000, got {dealing.direct_interest_before}"
        assert dealing.direct_interest_after == 162660000, f"Expected 162660000, got {dealing.direct_interest_after}"
        
        # Generate signal
        generator = InsiderSignalGenerator()
        signal = generator.generate(dealing)
        
        # Verify Signal fields (OFF_MARKET_PURCHASE should generate signal=True)
        assert signal.signal is True, f"Expected signal=True, got {signal.signal}"
        assert signal.signal_type == 'INSIDER_BUY', f"Expected 'INSIDER_BUY', got {signal.signal_type}"
        assert signal.direction == 'BULLISH', f"Expected 'BULLISH', got {signal.direction}"

    def test_form1_chan_market_purchase_via_extraction(self):
        """Test form1_chan.pdf: MARKET_PURCHASE extraction to signal."""
        ann = NS(announcement_id='t1', company_name='WONG FONG', stock_code='W03')
        doc = NS(text='', local_path='tests/fixtures/pdfs/form1_chan.pdf', filename='form1_chan.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        assert dealing.transaction_type == 'MARKET_PURCHASE'
        
        generator = InsiderSignalGenerator()
        signal = generator.generate(dealing)
        
        assert signal.signal is True
        assert signal.signal_type == 'INSIDER_BUY'
        assert signal.direction == 'BULLISH'
        # Market purchase should have high confidence
        assert signal.confidence == 98.0

    def test_market_sell_505_via_extraction_conflicting(self):
        """Test 505_disposal_1.pdf: MARKET_SELL with conflicting circumstances_others text.
        
        This PDF has code 8 (MARKET_SELL) but circumstances_others contains
        "Acceptance of employee share options..." which contradicts market disposal.
        Expected: confidence=50 due to conflicting text.
        """
        ann = NS(announcement_id='t1', company_name='ASIAMEDIC', stock_code='505')
        doc = NS(text='', local_path='tests/fixtures/pdfs/505_disposal_1.pdf', filename='505_disposal_1.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        assert dealing.transaction_type == 'MARKET_SELL'
        assert dealing.shares == 400000
        # Must have conflicting text
        assert dealing.circumstances_others is not None
        
        generator = InsiderSignalGenerator()
        signal = generator.generate(dealing)
        
        assert signal.signal is True
        assert signal.signal_type == 'INSIDER_SELL'
        assert signal.direction == 'BEARISH'
        # MUST be confidence=50 due to conflicting circumstances_others text
        assert signal.confidence == 50.0, f"Expected 50 (conflicting text), got {signal.confidence}"
        assert "conflicting" in signal.reason.lower()

    def test_lvy_market_sell_clean(self):
        """Test LYY_market_sell.pdf: Clean MARKET_SELL with empty circumstances_others."""
        ann = NS(announcement_id='t1', company_name='SINOCLOUD', stock_code='LYY')
        doc = NS(text='', local_path='tests/fixtures/pdfs/LYY_market_sell.pdf', filename='LYY_market_sell.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        assert dealing.transaction_type == 'MARKET_SELL'
        # Clean filing with no conflicting text
        assert dealing.circumstances_others is None
        
        generator = InsiderSignalGenerator()
        signal = generator.generate(dealing)
        
        assert signal.signal is True
        assert signal.signal_type == 'INSIDER_SELL'
        assert signal.direction == 'BEARISH'
        # Clean MARKET_SELL should have high confidence
        assert signal.confidence == 98.0, f"Expected 98 (clean), got {signal.confidence}"
        assert "conflicting" not in signal.reason.lower()

    def test_option_exercise_not_actionable(self):
        """Test that OPTION_EXERCISE is now non-actionable (signal=False)"""
        # Setup
        ann = NS(announcement_id='t1', company_name='SUTL ENTERPRISE', stock_code='BHU')
        doc = NS(text='', local_path='tests/fixtures/pdfs/BHU_option_exercise.pdf', filename='BHU_option_exercise.pdf')
        
        # Extract
        extractor = DirectorDealingsExtractor()
        dealing = extractor.extract(ann, doc)
        
        # Verify DirectorDealing
        assert dealing.transaction_type == 'OPTION_EXERCISE'
        
        # Generate signal
        generator = InsiderSignalGenerator()
        signal = generator.generate(dealing)
        
        # OPTION_EXERCISE should NOT generate actionable signal
        assert signal.signal is False, f"Expected signal=False for OPTION_EXERCISE, got {signal.signal}"
        assert signal.signal_type == 'OPTION_EXERCISE'
        assert signal.direction == 'NEUTRAL'  # Should revert to NEUTRAL when signal=False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])

