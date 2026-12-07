"""Verify Northwind read-back through localhost and restore only this run's CRM changes."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sqlite3
import time
import uuid

import httpx

from bdr_assistant.settings import ROOT, Settings


LEAD = 'l1'
REP = 'r2'
LEAD_SOURCE = 'crm:lead:l1'
CACHE = ROOT / '.cache' / 'crm-demo'
REPORTS = ROOT / 'evals' / 'reports'


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


@contextmanager
def connect(write=False):
    uri = Settings().db_path.resolve().as_uri()
    db = sqlite3.connect(uri + ('?mode=rw' if write else '?mode=ro'), uri=True, timeout=15)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        yield db
    finally:
        db.close()


def stage_state(db):
    row = db.execute('SELECT stage, updated_at FROM leads WHERE id=?', (LEAD,)).fetchone()
    require(row, 'Northwind lead is missing.')
    return dict(row)


def rows_for_lead(db, table):
    return [dict(row) for row in db.execute(f'SELECT * FROM {table} WHERE lead_id=? ORDER BY id', (LEAD,))]


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def baseline(db):
    row = db.execute('''SELECT l.*, a.name FROM leads l JOIN accounts a ON a.id=l.account_id
                        WHERE l.id=?''', (LEAD,)).fetchone()
    require(row and (row['name'], row['account_id'], row['contact_id'], row['owner_rep_id']) ==
            ('Northwind Traders', 'a1', 'c1', REP), 'Northwind identity or owner changed.')
    return {
        'stage': stage_state(db),
        'related': {
            table: {'ids': [item['id'] for item in items], 'fingerprint': fingerprint(items)}
            for table in ('activities', 'tasks')
            for items in [rows_for_lead(db, table)]
        },
    }


def committed_operation(db, proposal):
    row = db.execute('SELECT response FROM idempotency_keys WHERE key=?',
                     (proposal['id'] + ':0',)).fetchone()
    return json.loads(row['response'])['body'] if row else None


def restore(path, manifest):
    if 'restoration' in manifest:
        return manifest['restoration']
    counts = {'stage_restored': False, 'notes_removed': 0, 'tasks_removed': 0, 'proposals_cancelled': 0}
    # A confirm request may continue on the server after a lost client response.
    # Refuse to clean up while an owned confirmation can still write.
    for _ in range(31):
        with connect() as db:
            busy = any(db.execute('''SELECT 1 FROM turn_requests WHERE conversation_id=?
                                     AND request_id=? AND status='running' ''',
                                  (item['conversation'], item['confirm_request'])).fetchone()
                       for item in manifest['proposals'] if item.get('confirm_request'))
        if not busy:
            break
        time.sleep(1)
    require(not busy, 'A confirmation is still unresolved. Re-run --restore after checking the server.')

    with connect(write=True) as db:
        before = manifest['baseline']
        current = baseline(db)
        for item in manifest['proposals']:
            pending = db.execute('SELECT * FROM pending WHERE id=?', (item['id'],)).fetchone()
            result = committed_operation(db, item)
            if pending is None:
                require(result is None, 'A committed receipt is missing its proposal. Restoration stopped.')
                continue
            require((pending['rep_id'], pending['conversation_id'], pending['kind']) ==
                    (REP, item['conversation'], 'write'), 'Proposal ownership changed.')
            if not item.get('confirm_request'):
                require(result is None and pending['status'] != 'completed',
                        'A demo proposal was committed outside this verifier. Restoration stopped.')
                if pending['status'] == 'pending':
                    db.execute("UPDATE pending SET status='cancelled' WHERE id=?", (item['id'],))
                    counts['proposals_cancelled'] += 1
                continue
            expected = item['operation']
            stored_operations = json.loads(pending['payload'])['operations']
            require(stored_operations == [expected], 'Stored proposal changed.')
            if result:
                action = expected['action']
                payload = expected['payload']
                if action == 'stage':
                    require(result.get('id') == LEAD and result.get('stage') == payload['stage']
                            and result.get('updated_at'), 'Stage receipt has no exact committed version.')
                    if current['stage'] != before['stage']:
                        require(current['stage'] == {'stage': result['stage'], 'updated_at': result['updated_at']},
                                'Northwind changed after this run. Stage restoration stopped.')
                        db.execute('UPDATE leads SET stage=?, updated_at=? WHERE id=?',
                                   (before['stage']['stage'], before['stage']['updated_at'], LEAD))
                        counts['stage_restored'] = True
                else:
                    table = 'activities' if action == 'note' else 'tasks'
                    ident = result.get('id')
                    require(ident and ident not in before['related'][table]['ids'],
                            'The receipt overlaps an original CRM row.')
                    row = db.execute(f'SELECT * FROM {table} WHERE id=?', (ident,)).fetchone()
                    if row:
                        fields = (
                            {'lead_id': LEAD, 'contact_id': 'c1', 'created_by': REP,
                             'type': 'note', 'summary': payload['summary']}
                            if action == 'note' else
                            {'lead_id': LEAD, 'owner_rep_id': REP, 'status': 'open',
                             'due_at': payload['due_at'], 'description': payload['description']}
                        )
                        require(all(row[key] == value for key, value in fields.items()),
                                'A test-created row was edited. Restoration stopped.')
                        require(not item.get('committed_row') or fingerprint(dict(row)) == item['committed_row'],
                                'A test-created row version changed. Restoration stopped.')
                        db.execute(f'DELETE FROM {table} WHERE id=?', (ident,))
                        counts['notes_removed' if action == 'note' else 'tasks_removed'] += 1
            if pending['status'] in ('pending', 'approved'):
                db.execute("UPDATE pending SET status='cancelled' WHERE id=?", (item['id'],))
                counts['proposals_cancelled'] += 1
        restored = baseline(db)
        counts['baseline_matches'] = restored == before
        # Other users' newly added records are preserved. Verify the original rows independently.
        counts['original_related_rows_match'] = all(
            fingerprint([item for item in rows_for_lead(db, table) if item['id'] in original['ids']])
            == original['fingerprint'] for table, original in before['related'].items()
        )
        db.commit()
    manifest['restoration'] = counts
    save_json(path, manifest)
    return counts


class Demo:
    def __init__(self, client, path, manifest, report):
        self.client = client
        self.path = path
        self.manifest = manifest
        self.report = report

    def post(self, path, body, label):
        response = self.client.post(path, json=body)
        answer = response.json()
        step = {'step': label, 'status': response.status_code, 'kind': answer.get('kind'),
                'code': answer.get('code') or answer.get('error', {}).get('code'),
                'trace_id': answer.get('trace_id')}
        self.report['calls'].append(step)
        print(json.dumps(step), flush=True)
        require(response.is_success, f'{label} HTTP {response.status_code}.')
        return answer

    def conversation(self):
        cid = self.post('/conversations', {}, 'New demo conversation')['id']
        with connect() as db:
            row = db.execute('SELECT rep_id FROM conversations WHERE id=?', (cid,)).fetchone()
            require(row and row['rep_id'] == REP, 'Localhost is not using the expected CRM database and demo rep.')
        self.manifest['conversations'].append(cid)
        save_json(self.path, self.manifest)
        return cid

    def turn(self, cid, message, label):
        answer = self.post(f'/conversations/{cid}/messages',
                           {'message': message, 'mode': 'live', 'request_id': uuid.uuid4().hex}, label)
        if answer.get('kind') == 'target_confirmation':
            candidates = [item for item in answer['candidates']
                          if (item.get('account_id'), item.get('contact_id'), item.get('lead_id')) == ('a1', 'c1', LEAD)]
            require(len(candidates) == 1, 'Expected one exact Northwind target.')
            answer = self.post(f'/conversations/{cid}/select',
                               {'pending_id': answer['pending_id'], 'candidate_ref': candidates[0]['candidate_ref'],
                                'request_id': uuid.uuid4().hex}, label + ' target selection')
        return answer

    def change(self, cid, action, prompt, fields):
        with connect() as db:
            before = baseline(db)
        if action == 'stage':
            require(before == self.manifest['baseline'], 'Northwind changed since the demo baseline.')
        proposal = self.turn(cid, prompt, 'Propose ' + action)
        require(proposal.get('kind') == 'write_confirmation', f'{action} proposal was not returned.')
        item = {'id': proposal['proposal_id'], 'conversation': cid}
        self.manifest['proposals'].append(item)
        save_json(self.path, self.manifest)
        operations = proposal.get('operations', [])
        require(len(operations) == 1 and operations[0]['lead_id'] == LEAD and operations[0]['action'] == action,
                f'{action} proposal targets an unexpected operation.')
        require(operations[0]['payload'] == fields, f'{action} proposal payload differs from the request.')
        with connect() as db:
            require(baseline(db) == before, f'{action} proposal changed CRM before confirmation.')
        self.report['checks'][action + '_gated'] = True
        item['operation'] = operations[0]
        item['confirm_request'] = uuid.uuid4().hex
        save_json(self.path, self.manifest)
        reply = self.post(f'/conversations/{cid}/confirm', {'proposal_id': item['id'], 'confirm': True,
                          'request_id': item['confirm_request']}, 'Confirm ' + action)
        require(reply.get('kind') == 'write_result', f'{action} confirmation did not complete.')
        with connect() as db:
            receipt = committed_operation(db, item)
            require(receipt and reply['outcomes'][0]['result'] == receipt, f'{action} receipt differs from SQLite.')
            if action == 'stage':
                require(stage_state(db) == {'stage': fields['stage'], 'updated_at': receipt.get('updated_at')},
                        'Stage or committed version differs from SQLite.')
            else:
                table = 'activities' if action == 'note' else 'tasks'
                row = next((row for row in rows_for_lead(db, table) if row['id'] == receipt['id']), None)
                require(row and all(row[key] == value for key, value in fields.items()),
                        f'{action} fields differ from SQLite.')
                item['committed_row'] = fingerprint(row)
                save_json(self.path, self.manifest)
        self.report['checks'][action + '_committed'] = True
        return receipt['id']

    def readback(self, cid, note_id, task_id, prompt, label):
        reply = self.turn(cid, prompt, label)
        require(reply.get('kind') == 'answer', f'{label} did not answer the CRM question.')
        refs = {LEAD_SOURCE, 'crm:activity:' + note_id, 'crm:task:' + task_id}
        sources = reply.get('sources', {})
        require(refs <= sources.keys(), f'{label} missing fresh stage, note or task source.')
        claims = reply.get('claims', [])
        cited = {ref for claim in claims for ref in claim.get('sources', [])}
        require(refs <= cited, f'{label} missing a stage, note or task citation.')
        require(sources[LEAD_SOURCE]['data']['stage'] == 'Meeting Booked', f'{label} stage evidence is stale.')
        marker = '[CRM demo ' + self.manifest['run'] + ']'
        require(sources['crm:activity:' + note_id]['data']['summary'].startswith(marker),
                f'{label} note evidence does not match the current run.')
        require(sources['crm:task:' + task_id]['data']['description'].startswith(marker),
                f'{label} task evidence does not match the current run.')
        require(any('meeting booked' in claim['text'].casefold() for claim in claims),
                f'{label} omitted the confirmed stage.')
        require(any('backlog' in claim['text'].casefold()
                    and 'crm:activity:' + note_id in claim.get('sources', []) for claim in claims),
                f'{label} omitted the recorded warehouse backlog.')
        require(any('crm:task:' + task_id in claim.get('sources', [])
                    and any(word in claim['text'].casefold() for word in ('call', 'handoff')) for claim in claims),
                f'{label} omitted the recorded follow-up action.')
        self.report['checks'][label] = True
        return reply

    def original_icp(self, cid, label):
        reply = self.turn(cid, 'Using CRM only, does Northwind Traders meet our ICP criteria?', label)
        claims = reply.get('claims', [])
        pain = next((claim for claim in claims if claim['text'].startswith('Recent process pain: unknown')), {})
        require(reply.get('title') == 'ICP qualification: Insufficient evidence for a verdict'
                and sum(': met ' in claim['text'] for claim in claims) == 3
                and 'no explicit current process pain' in pain.get('text', '').casefold()
                and 'crm:activity:x1' in pain.get('sources', []),
                f'{label} did not verify three met criteria and unknown pain against the original pilot note.')
        self.report['checks'][label] = True

    def run(self):
        cid = self.conversation()
        first = self.turn(cid, 'Using CRM only, prepare a call brief for Priya Shah, VP Operations at Northwind Traders.',
                          'Northwind CRM brief')
        require(first.get('kind') == 'answer' and LEAD_SOURCE in first.get('sources', {}),
                'Initial CRM brief did not use the Northwind lead.')
        self.report['checks']['initial_crm_brief'] = True
        self.original_icp(cid, 'initial_icp_pain_unknown')
        draft = self.turn(cid, 'Draft an outreach email to Priya Shah at Northwind Traders.', 'Northwind outreach draft')
        require(draft.get('kind') == 'draft', 'Northwind outreach did not produce a draft.')
        self.report['checks']['outreach_draft'] = True

        marker = '[CRM demo ' + self.manifest['run'] + ']'
        note = (marker + ' Fictional demo discussion: Priya reported that manual warehouse exception routing '
                'causes an operations backlog every week and asked to review the handoff in a pilot.')
        due = (datetime.now(timezone.utc) + timedelta(days=14)).replace(hour=14, minute=0, second=0, microsecond=0)
        due_at = due.isoformat()
        description = marker + ' Call Priya to review the warehouse exception routing handoff.'
        self.change(cid, 'stage', 'Mark Northwind Traders lead l1 as Meeting Booked.', {'stage': 'Meeting Booked'})
        note_id = self.change(cid, 'note', 'Log this exact note on Northwind Traders lead l1: ' + note,
                              {'summary': note})
        task_id = self.change(cid, 'task', f'Create a follow-up call task for Northwind Traders lead l1 at {due_at}. '
                              f'Use this exact task description: {description}',
                              {'lead_id': LEAD, 'due_at': due_at, 'description': description})

        self.readback(cid, note_id, task_id,
                      'From CRM only, what is the current lead stage, what did our latest discussion note say, '
                      'and what open follow-up task is recorded for Northwind Traders?', 'same_conversation_readback')
        fresh = self.conversation()
        reply = self.readback(fresh, note_id, task_id,
                              'Using CRM records only, summarize the current stage, latest discussion note and open task for '
                              'Northwind Traders lead l1. Suggest one question grounded in the latest discussion note.',
                              'fresh_conversation_readback')
        questions = ' '.join(reply.get('open_questions', [])).casefold()
        require(any(term in questions for term in ('exception', 'routing', 'backlog', 'handoff')),
                'Fresh follow-up question was not grounded in the recorded discussion.')
        self.report['checks']['follow_up_question_grounded'] = True
        qualification = self.turn(fresh, 'Using CRM only, does Northwind Traders meet our ICP criteria?',
                                  'Northwind ICP after fictional discussion note')
        require(qualification.get('title') == 'ICP qualification: Insufficient evidence for a verdict'
                and any(claim['text'].startswith('Recent process pain: unknown')
                        and 'no explicit current process pain' in claim['text'].casefold()
                        for claim in qualification.get('claims', [])),
                'The explicitly fictional demo note must leave actual process pain unknown.')
        self.report['checks']['fictional_note_does_not_establish_actual_pain'] = True


@contextmanager
def local_demo(path, manifest, report):
    password = Settings().password_for(REP)
    require(password, 'Local demo password is unavailable.')
    with httpx.Client(base_url='http://127.0.0.1:8080', timeout=135, trust_env=False,
                      headers={'Origin': 'http://localhost:5173'}) as client:
        response = client.post('/auth/login', json={'username': REP, 'password': password})
        require(response.is_success and client.cookies, 'Miguel demo login failed.')
        yield Demo(client, path, manifest, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--live', action='store_true', help='Test the configured localhost app and restore test changes.')
    mode.add_argument('--restore', type=Path, help='Recover an interrupted run using its saved manifest.')
    options = parser.parse_args()
    if options.restore:
        path = options.restore.resolve()
        require(path.parent == CACHE.resolve() and path.suffix == '.json', 'Recovery requires a CRM demo cache manifest.')
        manifest = json.loads(path.read_text(encoding='utf-8'))
        result = restore(path, manifest)
        print(json.dumps(result))
        return int(not (result['baseline_matches'] and result['original_related_rows_match']))

    run = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid.uuid4().hex[:8]
    path = CACHE / f'{run}.json'
    with connect() as db:
        manifest = {'run': run, 'baseline': baseline(db), 'conversations': [], 'proposals': []}
    save_json(path, manifest)
    report = {'run': run, 'checks': {}, 'calls': [], 'status': 'failed'}
    report_path = REPORTS / f'crm-readback-{run}.json'
    try:
        with local_demo(path, manifest, report) as demo:
            demo.run()
        report['status'] = 'pass'
    except RuntimeError as exc:
        report['failure'] = str(exc)
    except (httpx.HTTPError, sqlite3.Error, ValueError, KeyError) as exc:
        report['failure'] = type(exc).__name__
    finally:
        try:
            report['restoration'] = restore(path, manifest)
            if not (report['restoration']['baseline_matches']
                    and report['restoration']['original_related_rows_match']):
                report['status'] = 'failed'
        except RuntimeError as exc:
            report.update(status='restoration_required', restoration_failure=str(exc))
        except (sqlite3.Error, OSError, ValueError, KeyError) as exc:
            report.update(status='restoration_required', restoration_failure=type(exc).__name__)
        if report['status'] == 'pass':
            try:
                with local_demo(path, manifest, report) as demo:
                    demo.original_icp(demo.conversation(), 'restored_icp_pain_unknown')
            except RuntimeError as exc:
                report.update(status='failed', failure=str(exc))
            except (httpx.HTTPError, sqlite3.Error, OSError, ValueError, KeyError) as exc:
                report.update(status='failed', failure=type(exc).__name__)
        save_json(report_path, report)
        print(f'{report["status"]}: {report_path}')
        if report['status'] == 'restoration_required':
            print(f'Recovery manifest: {path}')
    return int(report['status'] != 'pass')


if __name__ == '__main__':
    raise SystemExit(main())
