import pytest

from conftest import login


@pytest.mark.parametrize(
    'method,path,payload',
    [
        ('GET', '/api/leads/{lead}', None),
        ('GET', '/api/contacts/{contact}', None),
        ('GET', '/api/accounts/{account}/activities', None),
        ('GET', '/api/leads/{lead}/tasks', None),
        ('POST', '/api/leads/{lead}/stage', {'stage': 'Contacted'}),
        ('POST', '/api/leads/{lead}/notes', {'summary': 'Test note'}),
        ('POST', '/api/tasks', {'lead_id': '{lead}', 'due_at': '2027-01-01T09:00:00Z', 'description': 'Test task'}),
    ],
)
def test_crm_authorization_and_missing_record_errors(client, method, path, payload):
    headers = login(client, 'r1')

    def request(ids, request_headers=None):
        body = {key: value.format(**ids) for key, value in payload.items()} if payload else None
        return client.request(method, path.format(**ids), headers=request_headers, json=body)

    existing = {'lead': 'l1', 'contact': 'c1', 'account': 'a1'}
    missing = dict.fromkeys(existing, 'missing-record')
    for response, status, code, message in [
        (request(existing), 401, 'MISSING_REP', 'X-Rep-Id is required.'),
        (request(existing, headers), 403, 'FORBIDDEN_SEGMENT', 'Access denied for this segment.'),
        (request(missing, headers), 404, 'NOT_FOUND', 'Record not found.'),
    ]:
        assert response.status_code == status
        assert response.json() == {'error': {'code': code, 'message': message}}


def test_crm_stage_and_input_errors(client):
    headers = login(client)
    invalid_stage = client.post('/api/leads/l1/stage', headers=headers, json={'stage': 'Invented'})
    assert invalid_stage.status_code == 409
    assert invalid_stage.json() == {'error': {'code': 'INVALID_STAGE', 'message': 'Unknown lead stage.'}}

    for response in [
        client.post('/api/leads/l1/stage', headers=headers, json={'stage': 3}),
        client.post('/api/leads/l1/notes', headers=headers, json={'summary': ''}),
        client.post('/api/tasks', headers=headers, json={'lead_id': 'l1'}),
        client.get('/api/accounts/a1/activities?limit=0', headers=headers),
    ]:
        assert response.status_code == 422
        assert response.json() == {'error': {'code': 'VALIDATION_ERROR', 'message': 'Request does not match the API schema.'}}

    malformed_target = client.post('/api/entities/validate', headers=headers,
                                   json={'candidate_ref': 1, 'identity_hash': 'test'})
    assert malformed_target.status_code == 422
    assert malformed_target.json() == {'error': {'code': 'VALIDATION_ERROR', 'message': 'A target reference and identity hash are required.'}}


def test_crm_framework_and_internal_errors(client, app, monkeypatch):
    headers = login(client)

    def unavailable(*_):
        raise RuntimeError('Simulated CRM failure')

    monkeypatch.setattr(app.state.crm, 'get_lead', unavailable)
    internal = client.get('/api/leads/l1', headers=headers)
    assert internal.headers.get('X-Request-Id')
    for response, status, code, message in [
        (client.get('/api/unknown-route', headers=headers), 404, 'NOT_FOUND', 'Not Found'),
        (client.delete('/api/leads/l1', headers=headers), 405, 'METHOD_NOT_ALLOWED', 'Method Not Allowed'),
        (internal, 500, 'INTERNAL_ERROR', 'Unexpected server error. See local diagnostic logs.'),
    ]:
        assert response.status_code == status
        assert response.json() == {'error': {'code': code, 'message': message}}
