import pytest
from backend.agents.coordinator import CoordinatorAgent
from backend.services.web_search import WebSearchService
from backend.models.embedding_model import EmbeddingModel
from backend.models.llm_loader import LLMLoader

def test_coordinator_pipeline(monkeypatch):
    monkeypatch.setattr(WebSearchService, 'search', lambda self, query: [{'title':'Test source','url':'https://example.org/source','content':'Evidence for a fictional test subject.'}])
    monkeypatch.setattr(EmbeddingModel, 'get_embeddings', lambda self, texts: [[1.,0.,0.] for _ in texts])
    answers = iter(['Evidence-based summary.', '1. Evidence for a fictional subject.', 'Reviewed evidence.\nCONFIDENCE: 71', 'ABSTRACT\nA structured abstract.\nCONCLUSION\nThe test is complete.'])
    monkeypatch.setattr(LLMLoader, 'query', lambda *a, **kw: next(answers))
    agent = CoordinatorAgent()
    result = agent.run_research_workflow('Test subject')
    assert result['confidence'] == 71
    assert result['report']['abstract'] == 'A structured abstract.'
    assert result['sources'][0]['url'] == 'https://example.org/source'
    assert agent.get_status()['progress'] == 100

def test_no_live_sources_fails(monkeypatch):
    monkeypatch.setattr(WebSearchService, 'search', lambda *a, **kw: [])
    with pytest.raises(RuntimeError, match='No live sources'):
        CoordinatorAgent().run_research_workflow('Test subject')

def test_model_failure_is_not_success(monkeypatch):
    def fail(*a, **kw):
        raise RuntimeError('offline')
    monkeypatch.setattr(LLMLoader, '_call_model', fail)
    with pytest.raises(RuntimeError, match='Research provider unavailable'):
        LLMLoader().query('test')

def test_provider_outage_returns_labeled_sources(monkeypatch):
    monkeypatch.setattr(WebSearchService, 'search', lambda *a: [{'title':'Source','content':'Sample text','url':'https://example.org'}])
    def offline(*args):
        raise RuntimeError("Remote embeddings unavailable")
    monkeypatch.setattr(EmbeddingModel, 'get_embeddings', offline)
    result = CoordinatorAgent().run_research_workflow('Solar')
    assert result['confidence'] is None
    assert 'Sample text' in result['report']['key_findings']
    assert 'unverified' in result['report']['abstract']
