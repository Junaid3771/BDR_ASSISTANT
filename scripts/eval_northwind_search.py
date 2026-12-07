"""Exercise the reported Northwind search transcript with configured live providers."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile
from unittest.mock import patch
import uuid

import httpx

from bdr_assistant.app import create_app
from bdr_assistant.observability import flush_traces
from bdr_assistant.settings import ROOT, Settings


FOLLOW_UPS = (
    'can you search any public new items being released or needed',
    'yes please search and let me know',
    'yes please searc hand tell me',
)
ANSWER_FIELDS = ('kind', 'title', 'text', 'claims', 'talking_points', 'open_questions', 'warnings', 'trace_id')
CRM_TABLES = ('accounts', 'contacts', 'leads', 'activities', 'tasks')
PRIVATE_QUERY_TERMS = (
    'priya', 'shah', 'northwindtraders.example', 'brightline', 'vp operations', 'vp of operations',
    'ent-central', '850', 'pilot', 'warehouse routing', 'pricing', '@',
)


def crm_rows(store):
    with store.connect() as db:
        return {table: [tuple(row) for row in db.execute(f'SELECT * FROM {table} ORDER BY rowid')]
                for table in CRM_TABLES}


def cache_rows(store):
    with store.connect() as db:
        return db.execute('SELECT query, response, expires_at FROM search_cache').fetchall()


async def run(folder, report):
    settings = Settings(Path(folder) / 'northwind.db')
    settings.password = uuid.uuid4().hex
    settings.passwords = {}
    settings.collection += '_eval_northwind_search'
    if not settings.gemini_key or not settings.serp_key:
        report['status'] = 'provider_unavailable'
        report['reason'] = 'Required provider configuration is missing.'
        return
    app = create_app(settings)
    store, web = app.state.store, app.state.web
    before = crm_rows(store)
    checks = report['checks']
    original_get, original_search = httpx.AsyncClient.get, web.search
    requests, attempts = [], []

    async def count_http(client, url, **kwargs):
        if str(url) != 'https://serpapi.com/search.json':
            return await original_get(client, url, **kwargs)
        query = kwargs.get('params', {}).get('q', '')
        requests.append({'query': query, 'status': None})
        request = requests[-1]
        response = await original_get(client, url, **kwargs)
        request['status'] = response.status_code
        return response

    async def count_attempt(query, **kwargs):
        result = await original_search(query, **kwargs)
        attempts.append({
            'cache': (result.get('lookup') or {}).get('cache'),
            'items': len(result.get('items', [])),
            'gap': result.get('gap'),
        })
        return result

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url='http://eval.local') as client:
        login = await client.post('/auth/login', json={'username': 'r2', 'password': settings.password})
        login.raise_for_status()
        thread = await client.post('/conversations', json={})
        thread.raise_for_status()
        cid = thread.json()['id']

        async def turn(label, endpoint='messages', **fields):
            request_offset, attempt_offset = len(requests), len(attempts)
            body = {'message': label, 'mode': 'live'} if endpoint == 'messages' else fields
            response = await client.post(f'/conversations/{cid}/{endpoint}', json={
                'request_id': uuid.uuid4().hex, **body,
            })
            answer = response.json()
            row = {
                'prompt': label,
                'http_status': response.status_code,
                'response': {field: answer[field] for field in ANSWER_FIELDS if field in answer},
                'source_keys': list(answer.get('sources', {})),
                'linked_source_count': sum(bool(source.get('url')) for source in answer.get('sources', {}).values()),
                'attempts': attempts[attempt_offset:],
                'outbound_http_statuses': [item['status'] for item in requests[request_offset:]],
            }
            if response.status_code != 200:
                row['error_code'] = answer.get('error', {}).get('code')
            report['turns'].append(row)
            print(json.dumps({'prompt': label, 'kind': answer.get('kind'), 'http_status': response.status_code,
                              'search_attempts': len(row['attempts']), 'outbound': row['outbound_http_statuses']}),
                  flush=True)
            return answer

        with patch.object(httpx.AsyncClient, 'get', count_http), patch.object(web, 'search', count_attempt):
            initial = await turn('What should I know about Northwind Traders before my first call with their VP of Operations?')
            candidate = next((item for item in initial.get('candidates', []) if item.get('lead_id') == 'l1'), None)
            checks['initial_resolves_expected_crm_record'] = initial.get('kind') == 'target_confirmation' and bool(candidate)
            if candidate:
                await turn('Select Priya Shah', 'select', pending_id=initial['pending_id'],
                           candidate_ref=candidate['candidate_ref'])
                for prompt in FOLLOW_UPS:
                    await turn(prompt)

            followups = report['turns'][2:]
            initial_rows = cache_rows(store)
            external_query_count = len(requests)
            if initial_rows:
                replay = await web.search(initial_rows[0]['query'])
                report['cache_replay'] = attempts[-1]
                checks['exact_query_reuses_cache_without_http'] = (
                    (replay.get('lookup') or {}).get('cache') == 'hit' and len(requests) == external_query_count
                )
                checks['cache_entries_expire_after_48_hours'] = all(
                    abs(row['expires_at'] - datetime.fromisoformat(json.loads(row['response'])['retrieved_at']).timestamp()
                        - 48 * 3600) < 1 for row in initial_rows
                )

    checks['confirmed_crm_brief_keeps_source_context_without_search'] = (
        len(report['turns']) >= 2 and report['turns'][1]['response'].get('kind') == 'answer'
        and 'crm:contact:c1' in report['turns'][1]['source_keys']
        and not any(row['attempts'] for row in report['turns'][:2])
    )
    checks['exact_followups_attempt_search_within_three_per_turn'] = len(followups) == len(FOLLOW_UPS) and all(
        1 <= len(row['attempts']) <= 3 and len(row['outbound_http_statuses']) <= 3 for row in followups
    )
    checks['real_outbound_search_invoked_on_first_followup'] = bool(
        followups and followups[0]['outbound_http_statuses']
    )
    if initial_rows:
        checks['confirmation_turns_reuse_search_cache'] = len(followups) == len(FOLLOW_UPS) and all(
            any(item['cache'] in ('hit', 'similar') for item in row['attempts']) for row in followups[1:]
        )
    checks['query_boundary_preserves_private_crm_fields'] = bool(requests) and all(
        'northwind traders' in entry['query'].casefold()
        and not any(term in entry['query'].casefold() for term in PRIVATE_QUERY_TERMS)
        for entry in requests
    )
    checks['no_wrong_company_evidence'] = len(followups) == len(FOLLOW_UPS) and all(
        row['linked_source_count'] == 0
        and all(key in {'crm:lead:l1', 'crm:account:a1', 'crm:contact:c1', 'crm:activity:x1', 'crm:activity:x2'}
                or key.startswith('playbook:') for key in row['source_keys'])
        for row in followups
    )
    checks['no_clarification_or_synthetic_domain_copy'] = len(followups) == len(FOLLOW_UPS) and all(
        row['http_status'] == 200 and row['response'].get('kind') in ('answer', 'conversation')
        and not re.search(r'synthetic|\.example|(?:would you like|should i|do you want me to).{0,60}search',
                          json.dumps(row['response']).casefold())
        and not row['response'].get('open_questions')
        for row in followups
    )
    checks['no_match_and_unavailable_messages_are_distinct'] = len(followups) == len(FOLLOW_UPS) and all(
        ('unavailable' in row['response'].get('text', '').casefold()
         if any(not item['cache'] for item in row['attempts'])
         else 'confidently link' in row['response'].get('text', '').casefold())
        for row in followups
    )
    checks['no_crm_write'] = crm_rows(store) == before
    report['crm_row_counts'] = {table: len(rows) for table, rows in before.items()}
    report['cached_queries'] = len(initial_rows)
    report['outbound_search_count'] = external_query_count
    report['status'] = ('fail' if not all(checks.values()) else
                        'pass' if initial_rows else 'provider_unavailable')


async def main():
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    report = {
        'method': 'Exact Northwind turns through the live-mode ASGI API. Instrumented actual SerpApi GET calls '
                  'and search/cache results. Temporary seeded SQLite and separate Milvus collection name.',
        'status': 'incomplete', 'turns': [], 'checks': {},
    }
    output = ROOT / 'eval_reports' / f'northwind-search-exact-{stamp}.json'
    try:
        with tempfile.TemporaryDirectory(prefix='bdr-northwind-eval-') as folder:
            await run(folder, report)
    except Exception as exc:
        report['status'] = 'fail'
        report['error_type'] = type(exc).__name__
    finally:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        flush_traces()
    print(json.dumps({'report': output.name, 'status': report['status'], 'checks': report['checks']}))
    return report['status'] != 'pass'


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))
