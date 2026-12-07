import asyncio
from datetime import datetime
import json
import time
from unittest.mock import AsyncMock

import httpx
import pytest

from bdr_assistant.contracts import Matched, Prospect, PublicSearchPlan, Route
from bdr_assistant.public_research import public_company_evidence
from conftest import chat, login, select


def result(title, host, snippet, path='about'):
    return {'title': title, 'link': f'https://{host}/{path}', 'snippet': snippet}


def response(*items):
    return httpx.Response(200, json={'organic_results': items})


def test_scoped_cache_reuses_relevant_paraphrase_and_expires_after_48_hours(app, monkeypatch):
    app.state.settings.serp_key = 'isolated-test-key'
    acme = result('Acme recent developments', 'acme.com', 'Acme announced a new distribution center.')
    get = AsyncMock(return_value=response(acme))
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    web = app.state.web
    scope = 'acme.com:news'
    old_query = 'Acme latest news'
    fresh_query = 'Acme recent developments'

    def relevant(items):
        return items == [acme]

    first = asyncio.run(web.search(old_query, scope=scope, relevant=relevant))
    reused = asyncio.run(web.search(fresh_query, scope=scope, relevant=relevant))
    assert reused['lookup']['cache'] == 'similar'
    assert reused['items'] == first['items'] == [acme]
    assert get.await_count == 1

    with app.state.store.connect(True) as db:
        record = db.execute('SELECT expires_at FROM search_cache WHERE query=?', (old_query,)).fetchone()
        assert abs(record['expires_at'] - datetime.fromisoformat(first['lookup']['retrieved_at']).timestamp()
                   - 48 * 3600) < .01
        db.execute('UPDATE search_cache SET expires_at=? WHERE query=?', (time.time() - 1, old_query))
    expired = asyncio.run(web.search(fresh_query, scope=scope, relevant=relevant))
    assert expired['lookup']['cache'] == 'miss'
    assert get.await_count == 2


def test_similar_query_rejects_content_company_and_topic_near_matches(app, monkeypatch):
    app.state.settings.serp_key = 'isolated-test-key'
    jobs = result('Acme careers', 'acme.com', 'Apply for vacant roles.')
    acme = result('Acme company news', 'acme.com', 'Acme announced earnings.')
    other = result('Acme Canada company news', 'acme.ca', 'Acme Canada announced earnings.')
    ceo = result('Acme CEO', 'acme.com', 'CEO Jordan Avery leads Acme.')
    get = AsyncMock(side_effect=[response(jobs),response(acme),response(other),response(ceo)])
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    web = app.state.web

    def news(items):
        return any('announced' in item['snippet'] for item in items)

    asyncio.run(web.search('Acme latest news', scope='acme.com:news', relevant=news))
    for query,scope in [('Acme recent developments','acme.com:news'),
                        ('Acme Canada recent developments','acme.ca:news'),
                        ('Acme CEO news','acme.com:CEO')]:
        assert asyncio.run(web.search(query,scope=scope,relevant=news))['lookup']['cache'] == 'miss'
    assert get.await_count == 4


def test_public_search_refines_twice_and_never_exceeds_three_lookups(app):
    company = result('Acme company', 'acme.com', 'Acme is a retail company.')
    ceo = result('Acme CEO', 'acme.com', 'CEO Jordan Avery leads Acme.', path='leadership')
    app.state.web.search = AsyncMock(side_effect=[
        {'items': [], 'gap': 'No usable public search results were found.'},
        {'items': [company], 'gap': None},
        {'items': [ceo], 'gap': None},
    ])
    refine = AsyncMock(side_effect=['broader','official'])
    evidence = asyncio.run(public_company_evidence(app.state.web,company='Acme',role='CEO',refine=refine))
    assert evidence['sources']['web:0']['url'] == ceo['link']
    assert [call.args for call in refine.await_args_list] == [('identity',0), ('relevance',1)]
    queries = [call.args[0] for call in app.state.web.search.await_args_list]
    assert len(queries) == 3
    assert 'corporate homepage' in queries[1] and queries[2].startswith('site:acme.com ')


def test_recent_public_role_cache_reuses_ceo_paraphrase_after_domain_is_known(app, monkeypatch):
    app.state.settings.serp_key = 'isolated-test-key'
    company = result('Acme CEO', 'acme.com', 'Jordan Avery is chief executive officer of Acme.')
    get = AsyncMock(return_value=response(company))
    monkeypatch.setattr(httpx.AsyncClient, 'get', get)
    first = asyncio.run(public_company_evidence(app.state.web,company='Acme',domain='acme.com',role='CEO'))
    second = asyncio.run(public_company_evidence(app.state.web,company='Acme',domain='acme.com',role='chief executive officer'))
    assert first['sources'] == second['sources']
    assert second['lookups'][0]['cache'] == 'similar'
    assert get.await_count == 1


@pytest.mark.parametrize('topic', ['none','expansion'])
def test_supplemental_search_is_planned_after_loading_crm(client, app, topic):
    request = 'What should I know before my first call with Northwind Traders?'
    with app.state.store.connect(True) as db:
        db.execute("UPDATE accounts SET domain='northwindtraders.com' WHERE id='a1'")

    async def model(contract, instruction, context):
        if contract is Route:
            return Route(kind='task',workflow='research_brief',reuse_target=False,reply='',rewrites=['','',''],
                         prospect=Prospect(company='Northwind Traders'))
        if contract is PublicSearchPlan:
            assert {'crm:account:a1','crm:lead:l1','crm:contact:c1'} <= context['crm_evidence'].keys()
            assert any(name.startswith('crm:activity:') for name in context['crm_evidence'])
            return PublicSearchPlan(topic=topic)
        return Matched(kind='matched',candidate_refs=['a1:c1:l1'])

    app.state.model.structured = AsyncMock(side_effect=model)
    app.state.model.complete = AsyncMock(return_value={'content': json.dumps({
        'title':'Call prep','claims':[],'open_questions':[],'talking_points':[],
    })})
    official = result('Northwind Traders expansion','northwindtraders.com',
                      'Northwind Traders announced a warehouse expansion.')
    app.state.web.search = AsyncMock(return_value={'items':[official],'gap':None})
    login(client)
    cid,card = chat(client,request,mode='live')
    answer = select(client,cid,card)
    assert answer['kind'] == 'answer'
    if topic=='none':
        app.state.web.search.assert_not_awaited()
    else:
        app.state.web.search.assert_awaited_once()
        assert 'expansion' in app.state.web.search.await_args.args[0]
        assert answer['sources']['web:0']['url'] == official['link']
