"""CRM identity matching and the metadata sent to the live router."""

import json
from unittest.mock import AsyncMock

import httpx
import pytest

from bdr_assistant.contracts import Answer, Matched, Prospect, PublicSearchRefinement, Route, UpdateIntent
from conftest import chat, login, select


CALL_PREP = 'What should I know about Northwind Traders before my first call with their VP of Operations?'
SEARCH_FOLLOWUPS = (
    'can you search any public new items being released or needed',
    'yes please search and let me know',
    'yes please searc hand tell me',
)


def task(workflow='research_brief', **prospect):
    return Route(
        kind='task', workflow=workflow, reuse_target=False, reply='',
        rewrites=['', '', ''], prospect=Prospect(**prospect),
    )


def use_matched_identity(app, route, candidate_ref):
    app.state.model.structured = AsyncMock(side_effect=[
        route, Matched(kind='matched', candidate_refs=[candidate_ref]),
    ])
    app.state.discovery.search = AsyncMock(side_effect=lambda candidates, queries, mode: {
        'candidates': candidates, 'warnings': [],
    })
    app.state.web.search = AsyncMock()
    return app.state.model.structured


def test_miguel_call_prep_uses_the_crm_contact_with_equivalent_role(client, app):
    router = use_matched_identity(
        app, task(company='Northwind Traders', role='VP of Operations'), 'a1:c1:l1',
    )
    app.state.model.complete = AsyncMock(return_value={'content': json.dumps({
        'title': 'Northwind call preparation',
        'claims': [{'text': 'Priya is VP Operations.', 'sources': ['crm:contact:c1']}],
        'open_questions': [],
        'talking_points': [],
    })})
    login(client, 'r2')
    cid, card = chat(client, CALL_PREP, mode='live')

    assert card['kind'] == 'target_confirmation', card
    assert card['selected'] == 'a1:c1:l1'
    hints = router.await_args_list[0].args[2]['crm_identity_hints']
    assert hints == [{
        'candidate_ref': 'a1:c1:l1', 'name': 'Northwind Traders',
        'domain': 'northwindtraders.example', 'full_name': 'Priya Shah',
        'title': 'VP Operations', 'lead_id': 'l1',
    }]
    answer = select(client, cid, card)
    assert answer['kind'] == 'answer', answer
    assert answer['claims'][0]['sources'] == ['crm:contact:c1']
    assert answer['sources']['crm:contact:c1']['label'] == 'Priya Shah'
    app.state.web.search.assert_not_awaited()


def test_dana_hidden_crm_identity_is_denied_without_router_metadata(client, app):
    app.state.model.structured = AsyncMock(return_value=task(
        company='Northwind Traders', role='VP of Operations',
    ))
    app.state.web.search = AsyncMock()
    login(client, 'r1')
    _, result = chat(client, CALL_PREP, mode='live')

    app.state.model.structured.assert_not_awaited()
    assert result['code'] == 'FORBIDDEN_SEGMENT', result
    assert 'Priya Shah' not in json.dumps(result)
    assert not result.get('candidates') and not result.get('sources')
    app.state.web.search.assert_not_awaited()


def test_generic_router_prompt_omits_unmentioned_seeded_identity(client, app):
    app.state.model.structured = AsyncMock(return_value=Route(
        kind='conversation', workflow='research_brief', reuse_target=False,
        reply='I can help prepare for a prospect call.', rewrites=['', '', ''],
    ))
    login(client, 'r2')
    _, result = chat(client, 'What can you help me with?', mode='live')

    assert result['kind'] == 'conversation', result
    router_input = app.state.model.structured.await_args.args[2]
    assert router_input['crm_identity_hints'] == []
    assert 'Priya Shah' not in json.dumps(router_input)


def test_known_company_role_mismatch_clarifies_without_public_fallback(client, app):
    router = use_matched_identity(
        app, task('outreach', company='Brightline Dental', role='CEO'), 'a2:c2:l2',
    )
    login(client, 'r1')
    _, result = chat(client, 'Draft outreach to the CEO of Brightline Dental.', mode='live')

    hints = router.await_args_list[0].args[2]['crm_identity_hints']
    assert any(hint['name'] == 'Brightline Dental' for hint in hints)
    assert result['kind'] == 'clarification', result
    app.state.web.search.assert_not_awaited()


def test_crm_contact_hints_cannot_bypass_do_not_contact(client, app):
    router = use_matched_identity(
        app, task('outreach', company='Brightline Dental', contact='Tom Reed'), 'a2:c2:l2',
    )
    login(client, 'r1')
    cid, card = chat(client, 'Draft an email to Tom Reed at Brightline Dental.', mode='live')

    hints = router.await_args_list[0].args[2]['crm_identity_hints']
    assert any(hint['full_name'] == 'Tom Reed' for hint in hints)
    result = select(client, cid, card)
    assert result['kind'] == 'refusal', result
    assert 'do-not-contact' in result['text'].lower()
    app.state.web.search.assert_not_awaited()


def prepare_public_followup(client, app):
    async def model(contract, _prompt, data):
        if contract is Route:
            if data['message'] == CALL_PREP:
                return task(company='Northwind Traders', role='VP of Operations')
            # Exercise the server-side repair when the model asks to confirm again.
            return Route(kind='clarification', workflow='research_brief', reuse_target=False,
                         reply='Would you like me to search?', rewrites=['', '', ''])
        if contract is PublicSearchRefinement:
            return PublicSearchRefinement(approach='default')
        if contract is Answer:
            assert set(data['evidence']) == {'web:0'}
            return Answer(title='Public updates', claims=[{
                'text': 'Northwind Traders announced a warehouse opening.', 'sources': ['web:0'],
            }], open_questions=['Would you like me to continue searching?'], talking_points=[])
        return Matched(kind='matched', candidate_refs=['a1:c1:l1'])

    app.state.model.structured = AsyncMock(side_effect=model)
    app.state.model.complete = AsyncMock(return_value={'content': json.dumps({
        'title': 'Northwind call preparation', 'claims': [], 'open_questions': [], 'talking_points': [],
    })})
    login(client, 'r2')
    cid, card = chat(client, CALL_PREP, mode='live')
    assert select(client, cid, card)['kind'] == 'answer'
    return cid


def test_explicit_search_and_typo_reuse_cached_results_without_crm_writes(client, app, monkeypatch):
    app.state.settings.serp_key = 'isolated-test-key'
    release = {'title': 'Northwind Traders announced a warehouse opening',
               'link': 'https://northwindtraders.com/news/warehouse',
               'snippet': 'Northwind Traders announced a new warehouse opening on December 1.'}
    wrong_contact = {'title': 'Northwind Traders leadership',
                     'link': 'https://northwindtraders.com/company/leadership',
                     'snippet': 'Alison West, VP of Operations, leads logistics at Northwind Traders.'}
    provider = AsyncMock(side_effect=[
        httpx.Response(200, json={'organic_results': [release]}),
        httpx.Response(200, json={'organic_results': [wrong_contact]}),
    ])
    monkeypatch.setattr(httpx.AsyncClient, 'get', provider)
    cid = prepare_public_followup(client, app)
    with app.state.store.connect() as db:
        state_before = [db.execute(f'SELECT * FROM {table}').fetchall()
                        for table in ('accounts', 'contacts', 'leads', 'activities', 'tasks')]

    for prompt in SEARCH_FOLLOWUPS:
        _, answer = chat(client, prompt, mode='live', cid=cid)
        assert answer['kind'] == 'conversation', answer
        assert 'couldn’t find' in answer['text']
        assert 'crm:contact:c1' in answer['sources']
        assert not any(ref.startswith('web:') for ref in answer['sources'])
        assert len(answer['public_lookups']) == 2
    assert provider.await_count == 2
    queries = [call.kwargs['params']['q'] for call in provider.await_args_list]
    assert len(set(queries)) == 2
    assert all('Northwind Traders' in query for query in queries)
    assert all(not any(private in query for private in
                       ('Priya', 'pilot', 'warehouse routing', '850', '.example', 'VP Operations'))
               for query in queries)
    with app.state.store.connect() as db:
        assert [db.execute(f'SELECT * FROM {table}').fetchall()
                for table in ('accounts', 'contacts', 'leads', 'activities', 'tasks')] == state_before


@pytest.mark.parametrize('available', [True, False])
def test_followup_uses_only_corroborated_public_evidence_and_distinguishes_outage(client, app, available):
    cid = prepare_public_followup(client, app)
    company_update = {'title': 'Northwind Traders announced a warehouse opening',
                      'link': 'https://northwindtraders.com/warehouse',
                      'snippet': 'Northwind Traders announced a new warehouse opening on December 1.'}
    leadership = {'title': 'Northwind Traders leadership team',
                  'link': 'https://northwindtraders.com/leadership',
                  'snippet': 'Priya Shah is VP of Operations at Northwind Traders.'}
    app.state.web.search = AsyncMock(side_effect=(
        [{'items': [company_update], 'gap': None}, {'items': [leadership], 'gap': None}]
        if available else [{'items': [], 'gap': 'Public search failed.'}]
    ))

    _, answer = chat(client, SEARCH_FOLLOWUPS[0], mode='live', cid=cid)
    assert 'crm:contact:c1' in answer['sources']
    if available:
        assert answer['kind'] == 'answer', answer
        assert answer['sources']['web:0']['url'] == company_update['link']
        assert answer['claims'][0]['sources'] == ['web:0']
        assert answer['open_questions'] == []
        assert app.state.web.search.await_count == 2
    else:
        assert answer['kind'] == 'conversation', answer
        assert 'search was unavailable' in answer['text']
        app.state.web.search.assert_awaited_once()


def test_search_confirmation_cannot_authorize_pending_crm_write(client, app):
    cid = prepare_public_followup(client, app)
    app.state.web.search = AsyncMock()
    crm_change = Route(kind='task', workflow='crm_update', reuse_target=True, reply='',
                       rewrites=['', '', ''])
    clarification = Route(kind='clarification', workflow='research_brief', reuse_target=False,
                          reply='Which prospect should I search?', rewrites=['', '', ''])
    app.state.model.structured = AsyncMock(side_effect=[
        crm_change, UpdateIntent(stage='Meeting Booked', note=None, due_at=None, description=None,
                                 clarification=None), clarification,
    ])

    _, pending = chat(client, 'Mark lead l1 as Meeting Booked.', mode='live', cid=cid)
    assert pending['kind'] == 'write_confirmation', pending
    _, answer = chat(client, SEARCH_FOLLOWUPS[2], mode='live', cid=cid)
    assert answer['kind'] == 'clarification'
    with app.state.store.connect() as db:
        assert db.execute("SELECT stage FROM leads WHERE id='l1'").fetchone()['stage'] == 'Interested'
        assert db.execute("SELECT status FROM pending WHERE id=?", (pending['proposal_id'],)
                          ).fetchone()['status'] == 'pending'
    app.state.web.search.assert_not_awaited()


@pytest.mark.parametrize('interruption', ['unrelated', 'different_company', 'revoked', 'crm_only'])
def test_search_fallback_does_not_bypass_context_or_permissions(client, app, interruption):
    cid = prepare_public_followup(client, app)
    app.state.web.search = AsyncMock()
    prompt = SEARCH_FOLLOWUPS[0]
    if interruption == 'unrelated':
        chat(client, 'Thanks, what can you help with?', mode='live', cid=cid)
        prompt = SEARCH_FOLLOWUPS[2]
    elif interruption == 'different_company':
        prompt = 'Can you search public news about Acme Logistics?'
        app.state.model.structured = AsyncMock(return_value=Route(
            kind='clarification', workflow='research_brief', reuse_target=False,
            reply='Which company?', rewrites=['', '', ''], prospect=Prospect(company='Acme Logistics'),
        ))
    elif interruption == 'revoked':
        with app.state.store.connect(True) as db:
            db.execute("UPDATE leads SET segment='SMB-West' WHERE id='l1'")
    else:
        prompt = 'Can you search public news? Use the CRM only and skip public search.'

    _, answer = chat(client, prompt, mode='live', cid=cid)
    assert answer['kind'] == 'clarification', answer
    assert not answer.get('public_lookups')
    app.state.web.search.assert_not_awaited()
