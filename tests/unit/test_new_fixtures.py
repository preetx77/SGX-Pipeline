"""Test new real fixtures from raw data."""

import pytest
from types import SimpleNamespace as NS
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.signals.insider_signal_generator import InsiderSignalGenerator


class TestNewFixtures:
    
    def test_505_disposal_market_sell(self):
        """Test 505_disposal_1.pdf: MARKET_SELL (circumstances_code=8)"""
        ann = NS(announcement_id='t1', company_name='ASIAMEDIC', stock_code='505')
        doc = NS(text='', local_path='tests/fixtures/pdfs/505_disposal_1.pdf', filename='505_disposal_1.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        
        assert dealing.transaction_type == 'MARKET_SELL', f"Expected MARKET_SELL, got {dealing.transaction_type}"
        assert dealing.shares == 400000
        assert dealing.price == 0.022
        assert dealing.direct_interest_before == 500000
        assert dealing.direct_interest_after == 100000
    
    def test_1F1_rights_issue(self):
        """Test 1F1_rights_issue.pdf: RIGHTS_ISSUE (circumstances_code=4, direction=NONE)"""
        ann = NS(announcement_id='t1', company_name='Y VENTURES', stock_code='1F1')
        doc = NS(text='', local_path='tests/fixtures/pdfs/1F1_rights_issue.pdf', filename='1F1_rights_issue.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        
        assert dealing.transaction_type == 'RIGHTS_ISSUE', f"Expected RIGHTS_ISSUE, got {dealing.transaction_type}"
        assert dealing.shares is None
        assert dealing.price is None
    
    def test_42C_share_award(self):
        """Test 42C_share_award.pdf: SHARE_AWARD (circumstances_code=10, direction=NONE)"""
        ann = NS(announcement_id='t1', company_name='IX BIOPHARMA', stock_code='42C')
        doc = NS(text='', local_path='tests/fixtures/pdfs/42C_share_award.pdf', filename='42C_share_award.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        
        assert dealing.transaction_type == 'SHARE_AWARD', f"Expected SHARE_AWARD, got {dealing.transaction_type}"
        assert dealing.shares == 3036996
        assert dealing.price is None
    
    def test_BHU_option_exercise(self):
        """Test BHU_option_exercise.pdf: OPTION_EXERCISE (circumstances_code=12)"""
        ann = NS(announcement_id='t1', company_name='SUTL ENTERPRISE', stock_code='BHU')
        doc = NS(text='', local_path='tests/fixtures/pdfs/BHU_option_exercise.pdf', filename='BHU_option_exercise.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        
        assert dealing.transaction_type == 'OPTION_EXERCISE', f"Expected OPTION_EXERCISE, got {dealing.transaction_type}"
        assert dealing.shares == 494000
        assert dealing.price == pytest.approx(0.46481781376518216, rel=1e-9)
    
    def test_LYY_market_sell_clean(self):
        """Test LYY_market_sell.pdf: Clean MARKET_SELL (code 8, no others text)"""
        ann = NS(announcement_id='t1', company_name='SINOCLOUD', stock_code='LYY')
        doc = NS(text='', local_path='tests/fixtures/pdfs/LYY_market_sell.pdf', filename='LYY_market_sell.pdf')
        
        extractor = DirectorDealingsExtractor()
        dealings = extractor.extract_all(ann, doc)
        
        assert len(dealings) == 1
        dealing = dealings[0]
        
        assert dealing.transaction_type == 'MARKET_SELL', f"Expected MARKET_SELL, got {dealing.transaction_type}"
        assert dealing.shares == 642000
        assert dealing.price == 0.075
        assert dealing.direct_interest_before == 647000
        assert dealing.direct_interest_after == 5000
        
        # Test signal generation
        gen = InsiderSignalGenerator()
        signal = gen.generate(dealing)
        
        assert signal.signal is True, "MARKET_SELL should generate actionable signal"
        assert signal.direction == 'BEARISH'
        assert signal.confidence == 98.0, "Clean MARKET_SELL should have high confidence"
        assert "conflicting" not in signal.reason.lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
