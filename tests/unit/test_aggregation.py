"""Test signal aggregation logic."""

from types import SimpleNamespace as NS
from extractors.insider.director_dealings_extractor import DirectorDealingsExtractor
from services.insider_pipeline import InsiderPipeline
from services.signals.insider_signal_generator import InsiderSignalGenerator
from models.director_dealing import DirectorDealing


class MockRepository:
    def exists_by_key(self, announcement_id, trans_seq=None):
        return False
    
    def insert(self, signal):
        pass


def test_market_buy_via_real_pdf():
    """Test real form1_chan.pdf: MARKET_PURCHASE signal generation.
    
    Verifies single transaction uses normal (non-'Multiple') message.
    """
    ann = NS(announcement_id='t1', company_name='WONG FONG', stock_code='W03')
    doc = NS(text='', local_path='tests/fixtures/pdfs/form1_chan.pdf', filename='form1_chan.pdf')
    
    extractor = DirectorDealingsExtractor()
    dealings = extractor.extract_all(ann, doc)
    
    assert len(dealings) == 1
    dealing = dealings[0]
    
    gen = InsiderSignalGenerator()
    signal = gen.generate(dealing)
    
    # Single transaction should not say "Multiple"
    assert signal.signal is True
    assert "Multiple" not in signal.reason or signal.reason.count("transaction") == 1
    assert signal.direction == "BULLISH"


class TestAggregation:
    
    def test_single_transaction_uses_simple_message(self):
        """Single transaction should send normal message, not 'Multiple...'"""
        pipeline = InsiderPipeline()
        pipeline.repository = MockRepository()
        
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
        
        ann = NS(announcement_id='TEST001', company_name='TEST CORP', stock_code='TST')
        
        # Mock notifier to capture message
        captured_message = {}
        def mock_notify(sig):
            captured_message['msg'] = sig.reason
        
        pipeline.notifier = NS(notify=mock_notify)
        
        result = pipeline._aggregate_and_notify([signal], ann)
        
        assert result is True
        assert "Insider transaction detected:" in captured_message['msg']
        assert "Multiple" not in captured_message['msg']
    
    def test_mixed_buy_sell_aggregation(self):
        """Test aggregation of mixed buy/sell transactions"""
        pipeline = InsiderPipeline()
        pipeline.repository = MockRepository()
        
        # Create buy and sell transactions
        buy_dealing = DirectorDealing(
            announcement_id='TEST001',
            company_name='TEST CORP',
            stock_code='TST',
            director_name='John Doe',
            transaction_type='MARKET_PURCHASE',
            shares=100000,
            price=0.31,
            value=31000.0,
            trans_seq='A'
        )
        
        sell_dealing = DirectorDealing(
            announcement_id='TEST001',
            company_name='TEST CORP',
            stock_code='TST',
            director_name='John Doe',
            transaction_type='MARKET_SELL',
            shares=81100,
            price=0.32,
            value=25952.0,
            trans_seq='B'
        )
        
        gen = InsiderSignalGenerator()
        buy_signal = gen.generate(buy_dealing)
        sell_signal = gen.generate(sell_dealing)
        
        ann = NS(announcement_id='TEST001', company_name='TEST CORP', stock_code='TST')
        
        # Mock notifier
        captured = {}
        def mock_notify(sig):
            captured['shares'] = sig.shares
            captured['value'] = sig.value
            captured['direction'] = sig.direction
            captured['msg'] = sig.reason
        
        pipeline.notifier = NS(notify=mock_notify)
        
        result = pipeline._aggregate_and_notify([buy_signal, sell_signal], ann)
        
        assert result is True
        assert captured['shares'] == 18900  # 100000 - 81100
        assert captured['direction'] == 'BULLISH'  # Net value positive (31000 - 25952)
        assert "Bought 100,000 @ avg SGD 0.3100" in captured['msg']
        assert "Sold 81,100 @ avg SGD 0.3200" in captured['msg']
    
    def test_net_zero_direction_is_neutral(self):
        """When net value is zero, direction should be NEUTRAL"""
        pipeline = InsiderPipeline()
        pipeline.repository = MockRepository()
        
        # Create transactions with equal values
        buy_dealing = DirectorDealing(
            announcement_id='TEST001',
            company_name='TEST CORP',
            stock_code='TST',
            director_name='John Doe',
            transaction_type='MARKET_PURCHASE',
            shares=1000,
            price=1.00,
            value=1000.0,
            trans_seq='A'
        )
        
        sell_dealing = DirectorDealing(
            announcement_id='TEST001',
            company_name='TEST CORP',
            stock_code='TST',
            director_name='John Doe',
            transaction_type='MARKET_SELL',
            shares=1000,
            price=1.00,
            value=1000.0,
            trans_seq='B'
        )
        
        gen = InsiderSignalGenerator()
        buy_signal = gen.generate(buy_dealing)
        sell_signal = gen.generate(sell_dealing)
        
        ann = NS(announcement_id='TEST001', company_name='TEST CORP', stock_code='TST')
        
        captured = {}
        def mock_notify(sig):
            captured['direction'] = sig.direction
        
        pipeline.notifier = NS(notify=mock_notify)
        
        result = pipeline._aggregate_and_notify([buy_signal, sell_signal], ann)
        
        assert result is True
        assert captured['direction'] == 'NEUTRAL'


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])

