"""Test real XFA extraction against gold standard fixtures."""

import pytest
import json
from pathlib import Path
import sys

sys.path.insert(0, '.')

from modules.xfa_extractor import XFAExtractor


@pytest.fixture
def gold_data():
    """Load gold standard expected values."""
    gold_file = Path("tests/fixtures/gold.json")
    with open(gold_file) as f:
        return json.load(f)


class TestXFAExtraction:
    """Test XFA extraction accuracy."""
    
    def test_form1_buy_complete_data(self):
        """Test extracting Form 1 with complete transaction data."""
        result = XFAExtractor.extract_from_pdf("tests/fixtures/pdfs/form1_buy.pdf")
        
        assert result is not None
        assert result['form_type'] == 'Form 1'
        assert result['director_name'] == 'LIEW AH KUIE'
        assert result['issuer_name'] == 'WONG FONG INDUSTRIES LIMITED'
        assert result['notification_date'] == '2023-05-31'
        assert len(result['transactions']) > 0
        
        trans = result['transactions'][0]
        assert trans.date == '2023-05-31'
        assert trans.num_shares == 4380000
        assert trans.amt_consideration == 569400.0
        assert abs(trans.price_per_share - 0.13) < 0.01
        assert trans.direction == 'BUY'
        assert trans.holdings_before == 158280000
        assert trans.holdings_after == 162660000
    
    def test_form1_chan_direction_calculation(self):
        """Test direction is calculated correctly from holdings."""
        result = XFAExtractor.extract_from_pdf("tests/fixtures/pdfs/form1_chan.pdf")
        
        assert result is not None
        trans = result['transactions'][0]
        
        # Holdings increased from 0 to 100000, so BUY
        assert trans.holdings_before == 0
        assert trans.holdings_after == 100000
        assert trans.direction == 'BUY'
    
    def test_direction_buy_calculation(self):
        """Test BUY direction when holdings increase."""
        from modules.xfa_extractor import XFAExtractor as XFA
        
        assert XFA.calculate_direction(100, 150) == 'BUY'
        assert XFA.calculate_direction(0, 1) == 'BUY'
    
    def test_direction_sell_calculation(self):
        """Test SELL direction when holdings decrease."""
        from modules.xfa_extractor import XFAExtractor as XFA
        
        assert XFA.calculate_direction(150, 100) == 'SELL'
        assert XFA.calculate_direction(100, 0) == 'SELL'
    
    def test_direction_none_calculation(self):
        """Test NONE when holdings don't change."""
        from modules.xfa_extractor import XFAExtractor as XFA
        
        assert XFA.calculate_direction(100, 100) == 'NONE'
    
    def test_parse_shares(self):
        """Test shares parsing with various formats."""
        from modules.xfa_extractor import XFAExtractor as XFA
        
        assert XFA.parse_shares("4,380,000") == 4380000
        assert XFA.parse_shares("N.A.") is None
        assert XFA.parse_shares("n.a.") is None
        assert XFA.parse_shares(None) is None
        assert XFA.parse_shares("1000") == 1000
    
    def test_parse_consideration(self):
        """Test consideration parsing with various formats."""
        from modules.xfa_extractor import XFAExtractor as XFA
        
        assert abs(XFA.parse_consideration("$569,400.00") - 569400.0) < 0.01
        assert XFA.parse_consideration("N.A.") is None
        assert XFA.parse_consideration(None) is None
        assert abs(XFA.parse_consideration("$1000") - 1000.0) < 0.01
    
    def test_gold_fixture_form1_buy(self, gold_data):
        """Compare extraction against gold standard for form1_buy.pdf."""
        result = XFAExtractor.extract_from_pdf("tests/fixtures/pdfs/form1_buy.pdf")
        
        # Find in gold data
        fixture = next((f for f in gold_data['fixtures'] if f['filename'] == 'form1_buy.pdf'), None)
        
        if not fixture:
            pytest.skip("Fixture not in gold.json")
        
        # Assertions
        assert result['director_name'] == fixture['director_name']
        assert result['notification_date'] == fixture['notification_date']
        
        trans = result['transactions'][0]
        assert trans.direction == fixture['direction']
        assert trans.num_shares == fixture['shares']
    
    def test_extraction_source_field(self):
        """Test that extraction_source is marked as 'xfa'."""
        result = XFAExtractor.extract_from_pdf("tests/fixtures/pdfs/form1_buy.pdf")
        
        assert result is not None
        assert result['extraction_source'] == 'xfa'
    
    def test_form3_bain_now_extracts_data(self):
        """Test that Form 3 PDFs now correctly extract data."""
        result = XFAExtractor.extract_from_pdf("tests/fixtures/pdfs/form3_bain.pdf")
        
        # Should now have data
        assert result is not None
        assert result['form_type'] == 'Form 3'
        assert result['shareholder_name'] == 'Bain Equity Sdn. Bhd.'
        assert len(result.get('transactions', [])) > 0
    
    def test_form3_disposal_sell_direction(self):
        """Test that Form 3 SELL transaction is correctly identified."""
        result = XFAExtractor.extract_from_pdf("tests/fixtures/pdfs/form3_disposal.pdf")
        
        assert result is not None
        assert result['form_type'] == 'Form 3'
        trans = result['transactions'][0]
        
        # This is a disposal (sale), so SELL
        assert trans.direction == 'SELL'
        assert trans.holdings_before == 158280000
        assert trans.holdings_after == 0
        
        # Shares should be derived from holdings change
        assert trans.num_shares == 158280000
        assert trans.shares_source == 'derived'


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
