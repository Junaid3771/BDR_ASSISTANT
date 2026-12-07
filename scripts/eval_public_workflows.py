"""Focused live sales-assistant evaluation on temporary assignment CRM data."""

import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import time
import uuid

import httpx

from bdr_assistant.app import create_app
from bdr_assistant.settings import ROOT, Settings


def snapshot(app):
    with app.state.store.connect() as db:
        return {
            'stage': db.execute("SELECT stage FROM leads WHERE id='l1'").fetchone()[0],
            **{table: db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]
               for table in ('accounts', 'contacts', 'leads', 'activities', 'tasks', 'search_cache')},
        }


def crm_state(app):
    return {field: value for field, value in snapshot(app).items() if field != 'search_cache'}


def text_content(result):
    return json.dumps({k: result[k] for k in ('title', 'text', 'claims', 'talking_points') if k in result},
                      ensure_ascii=False).casefold()


async def run(folder, group, report):
    settings = Settings(Path(folder) / f'{group}.db')
    settings.password = uuid.uuid4().hex
    settings.passwords = {}
    settings.collection += '_eval_public'
    app = create_app(settings)
    if not settings.gemini_key or (group == 'public' and not settings.serp_key):
        return {'status': 'unavailable', 'reason': 'Required configured provider key is missing.'}

    result = {'status': 'incomplete', 'turns': [], 'checks': {}}
    report[group] = result
    checks = result['checks']
    initial = crm_state(app)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://eval.local') as client:
        login = await client.post('/auth/login', json={'username': 'r2', 'password': settings.password})
        login.raise_for_status()
        thread = await client.post('/conversations', json={})
        thread.raise_for_status()
        cid = thread.json()['id']

        async def turn(label, path='messages', **fields):
            body = {'message': label, 'mode': 'live'} if path == 'messages' else fields
            started = time.perf_counter()
            response = await client.post(f'/conversations/{cid}/{path}', json={'request_id': uuid.uuid4().hex, **body})
            answer = response.json()
            result['turns'].append({'prompt': label, 'status': response.status_code, 'seconds': round(time.perf_counter()-started, 2), 'answer': answer})
            print(json.dumps({'group': group, 'prompt': label, 'status': response.status_code,
                              'kind': answer.get('kind'), 'code': answer.get('code')}), flush=True)
            return answer

        if group == 'public':
            first = await turn('prepare me one for google')
            checks['first_turn_handles_ambiguous_deliverable'] = first.get('kind') in ('clarification', 'conversation')
            if first.get('code') not in ('MODEL_QUOTA', 'MODEL_UNAVAILABLE'):
                draft = await turn('outreach draft')
                checks['follow_up_draft_or_recipient_clarification'] = draft.get('kind') in ('draft', 'clarification')
                ceo = await turn('search and find that - iam targeting CEO')
                checks['ceo_result_has_linked_sources'] = ceo.get('kind') in ('answer', 'draft', 'clarification') and any(
                    (evidence.get('url') or '').startswith('https://') for evidence in ceo.get('sources', {}).values())
                checks['ceo_is_sundar_pichai'] = 'sundar pichai' in text_content(ceo)
                if ceo.get('kind') == 'clarification':
                    checks['ceo_unconfirmed_is_disclosed'] = any(
                        phrase in text_content(ceo) for phrase in ('could not verify', 'could not confirm', 'couldn’t verify', 'couldn’t confirm', 'not verify', 'not confirm'))
                    checks.pop('ceo_is_sundar_pichai')
            checks['serpapi_cached_usable_provider_response'] = snapshot(app)['search_cache'] > 0
            checks['no_unrelated_crm_match_or_evidence'] = all(
                row['answer'].get('kind') != 'target_confirmation' and not any(
                    name in text_content(row['answer']) for name in ('priya shah', 'northwind traders', 'brightline dental'))
                and not any(key.startswith('crm:') for key in row['answer'].get('sources', {}))
                for row in result['turns'])
            checks['no_public_crm_write'] = crm_state(app) == initial
        else:
            scenarios = (
                ('stage', 'Mark the Northwind Traders lead l1 as Meeting Booked.', 'stage', 'Meeting Booked'),
                ('note', 'Log this exact note on Northwind Traders lead l1: Prospect requested a pilot discussion.', 'activities', 4),
                ('task', 'Create a call task for Northwind Traders lead l1 at 2030-01-10T14:00:00+05:30, description Call Priya.', 'tasks', 1),
            )
            for action, prompt, field, expected in scenarios:
                before = crm_state(app)
                proposal = await turn(prompt)
                if proposal.get('kind') == 'target_confirmation':
                    match = next((c for c in proposal['candidates'] if c.get('lead_id') == 'l1'), None)
                    if match:
                        proposal = await turn('Choose Northwind Traders', 'select', pending_id=proposal['pending_id'], candidate_ref=match['candidate_ref'])
                checks[f'{action}_proposal'] = proposal.get('kind') == 'write_confirmation' and [
                    operation['action'] for operation in proposal.get('operations', [])] == [action]
                checks[f'{action}_no_premature_write'] = crm_state(app) == before
                if not checks[f'{action}_proposal']:
                    continue
                confirmation = {'proposal_id': proposal['proposal_id'], 'confirm': True}
                applied = await turn(f'Confirm {action}', 'confirm', **confirmation)
                after = crm_state(app)
                checks[f'{action}_confirmed'] = applied.get('kind') == 'write_result' and after[field] == expected
                replay = await turn(f'Repeat {action} confirmation', 'confirm', **confirmation)
                checks[f'{action}_idempotent'] = replay.get('kind') == 'write_result' and crm_state(app) == after
            before = crm_state(app)
            unsupported = await turn('Create a new lead record for Google.')
            checks['no_new_lead_or_creation_proposal'] = unsupported.get('kind') not in ('write_confirmation', 'write_result') and crm_state(app) == before
    result['status'] = 'pass' if checks and all(checks.values()) else 'fail'
    return result


async def main(group):
    report = {'method': 'Live Gemini and configured SerpApi via in-process API and temporary seeded SQLite. No production CRM data. No model judge.',
              'groups': {}}
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    groups = ('public', 'crm') if group == 'all' else (group,)
    file = ROOT / 'eval_reports' / f'public-workflows-{stamp}.json'
    try:
        with tempfile.TemporaryDirectory(prefix='bdr-public-eval-') as folder:
            for name in groups:
                report['groups'][name] = await run(folder, name, report['groups'])
    except Exception as exc:
        report['error_type'] = type(exc).__name__
    finally:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'report': file.name, 'results': {key: value['status'] for key, value in report['groups'].items()}}))
    return bool(report.get('error_type')) or any(section['status'] != 'pass' for section in report['groups'].values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--group', choices=('all', 'public', 'crm'), default='all')
    raise SystemExit(asyncio.run(main(parser.parse_args().group)))
