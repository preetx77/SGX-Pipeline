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


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
