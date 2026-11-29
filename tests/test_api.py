from dataclasses import replace
import pytest
pytest.importorskip("fastapi")
from fastapi.testclient import TestClient
from backend.pelab.config import Settings
from backend.pelab.main import create_app
from backend.pelab.models import ModelRegistry


@pytest.fixture
def client(tmp_path):
    settings = replace(Settings.from_env(), data_dir=tmp_path / "state", model_dir=tmp_path / "models", schema_file=tmp_path / "no-schema.json", max_upload_bytes=1024, workers=1)
    with TestClient(create_app(settings)) as value:
        yield value


def test_missing_model_service_runs_empty_no_prediction(client):
    assert client.get('/api/health').status_code == 200
    r = client.get('/api/readiness').json()
    assert r['service_ready'] is True and r['inference_ready'] is False
    assert r['analyses']['total'] == 0
    assert client.get('/api/models').json()['items'] == []
    assert client.get('/api/analyses').json()['total'] == 0
    assert client.get('/api/experiments').json()['items'] == []
    assert client.get('/').status_code == 200
    assert client.get('/api/unknown').status_code == 404
    assert client.get('/phan-tich/nonexistent-route').status_code == 200
    assert client.get('/api/openapi.json').json()['info']['title'] == 'PE Insight Lab API'


def test_stream_and_json_limits_and_validation(client):
    r = client.post('/api/analyses/features', content=b'?' * 1025, headers={'Content-Type': 'application/json'})
    assert r.status_code == 413 and r.json()['error']['code'] == 'FILE_TOO_LARGE'
    r = client.post('/api/analyses/features', content=b'{"vector":[NaN]}', headers={'Content-Type': 'application/json'})
    assert r.status_code == 422 and r.json()['error']['code'] == 'INVALID_FEATURE_JSON'
    r = client.post('/api/analyses', content=(b'x' * (1024 * 1024 + 1025)))
    assert r.status_code == 413
    assert list(client.app.state.settings.temp_dir.glob('*.upload')) == []


def test_origin_and_not_arbitrary_path_or_model_load(client):
    assert client.post('/api/analyses/features', json={}, headers={'Origin': 'https://outside.example'}).status_code == 403
    assert client.get('/api/models/load?url=http://example.invalid').status_code == 404
    assert client.get('/api/analyses', params={'page': 0}).status_code == 422
    assert client.get('/api/analyses', params={'since': 'not-a-date'}).status_code == 422
    assert client.get('/api/analyses/no/report').status_code == 404
    assert client.delete('/api/analyses/no').status_code == 404


def test_reports_and_delete_actual_repository_row(client):
    repo = client.app.state.repository
    repo.create('test-row', '<img src=x onerror=alert(1)>', None, 'features', {'environment': 'software test'})
    repo.update('test-row', {'status': 'completed', 'prediction': None, 'notice': 'Không có model.'})
    html = client.get('/api/analyses/test-row/report?format=html')
    assert html.status_code == 200 and '<img src=x' not in html.text
    assert '&lt;img' in html.text
    assert client.get('/api/analyses/test-row/explanation').json()['status'] == 'not_requested'
    assert client.delete('/api/analyses/test-row').status_code == 204
    assert client.get('/api/analyses/test-row').status_code == 404


def test_finite_feature_payload_missing_model_and_schema_api(client, tiny_schema):
    client.app.state.schema = tiny_schema
    client.app.state.registry = ModelRegistry(client.app.state.settings.model_dir, tiny_schema)
    payload = {"source_id": "software-only", "schema_id": tiny_schema["schema_id"], "schema_hash": tiny_schema["schema_hash"],
               "order": "schema", "vector": [0.0] * 10, "model_id": "no-model",
               "provenance": {"source": "in-memory software test", "prepared_by": "pytest", "prepared_at": "test", "environment": "feature-only"}}
    r = client.post('/api/analyses/features', json=payload)
    assert r.status_code == 503 and r.json()['error']['code'] == 'MODEL_NOT_READY'
    r = client.post('/api/analyses/features', json={**payload, 'schema_hash': 'f' * 64})
    assert r.status_code == 409 and r.json()['error']['code'] == 'SCHEMA_MISMATCH'
    r = client.post('/api/analyses/features', json={**payload, 'vector': [1.0]})
    assert r.status_code == 422
    assert client.get('/api/analyses').json()['total'] == 0


def test_actual_file_limits_stream_and_multipart_cleanup(client):
    # Chỉ ép trạng thái service để test bước nhận stream; không giả extractor/model
    # hoặc gửi PE hợp lệ, không tạo kết quả nghiên cứu.
    client.app.state.extractor = {'ready': True, 'reason': None}
    r = client.post('/api/analyses?known_benign=true', content=iter([b'text-only' * 100, b'text-only' * 100]), headers={'Content-Type': 'application/octet-stream'})
    assert r.status_code == 413 and r.json()['error']['code'] == 'FILE_TOO_LARGE'
    r = client.post('/api/analyses?known_benign=true', files={'file': ('text.txt', b'x' * 1025, 'text/plain')})
    assert r.status_code == 413 and r.json()['error']['code'] == 'FILE_TOO_LARGE'
    assert not list(client.app.state.settings.temp_dir.glob('*.upload'))
    assert client.app.state.repository.counts()['total'] == 0


def test_multipart_interruption_closes_spools(client, monkeypatch):
    from backend.pelab.errors import LabError
    import starlette.formparsers
    client.app.state.extractor = {'ready': True, 'reason': None}
    closed = []
    class Spool:
        def close(self):
            closed.append(True)
    class InterruptedParser:
        def __init__(self, *args, **kwargs):
            self._files_to_close_on_error = [Spool()]
        async def parse(self):
            raise LabError('UPLOAD_TIMEOUT', 'Kiểm thử gián đoạn đọc request.', 408)
    monkeypatch.setattr(starlette.formparsers, 'MultiPartParser', InterruptedParser)
    r = client.post('/api/analyses?known_benign=true', files={'file': ('test.txt', b'not-PE', 'text/plain')})
    assert r.status_code == 408 and closed
    assert not list(client.app.state.settings.temp_dir.glob('*.upload'))
