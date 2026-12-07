from conftest import chat, login, select


def test_revision_replaces_exact_multi_change_review(client, app):
    login(client)
    cid, card = chat(client, 'Mark lead l1 as Meeting Booked, log note: "Original" and create task at 2099-01-10T14:00:00+05:30.')
    proposed = select(client, cid, card)
    assert proposed['review']['company'] == 'Northwind Traders'
    assert proposed['review']['contact'] == 'Priya Shah'
    assert proposed['review']['current_stage'] == 'Interested'
    prior = proposed['proposal_id']
    changes = [
        {'action': 'stage', 'stage': 'Contacted'},
        {'action': 'note', 'summary': 'Revised exact note\nsecond line'},
        {'action': 'task', 'description': 'Revised reminder', 'due_at': '2099-02-10T09:30:00-05:00'},
    ]
    body = {'proposal_id': prior, 'changes': changes}
    invalid = client.post(f'/conversations/{cid}/edit-proposal', json={**body, 'changes': changes[:2]})
    assert invalid.json()['code'] == 'INVALID_CHANGE'
    revised = client.post(f'/conversations/{cid}/edit-proposal', json=body).json()
    revision = revised['proposal_id']
    assert revision != prior and revised['proposal_active']
    for approve in (True, False):
        stale = client.post(f'/conversations/{cid}/confirm', json={'proposal_id': prior, 'confirm': approve}).json()
        assert stale['code'] == 'STALE_PROPOSAL'
    assert client.post(f'/conversations/{cid}/edit-proposal', json=body).json()['code'] == 'STALE_PROPOSAL'
    _, yes = chat(client, 'yes', cid=cid)
    assert yes['kind'] == 'clarification'
    assert app.state.crm.get_lead('r2', 'l1')['stage'] == 'Interested'
    assert app.state.crm.get_tasks('r2', 'l1', 10)['items'] == []
    assert all(item['summary'] != changes[1]['summary'] for item in app.state.crm.get_activities('r2', 'a1', 10)['items'])
    result = client.post(f'/conversations/{cid}/confirm', json={'proposal_id': revision, 'confirm': True}).json()
    assert result['kind'] == 'write_result'
    assert app.state.crm.get_lead('r2', 'l1')['stage'] == 'Contacted'
    assert changes[1]['summary'] in [item['summary'] for item in app.state.crm.get_activities('r2', 'a1', 10)['items']]
    task, = app.state.crm.get_tasks('r2', 'l1', 10)['items']
    assert task['description'] == changes[2]['description']
    assert task['due_at'] == changes[2]['due_at']
    history = client.get(f'/conversations/{cid}/messages').json()
    assert [m['content']['proposal_active'] for m in history if m['content'].get('kind') == 'write_confirmation'] == [False, False]


def test_cancelled_revision_cannot_write(client, app):
    login(client)
    cid, card = chat(client, 'Mark lead l1 as Meeting Booked')
    proposal = select(client, cid, card)['proposal_id']
    response = client.post(f'/conversations/{cid}/confirm', json={'proposal_id': proposal, 'confirm': False})
    assert response.json()['kind'] == 'answer'
    assert client.post(f'/conversations/{cid}/confirm', json={'proposal_id': proposal, 'confirm': True}).json()['code'] == 'STALE_PROPOSAL'
    assert app.state.crm.get_lead('r2', 'l1')['stage'] == 'Interested'


def test_sales_stage_changed_after_review_is_not_overwritten(client, app):
    login(client)
    cid, card = chat(client, 'Mark lead l1 as Meeting Booked')
    proposal = select(client, cid, card)['proposal_id']
    with app.state.store.connect(True) as db:
        db.execute("UPDATE leads SET stage='Contacted' WHERE id='l1'")
    result = client.post(f'/conversations/{cid}/confirm', json={'proposal_id': proposal, 'confirm': True}).json()
    assert result['kind'] == 'partial' and not result['retryable']
    assert result['outcomes'][0]['code'] == 'STAGE_CHANGED'
    assert app.state.crm.get_lead('r2', 'l1')['stage'] == 'Contacted'
    history = client.get(f'/conversations/{cid}/messages').json()
    assert not any(msg['content'].get('proposal_retry') for msg in history)
