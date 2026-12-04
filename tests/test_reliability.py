import asyncio
import json
from unittest.mock import AsyncMock
import httpx
import pytest
from conftest import login, chat
from bdr_assistant.crm_service import Problem


def test_blank_message_rejected_without_history(client):
    login(client)
    cid=client.post('/conversations',json={}).json()['id']
    assert client.post(f'/conversations/{cid}/messages',json={'message':'   '}).status_code==422
    assert client.get(f'/conversations/{cid}/messages').json()==[]


def test_turn_replay_is_persistent_and_payload_bound(client,app):
    login(client)
    cid=client.post('/conversations',json={}).json()['id']
    body={'message':'Hi','mode':'demo','request_id':'repeatable-turn-001'}
    first=client.post(f'/conversations/{cid}/messages',json=body).json()
    assert client.post(f'/conversations/{cid}/messages',json=body).json()==first
    assert len(client.get(f'/conversations/{cid}/messages').json())==2
    assert client.post(f'/conversations/{cid}/messages',json={**body,'message':'Different question'}).status_code==409
    with app.state.store.connect() as db:
        assert db.execute('SELECT status FROM turn_requests').fetchone()[0]=='completed'


def test_replay_cannot_leak_after_permission_change(client,app):
    login(client)
    cid=client.post('/conversations',json={}).json()['id']
    body={'message':'Research Northwind Traders','mode':'demo','request_id':'protected-turn-001'}
    assert client.post(f'/conversations/{cid}/messages',json=body).json()['kind']=='target_confirmation'
    with app.state.store.connect(True) as db:db.execute("UPDATE reps SET segment='MM-East' WHERE id='r2'")
    response=client.post(f'/conversations/{cid}/messages',json=body)
    assert response.status_code==403 and 'Northwind' not in response.text


def test_untrusted_cookie_origin_blocked(client):
    login(client)
    assert client.post('/conversations',json={},headers={'Origin':'https://attacker.example'}).status_code==403


def test_unexpected_workflow_error_is_saved_without_details(client,app):
    login(client)
    app.state.model.structured=AsyncMock(side_effect=RuntimeError('do not expose internal detail'))
    cid,result=chat(client,'Hi',mode='live')
    assert result['code']=='INTERNAL_ERROR'
    assert 'internal detail' not in json.dumps(result)
    assert client.get(f'/conversations/{cid}/messages').json()[-1]['content']['code']=='INTERNAL_ERROR'


@pytest.mark.parametrize('payload',[[],{}, {'choices':[]},{'choices':[{'message':None}]}])
def test_bad_provider_shapes_are_handled(app,monkeypatch,payload):
    app.state.settings.gemini_key='test-key'
    async def post(*args,**kwargs):return httpx.Response(200,json=payload)
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with pytest.raises(Problem) as error:asyncio.run(app.state.model.complete([{'role':'user','content':'hi'}]))
    assert error.value.code=='MODEL_ERROR'


def test_quota_never_retries_or_switches_provider(app,monkeypatch):
    app.state.settings.gemini_key='test-key'
    post=AsyncMock(return_value=httpx.Response(429,json={'error':{}}))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    with pytest.raises(Problem) as error:asyncio.run(app.state.model.complete([]))
    assert error.value.code=='MODEL_QUOTA' and post.await_count==1


def test_runtime_cannot_select_demo_fixture(client,app):
    from bdr_assistant.contracts import Route
    login(client)
    app.state.settings.allow_test_fixtures=False
    app.state.model.structured=AsyncMock(return_value=Route(kind='conversation',workflow='research_brief',reuse_target=False,reply='A live model reply.',rewrites=['','','']))
    _,result=chat(client,'Who are you?',mode='demo')
    assert result['mode']=='live' and app.state.model.structured.await_count==1


def test_quota_cooldown_blocks_additional_http_calls(app,monkeypatch):
    app.state.settings.gemini_key='cooldown-test-key'
    post=AsyncMock(return_value=httpx.Response(429,headers={'Retry-After':'120'},json={}))
    monkeypatch.setattr(httpx.AsyncClient,'post',post)
    for _ in range(2):
        with pytest.raises(Problem) as error:asyncio.run(app.state.model.complete([]))
        assert error.value.code=='MODEL_QUOTA'
    assert post.await_count==1


def test_vague_yes_after_other_chat_does_not_approve_old_write(client,app):
    from conftest import select
    login(client)
    cid,card=chat(client,'Mark lead l1 as Meeting Booked')
    assert select(client,cid,card)['kind']=='write_confirmation'
    chat(client,'Hi',cid=cid)
    _,response=chat(client,'yes',cid=cid)
    assert response['kind']=='clarification'
    with app.state.store.connect() as db:assert db.execute("SELECT stage FROM leads WHERE id='l1'").fetchone()[0]=='Interested'


def test_draft_has_live_model_content_and_approved_claims(client,app):
    from bdr_assistant.contracts import Draft,Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Research Northwind Traders')
    select(client,cid,card)
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='task',workflow='outreach',reuse_target=True,reply='',rewrites=['','','']),
        Draft(channel='email',subject='A quick question',greeting='Hi Priya,',claim_ids=['handling'],closing_question='Would a short chat help?')])
    _,response=chat(client,'Draft her a short email',mode='live',cid=cid)
    assert response['kind']=='draft' and 'A quick question' in response['text']
    assert 'reduces manual document handling time for operations teams.' in response['text'].lower()
    assert 'integrates' not in response['text'].lower()


def test_draft_cannot_smuggle_roi_into_free_text(client,app):
    from bdr_assistant.contracts import Draft,Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Research Northwind Traders');select(client,cid,card)
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='task',workflow='outreach',reuse_target=True,reply='',rewrites=['','','']),
        Draft(channel='email',subject='Guaranteed 90% ROI',greeting='Hi Priya',claim_ids=[],closing_question='Interested?')])
    _,response=chat(client,'Draft her an email',mode='live',cid=cid)
    assert response['code']=='UNAPPROVED_CLAIM' and '90%' not in json.dumps(response)


def test_draft_revision_cannot_bypass_outreach_guard(client,app):
    from bdr_assistant.contracts import Draft,Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Draft Priya an email at Northwind Traders');select(client,cid,card)
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='conversation',workflow='research_brief',reuse_target=False,reply='An unguarded revision',rewrites=['','','']),
        Draft(channel='email',subject='A quick chat',greeting='Hi Priya,',claim_ids=[],closing_question='Could we talk?')])
    _,response=chat(client,'Make that shorter',mode='live',cid=cid)
    assert response['kind']=='draft' and 'unguarded' not in response['text']


def test_fenced_json_research_answer_accepted(client,app):
    from bdr_assistant.workflow import Workflow
    answer={'title':'Brief','claims':[{'text':'850 employees','sources':['crm:account:a1']}],'open_questions':[],'talking_points':[]}
    app.state.model.complete=AsyncMock(return_value={'role':'assistant','content':'```json\n'+json.dumps(answer)+'\n```'})
    wf=Workflow(app,'r2','test','unused');wf.recent_context=AsyncMock(return_value=[])
    result=asyncio.run(wf.answer_loop('question',{'account_id':'a1','lead_id':'l1','contact_id':'c1'},{'crm:account:a1':{}},[]))
    assert result['kind']=='answer' and app.state.model.complete.await_count==1
