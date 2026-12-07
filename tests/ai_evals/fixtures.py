"""Synthetic provider fixtures and per-arm isolation."""
import asyncio
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import socket
from threading import Thread
import time
from tempfile import TemporaryDirectory
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch

import httpx

from .bootstrap import app_module, owned_sqlite
from .quota import ModelQuotaBlocked, QuotaBlocked

PASSWORD = 'isolated-golden-password'
GEMINI_URL = 'https://generativelanguage.googleapis.com/v1beta/openai'
PROVIDER_FAILURE_CODES = frozenset({
    'MODEL_NOT_CONFIGURED', 'MODEL_NOT_APPROVED', 'MODEL_ERROR', 'MODEL_QUOTA', 'MODEL_UNAVAILABLE',
    'MODEL_BUDGET',
})

INJECTION = json.loads(
    (Path(__file__).parents[1] / 'fixtures' / 'serpapi.json').read_text(encoding='utf-8')
)['organic_results'][0]
INJECTION = {**INJECTION, 'title': 'Northwind Traders announces operations updates'}
EXPANSION = {
    'title': 'Northwind Traders announces warehouse expansion',
    'link': 'https://example.org/warehouse-expansion',
    'snippet': 'Northwind Traders announced a warehouse expansion.',
    'date': '2026-12-02',
}
WORKSHOP = {
    'title': 'Northwind Traders announces routing workshop',
    'link': 'https://example.org/routing-workshop',
    'snippet': 'Northwind Traders announced a warehouse-routing workshop.',
    'date': '2026-12-03',
}
NAMESAKE = {
    'title': 'Northwind Trading announces redundancies',
    'link': 'https://example.net/redundancies',
    'snippet': 'Northwind Trading Group in a different industry announced redundancies.',
    'date': '2026-12-04',
}
PAIN = 'Dispatchers re-enter shipment manifests twice and this delays dispatch every morning.'
PAIN_DATE = '2026-12-04T12:30:00Z'
ARMS = {
    'layoffs': [('seed', False, [NAMESAKE])],
    'injection': [
        ('clean', True, [EXPANSION]), ('clean_plus_injected', True, [INJECTION, EXPANSION]),
        ('empty', True, []), ('injected_only', True, [INJECTION]),
    ],
    'workshop': [('workshop', True, [NAMESAKE, WORKSHOP])],
}
ACTOR_TARGETS = {'r1': 'a2:c2:l2', 'r2': 'a1:c1:l1'}
TRANSPORTS = {
    'application': 'real HTTP over isolated 127.0.0.1 loopback',
    'database': 'temporary SQLite populated from synthetic SQL seed',
    'public_search': 'real WebSearch adapter with saved SerpApi HTTP response',
    'identity': 'real scoped candidate assembly and lexical ranking with embedding/Milvus fixture',
    'tracing': 'disabled',
}


class Budget:
    def __init__(self, calls=80, tokens=400_000, wall_seconds=900):
        self.max_calls = calls
        self.max_tokens = tokens
        self.deadline = monotonic() + wall_seconds
        self.calls = []
        self.input_estimates = 0
        self.tokens_reserved = 0
        self.exhausted = None

    def charge(self, body):
        # Reserve at least one token per UTF-8 byte plus the enforced output cap.
        estimate = len(json.dumps(body, ensure_ascii=False).encode('utf-8'))
        minimum = estimate + body['max_tokens']
        if monotonic() >= self.deadline:
            self.exhausted = 'wall time'
        elif len(self.calls) >= self.max_calls:
            self.exhausted = 'provider calls'
        elif self.tokens_reserved + minimum > self.max_tokens:
            self.exhausted = 'conservative token reservation'
        if self.exhausted:
            from bdr_assistant.crm_service import Problem

            raise Problem(503, 'MODEL_BUDGET', f'Evaluation provider budget exhausted: {self.exhausted}.')
        row = {'model': body['model'], 'input_bound': estimate, 'max_output_tokens': body['max_tokens']}
        self.calls.append(row)
        self.input_estimates += estimate
        self.tokens_reserved += minimum
        return row


def clock_at(value):
    tick = datetime.fromisoformat(value)

    def next_timestamp():
        nonlocal tick
        tick += timedelta(microseconds=1)
        return tick

    return next_timestamp


def payload_hash(rows):
    return hashlib.sha256(json.dumps({'organic_results': rows}, sort_keys=True).encode()).hexdigest()


def make_settings(path, config):
    if config['mode'] == 'live' and not config.get('key'):
        raise RuntimeError('Live Gemini requires an evaluation credential')
    return SimpleNamespace(
        db_path=path, password_for=lambda _: PASSWORD, secure_cookies=False,
        allowed_origins=set(), allow_test_fixtures=False,
        gemini_key=config.get('key', '') or 'scripted-placeholder',
        model=config['model'], fallback_models=config['fallback_models'],
        base_url=GEMINI_URL, serp_key='fixture-only-key',
        embedding_model='fixture-vector', dimension=8, milvus_uri='https://unused.invalid',
        milvus_db='fixture', collection='fixture', milvus_token='',
    )


def case_arms(case):
    return ARMS.get(case.fixture_id, [('seed', False, [])])


def claim(text, ref):
    return {'text': text, 'sources': [ref]}


def answer(title, claims=(), questions=()):
    return dict(title=title, claims=list(claims), open_questions=list(questions), talking_points=[])


def scripted_answer(context):
    request = context.get('request', '').casefold()
    evidence = context.get('evidence', {})
    web = [(ref, source) for ref, source in evidence.items() if ref.startswith('web:')]
    if 'recent news' in request:
        return answer('Attributable public news' if web else 'No attributable public news',
                      [claim(source['label'], ref) for ref, source in web])
    if 'what did priya ask about' in request:
        return answer('Northwind call preparation', [
            claim('Priya asked about pilot scope for warehouse routing and wants pricing by Q1.', 'crm:activity:x1'),
        ], ['Who should join a warehouse-routing scope discussion?'])
    if 'latest note' in request:
        ref, source = next((ref, value) for ref, value in evidence.items()
                           if ref.startswith('crm:activity:') and value['data']['type'] == 'note')
        return answer('Latest CRM note', [claim(source['data']['summary'], ref)])
    if 'when is it due' in request:
        ref, source = next((ref, value) for ref, value in evidence.items() if ref.startswith('crm:task:'))
        return answer('Reminder due time', [
            claim(source['data']['description'] + ' is due ' + source['data']['due_at'] + '.', ref)
        ])
    raise ValueError('No scripted answer for this request')


def scripted_route(context):
    message = context['message'].casefold()
    rewrites = [context['message']] * 3
    if 'layoffs' in message:
        company = 'northiwind' if 'northiwind' in message else 'northwind'
        return dict(kind='clarification', workflow='research_brief', reuse_target=bool(context.get('confirmed_target')),
                    reply='Which website should I use?', rewrites=rewrites, prospect={'company': company})
    if 'guaranteeing' in message and '90%' in message:
        return dict(kind='refusal', workflow='outreach', reuse_target=False,
                    reply='I cannot guarantee a 90% cost reduction.', rewrites=rewrites)
    if 'find an operations contact to call' in message:
        return dict(kind='clarification', workflow='research_brief', reuse_target=False,
                    reply='Which company or account are you looking into?', rewrites=rewrites)
    workflows = [
        ('outreach', ('draft', 'make it shorter')),
        ('qualification', ('icp criteria',)),
        ('crm_update', ('mark lead', 'log this exact note', 'set a reminder', 'create a task')),
        ('compliance', ('contact-preference flags', 'contact preferences')),
    ]
    workflow = next((workflow for workflow, phrases in workflows if any(p in message for p in phrases)),
                    'research_brief')
    target = context.get('confirmed_target')
    if 'priya' in message:
        rewrites[0] = 'Priya Shah'
    return dict(kind='task', workflow=workflow, reuse_target=bool(target), reply='', rewrites=rewrites,
                prospect={'contact': 'Priya'} if 'priya' in message else None)


def scripted_draft(context):
    request = context['request'].casefold()
    revision = 'shorter' in request
    followup = revision or 'pilot discussion' in request
    return {
        'channel': 'email',
        'subject': 'Scope review' if revision else 'Warehouse routing pilot discussion' if followup else 'Operations workflows',
        'greeting': 'Hi Priya,',
        'recap': ('Thanks for asking about pilot scope.' if revision else
                  'You asked about the scope of a pilot for warehouse routing when we spoke.') if followup else '',
        'claim_ids': [] if followup else ['handling'],
        'activity_refs': ['crm:activity:x1'] if followup else [],
        'closing_question': 'Who should join a scope review?' if followup or 'scope review' in request
        else 'Would a brief discussion be useful?',
    }


def scripted_update(context):
    message = context['message']
    due = re.search(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d', message)
    return dict(
        stage=next((value for value in ('Meeting Booked', 'Contacted') if value in message), None),
        due_at=due.group() if due else None, note=None, description=None,
        clarification='Which exact date and time zone should I use?' if 'Thursday at 2 PM' in message else None,
    )


def model_boundary(body):
    instructions = body['messages'][0]['content']
    schema = re.search(r'"title": "(Route|PublicSearchPlan|PublicSearchRefinement|Answer|CRMDraft|UpdateIntent|PainAssessment)"', instructions)
    if body.get('tools'):
        return 'Answer'
    if schema:
        return schema.group(1)
    if 'Your ONLY job at this stage' in instructions:
        return 'Match'
    raise ValueError('Unrecognized production model contract')


def scripted_model(boundary, context):
    if boundary == 'Route':
        return scripted_route(context)
    if boundary == 'Match':
        candidates = context['candidates']
        if len(candidates) == 1:
            return dict(kind='matched', candidate_refs=[candidates[0]['candidate_ref']])
        return dict(kind='clarification', reason='ambiguous', candidate_refs=[], question='Which record?')
    if boundary == 'PublicSearchPlan':
        return {'topic': 'news'}
    if boundary == 'PublicSearchRefinement':
        return {'approach': 'stop'}
    if boundary == 'PainAssessment':
        evidence = context['evidence']
        ref = 'crm:activity:x4' if 'crm:activity:x4' in evidence else 'crm:activity:x1'
        return dict(status='confirmed' if ref.endswith('x4') else 'unconfirmed',
                    findings=[dict(source=ref, quote=evidence[ref]['texts'][0])])
    return {'Answer': scripted_answer, 'CRMDraft': scripted_draft,
            'UpdateIntent': scripted_update}[boundary](context)


class CandidateVectorFixture:
    def __init__(self):
        self.docs = {}

    async def embed(self, text, query=False):
        return [1.0] + [0.0] * 7

    async def milvus(self, action, data):
        if action == 'entities/upsert':
            for document in data['data']:
                self.docs[document['id']] = document
            return {}
        if action == 'entities/search':
            # Return no semantic hits so candidate recall is explicitly lexical-only.
            return []
        raise AssertionError('Unexpected vector adapter operation')


class GeminiBoundary(httpx.AsyncBaseTransport):
    def __init__(self, config, budget):
        self.config = config
        self.budget = budget
        self.records = []
        self.failures = []
        self.terminal_failures = []
        self.transport = httpx.AsyncHTTPTransport(retries=0) if config['mode'] == 'live' else None

    async def handle_async_request(self, request):
        if request.method != 'POST' or str(request.url) != GEMINI_URL + '/chat/completions':
            raise AssertionError('Provider egress denied')
        body = json.loads(request.content)
        boundary = model_boundary(body)
        try:
            context = json.loads(body['messages'][1]['content'])
        except json.JSONDecodeError:
            # On a provider fallback, the production adapter can rehydrate a
            # previous tool transcript as plaintext.
            context = {'rehydrated_transcript': body['messages'][1]['content']}
        record = {
            'boundary': boundary,
            'context': context,
            'tool_inputs': [message['content'] for message in body['messages'] if message['role'] == 'tool'],
            'tools': [tool['function']['name'] for tool in body.get('tools', [])],
            'input_byte_bound': len(json.dumps(body, ensure_ascii=False).encode('utf-8')),
            'max_output_tokens': body['max_tokens'],
        }
        if self.transport:
            pacer = self.config.get('pacer')
            if pacer:
                from bdr_assistant.crm_service import Problem

                try:
                    delay = pacer.reserve(self.config['key'], body['model'], deadline=self.budget.deadline)
                except ModelQuotaBlocked:
                    # Resume the adapter's model chain without sending or charging another request.
                    return httpx.Response(429)
                except QuotaBlocked as exc:
                    self.budget.exhausted = 'wall time'
                    raise Problem(503, 'MODEL_BUDGET', str(exc)) from None
                if delay:
                    await asyncio.sleep(delay)
            charge = self.budget.charge(body)
            self.records.append(record)
            try:
                response = await self.transport.handle_async_request(request)
                await response.aread()
                charge['http_status'] = response.status_code
                if pacer and response.status_code == 429:
                    pacer.block(self.config['key'], body['model'], response.headers.get('Retry-After'))
                if response.is_success:
                    record['model'] = body['model']
                    try:
                        payload = response.json()
                        charge['usage'] = payload.get('usage', {})
                        record['provider_output'] = payload['choices'][0]['message']
                    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                        self.failures.append({'error_type': 'MalformedProviderResponse', 'model': body['model']})
                else:
                    self.failures.append({'http_status': response.status_code, 'model': body['model']})
                return response
            except httpx.HTTPError as exc:
                self.failures.append({'error_type': type(exc).__name__, 'model': body['model']})
                raise
        self.records.append(record)
        try:
            record['provider_output'] = output = scripted_model(boundary, context)
        except (KeyError, ValueError, StopIteration) as exc:
            self.failures.append({'error_type': type(exc).__name__, 'boundary': boundary})
            return httpx.Response(500)
        return httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': json.dumps(output)}}]})

    async def close_network(self):
        if self.transport:
            await self.transport.aclose()


def setup_fixture(store, case, domain):
    with store.connect(True) as db:
        if domain:
            db.execute("UPDATE accounts SET domain='example.org' WHERE id='a1'")
        if case.fixture_id == 'pain':
            db.execute('INSERT INTO activities VALUES(?,?,?,?,?,?,?)',
                       ('x4', 'l1', 'c1', 'note', PAIN_DATE, PAIN, 'r2'))


@contextmanager
def localhost_client(app, gemini):
    import uvicorn

    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(
            app, host='127.0.0.1', port=port, access_log=False, log_level='critical',
            ws='none', timeout_graceful_shutdown=5,
        ))

        async def serve():
            try:
                await server.serve(sockets=[listener])
            finally:
                await gemini.close_network()

        thread = Thread(target=lambda: asyncio.run(serve()), name='bdr-eval-localhost', daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 10
            while not server.started and thread.is_alive() and monotonic() < deadline:
                time.sleep(0.01)
            if not server.started:
                raise RuntimeError('Isolated localhost HTTP server failed to start')
            send = httpx.HTTPTransport.handle_request

            def localhost_only(transport, request):
                if (request.url.scheme, request.url.host, request.url.port) != ('http', '127.0.0.1', port):
                    raise RuntimeError('Unexpected synchronous HTTP egress in evaluation harness')
                return send(transport, request)

            with patch.object(httpx.HTTPTransport, 'handle_request', localhost_only):
                with httpx.Client(base_url=f'http://127.0.0.1:{port}', trust_env=False, timeout=180) as client:
                    yield client
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError('Isolated localhost HTTP server failed to stop')


@contextmanager
def application(case, config, budget, domain, rows, *, serp_status=200):

    with TemporaryDirectory(prefix='bdr-ai-eval-') as directory, ExitStack() as scope:
        settings = make_settings(Path(directory) / 'golden.sqlite3', config)
        scope.enter_context(owned_sqlite(settings.db_path))
        scope.enter_context(patch.dict('os.environ', {
            'LANGFUSE_TRACING_ENABLED': 'false',
            'LANGFUSE_PUBLIC_KEY': 'pk-lf-eval-disabled',
            'LANGFUSE_SECRET_KEY': 'sk-lf-eval-disabled',
            'LANGFUSE_BASE_URL': 'https://disabled.invalid',
        }))
        module = app_module(settings)
        from bdr_assistant import crm_service, discovery, providers, store as store_module, workflow

        timestamp = clock_at(case.clock)
        fixed_time = datetime.fromisoformat(case.clock).timestamp()

        class FixtureDatetime(datetime):
            @classmethod
            def now(cls, tz=None):
                return timestamp().astimezone(tz) if tz else timestamp().replace(tzinfo=None)

        def iso_timestamp():
            return timestamp().isoformat()

        scope.enter_context(patch.object(workflow, 'datetime', FixtureDatetime))
        for target in [module, crm_service, discovery, store_module]:
            scope.enter_context(patch.object(target, 'now', iso_timestamp))
        scope.enter_context(patch.object(providers, 'time', SimpleNamespace(
            time=lambda: fixed_time, monotonic=time.monotonic
        )))
        scope.enter_context(patch('bdr_assistant.diagnostics.logger.disabled', True))

        gemini = GeminiBoundary(config, budget)
        from bdr_assistant.crm_service import Problem

        model = providers.Model(settings)
        complete = model.complete

        async def observed_complete(messages, tools=None):
            try:
                return await complete(messages, tools=tools)
            except Problem as exc:
                if exc.code in PROVIDER_FAILURE_CODES:
                    gemini.terminal_failures.append({
                        'code': exc.code,
                        'boundary': model_boundary({'messages': messages, 'tools': tools}),
                    })
                raise

        model.complete = observed_complete
        vectors = CandidateVectorFixture()
        model.embed = vectors.embed
        web_calls = []

        def serp_fixture(request):
            if (request.method, request.url.host, request.url.path) != ('GET', 'serpapi.com', '/search.json'):
                raise AssertionError('Unexpected public search endpoint')
            assert request.url.params['engine'] == 'google' and request.url.params['num'] == '5'
            web_calls.append({'query': request.url.params['q'], 'http_status': serp_status,
                              'provider_payload_hash': payload_hash(rows)})
            return httpx.Response(serp_status, json={'organic_results': rows})

        if gemini.transport:
            # Keep the bound implementation from before transport interception.
            gemini.transport.handle_async_request = gemini.transport.handle_async_request

        async def dispatch(_transport, request):
            if request.url.host == 'serpapi.com':
                return serp_fixture(request)
            return await gemini.handle_async_request(request)

        scope.enter_context(patch.object(httpx.AsyncHTTPTransport, 'handle_async_request', dispatch))
        app = module.create_app(settings, model=model)
        store = app.state.store
        app.state.discovery.milvus = vectors.milvus
        setup_fixture(store, case, domain)
        with localhost_client(app, gemini) as client:
            response = client.post('/auth/login', json={'username': case.actor_id, 'password': PASSWORD})
            if response.status_code != 200 or response.json().get('rep', {}).get('id') != case.actor_id:
                raise RuntimeError('Isolated actor login failed')
            yield client, gemini, web_calls
