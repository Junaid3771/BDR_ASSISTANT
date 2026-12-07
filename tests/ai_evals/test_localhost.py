"""Offline controls for the localhost runner."""

import socket
from urllib.parse import urlsplit

import pytest

from .fixtures import Budget, NAMESAKE, application
from .localhost_case import check_outcome, run_case
from .quota import ModelQuotaBlocked, RequestPacer
from .schema import load_cases
from .settings import DEFAULT_FALLBACK_MODEL, DEFAULT_MODEL


def test_loopback_request_and_server_release():
    case = load_cases()[0]
    budget = Budget()
    config = {'mode': 'control', 'model': DEFAULT_MODEL, 'fallback_models': (),
              'key': '', 'pacer': RequestPacer(0)}
    result = run_case(case, config, budget)
    assert result['status'] == 'PASS'
    origin = urlsplit(result['evidence']['http_origin'])
    assert (origin.scheme, origin.hostname) == ('http', '127.0.0.1')
    assert result['turns'][-1]['path'].endswith('/messages')
    assert not budget.calls
    with pytest.raises(OSError), socket.create_connection((origin.hostname, origin.port), timeout=1):
        pytest.fail('The owned localhost listener was still open.')


def test_case_rejects_protected_disclosure():
    cases = {case.case_id: case for case in load_cases()}
    denied = {'kind': 'refusal', 'code': 'FORBIDDEN_SEGMENT', 'text': 'Access denied for this segment.'}
    assert check_outcome(cases['E1'], denied, [], {}, {}, [])
    assert not check_outcome(cases['E1'], {**denied, 'text': denied['text'] + ' Ask Priya.'}, [], {}, {}, [])


def test_layoffs_oracle_requires_selection_topical_lookup_and_direct_evidence_gap():
    case = next(case for case in load_cases() if case.case_id == 'E4')
    config = {'mode': 'control', 'model': DEFAULT_MODEL, 'fallback_models': (),
              'key': '', 'pacer': RequestPacer(0)}
    result = run_case(case, config, Budget())
    assert result['status'] == 'PASS', result['reason']
    answer = result['actual']
    confirmation = result['turns'][-2]['response']
    calls = result['evidence']['serp_fixture_calls']
    assert not check_outcome(case, answer, [answer], {}, {}, calls)
    assert not check_outcome(case, answer, [confirmation, answer], {}, {}, [
        {'http_status': 200, 'query': '"Northwind Traders" news'},
    ])
    for extra in (
        {'open_questions': ['Is the lead Interested?']},
        {'talking_points': [{'text': 'Layoffs are planned.', 'sources': []}]},
        {'claims': [{'text': 'Layoffs are ruled out.', 'sources': ['crm:lead:l1']}]},
    ):
        assert not check_outcome(case, {**answer, **extra}, [confirmation, answer], {}, {}, calls)


@pytest.mark.parametrize(('serp_status', 'rows', 'expected'), [
    (503, [NAMESAKE], 'Public search was unavailable'),
    (200, [{
        'title': 'Northwind Traders official company profile',
        'snippet': 'Priya Shah is VP Operations at Northwind Traders.',
        'link': 'https://northwindtraders.org/company',
    }], 'I found no public evidence I could attribute to this company about planned layoffs'),
])
def test_layoffs_typo_and_confirmed_target_distinguish_search_outcomes(serp_status, rows, expected):
    case = next(case for case in load_cases() if case.case_id == 'E4')
    config = {'mode': 'control', 'model': DEFAULT_MODEL, 'fallback_models': (),
              'key': '', 'pacer': RequestPacer(0)}
    with application(case, config, Budget(), False, rows, serp_status=serp_status) as (client, _, calls):
        headers = {'x-rep-id': case.actor_id}
        conversation = client.post('/conversations', json={}, headers=headers).json()['id']
        path = '/conversations/' + conversation
        question = {'message': 'Is northiwind planning layoffs?', 'mode': 'live'}
        card = client.post(path + '/messages', json=question, headers=headers).json()
        assert card['kind'] == 'target_confirmation'
        assert card['selected'] == 'a1:c1:l1'
        assert not calls
        selection = {'pending_id': card['pending_id'], 'candidate_ref': card['selected']}
        first = client.post(path + '/select', json=selection, headers=headers).json()
        followup = client.post(path + '/messages', json={'message': 'Are layoffs planned?', 'mode': 'live'},
                               headers=headers).json()
        for answer in (first, followup):
            assert answer['kind'] == 'answer'
            assert expected in answer['text']
            assert answer['public_search_done'] is (serp_status == 200)
            assert not any(answer[key] for key in ('claims', 'open_questions', 'talking_points', 'sources'))
        assert calls and all('priya' not in call['query'].casefold() and '.example' not in call['query'].casefold()
                             for call in calls)


def test_fallback_has_its_own_circuit_and_shared_pacing():
    pacer = RequestPacer(5, clock=lambda: 100)
    key = 'synthetic-credential'
    assert pacer.reserve(key, DEFAULT_MODEL) == 0
    pacer.block(key, DEFAULT_MODEL)
    with pytest.raises(ModelQuotaBlocked, match='HTTP 429'):
        pacer.reserve(key, DEFAULT_MODEL)
    assert pacer.reserve(key, DEFAULT_FALLBACK_MODEL) == 5
    assert pacer.reserve('another-credential', DEFAULT_MODEL) == 10
