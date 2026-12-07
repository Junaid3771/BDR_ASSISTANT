import asyncio
import json
from unittest.mock import AsyncMock
import httpx
import pytest
from conftest import login, chat
from bdr_assistant.crm_service import Problem


@pytest.mark.parametrize('kind,reply',[
    ('out_of_scope','Unrelated answer that must not be displayed'),
    ('scope_clarification','An unrelated answer instead of a clarification'),
])
def test_scope_decision_stops_before_tools_even_with_existing_target(client,app,kind,reply):
    from bdr_assistant.contracts import Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Research Northwind Traders');select(client,cid,card)
    app.state.model.structured=AsyncMock(return_value=Route(kind=kind,workflow='outreach',reuse_target=True,reply=reply,rewrites=['','','']))
    app.state.discovery.search=AsyncMock(side_effect=AssertionError('No discovery permitted'))
    app.state.web.search=AsyncMock(side_effect=AssertionError('No web search permitted'))
    app.state.crm.get_lead=AsyncMock(side_effect=AssertionError('No lead retrieval permitted'))
    _,result=chat(client,'Write a message about this unclear request',mode='live',cid=cid)
    assert result['kind']==('refusal' if kind=='out_of_scope' else 'clarification')
    assert app.state.model.structured.await_count==1
    app.state.discovery.search.assert_not_called();app.state.web.search.assert_not_called();app.state.crm.get_lead.assert_not_called()
    if kind=='out_of_scope':assert result['code']=='OUT_OF_SCOPE' and reply not in result['text']
    else:assert 'Which prospect' in result['text'] and reply not in result['text']


def test_named_workflow_does_not_override_live_route(client,app):
    from bdr_assistant.contracts import Route
    login(client)
    cid=client.post('/conversations',json={}).json()['id']
    app.state.model.structured=AsyncMock(return_value=Route(
        kind='task',workflow='qualification',reuse_target=False,reply='',rewrites=['Northwind']*3))
    app.state.discovery.search=AsyncMock(side_effect=AssertionError('No discovery permitted'))
    response=client.post(f'/assistant/crm_update/{cid}',json={'message':'Does Northwind fit the ICP?'})
    assert response.json()['kind']=='clarification'
    app.state.discovery.search.assert_not_called()


def test_mixed_message_cannot_confirm_pending_write(client,app):
    from bdr_assistant.contracts import Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Mark lead l1 as Meeting Booked')
    assert select(client,cid,card)['kind']=='write_confirmation'
    app.state.model.structured=AsyncMock(return_value=Route(
        kind='scope_clarification',workflow='research_brief',reuse_target=False,reply='',rewrites=['','','']))
    _,mixed=chat(client,'Yes, and plan my vacation',mode='live',cid=cid)
    _,later=chat(client,'yes',mode='live',cid=cid)
    assert mixed['kind']==later['kind']=='clarification'
    assert app.state.model.structured.await_count==1
    with app.state.store.connect() as db:
        assert db.execute("SELECT stage FROM leads WHERE id='l1'").fetchone()[0]=='Interested'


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
    from bdr_assistant.contracts import CRMDraft,Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Research Northwind Traders')
    select(client,cid,card)
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='task',workflow='outreach',reuse_target=True,reply='',rewrites=['','','']),
        CRMDraft(channel='email',subject='A quick question',greeting='Hi Priya,',claim_ids=['handling'],closing_question='Would a short chat help?')])
    _,response=chat(client,'Draft her a short email',mode='live',cid=cid)
    assert response['kind']=='draft' and 'A quick question' in response['text']
    assert 'reduces manual document handling time for operations teams.' in response['text'].lower()
    assert 'integrates' not in response['text'].lower()


def test_draft_cannot_smuggle_roi_into_free_text(client,app):
    from bdr_assistant.contracts import CRMDraft,Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Research Northwind Traders');select(client,cid,card)
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='task',workflow='outreach',reuse_target=True,reply='',rewrites=['','','']),
        CRMDraft(channel='email',subject='A follow-up',greeting='Hi Priya',claim_ids=[],
                 recap='Guaranteed 90% ROI',closing_question='Interested?')])
    _,response=chat(client,'Draft her an email',mode='live',cid=cid)
    assert response['code']=='UNAPPROVED_CLAIM' and '90%' not in json.dumps(response)


@pytest.mark.parametrize('activity_ref', ['crm:activity:route-note', 'crm:activity:unknown'])
def test_followup_draft_recaps_saved_discussion(client,app,activity_ref):
    from bdr_assistant.contracts import CRMDraft,Route
    from conftest import select

    login(client)
    note='Priya said route changes arrive by phone and the warehouse handover sheet can fall out of date.'
    with app.state.store.connect() as db:
        db.execute('INSERT INTO activities VALUES(?,?,?,?,?,?,?)',
                   ('route-note','l1','c1','note','2026-12-06T12:00:00Z',note,'r2'))
    cid,card=chat(client,'Research Northwind Traders')
    select(client,cid,card)
    recap='Thanks for explaining how phone updates can leave the warehouse handover sheet out of date.'
    request='Could the dispatch supervisor and warehouse coordinator join us to walk through one changed route?'
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='task',workflow='outreach',reuse_target=True,reply='',rewrites=['','','']),
        CRMDraft(channel='email',subject='Route-change walkthrough',greeting='Hi Priya,',claim_ids=[],
                 recap=recap,activity_refs=[activity_ref],closing_question=request)])
    _,response=chat(client,'Draft a follow-up to Priya about the saved route-change discussion and walkthrough.',
                    mode='live',cid=cid)

    contract,prompt,context=app.state.model.structured.await_args.args
    assert contract is CRMDraft
    assert context['evidence']['crm:activity:route-note']['data']['summary']==note
    assert 'budget' in prompt and 'attendance has been agreed' in prompt
    if activity_ref.endswith('unknown'):
        assert response['code']=='UNVERIFIED_RECAP'
    else:
        assert response['title']=='Email draft'
        assert response['text']==f'Subject: Route-change walkthrough\n\nHi Priya,\n\n{recap}\n\n{request}\n\nBest regards,'
        assert activity_ref in response['citations']
        assert 'playbook:claims' not in response['citations']


def test_cited_task_readback_keeps_exact_due_time_and_offset(client,app):
    from bdr_assistant.workflow import Workflow

    due_at='2026-12-08T15:30:00+05:30'
    ref='crm:task:reminder'
    description='Walk through one route change'
    brief={'title':'Brief','claims':[{'text':'A reminder is open for December 8.','sources':[ref]}],
           'open_questions':[],'talking_points':[]}
    app.state.model.complete=AsyncMock(return_value={'role':'assistant','content':json.dumps(brief)})
    wf=Workflow(app,'r2','test','unused')
    wf.recent_context=AsyncMock(return_value=[])
    result=asyncio.run(wf.answer_loop('What is the open reminder?',{},
                       {ref:{'data':{'description':description,'due_at':due_at}}},[]))
    assert due_at in result['claims'][0]['text']
    assert result['claims'][0]['sources']==[ref]


def test_misrouted_draft_revision_cannot_bypass_outreach_guard(client,app):
    from bdr_assistant.contracts import Draft,Route
    from conftest import select
    login(client)
    cid,card=chat(client,'Draft Priya an email at Northwind Traders');select(client,cid,card)
    app.state.model.structured=AsyncMock(side_effect=[
        Route(kind='conversation',workflow='research_brief',reuse_target=False,reply='An unguarded revision',rewrites=['','','']),
        Draft(channel='email',subject='A quick chat',greeting='Hi Priya,',claim_ids=[],closing_question='Could we talk?')])
    _,response=chat(client,'Make that shorter',mode='live',cid=cid)
    assert response['kind']=='clarification' and 'unguarded' not in response['text']
    assert app.state.model.structured.await_count==1


def test_fenced_json_research_answer_accepted(client,app):
    from bdr_assistant.workflow import Workflow
    answer={'title':'Brief','claims':[{'text':'850 employees','sources':['crm:account:a1']}],'open_questions':[],'talking_points':[]}
    app.state.model.complete=AsyncMock(return_value={'role':'assistant','content':'```json\n'+json.dumps(answer)+'\n```'})
    wf=Workflow(app,'r2','test','unused');wf.recent_context=AsyncMock(return_value=[])
    result=asyncio.run(wf.answer_loop('question',{'account_id':'a1','lead_id':'l1','contact_id':'c1'},{'crm:account:a1':{}},[]))
    assert result['kind']=='answer' and app.state.model.complete.await_count==1


def test_langfuse_outage_does_not_discard_successful_chat(client,monkeypatch):
    from unittest.mock import MagicMock
    from bdr_assistant import observability
    trace_client=MagicMock()
    trace_client.get_current_trace_id.return_value='a'*32
    trace_client.get_current_observation_id.return_value='b'*16
    trace_client.get_trace_url.side_effect=httpx.ConnectError('Langfuse unavailable')
    monkeypatch.setattr(observability,'get_client',lambda:trace_client)
    monkeypatch.setattr(observability,'_trace_url_retry_after',0)
    login(client)
    cid,result=chat(client,'Hi')
    assert result['kind']=='smalltalk' and result['trace_id']=='a'*32
    assert 'trace_url' not in result
    assert client.get(f'/conversations/{cid}/messages').json()[-1]['content']==result
    chat(client,'Hello',cid=cid)
    assert trace_client.get_trace_url.call_count==1
