from datetime import datetime, timezone
import json
import re
import time
from langfuse import observe
from .prospect import company_match, contains_identity, domain_name
from .store import fingerprint, now, uid

STAGES = ['New', 'Contacted', 'Interested', 'Meeting Booked', 'Disqualified']

class Problem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def row(db, table, record_id):
    # table is always a literal selected by code, never model/user input.
    result = db.execute(f'SELECT * FROM {table} WHERE id=?', (record_id,)).fetchone()
    if result is None:
        raise Problem(404, 'NOT_FOUND', 'Record not found.')
    return dict(result)


def allowed_account(db, rep_id, account_id):
    rep, account = row(db, 'reps', rep_id), row(db, 'accounts', account_id)
    if rep['segment'] != account['segment']:
        raise Problem(403, 'FORBIDDEN_SEGMENT', 'Access denied for this segment.')
    return account


def allowed_lead(db, rep_id, lead_id):
    lead, rep = row(db, 'leads', lead_id), row(db, 'reps', rep_id)
    if lead['segment'] != rep['segment']:
        raise Problem(403, 'FORBIDDEN_SEGMENT', 'Access denied for this segment.')
    account = allowed_account(db, rep_id, lead['account_id'])
    contact = row(db, 'contacts', lead['contact_id']) if lead['contact_id'] else None
    if contact and contact['account_id'] != account['id']:
        raise Problem(409, 'INCONSISTENT_RELATIONSHIP', 'CRM relationships need review.')
    return lead, account, contact


class CRM:
    def __init__(self, store):
        self.store = store

    @observe(name='Read permitted lead and account (get_lead)')
    def get_lead(self, rep_id, lead_id):
        with self.store.connect() as db:
            lead, account, contact = allowed_lead(db, rep_id, lead_id)
            return {**lead, 'account': account, 'contact': contact}

    @observe(name='Read permitted contact (get_contact)')
    def get_contact(self, rep_id, contact_id):
        with self.store.connect() as db:
            contact = row(db, 'contacts', contact_id)
            allowed_account(db, rep_id, contact['account_id'])
            return contact

    @observe(name='Read recent account activities (get_activities)')
    def get_activities(self, rep_id, account_id, limit):
        with self.store.connect() as db:
            allowed_account(db, rep_id, account_id)
            segment = row(db, 'reps', rep_id)['segment']
            rows = db.execute('''SELECT a.* FROM activities a JOIN leads l ON a.lead_id=l.id
                LEFT JOIN contacts c ON a.contact_id=c.id
                WHERE l.account_id=? AND l.segment=? AND (a.contact_id IS NULL OR c.account_id=l.account_id)
                ORDER BY a.occurred_at DESC,a.id DESC LIMIT ?''', (account_id, segment, limit+1)).fetchall()
            return {'items': [dict(x) for x in rows[:limit]], 'truncated': len(rows)>limit, 'limit': limit}

    @observe(name='Read permitted lead tasks (get_tasks)')
    def get_tasks(self, rep_id, lead_id, limit):
        with self.store.connect() as db:
            allowed_lead(db, rep_id, lead_id)
            rows = db.execute('''SELECT * FROM tasks WHERE lead_id=?
                ORDER BY (status='open') DESC, julianday(due_at), id LIMIT ?''',
                (lead_id, limit+1)).fetchall()
            return {'items': [dict(task) for task in rows[:limit]], 'truncated': len(rows)>limit, 'limit': limit}

    @observe(name='Read accessible identity metadata (candidates)')
    def candidates(self, rep_id, query='', prospect=None):
        with self.store.connect() as db:
            rep = row(db, 'reps', rep_id)
            # Exact-name denial stays inside the CRM; never return hidden candidates.
            for r in db.execute('SELECT name,domain,segment FROM accounts WHERE segment<>?',(rep['segment'],)):
                same_company=prospect and company_match(prospect.company,r['name'])
                requested_domain=domain_name(prospect.domain) if prospect and prospect.domain else None
                same_domain=requested_domain and requested_domain==domain_name(r['domain'] or '')
                if contains_identity(query,r['name']) or contains_identity(query,r['domain']) or same_company or same_domain:
                    raise Problem(403, 'FORBIDDEN_SEGMENT', 'Access denied for this segment.')
            for r in db.execute('''SELECT c.full_name FROM contacts c JOIN accounts a ON a.id=c.account_id
                                   WHERE a.segment<>?''',(rep['segment'],)):
                if contains_identity(query,r['full_name']) or (prospect and contains_identity(r['full_name'],prospect.contact)):
                    raise Problem(403, 'FORBIDDEN_SEGMENT', 'Access denied for this segment.')
            for r in db.execute('SELECT l.id,l.segment FROM leads l'):
                if r['segment'] != rep['segment'] and re.search(r'\b'+re.escape(r['id'])+r'\b', query, re.I):
                    raise Problem(403, 'FORBIDDEN_SEGMENT', 'Access denied for this segment.')
            rows = db.execute('''SELECT a.id account_id,a.name,a.domain,a.segment,c.id contact_id,c.full_name,c.title,l.id lead_id
                FROM accounts a LEFT JOIN contacts c ON c.account_id=a.id
                LEFT JOIN leads l ON l.account_id=a.id AND (l.contact_id=c.id OR (l.contact_id IS NULL AND c.id IS NULL)) AND l.segment=?
                WHERE a.segment=? ORDER BY a.id,c.id,l.id''', (rep['segment'],rep['segment'])).fetchall()
            result = []
            for r in rows:
                item = dict(r)
                item['candidate_ref'] = ':'.join([item['account_id'],item['contact_id'] or '',item['lead_id'] or ''])
                item['identity_hash'] = fingerprint(item)
                result.append(item)
            # Leads with no primary contact must remain discoverable even if account has contacts.
            for r in db.execute('''SELECT a.id account_id,a.name,a.domain,a.segment,l.id lead_id FROM leads l
                JOIN accounts a ON a.id=l.account_id WHERE l.contact_id IS NULL AND l.segment=? AND a.segment=?''',(rep['segment'],rep['segment'])):
                item={**dict(r),'contact_id':None,'full_name':None,'title':None}
                item['candidate_ref']=item['account_id']+'::'+item['lead_id']
                item['identity_hash']=fingerprint(item)
                if not any(x['candidate_ref']==item['candidate_ref'] for x in result): result.append(item)
            return result

    @observe(name='Validate current target and permission (validate_target)')
    def validate_target(self, rep_id, target):
        current = next((x for x in self.candidates(rep_id) if x['candidate_ref']==target['candidate_ref']), None)
        if not current:
            raise Problem(403, 'FORBIDDEN_SEGMENT', 'The selected record is no longer accessible. Select again.')
        if current['identity_hash'] != target['identity_hash']:
            raise Problem(409, 'TARGET_CHANGED', 'The target changed. Please select it again.')
        return current

    @observe(name='Commit confirmed CRM operation (write)')
    def write(self, rep_id, action, lead_id, payload, key, proposal_id, operation_index):
        with self.store.connect(True) as db:
            lead, account, contact = allowed_lead(db, rep_id, lead_id)
            if action=='stage' and payload['stage'] not in STAGES:
                raise Problem(409, 'INVALID_STAGE', 'Unknown lead stage.')
            if not key:
                raise Problem(422, 'VALIDATION_ERROR', 'Idempotency-Key is required.')
            if action=='task':
                try:
                    due = datetime.fromisoformat(payload['due_at'].replace('Z','+00:00'))
                    if due.tzinfo is None: raise ValueError()
                except ValueError:
                    raise Problem(422, 'VALIDATION_ERROR', 'due_at must include an explicit timezone.')
            expected = {'action':action, 'lead_id':lead_id, 'payload':payload}
            request_hash = fingerprint({'rep_id':rep_id, **expected})
            # Check actor/scope before replaying stored response.
            previous = db.execute('SELECT response FROM idempotency_keys WHERE key=?',(key,)).fetchone()
            if previous:
                saved=json.loads(previous['response'])
                if saved['fingerprint']!=request_hash:
                    raise Problem(409,'IDEMPOTENCY_CONFLICT','This key belongs to a different request.')
                return saved['body']
            pending=db.execute('SELECT * FROM pending WHERE id=?',(proposal_id or '',)).fetchone()
            if not pending or pending['rep_id']!=rep_id or pending['kind']!='write' or pending['status']!='approved' or pending['expires_at']<time.time():
                raise Problem(409,'CONFIRMATION_REQUIRED','An explicit confirmed proposal is required.')
            plan=json.loads(pending['payload'])
            operations=plan['operations']
            if operation_index is None or operation_index<0 or operation_index>=len(operations) or operations[operation_index]!=expected:
                raise Problem(409,'PROPOSAL_MISMATCH','Write does not match the confirmed proposal.')
            if key != proposal_id+':'+str(operation_index):
                raise Problem(409,'PROPOSAL_MISMATCH','Use the proposal operation idempotency key.')
            if plan['target']['account_id']!=account['id'] or plan['target']['contact_id']!=lead['contact_id']:
                raise Problem(409,'TARGET_CHANGED','CRM relationships changed after the proposal.')
            if action=='stage':
                if 'lead_version' in plan and (lead['updated_at']!=plan['lead_version'] or lead['stage']!=plan['current_stage']):
                    raise Problem(409,'STAGE_CHANGED','The current sales stage has changed. Ask for a new proposal to review it.')
                changed=lead['stage']!=payload['stage']
                updated_at=now()
                db.execute('UPDATE leads SET stage=?,updated_at=? WHERE id=?',(payload['stage'],updated_at,lead_id))
                response={'id':lead_id,'stage':payload['stage'],'changed':changed,'updated_at':updated_at}
            elif action=='note':
                note_id=uid()
                db.execute('INSERT INTO activities VALUES(?,?,?,?,?,?,?)',(note_id,lead_id,lead['contact_id'],'note',now(),payload['summary'],rep_id))
                response={'id':note_id,'lead_id':lead_id,'summary':payload['summary']}
            elif action=='task':
                task_id=uid()
                db.execute('INSERT INTO tasks VALUES(?,?,?,?,?,?)',(task_id,lead_id,rep_id,payload['due_at'],payload['description'],'open'))
                response={'id':task_id,**payload,'owner_rep_id':rep_id,'status':'open'}
            else:
                raise Problem(422,'VALIDATION_ERROR','Unknown operation.')
            db.execute('INSERT INTO idempotency_keys(key,response) VALUES(?,?)',(key,json.dumps({'fingerprint':request_hash,'body':response})))
            db.execute('INSERT INTO audit_log(request_id,rep_id,action,payload,status) VALUES(?,?,?,?,?)',(uid(),rep_id,'write:'+action,json.dumps(expected),'ok'))
            return response
