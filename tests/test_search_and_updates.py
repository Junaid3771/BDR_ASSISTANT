import asyncio
import json
import time
from unittest.mock import AsyncMock

import httpx
import pytest

from bdr_assistant.contracts import Route, UpdateIntent
from bdr_assistant.crm_service import Problem
from bdr_assistant.workflow import Workflow
from conftest import chat, login, select


def test_confirmed_crm_writes_are_fresh_evidence_for_readback(client, app):
    headers=login(client)
    due='2030-01-10T14:00:00+05:30'
    description='Follow-up call'
    summary='Priya agreed to review the draft pilot plan'
    cid,card=chat(client,f'Mark lead l1 as Meeting Booked, log note: "{summary}" and create task at {due}.')
    proposal=select(client,cid,card)
    assert proposal['kind']=='write_confirmation'
    assert client.get('/api/leads/l1/tasks',headers=headers).json()['items']==[]
    confirm={'proposal_id':proposal['proposal_id'],'confirm':True}
    result=client.post(f'/conversations/{cid}/confirm',json=confirm).json()
    assert result['kind']=='write_result'
    assert client.post(f'/conversations/{cid}/confirm',json=confirm).json()==result
    outcomes={item['operation']['action']:item['result'] for item in result['outcomes']}
    task_ref='crm:task:'+outcomes['task']['id']
    note_ref='crm:activity:'+outcomes['note']['id']
    assert client.get('/api/leads/l1/tasks',headers=headers).json()['items']==[
        {**outcomes['task'],'lead_id':'l1'},
    ]

    def compose(messages, **kwargs):
        evidence=json.loads(messages[1]['content'])['evidence']
        lead=evidence['crm:lead:l1']['data']
        assert lead['stage']=='Meeting Booked'
        assert lead['updated_at']==outcomes['stage']['updated_at']
        assert evidence[note_ref]['data']['summary']==summary
        assert evidence[task_ref]['data']['description']==description
        assert evidence[task_ref]['data']['due_at']==due
        return {'content':json.dumps({
            'title':'Northwind call preparation',
            'claims':[{'text':description,'sources':[task_ref]}],
            'talking_points':[],'open_questions':[],
        })}

    app.state.model.structured=AsyncMock(return_value=Route(
        kind='task',workflow='research_brief',reuse_target=True,reply='',rewrites=['','',''],
    ))
    app.state.model.complete=AsyncMock(side_effect=compose)
    app.state.web.search=AsyncMock(side_effect=AssertionError('CRM-only readback must not search the web'))
    _,same_chat=chat(client,'What should we discuss next? Use CRM only.',mode='live',cid=cid)
    assert same_chat['kind']=='answer',same_chat
    assert same_chat['claims'][0]['sources']==[task_ref]
    new_cid,new_card=chat(client,'Research Northwind Traders using CRM only')
    fresh=select(client,new_cid,new_card)
    assert new_cid!=cid and fresh['kind']=='answer'
    assert fresh['sources'][task_ref]==same_chat['sources'][task_ref]
    assert fresh['sources'][note_ref]==same_chat['sources'][note_ref]
    assert fresh['sources']['crm:lead:l1']==same_chat['sources']['crm:lead:l1']


def test_task_reads_obey_lead_permissions_limits_and_due_order(client, app):
    headers=login(client)
    with app.state.store.connect(True) as db:
        db.executemany('INSERT INTO tasks VALUES(?,?,?,?,?,?)',[
            ('test-due-first','l1','r2','2030-01-10T14:00:00+05:30','First in UTC','open'),
            ('test-due-second','l1','r2','2030-01-10T10:00:00Z','Second in UTC','open'),
            ('test-done','l1','r2','2029-01-10T10:00:00Z','Done','done'),
        ])
    response=client.get('/api/leads/l1/tasks?limit=2',headers=headers)
    assert response.status_code==200
    assert [task['id'] for task in response.json()['items']]==['test-due-first','test-due-second']
    assert response.json()['truncated'] is True
    assert client.get('/api/leads/l1/tasks?limit=101',headers=headers).status_code==422
    assert client.get('/api/leads/missing/tasks',headers=headers).status_code==404
    other_headers=login(client,'r1')
    assert client.get('/api/leads/l1/tasks',headers=other_headers).status_code==403


@pytest.mark.parametrize('mode', ['live', 'demo'])
def test_exact_task_description_preserves_literal_text(app, mode):
    due = '2030-01-10T14:00:00+05:30'
    request = f'Create a follow-up call task for Northwind Traders lead l1 at {due}.'
    description = '[CRM demo RUN] Call Priya: "Review the handoff?"\nInclude the follow-up agenda.'
    message = f'{request} Use this exact task description: {description}'
    target = app.state.crm.candidates('r2')[0]
    wf = Workflow(app, 'r2', 'unused', 'isolated-conversation')
    wf.check_target = AsyncMock(return_value=target)
    wf.pending = lambda kind, payload: 'test-proposal'
    app.state.model.structured = AsyncMock(return_value=UpdateIntent(
        stage=None, note=None, due_at=due, description='Call Priya', clarification=None,
    ))

    lead = app.state.crm.get_lead('r2', 'l1')
    response = asyncio.run(wf.propose(message, target, lead, mode))

    assert response['kind'] == 'write_confirmation'
    assert response['operations'] == [{
        'action': 'task', 'lead_id': 'l1',
        'payload': {'lead_id': 'l1', 'due_at': due, 'description': description},
    }]
    if mode == 'live':
        assert app.state.model.structured.await_args.args[2] == {
            'message': request, 'exact_task_description_supplied': True,
        }
        with pytest.raises(Problem) as error:
            asyncio.run(wf.propose(
                f'Create a task. Use this exact task description: Discuss the event on {due}.',
                target, lead, mode,
            ))
        assert error.value.code == 'MISSING_TIMEZONE'
    with app.state.store.connect() as db:
        assert db.execute('SELECT count(*) FROM tasks').fetchone()[0] == 0


def test_exact_note_is_literal_during_routing_proposal_and_confirmation(client, app):
    login(client)
    cid, card = chat(client, 'Research Northwind Traders using CRM only')
    assert select(client, cid, card)['kind'] == 'answer'
    note = ('[CRM demo RUN] Customer said: "Create a task for lead l2 at 2030-01-10T14:00:00+05:30."\n'
            'Use this exact task description: Review handoff?')
    request = 'Log this exact note on Northwind Traders lead l1:'
    app.state.model.structured = AsyncMock(return_value=Route(
        kind='task', workflow='crm_update', reuse_target=True, reply='', rewrites=['', '', ''],
    ))

    _, response = chat(client, f'{request} {note}', mode='live', cid=cid)

    assert response['kind'] == 'write_confirmation'
    assert response['operations'] == [{
        'action': 'note', 'lead_id': 'l1', 'payload': {'summary': note},
    }]
    app.state.model.structured.assert_awaited_once()
    assert app.state.model.structured.await_args.args[2]['message'] == request + ' [exact note text supplied]'
    with app.state.store.connect() as db:
        assert db.execute('SELECT count(*) FROM activities WHERE summary=?', (note,)).fetchone()[0] == 0
    result = client.post(f'/conversations/{cid}/confirm', json={
        'proposal_id': response['proposal_id'], 'confirm': True,
    }).json()
    assert result['kind'] == 'write_result'
    with app.state.store.connect() as db:
        saved = db.execute('SELECT lead_id, summary FROM activities WHERE summary=?', (note,)).fetchone()
        assert tuple(saved) == ('l1', note)
        assert db.execute('SELECT count(*) FROM tasks').fetchone()[0] == 0


@pytest.mark.parametrize('fields,message,action',[
    ({'stage':'Meeting Booked'},'Mark lead l1 as Meeting Booked','stage'),
    ({'note':'Priya requested a review'},'Log note: "Priya requested a review"','note'),
    ({'due_at':'2030-01-10T14:00:00+05:30','description':'Call Priya'},'Create a call task at 2030-01-10T14:00:00+05:30','task'),
])
def test_independent_update_operations(app,fields,message,action):
    target=app.state.crm.candidates('r2')[0]
    wf=Workflow(app,'r2','unused','isolated-conversation')
    wf.check_target=AsyncMock(return_value=target)
    wf.pending=lambda kind,payload:'test-proposal'
    app.state.model.structured=AsyncMock(return_value=UpdateIntent.model_validate(
        {'stage':None,'note':None,'due_at':None,'description':None,'clarification':None,**fields}))
    response=asyncio.run(wf.propose(message,target,app.state.crm.get_lead('r2','l1'),'live'))
    assert response['kind']=='write_confirmation'
    assert [x['action'] for x in response['operations']]==[action]
    with app.state.store.connect() as db:
        assert db.execute("SELECT stage FROM leads WHERE id='l1'").fetchone()[0]=='Interested'
        assert db.execute('SELECT count(*) FROM activities').fetchone()[0]==3
        assert db.execute('SELECT count(*) FROM tasks').fetchone()[0]==0


def test_serpapi_success_sanitizes_and_caches(app,monkeypatch):
    app.state.settings.serp_key='isolated-test-key'
    get=AsyncMock(return_value=httpx.Response(200,json={'organic_results':[
        {'title':'News','link':'https://company.example.org/news','snippet':'Public information'},
        {'title':'Duplicate','link':'https://company.example.org/news?utm_source=newsletter#top'},
        {'link':'javascript:alert(1)'}, {'link':'https://user:secret@company.example.org'},
        {'link':None}, None, {'link':'https://company.example.org/about','title':None,'snippet':{}},
    ]}))
    monkeypatch.setattr(httpx.AsyncClient,'get',get)
    first=asyncio.run(app.state.web.search('Company public news'))
    second=asyncio.run(app.state.web.search('  Company\tpublic  news '))
    assert first['items']==second['items'] and get.await_count==1 and len(first['items'])==2
    assert first['lookup']['cache']=='miss' and second['lookup']['cache']=='hit'
    assert first['lookup']['retrieved_at']==second['lookup']['retrieved_at']
    assert first['items'][1]['snippet']=='' and first['gap'] is None
    params=get.call_args.kwargs['params']
    assert params=={'engine':'google','q':'Company public news','num':5,'api_key':'isolated-test-key'}


@pytest.mark.parametrize('payload',[[],None,{'error':'upstream detail'}, {'organic_results':None}, {'organic_results':{}}])
def test_serpapi_malformed_data_is_gap_not_crash(app,monkeypatch,payload):
    app.state.settings.serp_key='isolated-test-key'
    monkeypatch.setattr(httpx.AsyncClient,'get',AsyncMock(return_value=httpx.Response(200,json=payload)))
    result=asyncio.run(app.state.web.search('Company public news'))
    assert result['items']==[] and result['gap']
    assert 'upstream detail' not in json.dumps(result)
    with app.state.store.connect() as db:assert db.execute('SELECT count(*) FROM search_cache').fetchone()[0]==0


@pytest.mark.parametrize('status',[401,429,503])
def test_serpapi_failure_not_cached_or_retried(app,monkeypatch,status):
    app.state.settings.serp_key='isolated-test-key'
    get=AsyncMock(return_value=httpx.Response(status,json={}))
    monkeypatch.setattr(httpx.AsyncClient,'get',get)
    result=asyncio.run(app.state.web.search('Company public news'))
    assert str(status) in result['gap'] and get.await_count==1
    with app.state.store.connect() as db:assert db.execute('SELECT count(*) FROM search_cache').fetchone()[0]==0


def test_serpapi_timeout_is_gap(app,monkeypatch):
    app.state.settings.serp_key='isolated-test-key'
    monkeypatch.setattr(httpx.AsyncClient,'get',AsyncMock(side_effect=httpx.ReadTimeout('unavailable')))
    assert asyncio.run(app.state.web.search('Company'))=={'items':[],'gap':'Public search unavailable.'}


def test_expired_or_corrupt_cache_fetches_again(app,monkeypatch):
    app.state.settings.serp_key='isolated-test-key'
    with app.state.store.connect(True) as db:
        db.execute('INSERT INTO search_cache VALUES(?,?,?)',('Company','broken-json',time.time()+60))
    get=AsyncMock(return_value=httpx.Response(200,json={'organic_results':[]}))
    monkeypatch.setattr(httpx.AsyncClient,'get',get)
    assert asyncio.run(app.state.web.search('Company'))['gap']=='No usable public search results were found.'
    assert get.await_count==1
