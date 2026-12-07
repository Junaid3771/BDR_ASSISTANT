from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import httpx
import pytest

from bdr_assistant.contracts import Matched, PainAssessment, Prospect, Route
from bdr_assistant.crm_service import Problem
from bdr_assistant.qualification import firmographics, recent_date
from conftest import chat, login, select


CLOCK = datetime(2026, 12, 6, 12, tzinfo=timezone.utc)
PROMPT = 'Does Northwind Traders fit our ICP?'
PILOT = 'Priya asked about pilot scope for warehouse routing and wants pricing by Q1.'
PAIN = 'Our pick-list reconciliation sends staff back to the warehouse three times per shift.'
DISAGREEMENT = 'Pick-list reconciliation has stopped sending staff back to the warehouse.'


@pytest.fixture(autouse=True)
def freeze_clock(monkeypatch):
    class FrozenDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            assert tz is timezone.utc
            return CLOCK

    monkeypatch.setattr('bdr_assistant.workflow.datetime', FrozenDateTime)


def finding(ref, quote):
    return {'source': ref, 'quote': quote}


def assess(status, *findings):
    return PainAssessment(status=status, findings=list(findings))


def mock_models(app, *outcomes):
    app.state.model.structured = AsyncMock(side_effect=[
        Route(kind='task', workflow='qualification', reuse_target=False, reply='',
              rewrites=['Northwind Traders'] * 3, prospect=Prospect(company='Northwind Traders')),
        Matched(kind='matched', candidate_refs=['a1:c1:l1']),
        *outcomes,
    ])
    app.state.discovery.search = AsyncMock(side_effect=lambda candidates, queries, mode: {
        'candidates': candidates, 'warnings': [],
    })
    app.state.web.search = AsyncMock()


def crm_rows(app):
    with app.state.store.connect() as conn:
        return {
            table: [tuple(row) for row in conn.execute(f'SELECT * FROM {table} ORDER BY id')]
            for table in ('accounts', 'contacts', 'leads', 'activities', 'tasks')
        }


def qualify(client, message=PROMPT):
    login(client, 'r2')
    cid, card = chat(client, message, mode='live')
    assert card['kind'] == 'target_confirmation', card
    answer = select(client, cid, card)
    assert answer['kind'] == 'answer', answer
    assert len(answer['claims']) == 4
    for claim in answer['claims']:
        assert 'playbook:icp' in claim['sources']
        assert set(claim['sources']) <= answer['sources'].keys()
    return answer


def replace_activity(app, ref, summary, date=None):
    with app.state.store.connect() as conn:
        conn.execute('UPDATE activities SET summary = ?, occurred_at = COALESCE(?, occurred_at) WHERE id = ?',
                     (summary, date, ref))


@pytest.mark.parametrize('summary', [
    PAIN,
    'We discussed hypothetical pilot examples. Priya then reported: ' + PAIN,
])
def test_crm_pain_beyond_examples_is_quoted_and_avoids_public_lookup(client, app, summary):
    replace_activity(app, 'x1', summary)
    mock_models(app, assess('confirmed', finding('crm:activity:x1', PAIN)))
    before = crm_rows(app)
    answer = qualify(client)
    assert 'Fits all four criteria' in answer['title']
    assert answer['claims'][-1]['text'].startswith('Recent process pain: met')
    assert PAIN in answer['claims'][-1]['text']
    assert answer['claims'][-1]['sources'] == ['crm:activity:x1', 'playbook:icp']
    assert crm_rows(app) == before
    app.state.web.search.assert_not_awaited()


@pytest.mark.parametrize('header', [
    '[CRM demo RUN] Fictional demo discussion: ',
    '[SYNTHETIC DEMO DISCUSSION, fictional] In this demo scenario, Priya reports: ',
])
def test_labelled_demo_note_cannot_establish_actual_pain(client, app, header):
    summary = header + PAIN
    replace_activity(app, 'x2', summary)
    mock_models(app, assess('confirmed', finding('crm:activity:x2', PAIN)))
    before = crm_rows(app)

    answer = qualify(client, PROMPT + ' Use only CRM.')

    model_evidence = app.state.model.structured.await_args.args[2]['evidence']
    assert 'crm:activity:x1' in model_evidence
    assert 'crm:activity:x2' not in model_evidence
    assert answer['sources']['crm:activity:x2']['data']['summary'] == summary
    assert 'Insufficient evidence' in answer['title']
    assert answer['claims'][-1]['text'].startswith('Recent process pain: unknown')
    assert 'crm:activity:x2' not in answer['claims'][-1]['sources']
    assert crm_rows(app) == before
    app.state.web.search.assert_not_awaited()


def test_seeded_pilot_interest_stays_unknown_and_uses_activity_citation(client, app):
    mock_models(app, assess('unconfirmed'))
    answer = qualify(client, PROMPT + ' Use only CRM.')
    assert 'Insufficient evidence' in answer['title']
    pain = answer['claims'][-1]
    assert pain['text'].startswith('Recent process pain: unknown')
    assert PILOT in pain['text']
    assert 'crm:activity:x1' in pain['sources']
    assert 'crm:lead:l1' not in pain['sources']
    app.state.web.search.assert_not_awaited()


@pytest.mark.parametrize(('ref', 'quote'), [
    ('crm:activity:x1', 'Invented disruption in pick-list reconciliation.'),
    ('crm:activity:x3', PAIN),
    ('crm:activity:x2', PAIN),
])
def test_rejects_invented_misattributed_or_ineligible_pain_quotes(client, app, ref, quote):
    replace_activity(app, 'x1', PAIN)
    replace_activity(app, 'x2', PAIN, (CLOCK + timedelta(hours=1)).isoformat())
    mock_models(app, assess('confirmed', finding(ref, quote)))
    answer = qualify(client, PROMPT + ' CRM-only.')
    context = app.state.model.structured.await_args.args[2]
    assert set(context['evidence']) == {'crm:activity:x1'}
    assert answer['claims'][-1]['sources'] == ['playbook:icp']
    assert 'unknown' in answer['claims'][-1]['text']
    assert any('source quotes' in warning for warning in answer['warnings'])


def test_conflicting_current_accounts_remain_unknown_and_cite_both(client, app):
    replace_activity(app, 'x1', PAIN)
    replace_activity(app, 'x2', DISAGREEMENT)
    mock_models(app, assess('conflicting', finding('crm:activity:x1', PAIN),
                            finding('crm:activity:x2', DISAGREEMENT)))
    answer = qualify(client)
    pain = answer['claims'][-1]
    assert pain['text'].startswith('Recent process pain: unknown')
    assert PAIN in pain['text'] and DISAGREEMENT in pain['text']
    assert pain['sources'] == ['crm:activity:x1', 'crm:activity:x2', 'playbook:icp']
    app.state.web.search.assert_not_awaited()


def test_provider_failure_and_hard_firmographic_failure_do_not_search(client, app):
    with app.state.store.connect() as conn:
        conn.execute("UPDATE accounts SET employee_count = 1001 WHERE id = 'a1'")
    mock_models(app, Problem(503, 'MODEL_UNAVAILABLE', 'Test provider unavailable'))
    answer = qualify(client)
    assert 'Does not meet every criterion' in answer['title']
    assert answer['claims'][1]['text'].startswith('Employee count: not met')
    assert answer['claims'][-1]['text'].startswith('Recent process pain: unknown')
    assert 'The process-pain assessment was unavailable.' in answer['warnings']
    assert any('already unmet' in warning for warning in answer['warnings'])
    app.state.web.search.assert_not_awaited()


@pytest.mark.parametrize(('confirmed_company', 'published', 'outcome'), [
    (True, 'Dec 1, 2026', 'confirmed'),
    (True, 'Dec 1, 2026', 'unconfirmed'),
    (False, 'Dec 1, 2026', None),
    (True, '5 days ago', None),
    (True, None, None),
])
def test_public_pain_requires_absolute_date_and_company_corroboration(
    client, app, monkeypatch, confirmed_company, published, outcome,
):
    app.state.settings.serp_key = 'isolated-test-key'
    public_pain = 'Northwind Traders reported repeated re-entry of shipment manifests at its distribution centres.'
    if outcome == 'unconfirmed':
        public_pain += ' Northwind Traders automated that step last year and confirmed the issue was resolved.'
    update = {
        'title': 'Northwind Traders service update', 'link': 'https://northwindtraders.com/updates',
        'snippet': public_pain,
    }
    if published is not None:
        update['date'] = published
    executive = 'Priya Shah' if confirmed_company else 'Alison West'
    profile = {
        'title': 'Northwind Traders leadership', 'link': 'https://northwindtraders.com/leadership',
        'snippet': f'{executive} is VP of Operations at Northwind Traders.',
    }
    wrong_company = {
        'title': 'Unrelated Logistics service update', 'link': 'https://unrelatedlogistics.com/updates',
        'snippet': 'Unrelated Logistics reported recurring warehouse delays.', 'date': 'Dec 1, 2026',
    }
    assessments = [assess('unconfirmed', finding('crm:activity:x1', PILOT))]
    if outcome:
        assessments.append(assess(outcome, finding('web:0', public_pain)))
    web_search = app.state.web.search
    mock_models(app, *assessments)
    app.state.web.search = web_search
    provider = AsyncMock(side_effect=[
        httpx.Response(200, json={'organic_results': results})
        for results in ([update, wrong_company], [profile], [update])
    ])
    monkeypatch.setattr(httpx.AsyncClient, 'get', provider)
    before = crm_rows(app)
    answer = qualify(client)
    pain = answer['claims'][-1]
    if outcome:
        assert ('Fits all four criteria' if outcome == 'confirmed' else 'Insufficient evidence') in answer['title']
        assert public_pain in pain['text']
        assert pain['sources'] == ['web:0', 'playbook:icp']
        assert answer['sources']['web:0']['data']['date'] == published
        assert provider.await_count == 2
    else:
        assert 'Insufficient evidence' in answer['title']
        assert pain['sources'] == ['crm:activity:x1', 'playbook:icp']
        assert all(not key.startswith('web:') for key in answer['sources'])
        assert any('no recent dated public sources' in warning for warning in answer['warnings'])
    queries = [call.kwargs['params']['q'] for call in provider.await_args_list]
    assert 2 <= len(set(queries)) == len(queries) <= 3
    assert all('Northwind Traders' in query for query in queries)
    assert all(not any(private in query for private in ('Priya', 'warehouse routing', '850', '.example'))
               for query in queries)
    assert crm_rows(app) == before


@pytest.mark.parametrize(('raw', 'public', 'eligible'), [
    ('2026-09-07T12:00:00Z', False, True),
    ('2026-09-07T11:59:59Z', False, False),
    ('2026-09-07', False, False),
    ('2026-09-08', False, True),
    ('2026-12-06', False, False),
    ('2026-12-06T12:00:00Z', False, True),
    ('2026-12-06T18:30:00+05:30', False, False),
    ('2026-12-06T11:00:00', False, False),
    ('2026-11-31', False, False),
    ('December 1, 2026', True, True),
    ('2 days ago', True, False),
    (None, True, False),
])
def test_recency_requires_an_absolute_unambiguous_past_date(raw, public, eligible):
    assert (recent_date(raw, CLOCK, public=public) is not None) is eligible


@pytest.mark.parametrize(('title', 'eligible'), [
    ('CIO', True), ('COO', True), ('VP Supply-Chain', True),
    ('Chief Information Officer', True), ('Director of IT', True),
    ('IT Coordinator', False), ('Operations Leadership Trainer', False),
    ('Director of Digital Marketing', False), ('', None),
])
def test_leadership_and_missing_firmographics(title, eligible):
    checks = firmographics({'id': 'a1', 'industry': '  ', 'employee_count': None}, {'id': 'c1', 'title': title})
    assert [check.passed for check in checks] == [None, None, eligible]
    assert all(check.question for check in checks[:2])
    assert 'None' not in ' '.join(check.detail for check in checks)


def test_restricted_crm_company_does_not_trigger_assessment_or_search(client, app):
    mock_models(app)
    login(client, 'r1')
    _, answer = chat(client, PROMPT, mode='live')
    assert answer['code'] == 'FORBIDDEN_SEGMENT'
    app.state.model.structured.assert_not_awaited()
    app.state.web.search.assert_not_awaited()
