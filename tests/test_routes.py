import threading
import time
from app import create_app
from backend.routes import research_routes as routes

def test_input_validation():
    client = create_app().test_client()
    assert client.post('/api/research', json=[1]).status_code == 400
    assert client.post('/api/research', json={'topic':'x'*501}).status_code == 400
    assert client.post('/api/settings', json={'maxResults':99}).status_code == 400
    assert client.get('/api/report?format=exe').status_code == 400

def test_single_job_and_session_isolation(monkeypatch):
    started = threading.Event()
    release = threading.Event()
    class Agent:
        def get_status(self):
            return {'status':'Running','progress':10}
        def run_research_workflow(self, topic):
            started.set()
            assert release.wait(5)
            return {'topic':topic,'report':{},'sources':[]}
    monkeypatch.setattr(routes.Config,'HUGGINGFACE_TOKEN','test-token')
    monkeypatch.setattr(routes,'make_coordinator',Agent)
    app = create_app()
    a,b = app.test_client(),app.test_client()
    assert a.post('/api/research', json={'topic':'Private topic'}).status_code == 202
    assert started.wait(2)
    assert b.get('/api/status').json['status'] == 'Idle'
    assert b.post('/api/research', json={'topic':'Another'}).status_code == 409
    release.set()
    for _ in range(100):
        if a.get('/api/result').status_code == 200: break
        time.sleep(.01)
    assert a.get('/api/result').json['topic'] == 'Private topic'
    assert b.get('/api/result').status_code == 404
    assert b.get('/api/report').status_code == 404

def test_pdf_and_docx_markup(tmp_path):
    from backend.services.report_service import ReportService
    report = {'title':'A < B & C', 'abstract':'Literal <unknown> and &', 'insights':['x < y'], 'references':['https://example.org/?q=a&b=c']}
    pdf = str(tmp_path / 'report.pdf')
    docx = str(tmp_path / 'report.docx')
    assert ReportService.generate_pdf(report,pdf) == pdf
    assert ReportService.generate_docx(report,docx) == docx
