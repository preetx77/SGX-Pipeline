"""Test processing all documents in an announcement."""

from types import SimpleNamespace as NS
from services.insider_pipeline import InsiderPipeline
from models.director_dealing import DirectorDealing


class MockExtractor:
    def __init__(self, num_dealings_per_doc):
        self.num_dealings_per_doc = num_dealings_per_doc
        self.call_count = 0
    
    def extract_all(self, announcement, document):
        # Return different number of dealings based on doc index
        num = self.num_dealings_per_doc.get(self.call_count, 1)
        self.call_count += 1
        
        if num == -1:  # Simulate error
            raise Exception("Extraction failed")
        
        dealings = []
        for i in range(num):
            dealing = DirectorDealing(
                announcement_id=announcement.announcement_id,
                company_name=announcement.company_name,
                stock_code=announcement.stock_code,
                director_name=f'Director {self.call_count}-{i}',
                transaction_type='MARKET_PURCHASE',
                shares=1000 * (i + 1),
                price=1.00,
                value=1000.0 * (i + 1),
                trans_seq=chr(65 + i)  # A, B, C, ...
            )
            dealings.append(dealing)
        
        return dealings


class MockRepository:
    def exists_by_key(self, announcement_id, trans_seq=None):
        return False
    
    def insert(self, signal):
        pass


class MockNotifier:
    def __init__(self):
        self.calls = []
    
    def notify(self, signal):
        self.calls.append(signal)


def test_process_all_documents():
    """Test that all documents are processed"""
    pipeline = InsiderPipeline()
    pipeline.repository = MockRepository()
    pipeline.notifier = MockNotifier()
    
    # Mock extractor that returns 2 dealings from doc 1, 3 from doc 2
    mock_extractor = MockExtractor({0: 2, 1: 3})
    pipeline.extractor = mock_extractor
    
    ann = NS(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST'
    )
    
    # Create 2 documents
    doc1 = NS(text='', local_path='test1.pdf', filename='test1.pdf')
    doc2 = NS(text='', local_path='test2.pdf', filename='test2.pdf')
    
    result = pipeline.process(ann, [doc1, doc2])
    
    # Should succeed (at least one actionable signal)
    assert result is True
    # Should have called extractor twice
    assert mock_extractor.call_count == 2
    # Should have notified (5 actionable signals total)
    assert len(pipeline.notifier.calls) > 0


def test_skip_failing_document():
    """Test that failed document is skipped and others are processed"""
    pipeline = InsiderPipeline()
    pipeline.repository = MockRepository()
    pipeline.notifier = MockNotifier()
    
    # Mock extractor: doc 1 fails, doc 2 succeeds
    mock_extractor = MockExtractor({0: -1, 1: 2})  # -1 means error
    pipeline.extractor = mock_extractor
    
    ann = NS(
        announcement_id='TEST001',
        company_name='TEST CORP',
        stock_code='TST'
    )
    
    doc1 = NS(text='', local_path='test1.pdf', filename='test1.pdf')
    doc2 = NS(text='', local_path='test2.pdf', filename='test2.pdf')
    
    result = pipeline.process(ann, [doc1, doc2])
    
    # Should succeed despite doc1 failure
    assert result is True
    # Should have attempted both documents
    assert mock_extractor.call_count == 2
    # Should have notified (2 signals from doc2)
    assert len(pipeline.notifier.calls) > 0


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
